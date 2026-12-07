from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session,selectinload
from sqlalchemy import func, or_, union
from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_resource_model import (
    AssignmentResource,
    AssignmentResourceType,
)
from app.models.course_subject_model import CourseSubject
from app.models.subject_model import Subject
from app.schemas.assignment_schema import AssignmentResourceResponse,AssignmentResponse,AssignmentStatusUpdateRequest,AssignmentListResponse
from app.models.course_model import Course
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.group_model import Group
from app.models.student_profile_model import StudentProfile
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
    StudentCourseAssessment,
)
from app.models.user_model import User
from app.services.s3_service import S3Service, S3StorageError
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.assignment_submission_file_model import AssignmentSubmissionFile
from app.models.assignment_evaluation_model import AssignmentEvaluation
from app.models.assignment_feedback_model import AssignmentFeedback
from app.models.assignment_similarity_result_model import AssignmentSimilarityResult
from app.models.assignment_teacher_review_model import AssignmentTeacherReview
from app.services.ai_notification_service import create_notification 
from app.core.enums import AINotificationType
from app.models.group_member_model import GroupMember
s3_service = S3Service()

MAX_IMAGE_SIZE = 5 * 1024 * 1024       # 5 MB
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024   # 10 MB

IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/svg+xml",
}

DOCUMENT_MIME_TYPES = {
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/pdf",
    "text/plain",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
}

def get_resource_type(
    content_type: str | None,
) -> AssignmentResourceType:

    if content_type in IMAGE_MIME_TYPES:
        return AssignmentResourceType.IMAGE

    if content_type in DOCUMENT_MIME_TYPES:
        return AssignmentResourceType.DOCUMENT

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Unsupported file type: {content_type}. "
            "Allowed types are documents "
            "(DOC, DOCX, PDF, TXT, ODT, XLSX, CSV) "
            "and images "
            "(JPEG, PNG, GIF, WebP, SVG)."
        ),
    )

def _upload_resource(**kwargs) -> None:
    # Surface storage failures (e.g. missing AWS credentials) as a clear 502
    # instead of an unhandled 500; callers' HTTPException handlers roll back.
    try:
        s3_service.upload_fileobj(**kwargs)
    except S3StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to upload file to secure storage. Please try again later.",
        ) from exc


def validate_resource_file(
    file: UploadFile,
) -> tuple[AssignmentResourceType, int]:

    resource_type = get_resource_type(
        file.content_type,
    )

    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file cannot be empty.",
        )

    if resource_type == AssignmentResourceType.IMAGE:

        if file_size > MAX_IMAGE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Image file size cannot exceed 5 MB."
                ),
            )

    elif resource_type == AssignmentResourceType.DOCUMENT:

        if file_size > MAX_DOCUMENT_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Document file size cannot exceed 10 MB."
                ),
            )

    return resource_type, file_size

def get_assignment_student_profile_ids(
    db: Session,
    assignment: Assignment,
) -> set[str]:
    """
    Returns unique student profile IDs for an assignment, whether it was
    assigned to individual students or to groups.
    """
    student_ids: set[str] = set()
    group_ids: set[str] = set()

    for recipient in assignment.recipients:
        if recipient.student_profile_id:
            student_ids.add(str(recipient.student_profile_id))
        if recipient.group_id:
            group_ids.add(str(recipient.group_id))

    if group_ids:
        rows = (
            db.query(GroupMember.student_profile_id)
            .filter(
                GroupMember.group_id.in_(group_ids),
                GroupMember.is_active.is_(True),
            )
            .all()
        )
        student_ids.update(str(row[0]) for row in rows)

    # A student in several selected groups is notified only once.
    return student_ids


