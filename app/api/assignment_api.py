from datetime import datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
    Query
)
from sqlalchemy.orm import Session
from app.models.assignment_model import AssignmentStatus
from app.core.database import get_db
from app.core.dependencies import required_role
from app.models.user_model import User
from app.schemas.assignment_schema import AssignmentResponse,AssignmentUpdateRequest,AssignmentStatusUpdateRequest,AssignmentListResponse
from app.services.assignment_service import (create_assignment_service,get_assignment_by_id_service, get_assignments_service,update_assignment_service,delete_assignment_service,
                                            update_assignment_status_service)


router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
)


@router.post(
    "",
    response_model=AssignmentResponse,
)
async def create_assignment(
    title: str = Form(..., max_length=50),
    description: str = Form(..., max_length=100),
    course_id: str = Form(...),
    subject_id: str = Form(...),
    instructions: str | None = Form(None, max_length=100),
    due_at: datetime | None = Form(None),
    resources: list[UploadFile] | None = File(None),
    resource_urls: list[str] | None = Form(None),
    student_profile_ids: list[str] | None = Form(None),
    group_ids: list[str] | None = Form(None),
    current_user: User = Depends(required_role(["teacher"])),
    db: Session = Depends(get_db),
):
    return await create_assignment_service(
        db=db,
        current_user=current_user,
        title=title,
        description=description,
        course_id=course_id,
        subject_id=subject_id,
        instructions=instructions,
        due_at=due_at,
        resources=resources,
        resource_urls=resource_urls,
        student_profile_ids=student_profile_ids,
        group_ids=group_ids,
    )

@router.get(
    "",
    response_model=AssignmentListResponse,
)
def get_assignments(
    search: str | None = Query(default=None),
    status_filter: AssignmentStatus | None = Query(
        default=None,
        alias="status",
    ),
    current_user: User = Depends(required_role(["teacher","admin"])),
    db: Session = Depends(get_db),
):
    return get_assignments_service(
        db=db,
        current_user=current_user,
        search=search,
        status_filter=status_filter,
    )

@router.get(
    "/{assignment_id}",
    response_model=AssignmentResponse,
)
def get_assignment_by_id(
    assignment_id: str,
    current_user: User = Depends(required_role(["teacher","admin"])),
    db: Session = Depends(get_db),
):
    return get_assignment_by_id_service(
        db=db,
        current_user=current_user,
        assignment_id=assignment_id,
    )

@router.put(
    "/{assignment_id}",
    response_model=AssignmentResponse,
)
async def update_assignment(
    assignment_id: str,

    title: str | None = Form(None, max_length=50),

    description: str | None = Form(None, max_length=100),

    course_id: str | None = Form(None),

    subject_id: str | None = Form(None),

    instructions: str | None = Form(None, max_length=100),

    due_at: datetime | None = Form(None),
    
    resource_urls: list[str] | None = Form(None),
    remove_resource_ids: list[str] | None = Form(None),
    student_profile_ids: list[str] | None = Form(None),
    group_ids: list[str] | None = Form(None),

    resources: list[UploadFile] | None = File(None),
    current_user: User = Depends(
        required_role(["teacher","admin"])
    ),

    db: Session = Depends(get_db),
):

    payload_data = {}
    if title is not None:

        payload_data["title"] = title
        
    if description is not None:

        payload_data["description"] = description

    if course_id is not None:

        payload_data["course_id"] = course_id

    if subject_id is not None:

        payload_data["subject_id"] = subject_id    

    if instructions is not None:

        payload_data["instructions"] = instructions

    if due_at is not None:

        payload_data["due_at"] = due_at

    if resource_urls is not None:

        payload_data["resource_urls"] = resource_urls

    if remove_resource_ids is not None:

        payload_data[
            "remove_resource_ids"
        ] = remove_resource_ids

    if student_profile_ids is not None:

        payload_data[
            "student_profile_ids"
        ] = student_profile_ids

    if group_ids is not None:

        payload_data[
            "group_ids"
        ] = group_ids

    payload = AssignmentUpdateRequest(
        **payload_data
    )

    return update_assignment_service(
        db=db,
        current_user=current_user,
        assignment_id=assignment_id,
        payload=payload,
        resources=resources,
    )

@router.delete(
    "/{assignment_id}",
)
def delete_assignment(
    assignment_id: str,
    current_user: User = Depends(
        required_role(["teacher","admin"])
    ),
    db: Session = Depends(get_db),
):
    return delete_assignment_service(
        db=db,
        current_user=current_user,
        assignment_id=assignment_id,
    )


@router.patch(
    "/{assignment_id}/status",
    response_model=AssignmentResponse,
)
def update_assignment_status(
    assignment_id: str,
    payload: AssignmentStatusUpdateRequest,
    current_user: User = Depends(required_role(["teacher","admin"])),
    db: Session = Depends(get_db),
):
    return update_assignment_status_service(
        db=db,
        current_user=current_user,
        assignment_id=assignment_id,
        payload=payload,
    )