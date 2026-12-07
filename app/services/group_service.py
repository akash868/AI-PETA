from datetime import datetime, time as time_type, timezone
import logging
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.enums import AINotificationType
from app.models.course_model import Course
from app.models.course_subject_model import CourseSubject
from app.models.group_member_model import GroupMember
from app.models.group_model import Group
from app.models.group_schedule_model import GroupSchedule
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User
from app.services.ai_notification_service import create_notification
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def _utc_now_naive() -> datetime:
    """Return UTC time as a naive datetime for the project's DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_teacher_profile(
    db: Session,
    current_user: User,
) -> TeacherProfile:
    teacher_profile = (
        db.query(TeacherProfile)
        .filter(TeacherProfile.user_id == str(current_user.id))
        .first()
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher profile not found.",
        )

    return teacher_profile


def _get_owned_group(
    db: Session,
    group_id: str,
    current_user: User,
    *,
    for_update: bool = False,
) -> Group:
    query = db.query(Group).filter(
        Group.id == str(group_id),
        Group.created_by == str(current_user.id),
    )

    if for_update:
        query = query.with_for_update()

    group = query.first()

    if group is None:
        # Do not disclose whether another teacher owns this group.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found.",
        )

    return group


def _get_course_for_teacher(
    db: Session,
    course_id: str,
    teacher_profile: TeacherProfile,
) -> Course:
    course = (
        db.query(Course)
        .filter(Course.id == str(course_id))
        .first()
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    if not course.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The selected course is inactive.",
        )

    # A course with an assigned instructor can only be used by that teacher.
    # Courses without an assigned instructor remain selectable.
    if (
        course.instructor_teacher_profile_id is not None
        and str(course.instructor_teacher_profile_id)
        != str(teacher_profile.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to manage classes for this course.",
        )

    return course


def _normalize_schedule_entries(
    schedules: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Validate recurring weekly schedule entries before persistence."""
    normalized: list[dict[str, Any]] = []

    for index, item in enumerate(schedules or []):
        try:
            day_of_week = int(item["day_of_week"])
            start_time = item["start_time"]
            end_time = item["end_time"]
            if isinstance(start_time, str):
                start_time = time_type.fromisoformat(start_time)
            if isinstance(end_time, str):
                end_time = time_type.fromisoformat(end_time)
            timezone_name = str(item.get("timezone") or "Asia/Kolkata").strip()
            is_active = bool(item.get("is_active", True))
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid schedule entry at position {index + 1}.",
            ) from exc

        if day_of_week < 0 or day_of_week > 6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Schedule day_of_week must be between 0 (Monday) and 6 (Sunday).",
            )

        if end_time <= start_time:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Schedule end_time must be later than start_time.",
            )

        try:
            ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid IANA timezone: {timezone_name}.",
            ) from exc

        normalized.append(
            {
                "day_of_week": day_of_week,
                "start_time": start_time,
                "end_time": end_time,
                "timezone": timezone_name,
                "is_active": is_active,
            }
        )

    return normalized


def _replace_group_schedules(
    db: Session,
    group: Group,
    schedules: list[dict[str, Any]],
) -> None:
    """Replace the complete recurring timetable for a group.

    An empty list clears all schedule entries. This helper is called inside
    the parent create/update transaction.
    """
    group.schedules.clear()
    db.flush()

    for schedule_data in schedules:
        group.schedules.append(
            GroupSchedule(**schedule_data)
        )


def _group_load_options():
    return (
        selectinload(Group.course)
        .selectinload(Course.course_subjects)
        .selectinload(CourseSubject.subject),
        selectinload(Group.members),
        selectinload(Group.schedules),
    )


def _serialize_group(group: Group) -> dict[str, Any]:
    course = group.course

    subjects = []
    if course is not None:
        for course_subject in course.course_subjects:
            subject = course_subject.subject
            if subject is not None:
                subjects.append(
                    {
                        "id": str(subject.id),
                        "name": subject.name,
                    }
                )

    active_student_count = sum(
        1 for member in group.members if member.is_active
    )

    return {
        "id": str(group.id),
        "name": group.name,
        "description": group.description,
        "course_id": str(group.course_id) if group.course_id else None,
        "course_title": course.title if course is not None else None,
        "subjects": subjects,
        "schedules": [
            {
                "id": str(schedule.id),
                "day_of_week": schedule.day_of_week,
                "start_time": schedule.start_time,
                "end_time": schedule.end_time,
                "timezone": schedule.timezone,
                "is_active": schedule.is_active,
            }
            for schedule in group.schedules
        ],
        "total_students": active_student_count,
        "is_active": group.is_active,
        "created_by": str(group.created_by),
        "created_at": group.created_at,
        "updated_at": group.updated_at,
    }