def get_assignment_publish_access_issues(
    db: Session,
    assignment: Assignment,
) -> list[str]:
    """
    Return human-readable issues that would make a published assignment
    invisible to its selected recipients on the student assignment page.
    """
    student_profile_ids = get_assignment_student_profile_ids(db, assignment)

    if not student_profile_ids:
        return ["select at least one active student or group member"]

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    enrolled_ids = {
        row[0]
        for row in (
            db.query(StudentCourseAssessment.student_profile_id)
            .filter(
                StudentCourseAssessment.course_id == assignment.course_id,
                StudentCourseAssessment.student_profile_id.in_(
                    student_profile_ids
                ),
                StudentCourseAssessment.enrollment_status
                == EnrollmentStatus.ACTIVE,
            )
            .all()
        )
    }

    entitled_ids = {
        row[0]
        for row in (
            db.query(Entitlement.student_id)
            .filter(
                Entitlement.course_id == assignment.course_id,
                Entitlement.student_id.in_(student_profile_ids),
                Entitlement.status == EntitlementStatus.ACTIVE,
                Entitlement.access_start_at <= now,
                or_(
                    Entitlement.access_expires_at.is_(None),
                    Entitlement.access_expires_at >= now,
                ),
            )
            .all()
        )
    }

    missing_enrollment = student_profile_ids - enrolled_ids
    missing_access = student_profile_ids - entitled_ids
    blocked_ids = missing_enrollment | missing_access

    if not blocked_ids:
        return []

    names_by_id = {
        profile_id: full_name or profile_id
        for profile_id, full_name in (
            db.query(StudentProfile.id, User.full_name)
            .join(User, User.id == StudentProfile.user_id)
            .filter(StudentProfile.id.in_(blocked_ids))
            .all()
        )
    }

    missing_names = [
        names_by_id.get(profile_id, profile_id)
        for profile_id in sorted(blocked_ids)
    ]
    shown = ", ".join(missing_names[:5])
    if len(missing_names) > 5:
        shown = f"{shown}, and {len(missing_names) - 5} more"

    issues = []
    if missing_enrollment:
        issues.append(f"not actively enrolled in this course: {shown}")
    if missing_access:
        issues.append(f"no active course access: {shown}")

    return issues

def build_assignment_response(
    assignment: Assignment,
) -> AssignmentResponse:

    resources = []

    for resource in assignment.resources:

        if resource.resource_type == AssignmentResourceType.LINK:
            resource_url = resource.resource_url

        else:
            resource_url = (
                s3_service.generate_presigned_url(
                    resource.file_key
                )
                if resource.file_key
                else None
            )

        resources.append(
            AssignmentResourceResponse(
                id=resource.id,
                resource_type=resource.resource_type,
                name=resource.name,
                resource_url=resource_url,
            )
        )

    student_profile_ids = [
        recipient.student_profile_id
        for recipient in assignment.recipients
        if recipient.student_profile_id
    ]

    group_ids = [
        recipient.group_id
        for recipient in assignment.recipients
        if recipient.group_id
    ]

    return AssignmentResponse(
        id=assignment.id,
        created_by=assignment.created_by,
        course_id=assignment.course_id,
        course_name=assignment.course.title if assignment.course.title else "",
        subject_id=assignment.subject_id,
        subject_name=assignment.subject.name if assignment.subject.name else "",
        title=assignment.title,
        description=assignment.description,
        instructions=assignment.instructions,
        due_at=assignment.due_at,
        status=assignment.status,
        published_at=assignment.published_at,
        resources=resources,
        student_profile_ids=student_profile_ids,
        group_ids=group_ids,
    )
    
