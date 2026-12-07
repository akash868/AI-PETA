from __future__ import annotations

from sqlalchemy import or_

from app.models.entitlement_model import (
    Entitlement,
    EntitlementStatus,
)

from datetime import datetime
from zoneinfo import ZoneInfo
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.assignment_model import (
    Assignment,
    AssignmentStatus,
)

from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.assignment_submission_file_model import (
    AssignmentSubmissionFile,
)
from app.models.assignment_evaluation_model import (
    AssignmentEvaluationStatus,
)
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.core.enums import AINotificationType
from app.services.ai_notification_service import notify_teacher
from app.services.s3_service import (
    S3Service,
    S3StorageError,
)

from app.schemas.student_assignment_submission_schema import (
    AssignmentStartResponse,
    AssignmentSubmissionDetailsResponse,
    AssignmentSubmissionResponse,
    SubmittedFileResponse,
)

# FILE UPLOAD CONFIGURATION

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".txt",
    ".jpg",
    ".jpeg",
    ".png",
}

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "image/jpeg",
    "image/png",
}

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
}

DOCUMENT_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".txt",
}

IMAGE_MAX_SIZE = 1 * 1024 * 1024          
DOCUMENT_MAX_SIZE = 5 * 1024 * 1024 

MAX_FILE_COUNT = 5

MAX_COMMENT_LENGTH = 1000


class StudentAssignmentSubmissionService:

    def __init__(
        self,
        db: Session,
        s3_service: S3Service | None = None,
    ):
        self.db = db
        self.s3_service = s3_service or S3Service()
 

    def _get_student_profile(
        self,
        current_user: User,
    ) -> StudentProfile:

        student_profile = (
            self.db.query(StudentProfile)
            .filter(
                StudentProfile.user_id == current_user.id
            )
            .first()
        )

        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )

        return student_profile

    def _get_assignment(
        self,
        assignment_id: str,
    ) -> Assignment:

        assignment = (
            self.db.query(Assignment)
            .filter(
                Assignment.id == assignment_id
            )
            .first()
        )

        if assignment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )

        if assignment.status != AssignmentStatus.PUBLISHED:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment is not available.",
            )

        return assignment

    def _validate_active_enrollment(
        self,
        student_profile_id: str,
        course_id: str,
    ) -> StudentCourseAssessment:

        enrollment = (
            self.db.query(StudentCourseAssessment)
            .filter(
                StudentCourseAssessment.student_profile_id
                == student_profile_id,
                StudentCourseAssessment.course_id
                == course_id,
                StudentCourseAssessment.enrollment_status
                == EnrollmentStatus.ACTIVE,
            )
            .first()
        )

        if enrollment is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have active access to this course.",
            )

        return enrollment

    def _get_existing_submission(
        self,
        assignment_id: str,
        student_profile_id: str,
    ) -> AssignmentSubmission | None:

        return (
            self.db.query(AssignmentSubmission)
            .filter(
                AssignmentSubmission.assignment_id
                == assignment_id,
                AssignmentSubmission.student_profile_id
                == student_profile_id,
            )
            .first()
        )


    def start_assignment(
        self,
        assignment_id: str,
        current_user: User,
    ) -> AssignmentStartResponse:

        student_profile = self._get_student_profile(
            current_user
        )

        assignment = self._get_assignment(
            assignment_id
        )

        self._validate_active_enrollment(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        self._validate_active_entitlement(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # Validate deadline


        current_time = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        if assignment.due_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assignment due date is not configured.",
        )

        if current_time > assignment.due_at:
            raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The assignment deadline has passed.",
        )

        # Existing submission

        submission = self._get_existing_submission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
        )

        if submission is not None:

            if submission.status == AssignmentSubmissionStatus.DRAFT:

                return AssignmentStartResponse(
                    assignment_id=assignment.id,
                    assignment_name=assignment.title,
                    due_date=assignment.due_at,
                    status=submission.status.value,
                    can_submit=True,
                )

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already submitted this assignment.",
            )

        # Create draft submission

        submission = AssignmentSubmission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
            status=AssignmentSubmissionStatus.DRAFT,
            submission_comment=None,
            submitted_at=None,
            is_late=False,
        )

        self.db.add(submission)
        self.db.commit()
        self.db.refresh(submission)

        return AssignmentStartResponse(
            assignment_id=assignment.id,
            assignment_name=assignment.title,
            due_date=assignment.due_at,
            status=submission.status.value,
            can_submit=True,
        )

    # FILE VALIDATION

    @staticmethod
    def _validate_comment(
        comment: str | None,
    ) -> str | None:

        if comment is None:
            return None

        comment = comment.strip()

        if not comment:
            return None

        if len(comment) > MAX_COMMENT_LENGTH:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Comment cannot exceed "
                    f"{MAX_COMMENT_LENGTH} characters."
                ),
            )

        return comment

    @staticmethod
    def _validate_file_extension(
        filename: str,
    ) -> str:

        extension = Path(filename).suffix.lower()

        if not extension:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"File '{filename}' does not have "
                    "a valid extension."
                ),
            )

        if extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"File type '{extension}' is not allowed "
                    f"for '{filename}'."
                ),
            )

        return extension

    @staticmethod
    def _validate_mime_type(
        content_type: str | None,
        filename: str,
    ) -> str:

        if not content_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Could not determine MIME type "
                    f"for '{filename}'."
                ),
            )

        if content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"MIME type '{content_type}' is not "
                    f"allowed for '{filename}'."
                ),
            )

        return content_type

    async def _read_and_validate_files(
        self,
        files: list[UploadFile],
    ) -> list[dict]:

        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one file is required.",
            )

        if len(files) > MAX_FILE_COUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"A maximum of {MAX_FILE_COUNT} "
                    "files can be submitted."
                ),
            )

        validated_files: list[dict] = []

        for upload_file in files:

            if not upload_file.filename:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Every uploaded file must have a filename.",
                )

            filename = Path(upload_file.filename).name

            extension = self._validate_file_extension(
                filename
            )

            mime_type = self._validate_mime_type(
                upload_file.content_type,
                filename,
            )

            file_content = await upload_file.read()

            if not file_content:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"File '{filename}' is empty."
                    ),
                )

            file_size = len(file_content)

