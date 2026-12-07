
from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repository.student_analytics_repository import (
    get_teacher_groups,
    get_group_members
)

def get_student_analytics_service(
    db: Session,
    current_user,
    class_id: str | None = None,
):
    
    groups = get_teacher_groups(
        db=db,
        teacher_id=current_user.id,
        class_id=class_id,
    )

    if class_id and not groups:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found or you do not have access to it.",
        )

    group_ids = [group.id for group in groups]


    member_records = get_group_members(
        db=db,
        group_ids=group_ids,
    )

    students = {}
    student_courses = defaultdict(set)

    groups_by_id = {
        group.id: group
        for group in groups
    }

    for member, student_profile, user in member_records:

        students[student_profile.id] = {
            "student_id": student_profile.id,
            "student_name": user.full_name,
            "profile_image_url": user.profile_image_url,
        }

        group = groups_by_id.get(member.group_id)

        if group and group.course_id:
            student_courses[student_profile.id].add(
                group.course_id
            )

    return {
        "total_students": len(students),
        "total_classes": len(groups),
        "average_score": 75,
        "currently_active": 4,
    }