async def create_assignment_service(
    db: Session,
    current_user: User,
    title: str,
    description: str,
    course_id: str,
    subject_id: str,
    instructions: str | None = None,
    due_at: datetime | None = None,
    resources: list[UploadFile] | None = None,
    resource_urls: list[str] | None = None,
    student_profile_ids: list[str] | None = None,
    group_ids: list[str] | None = None,
) -> Assignment:

    resources = resources or []
    resource_urls = resource_urls or []
    student_profile_ids = student_profile_ids or []
    group_ids = group_ids or []

    student_profile_ids = list(
        dict.fromkeys(student_profile_ids)
    )

    group_ids = list(
        dict.fromkeys(group_ids)
    )

    # if we want to remove duplicate resource URLs, we can uncomment the following line
    # resource_urls = list(
    #     dict.fromkeys(resource_urls)
    # )

    course = (
        db.query(Course)
        .filter(
            Course.id == course_id
        )
        .first()
    )

    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    subject = (
        db.query(Subject)
        .filter(Subject.id == subject_id)
        .first()
    )

    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject not found.",
        )

    if student_profile_ids:

        existing_student_ids = {
            row[0]
            for row in (
                db.query(StudentProfile.id)
                .filter(
                    StudentProfile.id.in_(
                        student_profile_ids
                    )
                )
                .all()
            )
        }

        invalid_student_ids = (
            set(student_profile_ids)
            - existing_student_ids
        )

        if invalid_student_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Invalid student profile IDs: "
                    + ", ".join(
                        invalid_student_ids
                    )
                ),
            )

    if group_ids:

        existing_group_ids = {
            row[0]
            for row in (
                db.query(Group.id)
                .filter(
                    Group.id.in_(group_ids)
                )
                .all()
            )
        }

        invalid_group_ids = (
            set(group_ids)
            - existing_group_ids
        )

        if invalid_group_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Invalid group IDs: "
                    + ", ".join(
                        invalid_group_ids
                    )
                ),
            )

    uploaded_keys: list[str] = []

    try:

        assignment = Assignment(
            created_by=current_user.id,
            course_id=course_id,
            subject_id=subject_id,
            title=title.strip(),
            description=description.strip(),
            instructions=(
                instructions.strip()
                if instructions
                else None
            ),
            due_at=due_at,
            status=AssignmentStatus.DRAFT,
            published_at=None,
        )

        db.add(assignment)

        db.flush()
        
        if len(resources) > 0:
            for file in resources:

                resource_type, file_size = (
                    validate_resource_file(file)
                )
                original_filename = file.filename or "file"

                # Generate unique S3 filename
                unique_filename = (
                    f"{uuid4()}_{original_filename}"
                )

                object_key = s3_service.build_s3_key(
                    "assignments",
                    assignment.id,
                    unique_filename,
                )

                # Make sure file pointer is at beginning
                file.file.seek(0)

                _upload_resource(
                    fileobj=file.file,
                    object_key=object_key,
                    content_type=(
                        file.content_type
                        or "application/octet-stream"
                    ),
                )

                uploaded_keys.append(object_key)

                resource = AssignmentResource(
                    assignment_id=assignment.id,
                    resource_type=resource_type,
                    name=original_filename,
                    file_key=object_key,
                    resource_url=None,
                    mime_type=file.content_type,
                    file_size=file_size,
                )

                db.add(resource)
                
        if len(resource_urls) > 0:
            for url in resource_urls:
                url = url.strip()
                if not url:
                    continue

                resource = AssignmentResource(
                    assignment_id=assignment.id,
                    resource_type=AssignmentResourceType.LINK,
                    name=url,
                    file_key=None,
                    resource_url=url,
                    mime_type=None,
                    file_size=None,
                )

                db.add(resource)

        assigned_at = datetime.now(timezone.utc)

        for student_profile_id in student_profile_ids:

            recipient = AssignmentRecipient(
                assignment_id=assignment.id,
                student_profile_id=student_profile_id,
                group_id=None,
                assigned_at=assigned_at,
            )

            db.add(recipient)

        for group_id in group_ids:

            recipient = AssignmentRecipient(
                assignment_id=assignment.id,
                student_profile_id=None,
                group_id=group_id,
                assigned_at=assigned_at,
            )

            db.add(recipient)

        db.commit()

        db.refresh(assignment)

        return build_assignment_response(assignment)


    except HTTPException:

        db.rollback()

        if uploaded_keys:
            s3_service.delete_multiple_files(
                uploaded_keys,
                raise_on_error=False,
            )

        raise

    except Exception:

        db.rollback()

        if uploaded_keys:
            s3_service.delete_multiple_files(
                uploaded_keys,
                raise_on_error=False,
            )

        raise

