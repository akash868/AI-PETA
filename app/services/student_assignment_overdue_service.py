from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models.assignment_model import (
    Assignment,
    AssignmentStatus,
)
from app.models.assignment_submission_model import (
    AssignmentSubmission,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.repository.student_assignment_repository import (
    _student_is_assignment_recipient,
    get_student_assignment_assigned_at,
)

from app.services.s3_service import S3Service

from app.schemas.student_assignment_overdue_schema import (
    OverdueAssignmentResponse,
    OverdueAssignmentDetailResponse,
    OverdueAssignmentsResponse,
)


IST = ZoneInfo("Asia/Kolkata")


class StudentAssignmentService:

    def __init__(
        self,
        s3_service: S3Service | None = None,
    ):
        self.s3_service = s3_service or S3Service()

    # -------------------------------------------------------------------------
    # Current Time
    # -------------------------------------------------------------------------

    @staticmethod
    def _get_current_time() -> datetime:
        """
        Returns current IST time as a naive datetime.

        Assignment.due_at is currently stored as a naive datetime,
        so the timezone information is removed before comparison.
        """

        return datetime.now(IST).replace(tzinfo=None)

    # -------------------------------------------------------------------------
    # Student Profile
    # -------------------------------------------------------------------------

    def _get_student_profile(
        self,
        db: Session,
        current_user: User,
    ) -> StudentProfile:

        student_profile = (
            db.query(StudentProfile)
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

    # -------------------------------------------------------------------------
    # Overdue Assignment Query
    # -------------------------------------------------------------------------

    def _overdue_assignment_query(
        self,
        db: Session,
        student_profile_id: str,
        current_time: datetime,
    ):
        """
        Returns assignments that:

        1. Are published.
        2. Have a due date.
        3. The due date has passed.
        4. The student has no submission.

        Assignments with DRAFT, SUBMITTED, LATE,
        AUTO_SUBMITTED, or GRADED submissions are not
        returned as overdue.
        """

        return (
            db.query(Assignment)
            .outerjoin(
                AssignmentSubmission,
                and_(
                    AssignmentSubmission.assignment_id
                    == Assignment.id,

                    AssignmentSubmission.student_profile_id
                    == student_profile_id,
                ),
            )
            .filter(
                Assignment.status
                == AssignmentStatus.PUBLISHED,

                Assignment.due_at.isnot(None),

                Assignment.due_at < current_time,

                AssignmentSubmission.id.is_(None),

                _student_is_assignment_recipient(
                    student_profile_id
                ),
            )
        )

    # -------------------------------------------------------------------------
    # Basic Overdue Response
    # -------------------------------------------------------------------------

    @staticmethod
    def _to_overdue_response(
        assignment: Assignment,
    ) -> OverdueAssignmentResponse:

        return OverdueAssignmentResponse(
            assignment_id=assignment.id,
            title=assignment.title,
            description=assignment.description,
            due_at=assignment.due_at,
            status="OVERDUE",
        )

    # -------------------------------------------------------------------------
    # Instructions
    # -------------------------------------------------------------------------

    @staticmethod
    def _get_instructions(
        assignment: Assignment,
    ) -> list[str]:

        if isinstance(assignment.instructions, list):
            return assignment.instructions

        if assignment.instructions:
            return [assignment.instructions]

        return []

    # -------------------------------------------------------------------------
    # Attached Resources
    # -------------------------------------------------------------------------

    def _get_attached_resources(
        self,
        assignment: Assignment,
    ) -> list[dict]:

        resources = []
        seen_resources = set()

        for resource in assignment.resources:
            resource_url = None

            # -------------------------------------------------------------
            # S3 file
            # -------------------------------------------------------------

            if resource.file_key:
                resource_url = self.s3_service.generate_presigned_url(
                    resource.file_key
                )

                # Use S3 object key as the unique identifier.
                unique_key = f"s3:{resource.file_key}"

            # -------------------------------------------------------------
            # External/direct URL
            # -------------------------------------------------------------

            elif resource.resource_url:
                resource_url = resource.resource_url

                unique_key = f"url:{resource.resource_url}"

            else:
                # No usable file reference.
                continue

            # -------------------------------------------------------------
            # Prevent duplicate resources
            # -------------------------------------------------------------

            if unique_key in seen_resources:
                continue

            seen_resources.add(unique_key)

            resources.append(
                {
                    "resource_id": resource.id,
                    "file_name": resource.name,
                    "file_url": resource_url,
                }
            )

        return resources

    # -------------------------------------------------------------------------
    # Get All Overdue Assignments
    # -------------------------------------------------------------------------

    def get_overdue_assignments(
        self,
        db: Session,
        current_user: User,
    ) -> OverdueAssignmentsResponse:

        student_profile = self._get_student_profile(
            db=db,
            current_user=current_user,
        )

        current_time = self._get_current_time()

        assignments = (
            self._overdue_assignment_query(
                db=db,
                student_profile_id=student_profile.id,
                current_time=current_time,
            )
            .order_by(
                Assignment.due_at.asc()
            )
            .all()
        )

        overdue_assignments = [
            self._to_overdue_response(
                assignment
            )
            for assignment in assignments
        ]

        return OverdueAssignmentsResponse(
            overdue_assignments=overdue_assignments,
            total=len(overdue_assignments),
        )

    # -------------------------------------------------------------------------
    # Get Single Overdue Assignment
    # -------------------------------------------------------------------------

    def get_overdue_assignment(
        self,
        db: Session,
        current_user: User,
        assignment_id: str,
    ) -> OverdueAssignmentDetailResponse:

        # -------------------------------------------------------------
        # Get Student
        # -------------------------------------------------------------

        student_profile = self._get_student_profile(
            db=db,
            current_user=current_user,
        )

        # -------------------------------------------------------------
        # Current IST Time
        # -------------------------------------------------------------

        current_time = self._get_current_time()

        # -------------------------------------------------------------
        # Get Overdue Assignment
        # -------------------------------------------------------------

        assignment = (
            self._overdue_assignment_query(
                db=db,
                student_profile_id=student_profile.id,
                current_time=current_time,
            )
            .filter(
                Assignment.id == assignment_id
            )
            .first()
        )

        if assignment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Overdue assignment not found.",
            )

        # -------------------------------------------------------------
        # Calculate Overdue Days
        # -------------------------------------------------------------

        overdue_days = (
            current_time.date()
            - assignment.due_at.date()
        ).days

        overdue_days = max(
            overdue_days,
            0,
        )

        # -------------------------------------------------------------
        # Instructions
        # -------------------------------------------------------------

        instructions = self._get_instructions(
            assignment
        )

        # -------------------------------------------------------------
        # Attached Resources
        # -------------------------------------------------------------

        attached_resources = (
            self._get_attached_resources(
                assignment
            )
        )

        # -------------------------------------------------------------
        # Course
        # -------------------------------------------------------------

        course_title = (
            assignment.course.title
            if assignment.course is not None
            else None
        )

        # -------------------------------------------------------------
        # Instructor
        # -------------------------------------------------------------

        assigned_by = (
            assignment.creator.full_name
            if assignment.creator is not None
            else None
        )

        assigned_at = get_student_assignment_assigned_at(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
            db=db,
        )

        # -------------------------------------------------------------
        # Response
        # -------------------------------------------------------------

        return OverdueAssignmentDetailResponse(
            assignment_id=assignment.id,
            assignment_no=assignment.id,
            title=assignment.title,
            student_name=current_user.full_name,
            student_id=current_user.registration_number,
            description=assignment.description,
            due_at=assignment.due_at,
            assigned_at=assigned_at,
            status="OVERDUE",

            instructions=instructions,

            course_title=course_title,

            assigned_by=assigned_by,

            submission_status="NOT_SUBMITTED",

            submitted_at=None,

            is_late=False,

            overdue_days=overdue_days,

            submitted_files=[],

            attached_resources=attached_resources,
        )
