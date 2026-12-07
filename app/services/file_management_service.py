from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.course_model import Course
from app.models.coursemodule_model import CourseModule
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.file_attachment_model import (
    FileAttachment,
    FileAttachmentScope,
    UploadedFileType,
)
from app.models.lesson_model import Lesson
from app.models.parent_child_model import ParentChild
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User
from app.services.content_url_service import build_s3_content_url, parse_s3_content_url
from app.services.s3_service import S3Service, S3StorageError
from app.utils.file_validation import ValidatedUpload, validate_upload_file
from app.utils.s3_key_builder import (
    course_resource_key,
    course_thumbnail_key,
    lesson_file_key,
    module_resource_key,
    profile_photo_key,
)

logger = logging.getLogger(__name__)

KeyFactory = Callable[[ValidatedUpload], tuple[str, str]]


class FileManagementService:
    """S3-backed file metadata service for user, course, module, and lesson files."""

    def __init__(self, db: Session, s3: S3Service | None = None) -> None:
        self.db = db
        self.s3 = s3 or S3Service()

    def upload_profile_photo(self, current_user: User, file: UploadFile) -> FileAttachment:
        role_name = self._role_name(current_user)
        owner_profile_id = self._profile_owner_id(current_user, role_name)
        previous_key = current_user.profile_image_url

        attachment = self._upload_one(
            file=file,
            scope=FileAttachmentScope.PROFILE_PHOTO,
            owner_id=current_user.id,
            uploaded_by=current_user.id,
            key_factory=lambda validated: profile_photo_key(
                role_name,
                owner_profile_id,
                validated.extension,
            ),
            allowed_types={"image"},
            student_profile_id=(
                current_user.student_profile.id
                if role_name == "student" and current_user.student_profile
                else None
            ),
        )

        try:
            current_user.profile_image_url = build_s3_content_url(
                attachment.s3_bucket,
                attachment.s3_key,
            )
            self.db.add(current_user)
            self.db.commit()
            self.db.refresh(attachment)
        except Exception:
            self.db.rollback()
            self._cleanup_uploaded([attachment.s3_key])
            logger.exception("Profile photo database update failed for user_id=%s", current_user.id)
            raise

        self._delete_previous_s3_key(previous_key, exclude_key=attachment.s3_key)
        return attachment

    def upload_course_thumbnail(
        self,
        current_user: User,
        course_id: str,
        file: UploadFile,
    ) -> FileAttachment:
        course = self._require_manageable_course(current_user, course_id)
        previous_key = course.thumbnail_url

        attachment = self._upload_one(
            file=file,
            scope=FileAttachmentScope.COURSE_THUMBNAIL,
            owner_id=course.id,
            uploaded_by=current_user.id,
            key_factory=lambda validated: course_thumbnail_key(course.id, validated.extension),
            allowed_types={"image"},
            course_id=course.id,
        )

        try:
            course.thumbnail_url = build_s3_content_url(
                attachment.s3_bucket,
                attachment.s3_key,
            )
            self.db.add(course)
            self.db.commit()
            self.db.refresh(attachment)
        except Exception:
            self.db.rollback()
            self._cleanup_uploaded([attachment.s3_key])
            logger.exception("Course thumbnail database update failed for course_id=%s", course.id)
            raise

        self._delete_previous_s3_key(previous_key, exclude_key=attachment.s3_key)
        return attachment

    def upload_course_resources(
        self,
        current_user: User,
        course_id: str,
        files: list[UploadFile],
    ) -> list[FileAttachment]:
        course = self._require_manageable_course(current_user, course_id)
        return self._upload_many_atomic(
            files=files,
            scope=FileAttachmentScope.COURSE_RESOURCE,
            owner_id=course.id,
            uploaded_by=current_user.id,
            key_factory=lambda validated: course_resource_key(course.id, validated.extension),
            course_id=course.id,
        )

    def upload_module_resources(
        self,
        current_user: User,
        module_id: str,
        files: list[UploadFile],
    ) -> list[FileAttachment]:
        module = self._require_manageable_module(current_user, module_id)
        return self._upload_many_atomic(
            files=files,
            scope=FileAttachmentScope.MODULE_RESOURCE,
            owner_id=module.id,
            uploaded_by=current_user.id,
            key_factory=lambda validated: module_resource_key(module.id, validated.extension),
            course_id=module.course_id,
            module_id=module.id,
        )

    def upload_lesson_files(
        self,
        current_user: User,
        lesson_id: str,
        files: list[UploadFile],
    ) -> list[FileAttachment]:
        lesson = self._require_manageable_lesson(current_user, lesson_id)
        return self._upload_many_atomic(
            files=files,
            scope=FileAttachmentScope.LESSON_FILE,
            owner_id=lesson.id,
            uploaded_by=current_user.id,
            key_factory=lambda validated: lesson_file_key(
                lesson.id,
                validated.file_type,
                validated.extension,
            ),
            course_id=lesson.module.course_id,
            module_id=lesson.module_id,
            lesson_id=lesson.id,
        )

    def list_lesson_files(self, current_user: User, lesson_id: str) -> dict[str, list[FileAttachment]]:
        lesson = self._require_viewable_lesson(current_user, lesson_id)
        rows = (
            self.db.query(FileAttachment)
            .filter(
                FileAttachment.scope == FileAttachmentScope.LESSON_FILE,
                FileAttachment.lesson_id == lesson.id,
                FileAttachment.is_deleted.is_(False),
            )
            .order_by(FileAttachment.display_order.asc(), FileAttachment.created_at.asc())
            .all()
        )

        grouped: dict[str, list[FileAttachment]] = {
            "videos": [],
            "documents": [],
            "audio": [],
            "images": [],
        }
        for row in rows:
            if row.file_type == UploadedFileType.VIDEO:
                grouped["videos"].append(row)
            elif row.file_type == UploadedFileType.DOCUMENT:
                grouped["documents"].append(row)
            elif row.file_type == UploadedFileType.AUDIO:
                grouped["audio"].append(row)
            elif row.file_type == UploadedFileType.IMAGE:
                grouped["images"].append(row)
        return grouped

    def get_presigned_url(self, current_user: User, file_id: str) -> str:
        attachment = self._require_attachment(file_id)
        self._authorize_attachment_access(current_user, attachment)
        try:
            return self.s3.generate_presigned_url(
                attachment.s3_key,
                expires_in=settings.S3_PRESIGNED_URL_EXPIRY,
            )
        except S3StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to create a secure file URL.",
            ) from exc

    def delete_file(self, current_user: User, file_id: str) -> dict:
        attachment = self._require_attachment(file_id)
        self._authorize_attachment_delete(current_user, attachment)

        try:
            self.s3.delete_file(attachment.s3_key)
        except S3StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to delete file from secure storage.",
            ) from exc

        try:
            attachment.is_deleted = True
            self.db.add(attachment)
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            logger.exception("Database update failed after S3 delete for file_id=%s", file_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="File was removed from storage but metadata update failed.",
            ) from exc

        return {"message": "File deleted successfully."}

    def generate_lesson_presigned_upload_url(
        self,
        current_user: User,
        lesson_id: str,
        file_name: str,
        mime_type: str,
    ) -> dict:
        lesson = self._require_manageable_lesson(current_user, lesson_id)
        upload_file = _UploadInfo(file_name, mime_type)
        validated = validate_upload_file(upload_file)
        stored_name, s3_key = lesson_file_key(
            lesson.id,
            validated.file_type,
            validated.extension,
        )
        try:
            url = self.s3.generate_presigned_upload_url(
                s3_key,
                validated.mime_type,
                expires_in=settings.S3_PRESIGNED_URL_EXPIRY,
            )
        except S3StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to create a secure upload URL.",
            ) from exc
        return {
            "s3_key": s3_key,
            "url": url,
            "expires_in": settings.S3_PRESIGNED_URL_EXPIRY,
            "file_name": stored_name,
            "file_type": validated.file_type,
            "mime_type": validated.mime_type,
        }

    def _upload_many_atomic(
        self,
        files: list[UploadFile],
        scope: FileAttachmentScope,
        owner_id: str,
        uploaded_by: str,
        key_factory: KeyFactory,
        course_id: str | None = None,
        module_id: str | None = None,
        lesson_id: str | None = None,
        student_profile_id: str | None = None,
        allowed_types: set[str] | None = None,
    ) -> list[FileAttachment]:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one file is required.",
            )

        uploaded_keys: list[str] = []
        attachments: list[FileAttachment] = []
        try:
            for file in files:
                attachment = self._upload_one(
                    file=file,
                    scope=scope,
                    owner_id=owner_id,
                    uploaded_by=uploaded_by,
                    key_factory=key_factory,
                    course_id=course_id,
                    module_id=module_id,
                    lesson_id=lesson_id,
                    student_profile_id=student_profile_id,
                    allowed_types=allowed_types,
                    commit=False,
                )
                uploaded_keys.append(attachment.s3_key)
                attachments.append(attachment)
            self.db.commit()
            for attachment in attachments:
                self.db.refresh(attachment)
            return attachments
        except HTTPException:
            self.db.rollback()
            self._cleanup_uploaded(uploaded_keys)
            raise
        except Exception:
            self.db.rollback()
            self._cleanup_uploaded(uploaded_keys)
            logger.exception("Atomic file upload failed for scope=%s owner_id=%s", scope.value, owner_id)
            raise

    def _upload_one(
        self,
        file: UploadFile,
        scope: FileAttachmentScope,
        owner_id: str,
        uploaded_by: str,
        key_factory: KeyFactory,
        course_id: str | None = None,
        module_id: str | None = None,
        lesson_id: str | None = None,
        student_profile_id: str | None = None,
        allowed_types: set[str] | None = None,
        commit: bool = False,
    ) -> FileAttachment:
        validated = validate_upload_file(file, allowed_types=allowed_types)
        file_name, s3_key = key_factory(validated)
        try:
            self.s3.upload_file(
                file.file,
                object_key=s3_key,
                content_type=validated.mime_type,
            )
        except S3StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to upload file to secure storage.",
            ) from exc

        attachment = FileAttachment(
            scope=scope,
            owner_id=owner_id,
            course_id=course_id,
            module_id=module_id,
            lesson_id=lesson_id,
            student_profile_id=student_profile_id,
            uploaded_by=uploaded_by,
            file_name=file_name,
            original_file_name=validated.original_file_name,
            file_type=UploadedFileType(validated.file_type),
            mime_type=validated.mime_type,
            s3_bucket=self.s3.bucket_name,
            s3_key=s3_key,
            file_size=validated.file_size,
            display_order=self._next_display_order(scope, owner_id),
        )
        try:
            self.db.add(attachment)
            self.db.flush()
            self.db.refresh(attachment)
        except Exception:
            self.db.rollback()
            self._cleanup_uploaded([s3_key])
            logger.exception("File metadata insert failed for s3_key=%s", s3_key)
            raise

        if commit:
            self.db.commit()
            self.db.refresh(attachment)
        return attachment

    def _next_display_order(self, scope: FileAttachmentScope, owner_id: str) -> int:
        max_order = (
            self.db.query(func.max(FileAttachment.display_order))
            .filter(
                FileAttachment.scope == scope,
                FileAttachment.owner_id == owner_id,
                FileAttachment.is_deleted.is_(False),
            )
            .scalar()
        )
        return int(max_order or 0) + 1

    def _require_attachment(self, file_id: str) -> FileAttachment:
        attachment = (
            self.db.query(FileAttachment)
            .filter(FileAttachment.id == file_id, FileAttachment.is_deleted.is_(False))
            .first()
        )
        if attachment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found.",
            )
        return attachment

    def _require_manageable_course(self, current_user: User, course_id: str) -> Course:
        course = self.db.query(Course).filter(Course.id == course_id).first()
        if course is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
        if not self._can_manage_course(current_user, course):
            self._log_unauthorized(current_user, "manage_course", course_id)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        return course

    def _require_manageable_module(self, current_user: User, module_id: str) -> CourseModule:
        module = (
            self.db.query(CourseModule)
            .options(joinedload(CourseModule.course))
            .filter(CourseModule.id == module_id)
            .first()
        )
        if module is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found.")
        if not self._can_manage_course(current_user, module.course):
            self._log_unauthorized(current_user, "manage_module", module_id)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        return module

    def _require_manageable_lesson(self, current_user: User, lesson_id: str) -> Lesson:
        lesson = self._get_lesson_with_course(lesson_id)
        if not self._can_manage_course(current_user, lesson.module.course):
            self._log_unauthorized(current_user, "manage_lesson", lesson_id)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        return lesson

    def _require_viewable_lesson(self, current_user: User, lesson_id: str) -> Lesson:
        lesson = self._get_lesson_with_course(lesson_id)
        if not self._can_view_course(current_user, lesson.module.course):
            self._log_unauthorized(current_user, "view_lesson", lesson_id)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        return lesson

    def _get_lesson_with_course(self, lesson_id: str) -> Lesson:
        lesson = (
            self.db.query(Lesson)
            .options(joinedload(Lesson.module).joinedload(CourseModule.course))
            .filter(Lesson.id == lesson_id)
            .first()
        )
        if lesson is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
        return lesson

    def _authorize_attachment_access(self, current_user: User, attachment: FileAttachment) -> None:
        if attachment.scope == FileAttachmentScope.PROFILE_PHOTO:
            if current_user.id == attachment.owner_id or self._is_admin(current_user):
                return
        elif attachment.lesson_id:
            self._require_viewable_lesson(current_user, attachment.lesson_id)
            return
        elif attachment.module_id:
            module = self.db.query(CourseModule).filter(CourseModule.id == attachment.module_id).first()
            if module and self._can_view_course(current_user, module.course):
                return
        elif attachment.course_id:
            course = self.db.query(Course).filter(Course.id == attachment.course_id).first()
            if course and self._can_view_course(current_user, course):
                return
        elif attachment.student_profile_id and self._can_access_student_profile(current_user, attachment.student_profile_id):
            return
        elif self._is_admin(current_user) or attachment.uploaded_by == current_user.id:
            return

        self._log_unauthorized(current_user, "access_file", attachment.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    def _authorize_attachment_delete(self, current_user: User, attachment: FileAttachment) -> None:
        if self._is_admin(current_user):
            return
        if attachment.scope == FileAttachmentScope.PROFILE_PHOTO and attachment.owner_id == current_user.id:
            return
        if attachment.scope == FileAttachmentScope.ASSESSMENT_SUBMISSION and attachment.student_profile_id:
            student_profile = current_user.student_profile
            if student_profile and student_profile.id == attachment.student_profile_id:
                return
        if attachment.course_id:
            course = self.db.query(Course).filter(Course.id == attachment.course_id).first()
            if course and self._can_manage_course(current_user, course):
                return

        self._log_unauthorized(current_user, "delete_file", attachment.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    def _can_manage_course(self, current_user: User, course: Course) -> bool:
        if self._is_admin(current_user):
            return True
        if self._role_name(current_user) != "teacher":
            return False
        teacher_profile = current_user.teacher_profile or (
            self.db.query(TeacherProfile)
            .filter(TeacherProfile.user_id == current_user.id)
            .first()
        )
        return bool(
            teacher_profile
            and (
                course.instructor_teacher_profile_id == teacher_profile.id
                or course.created_by == current_user.id
            )
        )

    def _can_view_course(self, current_user: User, course: Course) -> bool:
        if self._can_manage_course(current_user, course):
            return True
        role_name = self._role_name(current_user)
        if role_name == "student":
            student_profile = current_user.student_profile
            return bool(student_profile and self._student_is_enrolled(student_profile.id, course.id))
        if role_name == "parent":
            return any(
                self._student_is_enrolled(student_profile.id, course.id)
                for student_profile in self._parent_child_student_profiles(current_user)
            )
        return False

    def _can_access_student_profile(self, current_user: User, student_profile_id: str) -> bool:
        if self._is_admin(current_user):
            return True
        if current_user.student_profile and current_user.student_profile.id == student_profile_id:
            return True
        if self._role_name(current_user) == "parent":
            return any(
                child.id == student_profile_id
                for child in self._parent_child_student_profiles(current_user)
            )
        return False

    def _student_is_enrolled(self, student_profile_id: str, course_id: str) -> bool:
        # Students can only access files of courses they have purchased.
        now = datetime.utcnow()
        return (
            self.db.query(Entitlement)
            .filter(
                Entitlement.student_id == student_profile_id,
                Entitlement.course_id == course_id,
                Entitlement.status == EntitlementStatus.ACTIVE,
                Entitlement.access_start_at <= now,
                or_(
                    Entitlement.access_expires_at.is_(None),
                    Entitlement.access_expires_at >= now,
                ),
            )
            .first()
            is not None
        )

    def _parent_child_student_profiles(self, current_user: User) -> list[StudentProfile]:
        parent_profile = current_user.parent_profile
        if parent_profile is None:
            return []
        return (
            self.db.query(StudentProfile)
            .join(ParentChild, ParentChild.student_id == StudentProfile.user_id)
            .filter(ParentChild.parent_profile_id == parent_profile.id)
            .all()
        )

    def _profile_owner_id(self, current_user: User, role_name: str) -> str:
        if role_name == "student" and current_user.student_profile:
            return current_user.student_profile.id
        if role_name == "teacher" and current_user.teacher_profile:
            return current_user.teacher_profile.id
        if role_name == "parent" and current_user.parent_profile:
            return current_user.parent_profile.id
        return current_user.id

    def _role_name(self, current_user: User) -> str:
        return current_user.role.name.strip().lower() if current_user.role else ""

    def _is_admin(self, current_user: User) -> bool:
        return self._role_name(current_user) == "admin"

    def _cleanup_uploaded(self, s3_keys: list[str]) -> None:
        for s3_key in s3_keys:
            try:
                self.s3.delete_file(s3_key)
            except S3StorageError:
                logger.exception("S3 cleanup failed for orphaned key=%s", s3_key)

    def _delete_previous_s3_key(self, previous_key: str | None, exclude_key: str) -> None:
        if not previous_key or previous_key == exclude_key:
            return
        if previous_key.startswith(("http://", "https://", "/uploads", "uploads/")):
            return
        s3_location = parse_s3_content_url(previous_key)
        if s3_location:
            _, previous_key = s3_location
        if previous_key == exclude_key:
            return
        try:
            self.s3.delete_file(previous_key)
        except S3StorageError:
            logger.warning("Previous S3 object cleanup failed for key=%s", previous_key)

    @staticmethod
    def _log_unauthorized(current_user: User, action: str, resource_id: str) -> None:
        logger.warning(
            "Unauthorized file action user_id=%s action=%s resource_id=%s",
            current_user.id,
            action,
            resource_id,
        )


class _UploadInfo:
    def __init__(self, filename: str, content_type: str) -> None:
        self.filename = filename
        self.content_type = content_type
        self.file = _EmptyFile()


class _EmptyFile:
    def seek(self, _offset: int, _whence: int = 0) -> None:
        return None

    def tell(self) -> int:
        return 1
