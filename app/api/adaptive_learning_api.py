from fastapi import (
    APIRouter,
    Depends
)
from sqlalchemy.orm import Session
from app.schemas.adaptive_learning_schema import (
    StudentAdaptiveProfileResponse,
    StudentPerformanceSummaryResponse,
    StudentRecommendedHistoryListResponse,
    StudentRecommendedLessonListResponse
)
from app.services.adaptive_learning_service import (get_student_adaptive_profile_service,get_performance_summary_service,
                                                    get_recommended_history_service,get_recommended_lessons_service)
from app.core.dependencies import get_current_active_student
from app.models.user_model import (User)
from app.core.database import (get_db)

router = APIRouter(
    prefix="/adaptive-learning",
    tags=["Adaptive Learning"],
)

@router.get(
    "/get",
    response_model=StudentAdaptiveProfileResponse,
)
def get_adaptive_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return get_student_adaptive_profile_service(
        db,
        current_user.student_profile.id,
    )
    
@router.get(
    "/get-performance-summary",
    response_model=StudentPerformanceSummaryResponse,
)
def get_performance_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return get_performance_summary_service(
        db,
        current_user.student_profile.id,
    )

@router.get("/get-recommended-history",
    response_model=StudentRecommendedHistoryListResponse,
)
def get_recommended_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return get_recommended_history_service(
        db,
        current_user.student_profile.id,
    )

@router.get("/get-recommended-lessons",
    response_model=StudentRecommendedLessonListResponse,
)
def get_recommended_lessons(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return get_recommended_lessons_service(
        db,
        current_user.student_profile.id,
    )