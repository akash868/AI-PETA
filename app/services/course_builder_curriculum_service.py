from fastapi import HTTPException,UploadFile
from sqlalchemy.orm import Session
from starlette import status

from app.models.user_model import User
from app.services.content_url_service import resolve_secure_content_url
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_lecture_model import CourseBuilderLecture
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.schemas.course_builder_curriculum_schema import (
    CourseBuilderSectionCreateRequest,CourseBuilderSectionUpdateRequest,
    CourseBuilderLectureCreateRequest,CourseBuilderLectureUpdateRequest,
    CourseBuilderCurriculumResponse,CourseBuilderLectureTextContentRequest,)
from app.core.enums import (LectureContentType,CourseBuilderStep)
from app.repository.teacher_profile_repository import (
    get_teacher_profile_by_user_id,
)
from app.core.enums import LectureContentType
from app.models.course_builder_lecture_content_model import CourseBuilderLectureContent
from app.utils.course_builder_curriculum_utils import upload_pdf_content,upload_video_content

from app.repository.course_builder_curriculum_repository import (
    get_course_builder_by_id,section_title_exists,get_last_section,
    get_section_by_id,section_title_exists_for_update,reorder_sections_after_delete,
    lecture_title_exists,get_last_lecture,
    lecture_title_exists_for_update,get_lecture_by_id,
    reorder_lectures_after_delete,get_lecture_content_by_lecture_id
)

