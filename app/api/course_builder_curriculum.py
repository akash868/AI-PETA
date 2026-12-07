from fastapi import APIRouter,Depends,File,UploadFile
from sqlalchemy.orm import Session
from starlette import status
from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher
from app.models.user_model import User
from app.services.course_builder_curriculum_service import CourseBuilderCurriculumService

from app.schemas.course_builder_curriculum_schema import (CourseBuilderSectionCreateRequest,CourseBuilderSectionResponse,
                                                          CourseBuilderSectionUpdateRequest,CourseBuilderSectionUpdateResponse,
                                                          CourseBuilderLectureResponse,CourseBuilderLectureCreateRequest,
                                                          CourseBuilderLectureUpdateResponse,CourseBuilderLectureUpdateRequest,
                                                          CourseBuilderLectureContentResponse,CourseBuilderCurriculumResponse,
                                                          CourseBuilderLectureTextContentRequest)

router = APIRouter(prefix="/course-builder",tags=["Course Builder Curriculum"])
service = CourseBuilderCurriculumService()


@router.post("/sections",status_code=status.HTTP_201_CREATED,response_model=CourseBuilderSectionResponse,name="Create Section",)
def create_section(create_section: CourseBuilderSectionCreateRequest,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.create_course_builder_section(create_section,current_user,db)

@router.patch("/sections/{section_id}",status_code=status.HTTP_200_OK,response_model=CourseBuilderSectionUpdateResponse,name="Update Section",)
def update_section(section_id: str,
    update_section: CourseBuilderSectionUpdateRequest,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.update_course_builder_section(section_id,update_section,current_user,db)

@router.delete("/sections/{section_id}",status_code=status.HTTP_200_OK,name="Delete Section",)
def delete_section(section_id: str,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.delete_course_builder_section(section_id,current_user,db)

@router.post("/sections/{section_id}/lectures",status_code=status.HTTP_201_CREATED,response_model=CourseBuilderLectureResponse,name="Create Lecture",)
def create_lecture(section_id: str,
    create_lecture: CourseBuilderLectureCreateRequest,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.create_course_builder_lecture(section_id,create_lecture,current_user,db)

@router.patch("/lectures/{lecture_id}",status_code=status.HTTP_200_OK,response_model=CourseBuilderLectureUpdateResponse,name="Update Lecture",)
def update_lecture(lecture_id: str,
    update_lecture: CourseBuilderLectureUpdateRequest,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.update_course_builder_lecture(lecture_id,update_lecture,current_user,db)

@router.delete("/lectures/{lecture_id}",status_code=status.HTTP_200_OK,name="Delete Lecture",)
def delete_lecture(lecture_id: str,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db)):
    return service.delete_course_builder_lecture(lecture_id,current_user,db)

@router.post("/lectures/{lecture_id}/content",status_code=status.HTTP_201_CREATED,response_model=CourseBuilderLectureContentResponse,name="Upload Lecture Content",)
def upload_lecture_content(lecture_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db),):
    return service.upload_course_builder_lecture_content(lecture_id,file,current_user,db)

@router.post("/lectures/{lecture_id}/text-content",status_code=status.HTTP_201_CREATED,response_model=CourseBuilderLectureContentResponse,name="Create Lecture Text Content",)
def create_lecture_text_content(lecture_id: str,
    payload: CourseBuilderLectureTextContentRequest,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db),):
    return service.create_course_builder_lecture_text_content(lecture_id,payload,current_user,db)

@router.get("/{course_builder_id}/curriculum",status_code=status.HTTP_200_OK,response_model=CourseBuilderCurriculumResponse,name="Get Course Builder Curriculum")
def get_course_builder_curriculum(course_builder_id: str,
    current_user: User = Depends(get_current_active_teacher),
    db: Session = Depends(get_db),):
    return service.get_course_builder_curriculum(course_builder_id,current_user,db)