def get_assignment_by_id_service(
    db: Session,
    current_user: User,
    assignment_id: str,
) -> AssignmentResponse:

    assignment = (
        db.query(Assignment)
        .filter(
            Assignment.id == assignment_id,
            Assignment.created_by == current_user.id,
        )
        .first()
    )

    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        )

    return build_assignment_response(assignment)

def get_assignments_service(
    db: Session,
    current_user: User,
    search: str | None = None,
    status_filter: AssignmentStatus | None = None,
) -> AssignmentListResponse:

    base_query = db.query(Assignment).filter(
        Assignment.created_by == current_user.id,
    )

    total_assignments = base_query.count()

    published_assignments_count = (
        base_query
        .filter(Assignment.status == AssignmentStatus.PUBLISHED)
        .count()
    )

    pending_submission_count = (
        db.query(AssignmentSubmission)
        .join(
            Assignment,
            Assignment.id == AssignmentSubmission.assignment_id,
        )
        .filter(
            Assignment.created_by == current_user.id,
            AssignmentSubmission.status == AssignmentSubmissionStatus.DRAFT,
        )
        .count()
    )

    assignments_query = base_query

    if search and search.strip():
        search_term = f"%{search.strip()}%"

        assignments_query = assignments_query.filter(
            or_(
                Assignment.title.ilike(search_term),
                Assignment.description.ilike(search_term),
            )
        )

    if status_filter is not None:
        assignments_query = assignments_query.filter(
            Assignment.status == status_filter
        )

    assignments = (
        assignments_query
        .options(
            selectinload(Assignment.resources),
            selectinload(Assignment.recipients),
            selectinload(Assignment.course),
            selectinload(Assignment.subject),
        )
        .order_by(Assignment.created_at.desc())
        .all()
    )

    # One query each for group members and submitted learners across all
    # assignments, instead of one or two queries per assignment.
    group_assignment_group_ids = {
        group_id
        for assignment in assignments
        if assignment.recipients
        and assignment.recipients[0].student_profile_id is None
        and assignment.recipients[0].group_id is not None
        for group_id in (
            recipient.group_id
            for recipient in assignment.recipients
            if recipient.group_id is not None
        )
    }
    students_by_group: dict[str, set] = {}
    if group_assignment_group_ids:
        for group_id, student_id in (
            db.query(GroupMember.group_id, GroupMember.student_profile_id)
            .filter(GroupMember.group_id.in_(group_assignment_group_ids))
            .distinct()
        ):
            students_by_group.setdefault(group_id, set()).add(student_id)

    submitted_by_assignment: dict[str, set] = {}
    if assignments:
        for assignment_id, student_id in (
            db.query(
                AssignmentSubmission.assignment_id,
                AssignmentSubmission.student_profile_id,
            )
            .filter(
                AssignmentSubmission.assignment_id.in_(
                    [assignment.id for assignment in assignments]
                ),
                AssignmentSubmission.status.in_([
                    AssignmentSubmissionStatus.SUBMITTED,
                    AssignmentSubmissionStatus.EVALUATED,
                ]),
            )
            .distinct()
        ):
            submitted_by_assignment.setdefault(assignment_id, set()).add(
                student_id
            )

    # Overall counts across the teacher's assignments
    assigned_not_submitted_count = 0
    total_learners = 0
    submitted_learners = 0

    # Build each assignment response with its own learner counts
    assignment_responses = []

    for assignment in assignments:

        # Determine whether this assignment is assigned to individuals or groups
        recipients = assignment.recipients

        if recipients and recipients[0].student_profile_id is not None:
            assigned_student_ids = {
                recipient.student_profile_id
                for recipient in recipients
                if recipient.student_profile_id is not None
            }

        elif recipients and recipients[0].group_id is not None:
            group_ids = {
                recipient.group_id
                for recipient in recipients
                if recipient.group_id is not None
            }

            assigned_student_ids = {
                student_id
                for group_id in group_ids
                for student_id in students_by_group.get(group_id, ())
            }

        else:
            assigned_student_ids = set()

        # Submitted learners for this assignment
        submitted_student_ids = (
            submitted_by_assignment.get(assignment.id, set())
            & assigned_student_ids
        )

        assignment_total_learners = len(assigned_student_ids)
        assignment_submitted_learners = len(submitted_student_ids)
        assignment_not_submitted_learners = (
            assignment_total_learners - assignment_submitted_learners
        )

        total_learners += assignment_total_learners
        submitted_learners += assignment_submitted_learners
        assigned_not_submitted_count += assignment_not_submitted_learners

        assignment_response = build_assignment_response(assignment)

        assignment_response = assignment_response.model_copy(
            update={
                "total_learners": assignment_total_learners,
                "submitted_learners": assignment_submitted_learners,
                "not_submitted_learners": assignment_not_submitted_learners,
            }
        )

        assignment_responses.append(assignment_response)

    return AssignmentListResponse(
        total_assignments=total_assignments,
        published_assignments_count=published_assignments_count,
        pending_review_count=pending_submission_count,
        assigned_not_submitted_count=assigned_not_submitted_count,
        total_learners=total_learners,
        submitted_learners=submitted_learners,
        assignments=assignment_responses,
    )