class CourseBuilderCurriculumService:
    def verify_course_builder_owner(self,course_builder: CourseBuilder,current_user: User,db: Session,):
        teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
        if not teacher_profile:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher verification is not complete.",)

        if course_builder.teacher_profile_id != teacher_profile.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course builder.")

    def create_course_builder_section(self,create_section: CourseBuilderSectionCreateRequest,current_user: User,db: Session,):
        try:
            course_builder = get_course_builder_by_id(create_section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")
            
            self.verify_course_builder_owner(course_builder,current_user,db)

            # existing_section = section_title_exists(create_section.section_title.strip(),course_builder.id,db)
            # if existing_section:
            #     raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Section title already exists.")

            last_section = get_last_section(course_builder.id,db,)
            display_order = 1
            if last_section:
                display_order = last_section.display_order + 1
            section = CourseBuilderSection(
                course_builder_id=course_builder.id,
                section_title=create_section.section_title,
                section_description=create_section.section_description,
                display_order=display_order)

            db.add(section)
            db.commit()
            db.refresh(section)

            return section
        except HTTPException:
            raise
        except Exception:
            db.rollback()
            raise

    def update_course_builder_section(self,section_id: str,update_section: CourseBuilderSectionUpdateRequest,current_user: User,db: Session,):
        try:
            section = get_section_by_id(section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            # existing_section = section_title_exists_for_update(update_section.section_title.strip(),course_builder.id,section.id,db)
            # if existing_section:
            #     raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Section title already exists.")
            
            section.section_title = update_section.section_title
            section.section_description = update_section.section_description

            db.commit()
            db.refresh(section)
            return section
        
        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def delete_course_builder_section(self,section_id: str,current_user: User,db: Session,):
        try:
            section = get_section_by_id(section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            deleted_order = section.display_order
            db.delete(section)
            db.flush()

            reorder_sections_after_delete(
                course_builder.id,
                deleted_order,
                db,
            )

            db.commit()

            return {"message":"Section deleted successfully."}

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def create_course_builder_lecture(self,section_id: str,create_lecture: CourseBuilderLectureCreateRequest,current_user: User,db: Session,):
        try:
            section = get_section_by_id(section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            # existing_lecture = lecture_title_exists(section.id,create_lecture.lecture_title.strip(),db)
            # if existing_lecture:
            #     raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Lecture title already exists.")

            last_lecture = get_last_lecture(section.id,db)
            display_order = 1
            if last_lecture:
                display_order = last_lecture.display_order + 1

            lecture = CourseBuilderLecture(
                section_id=section.id,
                lecture_title=create_lecture.lecture_title,
                lecture_description=create_lecture.lecture_description,
                lecture_type=create_lecture.lecture_type,
                display_order=display_order,
                is_preview=create_lecture.is_preview,
            )

            db.add(lecture)
            db.commit()
            db.refresh(lecture)

            return lecture

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def update_course_builder_lecture(self,lecture_id: str,update_lecture: CourseBuilderLectureUpdateRequest,current_user: User,db: Session,):
        try:
            lecture = get_lecture_by_id(lecture_id,db)
            if not lecture:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Lecture not found.")

            section = get_section_by_id(lecture.section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            # existing_lecture = lecture_title_exists_for_update(section.id,update_lecture.lecture_title.strip(),lecture.id,db)

            # if existing_lecture:
            #     raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Lecture title already exists.")

            lecture.lecture_title = update_lecture.lecture_title
            lecture.lecture_description = update_lecture.lecture_description
            lecture.lecture_type = update_lecture.lecture_type
            lecture.is_preview = update_lecture.is_preview

            db.commit()
            db.refresh(lecture)

            return lecture

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def delete_course_builder_lecture(self,lecture_id: str,current_user: User,db: Session,):
        try:
            lecture = get_lecture_by_id(lecture_id,db)
            if not lecture:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Lecture not found.")

            section = get_section_by_id(lecture.section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            deleted_order = lecture.display_order

            db.delete(lecture)
            db.flush()

            reorder_lectures_after_delete(
                section.id,
                deleted_order,
                db,
            )

            db.commit()

            return {"message":"Lecture deleted successfully."}

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def upload_course_builder_lecture_content(self,lecture_id: str,file: UploadFile,current_user: User,db: Session,):
        try:
            lecture = get_lecture_by_id(lecture_id,db)
            if not lecture:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Lecture not found.")

            section = get_section_by_id(lecture.section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            existing_content = get_lecture_content_by_lecture_id(lecture.id,db)

            if existing_content:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Lecture content already exists.",)

            if lecture.lecture_type == LectureContentType.VIDEO:

                file_details = upload_video_content(
                    file,
                    course_builder_id=course_builder.id,
                    lecture_id=lecture.id,
                )

                lecture.duration_seconds = file_details["duration_seconds"]

            elif lecture.lecture_type == LectureContentType.PDF:

                file_details = upload_pdf_content(
                    file,
                    course_builder_id=course_builder.id,
                    lecture_id=lecture.id,
                )

            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unsupported lecture type.",
                )

            lecture_content = CourseBuilderLectureContent(
                lecture_id=lecture.id,
                content_url=file_details["content_url"],
                text_content=file_details.get("text_content"),
                original_file_name=file_details["original_file_name"],
                file_size=file_details["file_size"],
                mime_type=file_details["mime_type"],
                page_count=file_details["page_count"],
                duration_seconds=file_details["duration_seconds"],
                is_downloadable=False,
            )

            db.add(lecture_content)
            mark_step_completed_and_update_progress(
                db,
                course_builder,
                CourseBuilderStep.CURRICULUM,
            )

            db.commit()

            db.refresh(lecture_content)

            return lecture_content

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def create_course_builder_lecture_text_content(
        self,
        lecture_id: str,
        payload: CourseBuilderLectureTextContentRequest,
        current_user: User,
        db: Session,
    ):
        try:
            lecture = get_lecture_by_id(lecture_id,db)
            if not lecture:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Lecture not found.")

            section = get_section_by_id(lecture.section_id,db)
            if not section:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Section not found.")

            course_builder = get_course_builder_by_id(section.course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            existing_content = get_lecture_content_by_lecture_id(lecture.id,db)

            if existing_content:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Lecture content already exists.",)

            if lecture.lecture_type != LectureContentType.ARTICLE:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Text content can only be attached to Article lectures.",
                )

            text_content = payload.text_content.strip()
            lecture_content = CourseBuilderLectureContent(
                lecture_id=lecture.id,
                text_content=text_content,
                file_size=len(text_content.encode("utf-8")),
                mime_type="text/plain",
                duration_seconds=0,
                is_downloadable=False,
            )

            db.add(lecture_content)
            mark_step_completed_and_update_progress(
                db,
                course_builder,
                CourseBuilderStep.CURRICULUM,
            )

            db.commit()
            db.refresh(lecture_content)

            return lecture_content

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise



    def get_course_builder_curriculum(self,course_builder_id: str,current_user: User,db: Session,):
        try:
            course_builder = get_course_builder_by_id(course_builder_id,db)
            if not course_builder:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course builder not found.")

            self.verify_course_builder_owner(course_builder,current_user,db)

            course_builder.sections.sort(key=lambda section: section.display_order)

            for section in course_builder.sections:
                section.lectures.sort(key=lambda lecture: lecture.display_order)

            return CourseBuilderCurriculumResponse(
                id=course_builder.id,
                course_title=course_builder.course_title,
                course_subtitle=course_builder.course_subtitle,
                course_description=course_builder.course_description,
                language=course_builder.language,
                level=course_builder.level,
                category=course_builder.category.name if course_builder.category else None,
                thumbnail_url=resolve_secure_content_url(course_builder.thumbnail_url),
                course_outline=course_builder.course_outline,
                course_format=course_builder.course_format,
                estimated_duration=course_builder.estimated_duration,
                planned_sections=course_builder.planned_sections,
                sections=course_builder.sections,
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise
