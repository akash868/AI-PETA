from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import required_role
from app.models.user_model import User
from app.schemas.teacher_student_analytics_schema import (
    AnalyticsClassListResponse,
    RemoveStudentResponse,
    StudentAnalyticsResponse,
    StudentProfileResponse,
)
from app.services import teacher_student_analytics_service as service

router = APIRouter(
    prefix="/teacher-analytics/students",
    tags=["Teacher - Student Analytics"],
)


@router.get("/classes", response_model=AnalyticsClassListResponse)
def list_classes(
    current_user: User = Depends(required_role(["teacher"])),
    db: Session = Depends(get_db),
):
    
    return service.get_classes(db, current_user.id)


@router.get("", response_model=StudentAnalyticsResponse)
def get_student_analytics(
    class_id: str = Query(..., description="Selected class (group) id"),
    search: Optional[str] = Query(
        None, description="Search by student name, email, phone number or class name"
    ),
    status: str = Query("all", description="all | active | at_risk | inactive"),
    current_user: User = Depends(required_role(["teacher"])),
    db: Session = Depends(get_db),
):
    
    return service.get_student_analytics(
        db=db,
        teacher_id=current_user.id,
        class_id=class_id,
        search=search,
        status=status,
    )


@router.get("/{student_id}", response_model=StudentProfileResponse)
def get_student_profile(
    student_id: str,
    class_id: str = Query(..., description="Class (group) the student is viewed in"),
    current_user: User = Depends(required_role(["teacher"])),
    db: Session = Depends(get_db),
):
    return service.get_student_profile(
        db=db,
        teacher_id=current_user.id,
        class_id=class_id,
        student_id=student_id,
    )


@router.delete("/{student_id}", response_model=RemoveStudentResponse)
def remove_student_from_class(
    student_id: str,
    class_id: str = Query(..., description="Class (group) to remove the student from"),
    current_user: User = Depends(required_role(["teacher"])),
    db: Session = Depends(get_db),
):
    
    return service.remove_student_from_class(
        db=db,
        teacher_id=current_user.id,
        class_id=class_id,
        student_id=student_id,
    )
