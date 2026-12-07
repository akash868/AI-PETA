from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user_model import User
from app.schemas.live_classroom_hub_schema import LiveClassroomHubResponse
from app.services.live_classroom_hub_service import get_live_classroom_hub

router = APIRouter(
    prefix="/live-classrooms",
    tags=["Live Classes"],
)


@router.get(
    "/hub",
    response_model=LiveClassroomHubResponse,
    summary="Live Classrooms Hub",
)
def live_classrooms_hub(
    upcoming_limit: int = Query(default=3, ge=1, le=20),
    completed_limit: int = Query(default=3, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_live_classroom_hub(
        db=db,
        user=current_user,
        upcoming_limit=upcoming_limit,
        completed_limit=completed_limit,
    )