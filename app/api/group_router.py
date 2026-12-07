from fastapi import APIRouter, Depends, Query, Security, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher
from app.models.user_model import User
from app.schemas.group_schema import (
    GroupAddStudentsRequest,
    GroupAddStudentsResponse,
    GroupCreateRequest,
    GroupRemoveStudentResponse,
    GroupResponse,
    GroupStudentResponse,
    GroupUpdateRequest,
)
from app.services.group_service import (
    add_students_to_group,
    create_group,
    get_group_details,
    get_group_students,
    get_teacher_groups,
    remove_student_from_group,
    update_group,
)


router = APIRouter(
    prefix="/teacher/groups",
    tags=["Teacher Class Management"],
)


@router.post("", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
def create_teacher_group(
    payload: GroupCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return create_group(
        db=db,
        current_user=current_user,
        name=payload.name,
        course_id=payload.course_id,
        description=payload.description,
        is_active=payload.is_active,
        schedules=[item.model_dump() for item in payload.schedules],
    )


@router.get("", response_model=list[GroupResponse])
def get_teacher_groups_list(
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return get_teacher_groups(
        db=db,
        current_user=current_user,
        search=search,
        is_active=is_active,
    )


@router.get("/{group_id}", response_model=GroupResponse)
def get_teacher_group_details(
    group_id: str,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return get_group_details(db=db, group_id=group_id, current_user=current_user)


@router.patch("/{group_id}", response_model=GroupResponse)
def update_teacher_group(
    group_id: str,
    payload: GroupUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    updates = payload.model_dump(exclude_unset=True)
    return update_group(
        db=db,
        group_id=group_id,
        current_user=current_user,
        updates=updates,
    )


@router.post("/{group_id}/students", response_model=GroupAddStudentsResponse)
def add_students(
    group_id: str,
    payload: GroupAddStudentsRequest,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return add_students_to_group(
        db=db,
        group_id=group_id,
        student_profile_ids=payload.student_profile_ids,
        current_user=current_user,
    )


@router.get("/{group_id}/students", response_model=list[GroupStudentResponse])
def get_group_students_list(
    group_id: str,
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return get_group_students(
        db=db,
        group_id=group_id,
        current_user=current_user,
        search=search,
        is_active=is_active,
    )


@router.delete(
    "/{group_id}/students/{student_profile_id}",
    response_model=GroupRemoveStudentResponse,
)
def remove_student(
    group_id: str,
    student_profile_id: str,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_active_teacher),
):
    return remove_student_from_group(
        db=db,
        group_id=group_id,
        student_profile_id=student_profile_id,
        current_user=current_user,
    )
