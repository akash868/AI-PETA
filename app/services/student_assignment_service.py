from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assignment_submission_model import (
    AssignmentSubmissionStatus,
)
from app.models.user_model import User
from app.services.s3_service import S3Service

from app.repository.student_assignment_repository import (
    get_student_profile,
    get_student_assignments,
    get_student_assignment_detail,
    get_student_assignment_assigned_at,
)

from app.schemas.student_assignment_schema import (
    AssignmentCountsResponse,
    StudentAssignmentResponse,
    StudentAssignmentsResponse,
    AssignmentResourceResponse,
    StudentAssignmentDetailResponse
)


class StudentAssignmentService:

    s3_service = S3Service()

    def get_student_assignments(self,current_user: User,db: Session,) -> StudentAssignmentsResponse:

        student_profile = get_student_profile(current_user,db)

        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )

        assignments = get_student_assignments(
            student_profile.id,
            db,
        )

        response = []

        pending_count = 0
        overdue_count = 0
        submitted_count = 0
        graded_count = 0

        now = datetime.now()

        for assignment, course, submission in assignments:
            if submission is None:
                if assignment.due_at is not None and assignment.due_at < now:
                    assignment_status = "OVERDUE"
                    overdue_count += 1
                else:
                    assignment_status = "PENDING"
                    pending_count += 1

                action = "VIEW_ASSIGNMENT"
                submitted_at = None

            elif submission.status == AssignmentSubmissionStatus.DRAFT:
                assignment_status = "PENDING"
                pending_count += 1
                action = "RESUME_ASSIGNMENT"
                submitted_at = None

            elif submission.status == AssignmentSubmissionStatus.SUBMITTED:
                assignment_status = "SUBMITTED"
                submitted_count += 1
                action = "VIEW_SUBMISSION"
                submitted_at = submission.submitted_at
                
            elif submission.status == AssignmentSubmissionStatus.LATE:
                assignment_status = "LATE"
                submitted_count += 1
                action = "VIEW_SUBMISSION"
                submitted_at = submission.submitted_at

            elif submission.status == AssignmentSubmissionStatus.EVALUATED:
                assignment_status = "GRADED"
                graded_count += 1
                action = "VIEW_ASSIGNMENT"
                submitted_at = submission.submitted_at

            else:
                # ponytail: EVALUATING is filtered out in the repo query, so this
                # only trips on a new enum member. Show it as submitted rather
                # than 500 on an unbound status.
                assignment_status = "SUBMITTED"
                submitted_count += 1
                action = "VIEW_SUBMISSION"
                submitted_at = submission.submitted_at


            response.append(
                StudentAssignmentResponse(
                    assignment_id=assignment.id,
                    assignment_name=assignment.title,
                    course_name=course.title,
                    due_at=assignment.due_at,
                    submitted_at=submitted_at,
                    status=assignment_status,
                    action=action,
                )
            )

        return StudentAssignmentsResponse(
            counts=AssignmentCountsResponse(
                all=len(response),
                pending=pending_count,
                overdue=overdue_count,
                submitted=submitted_count,
                graded=graded_count,
            ),
            assignments=response,
        )

    def get_student_assignment_detail(
        self,
        current_user: User,
        assignment_id: str,
        db: Session,
    ):
        student_profile = get_student_profile(
            current_user,
            db,
        )

        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )

        assignment = get_student_assignment_detail(
            assignment_id,
            student_profile.id,
            db,
        )

        if assignment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )

        assigned_at = get_student_assignment_assigned_at(
            assignment_id,
            student_profile.id,
            db,
        )

        resources = []

        for resource in assignment.resources:
            if resource.file_key:
                url = self.s3_service.generate_presigned_url(
                    resource.file_key,
                )
            else:
                url = resource.resource_url

            resources.append(
                AssignmentResourceResponse(
                    id=resource.id,
                    name=resource.name,
                    resource_type=resource.resource_type,
                    url=url,
                )
            )

        return StudentAssignmentDetailResponse(
            assignment_id=assignment.id,
            assignment_no=assignment.id,
            assignment_name=assignment.title,
            student_name=current_user.full_name,
            student_id=current_user.registration_number,
            course_name=assignment.course.title,
            assigned_by=assignment.creator.full_name,
            assigned_at=assigned_at,
            due_at=assignment.due_at,
            description=assignment.description,
            instructions=(
                [line.strip() for line in assignment.instructions.splitlines() if line.strip()]
                if isinstance(assignment.instructions, str)
                else assignment.instructions
            ),
            resources=resources,
            can_start_submission=True,
        )
