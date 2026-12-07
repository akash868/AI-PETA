from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher

from app.models.lesson_model import LessonType
from app.models.user_model import User

from app.schemas.lesson_content_schema import (
    LessonUploadSchema,
    LessonTextSchema,
    LessonResponseSchema,
    LessonSummarySchema,
    LessonUpdateSchema,
)

from app.services.lesson_content_service import (
    upload_lesson_service,
    create_text_lesson_service,
    get_teacher_lessons_service,
    get_teacher_lesson_service,
    update_lesson_service,
    delete_lesson_service,
)

router = APIRouter(prefix="/teacher",tags=["Course Curriculum Management"])


#upload vid/pdf/txt
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=LessonResponseSchema,
)
async def upload_lesson(
    module_id: str = Form(...),
    lesson_id: str = Form(...),
    # lesson_description: str | None = Form(None),
    lesson_type: LessonType = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    lesson = LessonUploadSchema(
        module_id=module_id,
        lesson_id=lesson_id,
        # lesson_description=lesson_description,
        lesson_type=lesson_type,
    )

    return await upload_lesson_service(
        db=db,
        current_user=current_user,
        lesson_data=lesson,
        file=file,
    )
#text lesson

# @router.post(
#     "/text",
#     status_code=status.HTTP_201_CREATED,
#     response_model=LessonResponseSchema,
# )
# async def create_text_lesson(
#     lesson: LessonTextSchema,
#     db: Session = Depends(get_db),
#     current_user: User = Depends(get_current_active_teacher),
# ):
#     return await create_text_lesson_service(
#         db=db,
#         current_user=current_user,
#         lesson_data=lesson,
#     )

#get all lessons
@router.get(
    "",
    response_model=list[LessonSummarySchema],
)
def get_teacher_lessons(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_teacher_lessons_service(
        db=db,
        current_user=current_user,
    )

#to get a lesson
@router.get(
    "/{lesson_id}",
    response_model=LessonResponseSchema,
)
def get_teacher_lesson(
    lesson_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_teacher_lesson_service(
        db=db,
        current_user=current_user,
        lesson_id=lesson_id,
    )

#update lesson
# @router.put(
#     "/{lesson_id}",
#     response_model=LessonResponseSchema,
# )
# @router.patch(
#     "/{lesson_id}",
#     response_model=LessonResponseSchema,
# )
# async def update_lesson(
#     lesson_id: str,
#     # lesson_title: str | None = Form(None),
#     # lesson_description: str | None = Form(None),
#     display_order: int | None = Form(None),
#     duration_minutes: int | None = Form(None),
#     file: UploadFile | None = File(None),
#     text_content: str | None = Form(None),
#     db: Session = Depends(get_db),
#     current_user: User = Depends(get_current_active_teacher),
# ):
#     lesson_data = LessonUpdateSchema(
#         # lesson_title=lesson_title,
#         # lesson_description=lesson_description,
#         display_order=display_order,
#         duration_minutes=duration_minutes,
#     )
#     return await update_lesson_service(
#         db=db,
#         current_user=current_user,
#         lesson_id=lesson_id,
#         lesson_data=lesson_data,
#         file=file,
#         text_content=text_content,
#     )

#to delete
@router.delete(
    "/{lesson_id}",
    status_code=status.HTTP_200_OK,
)
def delete_lesson_content(
    lesson_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return delete_lesson_service(
        db=db,
        current_user=current_user,
        lesson_id=lesson_id,
    )
