from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.schemas.skill_gap_schema import (
    ImprovementPlanScreenResponse,
    SkillGapAnalysisScreenResponse,
    SkillGapHistoryScreenResponse,
)
from app.services.skill_gap_service import (
    get_improvement_plan_screen_service,
    get_skill_gap_analysis_screen_service,
    get_skill_gap_history_screen_service,
)


router = APIRouter(
    prefix="/skill-gap",
    tags=["Skill Gap Detection"],
)

@router.get(
    "/analysis",
    response_model=SkillGapAnalysisScreenResponse,
)
def get_skill_gap_analysis(
    course_id: str | None = Query(
        default=None,
        description="Limit the analysis to the topics of one course.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Skill gap per topic, recalculated from assessment results and lesson completion."""
    return get_skill_gap_analysis_screen_service(
        db, current_user.student_profile.id, course_id
    )


@router.get(
    "/improvement-plan",
    response_model=ImprovementPlanScreenResponse,
)
def get_improvement_plan(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return get_improvement_plan_screen_service(db, current_user.student_profile.id)



@router.get(
    "/history",
    response_model=SkillGapHistoryScreenResponse,
)
def get_skill_gap_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Get Skill Gap History — previous reports and mastery progress over time."""
    return get_skill_gap_history_screen_service(db, current_user.student_profile.id)