def update_assignment_service(
    db: Session,
    current_user: User,
    assignment_id: str,
    payload,
    resources: list[UploadFile] | None = None,
) -> AssignmentResponse:

    resources = resources or []

    uploaded_keys: list[str] = []

    s3_keys_to_delete: list[str] = []

    try:
        assignment = (
            db.query(Assignment)
            .options(
                selectinload(Assignment.resources),
                selectinload(Assignment.recipients),
            )
            .filter(
                Assignment.id == assignment_id,
                Assignment.created_by == current_user.id,
            )
            .first()
        )

        if not assignment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )
            
        if assignment.status == AssignmentStatus.CLOSED:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Closed assignments cannot be updated.",
            )
        fields_set = payload.model_fields_set
        if "title" in fields_set:
            if payload.title is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Title is required.",
                )

            title = payload.title.strip()

            if not title:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Title cannot be empty.",
                )
            assignment.title = title

        if "description" in fields_set:

            if payload.description is None:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Description is required.",
                )

            description = payload.description.strip()

            if not description:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Description cannot be empty.",
                )

            assignment.description = description

        if "instructions" in fields_set:

            if payload.instructions is None:

                assignment.instructions = None

            else:

                instructions = payload.instructions.strip()

                assignment.instructions = (
                    instructions
                    if instructions
                    else None
                )

        if "due_at" in fields_set:

            assignment.due_at = payload.due_at

        if assignment.due_at is not None:

            now = datetime.now(timezone.utc)

            due_at = assignment.due_at

            # Database DateTime is currently naive.
            if due_at.tzinfo is None:

                now = now.replace(
                    tzinfo=None
                )

            if due_at <= now:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Due date must be in the future.",
                )

        if "course_id" in fields_set or "subject_id" in fields_set:

            new_course_id = (
                payload.course_id
                if "course_id" in fields_set
                else assignment.course_id
            )

            new_subject_id = (
                payload.subject_id
                if "subject_id" in fields_set
                else assignment.subject_id
            )

            course = (
                db.query(Course)
                .filter(Course.id == new_course_id)
                .first()
            )

            if not course:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Course not found.",
                )

            if not new_subject_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Subject ID is required.",
                )

            subject_mapping = (
                db.query(CourseSubject)
                .filter(
                    CourseSubject.course_id == new_course_id,
                    CourseSubject.subject_id == new_subject_id,
                )
                .first()
            )

            if not subject_mapping:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected subject does not belong to the selected course.",
                )

            assignment.course_id = new_course_id
            assignment.subject_id = new_subject_id    

        student_profile_ids: list[str] | None = None

        if "student_profile_ids" in fields_set:

            if payload.student_profile_ids is None:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Student profile IDs are required.",
                )

            student_profile_ids = list(
                dict.fromkeys(
                    payload.student_profile_ids
                )
            )

            if student_profile_ids:

                existing_student_ids = {
                    row[0]
                    for row in (
                        db.query(
                            StudentProfile.id
                        )
                        .filter(
                            StudentProfile.id.in_(
                                student_profile_ids
                            )
                        )
                        .all()
                    )
                }

                invalid_student_ids = (
                    set(student_profile_ids)
                    - existing_student_ids
                )

                if invalid_student_ids:

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            "Invalid student profile IDs: "
                            f"{sorted(invalid_student_ids)}"
                        ),
                    )

        group_ids: list[str] | None = None

        if "group_ids" in fields_set:

            if payload.group_ids is None:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Group IDs are required.",
                )

            group_ids = list(
                dict.fromkeys(
                    payload.group_ids
                )
            )

            if group_ids:

                existing_group_ids = {
                    row[0]
                    for row in (
                        db.query(
                            Group.id
                        )
                        .filter(
                            Group.id.in_(group_ids)
                        )
                        .all()
                    )
                }

                invalid_group_ids = (
                    set(group_ids)
                    - existing_group_ids
                )

                if invalid_group_ids:

                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            "Invalid group IDs: "
                            f"{sorted(invalid_group_ids)}"
                        ),
                    )

        remove_resource_ids: list[str] = []

        if "remove_resource_ids" in fields_set:

            remove_resource_ids = list(
                dict.fromkeys(
                    payload.remove_resource_ids or []
                )
            )

        resources_to_remove = []

        if remove_resource_ids:

            resources_to_remove = [
                resource
                for resource in assignment.resources
                if resource.id in remove_resource_ids
            ]

            found_resource_ids = {
                resource.id
                for resource in resources_to_remove
            }

            invalid_resource_ids = (
                set(remove_resource_ids)
                - found_resource_ids
            )

            if invalid_resource_ids:

                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=(
                        "Resource(s) not found: "
                        f"{sorted(invalid_resource_ids)}"
                    ),
                )

            for resource in resources_to_remove:

                # Save S3 key for deletion AFTER DB commit
                if (
                    resource.resource_type
                    != AssignmentResourceType.LINK
                    and resource.file_key
                ):
                    s3_keys_to_delete.append(
                        resource.file_key
                    )

                db.delete(resource)

        if "resource_urls" in fields_set:

            if payload.resource_urls is None:

                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Resource URLs are required.",
                )

            removed_ids = set(
                remove_resource_ids
            )

            existing_urls = {
                resource.resource_url.strip()
                for resource in assignment.resources
                if (
                    resource.id not in removed_ids
                    and resource.resource_type
                    == AssignmentResourceType.LINK
                    and resource.resource_url
                )
            }

            new_urls: set[str] = set()

            for url in payload.resource_urls:

                url = url.strip()

                if not url:
                    continue

                if url in existing_urls:
                    continue

                if url in new_urls:
                    continue

                new_urls.add(url)

                db.add(
                    AssignmentResource(
                        assignment_id=assignment.id,
                        resource_type=(
                            AssignmentResourceType.LINK
                        ),
                        name=url,
                        file_key=None,
                        resource_url=url,
                        mime_type=None,
                        file_size=None,
                    )
                )

        for file in resources:

            resource_type, file_size = (
                validate_resource_file(file)
            )

            original_filename = (
                file.filename or "file"
            )

            unique_filename = (
                f"{uuid4()}_{original_filename}"
            )

            object_key = (
                s3_service.build_s3_key(
                    "assignments",
                    assignment.id,
                    unique_filename,
                )
            )

            # Make sure pointer is at beginning
            file.file.seek(0)

            # Upload to S3
            _upload_resource(
                fileobj=file.file,
                object_key=object_key,
                content_type=(
                    file.content_type
                    or "application/octet-stream"
                ),
            )

            uploaded_keys.append(
                object_key
            )

            # Store ONLY object key in DB
            db.add(
                AssignmentResource(
                    assignment_id=assignment.id,
                    resource_type=resource_type,
                    name=original_filename,
                    file_key=object_key,
                    resource_url=None,
                    mime_type=file.content_type,
                    file_size=file_size,
                )
            )

        if (
            student_profile_ids is not None
            or group_ids is not None
        ):

            db.query(
                AssignmentRecipient
            ).filter(
                AssignmentRecipient.assignment_id
                == assignment.id
            ).delete(
                synchronize_session=False
            )

            assigned_at = datetime.now(
                timezone.utc
            )

            if student_profile_ids:

                for student_profile_id in (
                    student_profile_ids
                ):

                    db.add(
                        AssignmentRecipient(
                            assignment_id=assignment.id,
                            student_profile_id=(
                                student_profile_id
                            ),
                            group_id=None,
                            assigned_at=assigned_at,
                        )
                    )

            if group_ids:

                for group_id in group_ids:

                    db.add(
                        AssignmentRecipient(
                            assignment_id=assignment.id,
                            student_profile_id=None,
                            group_id=group_id,
                            assigned_at=assigned_at,
                        )
                    )

        db.flush()

        db.commit()
        
        if s3_keys_to_delete:

            s3_service.delete_multiple_files(
                s3_keys_to_delete,
                raise_on_error=False,
            )
            
        assignment = (
            db.query(Assignment)
            .options(
                selectinload(
                    Assignment.resources
                ),
                selectinload(
                    Assignment.recipients
                ),
            )
            .filter(
                Assignment.id == assignment_id
            )
            .first()
        )

        if not assignment:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found after update.",
            )

        return build_assignment_response(
            assignment
        )

    except HTTPException:

        db.rollback()

        # Delete newly uploaded files
        if uploaded_keys:

            s3_service.delete_multiple_files(
                uploaded_keys,
                raise_on_error=False,
            )

        raise

    except Exception:

        db.rollback()

        # Delete newly uploaded files
        if uploaded_keys:

            s3_service.delete_multiple_files(
                uploaded_keys,
                raise_on_error=False,
            )

        raise

