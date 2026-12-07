
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import required_role

from app.schemas.live_class_schema import LiveClassJoinResponse

from app.services.live_class_services.live_class_join_service import (
    join_live_class,
)

from app.services.live_class_services.live_class_leave_service import (
    leave_live_class,
)


router = APIRouter(
    prefix="/live-classes",
    tags=["Live Class Joining"],
)


@router.post(
    "/{class_id}/join",
    response_model=LiveClassJoinResponse,
    status_code=status.HTTP_200_OK,
    summary="Start or Join a Live Class",
)
async def join_live_class_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "student"])),
):
    return await join_live_class(
        db=db,
        class_id=class_id,
        current_user=current_user,
    )


@router.post(
    "/{class_id}/leave",
    summary="Leave a Live Class",
)
async def leave_live_class_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "student"])),
):
    return await leave_live_class(
        db=db,
        class_id=class_id,
        current_user=current_user,
    )