# ---------------------------------------------------------------------
# Create class
# ---------------------------------------------------------------------


def create_group(
    db: Session,
    current_user: User,
    *,
    name: str,
    course_id: str,
    description: str | None = None,
    is_active: bool = True,
    schedules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a teacher-owned class and its recurring weekly timetable."""
    clean_name = (name or "").strip()

    if not clean_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Class name is required.",
        )

    if len(clean_name) > 255:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Class name cannot exceed 255 characters.",
        )

    teacher_profile = _get_teacher_profile(db, current_user)
    _get_course_for_teacher(db, course_id, teacher_profile)
    normalized_schedules = _normalize_schedule_entries(schedules)

    group = Group(
        name=clean_name,
        description=description.strip() if description else None,
        course_id=str(course_id),
        created_by=str(current_user.id),
        is_active=bool(is_active),
    )

    try:
        db.add(group)
        db.flush()
        _replace_group_schedules(db, group, normalized_schedules)
        db.commit()
        db.refresh(group)
        create_notification(
            db=db,
            user_id=str(current_user.id),
            student_profile_id=None,
            notification_type=AINotificationType.GROUP_CREATED,
            title="Group created successfully",
            message=f'Group "{group.name}" has been created successfully.',
            commit=True,
            group_id=str(group.id),
            target_route=f"/teacher/student-analytics/classes/{group.id}"
        )
    except Exception:
        db.rollback()
        raise

    # Load relationships used by the response serializer.
    group = (
        db.query(Group)
        .options(*_group_load_options())
        .filter(Group.id == group.id)
        .first()
    )

    return _serialize_group(group)


# ---------------------------------------------------------------------
# List classes and class details
# ---------------------------------------------------------------------


def get_teacher_groups(
    db: Session,
    current_user: User,
    *,
    search: str | None = None,
    is_active: bool | None = None,
) -> list[dict[str, Any]]:
    """Return classes created by the authenticated teacher."""
    query = (
        db.query(Group)
        .options(*_group_load_options())
        .filter(Group.created_by == str(current_user.id))
    )

    if is_active is not None:
        query = query.filter(Group.is_active.is_(is_active))

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Group.name.ilike(term),
                Group.description.ilike(term),
            )
        )

    groups = query.order_by(Group.created_at.desc()).all()
    return [_serialize_group(group) for group in groups]


def get_group_details(
    db: Session,
    group_id: str,
    current_user: User,
) -> dict[str, Any]:
    """Return one class and its course-subject and enrollment summary."""
    group = (
        db.query(Group)
        .options(*_group_load_options())
        .filter(
            Group.id == str(group_id),
            Group.created_by == str(current_user.id),
        )
        .first()
    )

    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found.",
        )

    return _serialize_group(group)


# ---------------------------------------------------------------------
# Update class
# ---------------------------------------------------------------------


def update_group(
    db: Session,
    group_id: str,
    current_user: User,
    updates: dict[str, Any],
) -> dict[str, Any]:
    """Update allowed class fields. Pass only fields supplied by the API."""
    allowed_fields = {
        "name",
        "description",
        "course_id",
        "is_active",
        "schedules",
    }
    unknown_fields = set(updates) - allowed_fields

    if unknown_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported class fields: {', '.join(sorted(unknown_fields))}",
        )

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field is required to update the class.",
        )

    group = _get_owned_group(
        db,
        group_id,
        current_user,
        for_update=True,
    )

    schedule_updated = "schedules" in updates

    if "name" in updates:
        name = (updates["name"] or "").strip()
        if not name or len(name) > 255:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Class name is required and cannot exceed 255 characters.",
            )
        group.name = name

    if "description" in updates:
        description = updates["description"]
        group.description = description.strip() if description else None

    if "course_id" in updates:
        course_id = updates["course_id"]
        if not course_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A course is required for a class.",
            )
        teacher_profile = _get_teacher_profile(db, current_user)
        _get_course_for_teacher(db, str(course_id), teacher_profile)
        group.course_id = str(course_id)

    if "is_active" in updates:
        group.is_active = bool(updates["is_active"])

    if "schedules" in updates:
        if updates["schedules"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide schedules as a list. Pass an empty list to clear the timetable.",
            )
        normalized_schedules = _normalize_schedule_entries(updates["schedules"])
        _replace_group_schedules(db, group, normalized_schedules)

    try:
        db.commit()
        db.refresh(group)
        create_notification(
            db=db,
            user_id=str(current_user.id),
            student_profile_id=None,
            notification_type=AINotificationType.GROUP_UPDATED,
            title="Group updated successfully",
            message=f'Group "{group.name}" has been updated successfully.',
            commit=True,
            group_id=str(group.id),
            target_route=f"/teacher/student-analytics/classes/{group.id}"
        )

    except Exception:
        db.rollback()
        raise

    # --------------------------------------------------
    # Notify enrolled students if timetable was updated
    # --------------------------------------------------

    if schedule_updated:
        try:
            enrolled_students = (
                db.query(
                    StudentProfile.id,
                    StudentProfile.user_id,
                )
                .join(
                    GroupMember,
                    GroupMember.student_profile_id == StudentProfile.id,
                )
                .filter(
                    GroupMember.group_id == str(group.id),
                    GroupMember.is_active.is_(True),
                )
                .all()
            )

            for student_profile_id, student_user_id in enrolled_students:

                create_notification(
                    db=db,
                    student_profile_id=str(student_profile_id),
                    user_id=str(student_user_id),
                    notification_type=(
                        AINotificationType.GROUP_SCHEDULE_UPDATED
                    ),
                    title="Group Schedule Updated",
                    message=(
                        f'The timetable for "{group.name}" '
                        "has been updated by your teacher. "
                        "Please check your class schedule."
                    ),
                    commit=False,
                )

            if enrolled_students:
                db.commit()

        except Exception:
            db.rollback()
            logger.exception(
                "Failed to notify students about group schedule update. "
                "Group ID: %s",
                group.id,
            )

    group = (
        db.query(Group)
        .options(*_group_load_options())
        .filter(Group.id == str(group_id))
        .first()
    )

    return _serialize_group(group)


# ---------------------------------------------------------------------
# Add students to a class
# ---------------------------------------------------------------------


def add_students_to_group(
    db: Session,
    group_id: str,
    student_profile_ids: list[str],
    current_user: User,
) -> dict[str, Any]:
    """Add students, or reactivate their existing soft-deleted membership."""

    normalized_ids = list(dict.fromkeys(
        str(student_id).strip()
        for student_id in student_profile_ids
        if student_id is not None and str(student_id).strip()
    ))

    if not normalized_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select at least one student.",
        )

    try:
        group = _get_owned_group(
            db,
            group_id,
            current_user,
            for_update=True,
        )

        group_id_value = str(group.id)
        group_name = group.name

        # Fetch student IDs and their associated user IDs.
        student_rows = (
            db.query(StudentProfile.id, StudentProfile.user_id)
            .filter(StudentProfile.id.in_(normalized_ids))
            .all()
        )

        student_user_map = {
            str(student_id): (
                str(user_id) if user_id is not None else None
            )
            for student_id, user_id in student_rows
        }

        missing_ids = [
            student_id
            for student_id in normalized_ids
            if student_id not in student_user_map
        ]

        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "One or more students were not found.",
                    "student_profile_ids": missing_ids,
                },
            )

        existing_memberships = (
            db.query(GroupMember)
            .filter(
                GroupMember.group_id == group_id_value,
                GroupMember.student_profile_id.in_(normalized_ids),
            )
            .with_for_update()
            .all()
        )

        membership_by_student = {
            str(member.student_profile_id): member
            for member in existing_memberships
        }

        already_active_ids = {
            student_id
            for student_id, member in membership_by_student.items()
            if member.is_active
        }

        ids_to_add = [
            student_id
            for student_id in normalized_ids
            if student_id not in already_active_ids
        ]

        added_ids = []
        reactivated_ids = []

        for student_id in ids_to_add:
            existing = membership_by_student.get(student_id)

            if existing is not None:
                existing.is_active = True
                existing.joined_at = _utc_now_naive()
                reactivated_ids.append(student_id)

            else:
                db.add(
                    GroupMember(
                        group_id=group_id_value,
                        student_profile_id=student_id,
                        joined_at=_utc_now_naive(),
                        is_active=True,
                    )
                )
                added_ids.append(student_id)

        # Commit enrollment changes first.
        db.commit()

    except Exception:
        db.rollback()
        raise

    # Create student notifications in a separate transaction.
    enrolled_ids = added_ids + reactivated_ids

    if enrolled_ids:
        try:
            for student_profile_id in enrolled_ids:
                create_notification(
                    db=db,
                    user_id=student_user_map[student_profile_id],
                    student_profile_id=student_profile_id,
                    notification_type=AINotificationType.STUDENT_ADDED_TO_GROUP,
                    title="Group enrollment updated",
                    message=(
                        f'You have been enrolled in the group "{group_name}".'
                    ),
                    commit=False,
                )

            db.commit()

        except Exception:
            db.rollback()
            logger.exception(
                "Failed to create enrollment notifications for group %s",
                group_id_value,
            )

    return {
        "message": "Student enrollment updated successfully.",
        "group_id": group_id_value,
        "added_student_profile_ids": added_ids,
        "reactivated_student_profile_ids": reactivated_ids,
        "already_enrolled_student_profile_ids": sorted(already_active_ids),
        "added_count": len(added_ids),
        "reactivated_count": len(reactivated_ids),
        "already_enrolled_count": len(already_active_ids),
    }


# ---------------------------------------------------------------------
# List/manage students in a class
# ---------------------------------------------------------------------


def get_group_students(
    db: Session,
    group_id: str,
    current_user: User,
    *,
    search: str | None = None,
    is_active: bool | None = True,
) -> list[dict[str, Any]]:
    """Return students enrolled in a teacher-owned class."""
    _get_owned_group(db, group_id, current_user)

    query = (
        db.query(GroupMember)
        .join(GroupMember.student_profile)
        .join(StudentProfile.user)
        .options(
            joinedload(GroupMember.student_profile).joinedload(
                StudentProfile.user
            )
        )
        .filter(GroupMember.group_id == str(group_id))
    )

    if is_active is not None:
        query = query.filter(GroupMember.is_active.is_(is_active))

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(term),
                User.email.ilike(term),
                User.registration_number.ilike(term),
            )
        )

    memberships = query.order_by(GroupMember.joined_at.desc()).all()

    return [
        {
            "membership_id": str(membership.id),
            "student_profile_id": str(membership.student_profile_id),
            "student_name": membership.student_profile.user.full_name,
            "email": membership.student_profile.user.email,
            "registration_number": (
                membership.student_profile.user.registration_number
            ),
            "grade": membership.student_profile.grade,
            "joined_at": membership.joined_at,
            "is_active": membership.is_active,
        }
        for membership in memberships
    ]


# ---------------------------------------------------------------------
# Remove student from a class (soft removal)
# ---------------------------------------------------------------------


def remove_student_from_group(
    db: Session,
    group_id: str,
    student_profile_id: str,
    current_user: User,
) -> dict[str, Any]:
    """Soft-remove a student by setting GroupMember.is_active to False."""
    try:
        group = _get_owned_group(
            db,
            group_id,
            current_user,
            for_update=True,
        )

        membership = (
            db.query(GroupMember)
            .filter(
                GroupMember.group_id == str(group.id),
                GroupMember.student_profile_id == str(student_profile_id),
                GroupMember.is_active.is_(True),
            )
            .with_for_update()
            .first()
        )

        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active student enrollment not found in this class.",
            )

        membership.is_active = False
        db.commit()
        create_notification(
            db=db,
            user_id=str(membership.student_profile.user_id),
            student_profile_id=str(student_profile_id),
            notification_type=AINotificationType.STUDENT_REMOVED_FROM_GROUP,
            title="Group enrollment updated",
            message=(
                f'You have been removed from the group "{group.name}".'
            ),
            commit=True,
        )

        return {
            "message": "Student removed from class successfully.",
            "group_id": str(group.id),
            "student_profile_id": str(student_profile_id),
        }

    except Exception:
        db.rollback()
        raise
