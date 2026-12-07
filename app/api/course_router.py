from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session
from typing import Optional, Union
from fastapi import Query

from app.core.database import get_db
from app.core.dependencies import required_role, get_current_user

from app.models.user_model import User

from app.schemas.course_schema import (
    CourseAdminListResponse,
    CreateCourseRequest,
    UpdateCourseRequest,
    CourseDifficulty,
    CourseResponse,
    CourseListResponse,
    CourseReviewResponse,
    PublishCourseResponse,
    UnpublishCourseResponse,
    CourseBuilderListResponse,
    CourseBuilderPublishResponse,
    CourseBuilderReviewResponse,
    CourseBuilderSubmitResponse,
    MessageResponse,
)
from app.schemas.course_visibility_schema import (
    UpdateCourseVisibilitySchema,
)
from app.models.course_model import CourseStatus
from app.services.course_visibility_service import (
    get_course_visibility as get_course_visibility_service,
    update_course_visibility as update_course_visibility_service
)
from app.services.course_service import (
    create_course_service,
    get_my_courses_service,
    get_course_details_service,
    get_course_review_service,
    update_course_service,
    save_draft_service,
    publish_course_service,
    unpublish_course_service,
    get_my_course_builders_service,
    delete_course_builder_service,
)
from app.services.course_builder_review_service import (
    get_course_builder_review_service,
    publish_course_builder_service,
    submit_course_builder_for_review_service,
)


router = APIRouter(
    prefix="/courses",
    tags=["Courses"],
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CourseResponse,
)
def create_course(
    title: str = Form(...),
    description: str = Form(None),
    category_id: str = Form(...),
    subject_ids: Optional[list[str]] = Form(None),
    difficulty_level: CourseDifficulty = Form(...),
    thumbnail: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher"])),
):
    if subject_ids:
        if len(subject_ids) == 1 and "," in subject_ids[0]:
            subject_ids = [
                s.strip()
                for s in subject_ids[0].split(",")
                if s.strip()
            ]
        else:
            subject_ids = [
                s.strip()
                for s in subject_ids
                if s.strip()
            ]

        if not subject_ids:
            subject_ids = None
    else:
        subject_ids = None

    payload = CreateCourseRequest(
        title=title,
        description=description,
        category_id=category_id,
        subject_ids=subject_ids,
        difficulty_level=difficulty_level,
    )

    return create_course_service(
        db,
        current_user,
        payload,
        thumbnail,
    )



@router.get(
    "",
    response_model=list[Union[CourseAdminListResponse, CourseListResponse]],
)
def get_my_courses(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return get_my_courses_service(
        search,
        db,
        current_user,
    )
@router.get(
    "/get-builder-course",
    response_model=list[CourseBuilderListResponse],
)
def get_my_course_builders(
    search: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return get_my_course_builders_service(
        search=search,
        db=db,
        current_user=current_user,
    )

@router.get(
    "/builder/{course_builder_id}/review",
    response_model=CourseBuilderReviewResponse,
)
def get_course_builder_review(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return get_course_builder_review_service(
        db,
        current_user,
        course_builder_id,
    )


@router.delete(
    "/builder/{course_builder_id}",
    response_model=MessageResponse,
)
def delete_course_builder(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return delete_course_builder_service(
        db,
        current_user,
        course_builder_id,
    )


@router.patch(
    "/builder/{course_builder_id}/submit-review",
    response_model=CourseBuilderSubmitResponse,
)
def submit_course_builder_for_review(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher"])),
):
    return submit_course_builder_for_review_service(
        db,
        current_user,
        course_builder_id,
    )


@router.patch(
    "/builder/{course_builder_id}/publish",
    response_model=CourseBuilderPublishResponse,
)
def publish_course_builder(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["admin"])),
):
    return publish_course_builder_service(
        db,
        current_user,
        course_builder_id,
    )


@router.get(
    "/{course_id}",
    response_model=CourseResponse,
)
def get_course_details(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_course_details_service(
        db,
        current_user,
        course_id,
    )


@router.get(
    "/{course_id}/review",
    response_model=CourseReviewResponse,
)
def get_course_review(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return get_course_review_service(
        db,
        current_user,
        course_id,
    )

@router.patch(
    "/{course_id}/publish",
    response_model=PublishCourseResponse,
)
def publish_course(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        required_role(["teacher", "admin"])
    ),
):
    return publish_course_service(
        db,
        current_user,
        course_id,
    )

@router.patch(
    "/{course_id}/unpublish",
    response_model=UnpublishCourseResponse,
)
def unpublish_course(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        required_role(["teacher", "admin"])
    ),
):
    return unpublish_course_service(
        db,
        current_user,
        course_id,
    )

@router.put(
    "/{course_id}",
    response_model=CourseResponse,
)
def update_course(
    course_id: str,
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    category_id: Optional[str] = Form(None),
    subject_ids: Optional[list[str]] = Form(None),
    difficulty_level: Optional[CourseDifficulty] = Form(None),
    status: Optional[CourseStatus] = Form(None),
    thumbnail: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    # Normalize subject_ids
    if subject_ids:
        if len(subject_ids) == 1 and "," in subject_ids[0]:
            subject_ids = [
                s.strip()
                for s in subject_ids[0].split(",")
                if s.strip()
            ]
        else:
            subject_ids = [
                s.strip()
                for s in subject_ids
                if s.strip()
            ]

        if not subject_ids:
            subject_ids = []

    payload = UpdateCourseRequest(
        title=title,
        description=description,
        category_id=category_id,
        subject_ids=subject_ids,
        difficulty_level=difficulty_level,
        status=status,
    )

    return update_course_service(
        db=db,
        current_user=current_user,
        course_id=course_id,
        payload=payload,
        thumbnail=thumbnail,
    )


@router.patch(
    "/{course_id}/draft",
)
def save_draft(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(required_role(["teacher", "admin"])),
):
    return save_draft_service(
        db,
        current_user,
        course_id,
    )
    
    
@router.get("/{course_id}/visibility")
def get_course_visibility(
    course_id: str,
    db: Session = Depends(get_db),
    # Returns assigned students' names; was unauthenticated. Same roles as update.
    current_user=Depends(required_role(["admin", "teacher"])),
):

    return get_course_visibility_service(
        db=db,
        course_id=course_id,
    )
    

@router.put("/{course_id}/update-visibility")
def update_course_visibility(
    course_id: str,
    payload: UpdateCourseVisibilitySchema,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["admin", "teacher"])),
):

    return update_course_visibility_service(
        db=db,
        course_id=course_id,
        current_user_id=current_user.id,
        payload=payload,
    )
