
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import required_role

from app.models.live_class_model import LiveClassStatus
from app.models.user_model import User

from app.schemas.live_class_schema import TeacherLiveClassAttendanceResponse
from app.schemas.live_class_schema import (
    LiveClassCreateRequest,
    LiveClassUpdateRequest,
    LiveClassResponse,
    LiveClassListResponse,
    LiveClassRecordingStatusResponse,
)
from app.models.live_class_recording_model import LiveClassRecordingTrigger
from app.services.live_class_services.live_class_recording_service import (
    start_live_class_recording,
    stop_live_class_recording,
    get_live_class_recording_status,
)

from app.services.live_class_services.live_class_service import (
    create_live_class,
    list_live_classes,
    get_live_class,
    update_live_class,
    schedule_live_class,
    cancel_live_class,
    # start_live_class,
    # end_live_class,
    get_class_attendance_service
)


router = APIRouter(
    prefix="/live-classes",
    tags=["Live Classes"],
)


@router.get("/{class_id}/recording", response_model=LiveClassRecordingStatusResponse)
async def recording_status_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    get_live_class(db=db, class_id=class_id, current_user=current_user)
    return await get_live_class_recording_status(db, class_id)


@router.post("/{class_id}/recording/start", response_model=LiveClassRecordingStatusResponse)
async def start_recording_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    get_live_class(db=db, class_id=class_id, current_user=current_user)
    recording = await start_live_class_recording(db, class_id, LiveClassRecordingTrigger.MANUAL)
    return {"recording": recording, "state": "STARTING"}


@router.post("/{class_id}/recording/stop", response_model=LiveClassRecordingStatusResponse)
async def stop_recording_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    get_live_class(db=db, class_id=class_id, current_user=current_user)
    recording = await stop_live_class_recording(db, class_id)
    return {"recording": recording, "state": "STOPPING"}


@router.post(
    "",
    response_model=LiveClassResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Live Class",
)
def create_live_class_api(
    payload: LiveClassCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return create_live_class(
        db=db,
        payload=payload,
        current_user=current_user,
    )


@router.get(
    "",
    response_model=LiveClassListResponse,
    summary="List Live Classes",
)
def list_live_classes_api(
    status_filter: LiveClassStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    items = list_live_classes(
        db=db,
        current_user=current_user,
        status_filter=status_filter,
    )

    return {
        "total": len(items),
        "items": items,
    }


@router.get(
    "/{class_id}",
    response_model=LiveClassResponse,
    summary="Get Live Class",
)
def get_live_class_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return get_live_class(
        db=db,
        class_id=class_id,
        current_user=current_user,
    )


@router.patch(
    "/{class_id}",
    response_model=LiveClassResponse,
    summary="Update Live Class",
)
def update_live_class_api(
    class_id: str,
    payload: LiveClassUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return update_live_class(
        db=db,
        class_id=class_id,
        payload=payload,
        current_user=current_user,
    )


@router.post(
    "/{class_id}/schedule",
    response_model=LiveClassResponse,
    summary="Schedule Live Class",
)
def schedule_live_class_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return schedule_live_class(
        db=db,
        class_id=class_id,
        current_user=current_user,
    )


@router.post(
    "/{class_id}/cancel",
    response_model=LiveClassResponse,
    summary="Cancel Live Class",
)
def cancel_live_class_api(
    class_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return cancel_live_class(
        db=db,
        class_id=class_id,
        current_user=current_user,
    )


# @router.post(
#     "/{class_id}/end",
#     response_model=LiveClassResponse,
#     summary="End Live Class",
# )
# def end_live_class_api(
#     class_id: str,
#     db: Session = Depends(get_db),
#     current_user=Depends(required_role(["teacher", "admin"])),
# ):
#     return end_live_class(
#         db=db,
#         class_id=class_id,
#         current_user=current_user,
#     )

@router.get(
    "/{class_id}/attendance",
    response_model=TeacherLiveClassAttendanceResponse,
)
def get_class_attendance(
    class_id: str,
    search: str | None = Query(default=None, max_length=100),
    attendance_status: str = Query(
        default="ALL",
        alias="status",
    ),
    order: str = Query(default="asc"),
    current_user: User = Depends(required_role(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    return get_class_attendance_service(
        class_id=class_id,
        current_user=current_user,
        db=db,
        search=search,
        attendance_status=attendance_status.upper(),
        order=order.lower(),
    )