def delete_assignment_service(
    db: Session,
    current_user: User,
    assignment_id: str,
) -> dict:

    s3_keys_to_delete: list[str] = []

    try:
        
        assignment = (
            db.query(Assignment)
            .options(
                selectinload(Assignment.resources),
                selectinload(Assignment.recipients),
            )
            .filter(
                Assignment.id == assignment_id,
                Assignment.created_by == current_user.id,
            )
            .first()
        )

        if not assignment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )

        # if assignment.status == AssignmentStatus.CLOSED:
        #     raise HTTPException(
        #         status_code=status.HTTP_400_BAD_REQUEST,
        #         detail="Closed assignments cannot be deleted.",
        #     )

        for resource in assignment.resources:

            if (
                resource.resource_type
                != AssignmentResourceType.LINK
                and resource.file_key
            ):
                s3_keys_to_delete.append(
                    resource.file_key
                )

        submission_ids = [
            row[0]
            for row in (
                db.query(AssignmentSubmission.id)
                .filter(
                    AssignmentSubmission.assignment_id
                    == assignment.id
                )
                .all()
            )
        ]

        if submission_ids:

            s3_keys_to_delete.extend(
                file_key
                for (file_key,) in (
                    db.query(
                        AssignmentSubmissionFile.file_url
                    )
                    .filter(
                        AssignmentSubmissionFile.submission_id.in_(
                            submission_ids
                        )
                    )
                    .all()
                )
                if file_key
            )

            evaluation_ids = [
                row[0]
                for row in (
                    db.query(AssignmentEvaluation.id)
                    .filter(
                        AssignmentEvaluation.submission_id.in_(
                            submission_ids
                        )
                    )
                    .all()
                )
            ]

            if evaluation_ids:
                db.query(AssignmentFeedback).filter(
                    AssignmentFeedback.evaluation_id.in_(
                        evaluation_ids
                    )
                ).delete(synchronize_session=False)

                db.query(AssignmentSimilarityResult).filter(
                    AssignmentSimilarityResult.evaluation_id.in_(
                        evaluation_ids
                    )
                ).delete(synchronize_session=False)

                db.query(AssignmentTeacherReview).filter(
                    AssignmentTeacherReview.evaluation_id.in_(
                        evaluation_ids
                    )
                ).delete(synchronize_session=False)

                db.query(AssignmentEvaluation).filter(
                    AssignmentEvaluation.id.in_(
                        evaluation_ids
                    )
                ).delete(synchronize_session=False)

            db.query(AssignmentSubmissionFile).filter(
                AssignmentSubmissionFile.submission_id.in_(
                    submission_ids
                )
            ).delete(synchronize_session=False)

            db.query(AssignmentSubmission).filter(
                AssignmentSubmission.id.in_(
                    submission_ids
                )
            ).delete(synchronize_session=False)

        db.query(AssignmentRecipient).filter(
            AssignmentRecipient.assignment_id
            == assignment.id
        ).delete(synchronize_session=False)

        db.query(AssignmentResource).filter(
            AssignmentResource.assignment_id
            == assignment.id
        ).delete(synchronize_session=False)

        db.query(Assignment).filter(
            Assignment.id == assignment.id
        ).delete(synchronize_session=False)

        db.commit()

        if s3_keys_to_delete:

            s3_service.delete_multiple_files(
                s3_keys_to_delete,
                raise_on_error=False,
            )
            
        return {
            "message": "Assignment deleted successfully.",
            "assignment_id": assignment_id,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

def update_assignment_status_service(
    db: Session,
    current_user: User,
    assignment_id: str,
    payload: AssignmentStatusUpdateRequest,
) -> AssignmentResponse:

    try:
        assignment = (
            db.query(Assignment)
            .options(
                selectinload(Assignment.resources),
                selectinload(Assignment.recipients),
            )
            .filter(
                Assignment.id == assignment_id,
                Assignment.created_by == current_user.id,
            )
            .first()
        )

        if not assignment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )

        if assignment.status == AssignmentStatus.CLOSED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Closed assignments cannot be updated.",
            )

        requested_status = payload.status

        if requested_status not in {
            AssignmentStatus.DRAFT,
            AssignmentStatus.PUBLISHED,
        }:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Status must be DRAFT or PUBLISHED.",
            )

        if requested_status == AssignmentStatus.PUBLISHED:

            if assignment.due_at is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Due date is required before publishing the assignment.",
                )

            access_issues = get_assignment_publish_access_issues(
                db,
                assignment,
            )
            if access_issues:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Assignment cannot be published because selected "
                        "recipients cannot see it on the student assignments "
                        f"page. Please fix: {'; '.join(access_issues)}."
                    ),
                )

            # Only notify on the transition into PUBLISHED.
            is_first_publish = assignment.status != AssignmentStatus.PUBLISHED

            assignment.status = AssignmentStatus.PUBLISHED

            if assignment.published_at is None:
                assignment.published_at = datetime.now(
                    timezone.utc
                ).replace(tzinfo=None)
            if is_first_publish:
                student_profile_ids = get_assignment_student_profile_ids(
                    db, assignment
                )

                due_text = assignment.due_at.strftime("%d-%m-%Y %H:%M")

                for student_profile_id in student_profile_ids:
                    create_notification(
                        db=db,
                        student_profile_id=student_profile_id,
                        user_id=None,  # Assuming user_id is not required for this notification
                        notification_type=AINotificationType.ASSIGNMENT_ASSIGNED,
                        assignment_id=str(assignment.id),
                        # Committed together with the status change below.
                        commit=False,
                        title="New Assignment Assigned",
                        message=(
                            f'A new assignment "{assignment.title}" has been assigned. '
                            f"Due on {due_text}."
                        )
                    )

        elif requested_status == AssignmentStatus.DRAFT:

            assignment.status = AssignmentStatus.DRAFT
            assignment.published_at = None

        db.commit()

        assignment = (
            db.query(Assignment)
            .options(
                selectinload(Assignment.resources),
                selectinload(Assignment.recipients),
            )
            .filter(
                Assignment.id == assignment_id,
                Assignment.created_by == current_user.id,
            )
            .first()
        )

        if not assignment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found after status update.",
            )

        return build_assignment_response(assignment)

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
