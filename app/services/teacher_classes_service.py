
from collections import defaultdict

from sqlalchemy.orm import Session

from app.repository.teacher_classes_repository import (
    get_teacher_classes_repository,
    get_class_students_repository,
)
from app.schemas.teacher_classes_schema import TeacherClassItemResponse


DAY_LABELS = (
    "Mon",
    "Tue",
    "Wed",
    "Thu",
    "Fri",
    "Sat",
    "Sun",
)


def format_schedule_time(value):
    """Format Python time as 9:00 AM instead of 09:00:00."""
    return value.strftime("%I:%M %p").lstrip("0")


def get_teacher_classes_service(
    db: Session,
    current_user,
):
    # 1. Fetch active classes belonging to the logged-in teacher
    groups = get_teacher_classes_repository(
        db=db,
        teacher_id=current_user.id,
    )

    group_ids = [group.id for group in groups]

    # 2. Fetch active students belonging to these classes
    student_records = get_class_students_repository(
        db=db,
        group_ids=group_ids,
    )

    students_by_group = defaultdict(list)

    for member, student_profile, user in student_records:
        students_by_group[member.group_id].append({
            "student_id": student_profile.id,
            "student_name": user.full_name,
            "profile_image_url": user.profile_image_url,
        })

    # 3. Prepare class card information
    class_list = []

    for group in groups:
        course = group.course

        # Get subject names
        subject_names = []

        if course:
            for course_subject in course.course_subjects:
                if course_subject.subject:
                    subject_names.append(
                        course_subject.subject.name
                    )

        # 4. Group active schedules by start time, end time and timezone
        schedule_groups = defaultdict(set)

        for schedule in group.schedules:
            if not schedule.is_active:
                continue

            schedule_key = (
                schedule.start_time,
                schedule.end_time,
                schedule.timezone,
            )

            schedule_groups[schedule_key].add(
                schedule.day_of_week
            )

        # 5. Format schedules for the Figma design
        formatted_schedules = []

        for (
            start_time,
            end_time,
            timezone,
        ), day_numbers in schedule_groups.items():

            valid_days = sorted(
                day for day in day_numbers
                if 0 <= day <= 6
            )

            if not valid_days:
                continue

            day_label = " & ".join(
                DAY_LABELS[day]
                for day in valid_days
            )

            formatted_schedules.append({
                "day_label": day_label,
                "start_time": format_schedule_time(start_time),
                "end_time": format_schedule_time(end_time),
                "timezone": timezone,
            })

        # Sort schedules by weekday and start time
        formatted_schedules.sort(
            key=lambda item: (
                DAY_LABELS.index(item["day_label"].split(" & ")[0]),
                item["start_time"],
            )
        )

        # 6. Get students for the current class
        students = sorted(
            students_by_group[group.id],
            key=lambda student: student["student_name"],
        )

        # 7. Prepare class response
        class_list.append({
            "class_id": group.id,
            "class_name": group.name,
            "description": group.description,
            "course_id": group.course_id,
            "course_title": course.title if course else None,
            "subject_names": subject_names,
            "teacher_name": current_user.full_name,
            "student_count": len(students),
            "students": students,
            "schedules": formatted_schedules,
        })

    # 8. Return response
    return [
        TeacherClassItemResponse(**class_info)
        for class_info in class_list    
    ]
