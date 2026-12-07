from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
 
from app.core.database import get_db
from app.models.user_model import User
from app.core.dependencies import get_current_active_student
 
from app.schemas.learning_path_schema import (
    StudentLearningProgressResponse,
)
from app.services.student_learning_progress_service import StudentLearningProgressService
 
 
router = APIRouter(
    prefix="/students/me",
    tags=["Student Learning Progress"],
)
 
 
student_learning_progress_service = (
    StudentLearningProgressService()
)
 
 
@router.get(
    "/learning-progress",
    response_model=StudentLearningProgressResponse,
)
def get_my_learning_progress(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(
        get_db
    ),
):
 
    return (
        student_learning_progress_service
        .get_my_learning_progress(
            current_user=current_user,
            db=db,
        )
    )
 