# Apply size limit based on file type

            if extension in IMAGE_EXTENSIONS:
                max_file_size = IMAGE_MAX_SIZE
                max_size_text = "250 KB"
            else:
                max_file_size = DOCUMENT_MAX_SIZE
                max_size_text = "5 MB"

            if file_size > max_file_size:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"File '{filename}' exceeds the maximum "
                        f"allowed size of {max_size_text}."
                    ),
                )


            validated_files.append(
                {
                    "filename": filename,
                    "extension": extension,
                    "mime_type": mime_type,
                    "file_size": file_size,
                    "content": file_content,
                }
            )

        return validated_files


    async def submit_assignment(
        self,
        assignment_id: str,
        current_user: User,
        files: list[UploadFile],
        comment: str | None = None,
    ) -> AssignmentSubmissionResponse:

        student_profile = self._get_student_profile(
            current_user
        )

        assignment = self._get_assignment(
            assignment_id
        )

        self._validate_active_enrollment(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        self._validate_active_entitlement(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # ----------------------------------------------------
        # Find draft submission
        # ----------------------------------------------------

        submission = self._get_existing_submission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
        )

        if submission is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "You must start the assignment before "
                    "submitting it."
                ),
            )

        if submission.status != AssignmentSubmissionStatus.DRAFT:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This assignment has already been submitted.",
            )


        current_time = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        if assignment.due_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assignment due date is not configured.",
            )

        submission.is_late = current_time > assignment.due_at

        validated_comment = self._validate_comment(
            comment
        )

        validated_files = await self._read_and_validate_files(
            files
        )

        uploaded_keys: list[str] = []

        try:

            for file_data in validated_files:

                unique_name = (
                    f"{uuid4().hex}"
                    f"{file_data['extension']}"
                )

                object_key = S3Service.build_s3_key(
                    "assignments",
                    assignment.id,
                    "submissions",
                    submission.id,
                    unique_name,
                )

                file_stream = BytesIO(
                    file_data["content"]
                )

                self.s3_service.upload_fileobj(
                    file_stream,
                    object_key,
                    file_data["mime_type"],
                )

                uploaded_keys.append(object_key)

                submission_file = AssignmentSubmissionFile(
                    submission_id=submission.id,
                    file_name=file_data["filename"],
                    file_url=object_key,
                    mime_type=file_data["mime_type"],
                    file_size=file_data["file_size"],
                )

                self.db.add(submission_file)

            submission.submission_comment = validated_comment
            submission.submitted_at = current_time

            submission.is_late = current_time > assignment.due_at

            if submission.is_late:
                submission.status = AssignmentSubmissionStatus.LATE
            else:
                submission.status = AssignmentSubmissionStatus.SUBMITTED

            self.db.commit()
            self.db.refresh(submission)

            notify_teacher(
                self.db,
                assignment.created_by,
                AINotificationType.ASSIGNMENT_SUBMITTED,
                "Assignment Submitted",
                f'Student {current_user.full_name} submitted "{assignment.title}"'
                + (" (late)." if submission.is_late else "."),
                assignment_id=str(assignment.id),
                target_route=f"/teacher/assignments/{assignment.id}/submissions/{submission.id}",
            )

            try:
                from app.ml.assignment_evaluation import AttachmentContent
                from app.services.ai_evaluate_assignment_service import (
                    evaluate_assignment_submission_service,
                )

                evaluate_assignment_submission_service(
                    db=self.db,
                    submission_id=submission.id,
                    current_user=None,
                    attachment_overrides={
                        submission.id: [
                            AttachmentContent(
                                file_name=file_data["filename"],
                                mime_type=file_data["mime_type"],
                                file_bytes=file_data["content"],
                            )
                            for file_data in validated_files
                        ]
                    },
                    raise_on_failure=False,
                )
                self.db.refresh(submission)
            except Exception:
                self.db.rollback()

        except S3StorageError as exc:

            self.db.rollback()

            # Remove anything that was already uploaded.
            if uploaded_keys:
                self.s3_service.delete_multiple_files(
                    uploaded_keys,
                    raise_on_error=False,
                )

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Unable to upload submission files. "
                    "The submission was not completed."
                ),
            ) from exc

        except Exception:

            self.db.rollback()

            if uploaded_keys:
                self.s3_service.delete_multiple_files(
                    uploaded_keys,
                    raise_on_error=False,
                )

            raise


        response_files: list[SubmittedFileResponse] = []

        for submission_file in submission.files:

            file_url = self.s3_service.generate_presigned_url(
                submission_file.file_url
            )

            response_files.append(
                SubmittedFileResponse(
                    file_id=submission_file.id,
                    file_name=submission_file.file_name,
                    file_url=file_url,
                    mime_type=submission_file.mime_type,
                    file_size=submission_file.file_size,
                )
            )

        return AssignmentSubmissionResponse(
            submission_id=submission.id,
            assignment_id=assignment.id,
            assignment_name=assignment.title,
            due_date=assignment.due_at,
            submitted_at=submission.submitted_at,
            status=submission.status.value,
            comment=submission.submission_comment,
            files=response_files,
        )


    def get_submission(
        self,
        assignment_id: str,
        current_user: User,
    ) -> AssignmentSubmissionDetailsResponse:

        student_profile = self._get_student_profile(
            current_user
        )

        assignment = self._get_assignment(
            assignment_id
        )

        self._validate_active_enrollment(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        self._validate_active_entitlement(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        submission = self._get_existing_submission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
        )

        if submission is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No submission found for this assignment.",
            )

        course_name = ""
        instructor_name = None

        if assignment.course:

            course_name = assignment.course.title

            if assignment.course.instructor:

                instructor = assignment.course.instructor

                # TeacherProfile normally has a User relationship.
                # We safely attempt to read it.
                instructor_user = getattr(
                    instructor,
                    "user",
                    None,
                )

                if instructor_user:
                    instructor_name = getattr(
                        instructor_user,
                        "full_name",
                        None,
                    )


        resources = []

        for resource in assignment.resources:
            resource_url = None

            if resource.file_key:
                resource_url = self.s3_service.generate_presigned_url(
                    resource.file_key
                )
            elif resource.resource_url:
                resource_url = resource.resource_url

            resources.append(
                {
                    "resource_id": resource.id,
                    "file_name": resource.name,
                    "file_url": resource_url,
                }
            )

        submitted_files = []

        for submission_file in submission.files:
            file_url = self.s3_service.generate_presigned_url(
                submission_file.file_url
            )

            submitted_files.append(
                SubmittedFileResponse(
                    file_id=submission_file.id,
                    file_name=submission_file.file_name,
                    file_url=file_url,
                    mime_type=submission_file.mime_type,
                    file_size=submission_file.file_size,
                )
            )

        evaluation_status = AssignmentEvaluationStatus.PENDING.value

        if submission.evaluations:
            # Use the most recently processed evaluation if
            # multiple evaluations exist.
            evaluation = sorted(
                submission.evaluations,
                key=lambda item: (item.processed_at or datetime.min),
                reverse=True,
            )[0]

            evaluation_status = evaluation.status.value

        return AssignmentSubmissionDetailsResponse(
            submission_id=submission.id,
            assignment_id=assignment.id,
            assignment_name=assignment.title,
            course_name=course_name,
            instructor_name=instructor_name,
            description=assignment.description,
            due_date=assignment.due_at,
            submitted_at=submission.submitted_at,
            status=submission.status.value,
            evaluation_status=evaluation_status,
            comment=submission.submission_comment,
            resources=resources,
            submitted_files=submitted_files,
        )


    def _validate_active_entitlement(
        self,
        student_profile_id: str,
        course_id: str,
    ) -> None:
        current_time = datetime.now()

        entitlement = (
            self.db.query(Entitlement)
            .filter(
                Entitlement.course_id == course_id,
                Entitlement.student_id == student_profile_id,
                Entitlement.status == EntitlementStatus.ACTIVE,
                Entitlement.access_start_at <= current_time,
                or_(
                    Entitlement.access_expires_at.is_(None),
                    Entitlement.access_expires_at >= current_time,
                ),
            )
            .first()
        )

        if entitlement is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have active access to this course.",
            )
