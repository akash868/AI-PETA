from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assignment_model import (
    Assignment,
    AssignmentStatus,
)

from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)

from app.models.assignment_feedback_model import (
    AssignmentFeedback,
)

from app.models.assignment_submission_model import (
    AssignmentSubmission,
)

from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)

from app.models.student_profile_model import (
    StudentProfile,
)

from app.models.user_model import (
    User,
)

from app.models.entitlement_model import (
    Entitlement,
    EntitlementStatus,
)

from app.services.s3_service import (
    S3Service,
)

from app.schemas.student_assignment_result_schema import (
    AssignmentResultResponse,
    AssignmentResultScoreResponse,
    AssignmentResultFeedbackResponse,
)

from app.schemas.ai_evaluate_assignment_schema import (
    DetailedFeedbackResponse,
)


class StudentAssignmentResultService:

    def __init__(
        self,
        db: Session,
        s3_service: S3Service | None = None,
    ):
        self.db = db
        self.s3_service = s3_service or S3Service()

    # =========================================================
    # STUDENT
    # =========================================================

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

    # =========================================================
    # ASSIGNMENT
    # =========================================================

    def _get_assignment(
        self,
        assignment_id: str,
    ) -> Assignment:

        assignment = (
            self.db.query(Assignment)
            .filter(
                Assignment.id == assignment_id,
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

    # =========================================================
    # ENROLLMENT
    # =========================================================

    def _validate_active_enrollment(
        self,
        student_profile_id: str,
        course_id: str,
    ) -> None:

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
                detail=(
                    "You do not have active access "
                    "to this course."
                ),
            )

    # =========================================================
    # ENTITLEMENT
    # =========================================================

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

                Entitlement.student_id
                == student_profile_id,

                Entitlement.status
                == EntitlementStatus.ACTIVE,

                Entitlement.access_start_at
                <= current_time,

                (
                    Entitlement.access_expires_at.is_(None)
                    |
                    (
                        Entitlement.access_expires_at
                        >= current_time
                    )
                ),
            )
            .first()
        )

        if entitlement is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "You do not have active access "
                    "to this course."
                ),
            )

    # =========================================================
    # SUBMISSION
    # =========================================================

    def _get_submission(
        self,
        assignment_id: str,
        student_profile_id: str,
    ) -> AssignmentSubmission:

        submission = (
            self.db.query(AssignmentSubmission)
            .filter(
                AssignmentSubmission.assignment_id
                == assignment_id,

                AssignmentSubmission.student_profile_id
                == student_profile_id,
            )
            .first()
        )

        if submission is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "No submission found "
                    "for this assignment."
                ),
            )

        return submission

    # =========================================================
    # EVALUATION
    # =========================================================

    def _get_completed_evaluation(
        self,
        submission_id: str,
    ) -> AssignmentEvaluation:

        evaluations = (
            self.db.query(AssignmentEvaluation)
            .filter(
                AssignmentEvaluation.submission_id
                == submission_id,
            )
            .all()
        )

        if not evaluations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evaluation is not available yet.",
            )

        # Get the most recently processed evaluation.
        evaluation = sorted(
            evaluations,
            key=lambda item: (
                item.processed_at
                or datetime.min
            ),
            reverse=True,
        )[0]

        if (
            evaluation.status
            != AssignmentEvaluationStatus.COMPLETED
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Assignment evaluation is "
                    "not completed yet."
                ),
            )

        return evaluation

    # =========================================================
    # FEEDBACK
    # =========================================================

    def _get_feedback(
        self,
        evaluation_id: str,
    ) -> AssignmentFeedback | None:

        return (
            self.db.query(AssignmentFeedback)
            .filter(
                AssignmentFeedback.evaluation_id
                == evaluation_id,
            )
            .first()
        )

    # =========================================================
    # UTILITY - STRING LIST
    # =========================================================

    @staticmethod
    def _to_string_list(
        value,
    ) -> list[str]:

        if value is None:
            return []

        if isinstance(value, (list, tuple)):
            return [
                str(item)
                for item in value
                if item is not None
                and item != ""
            ]

        if isinstance(value, str):
            return [value] if value else []

        return [str(value)]

    # =========================================================
    # FEEDBACK CONVERSION
    # =========================================================

    @classmethod
    def _convert_feedback(
        cls,
        evaluation: AssignmentEvaluation,
    ) -> list[AssignmentResultFeedbackResponse]:

        feedback_response = []

        for feedback in evaluation.feedback:

            strengths = cls._to_string_list(
                feedback.strengths
            )

            areas_to_improve = cls._to_string_list(
                feedback.areas_to_improve
            )

            improvement_suggestions = (
                cls._to_string_list(
                    feedback.improvement_suggestions
                )
            )

            feedback_response.append(
                AssignmentResultFeedbackResponse(
                    feedback_text=feedback.feedback_text,

                    strengths=strengths,

                    areas_to_improve=areas_to_improve,

                    improvement_suggestions=(
                        improvement_suggestions
                    ),
                )
            )

        return feedback_response

    # =========================================================
    # SCORE
    # =========================================================

    @staticmethod
    def _calculate_score(
        evaluation: AssignmentEvaluation,
    ) -> tuple[float, float, float]:

        score_obtained = (
            float(evaluation.marks_obtained)
            if evaluation.marks_obtained is not None
            else 0.0
        )

        maximum_score = (
            float(evaluation.total_marks)
            if evaluation.total_marks is not None
            else 0.0
        )

        percentage = (
            float(evaluation.percentage)
            if evaluation.percentage is not None
            else (
                (score_obtained / maximum_score) * 100
                if maximum_score > 0
                else 0.0
            )
        )

        return (
            score_obtained,
            maximum_score,
            percentage,
        )

    # =========================================================
    # EVALUATION STATUS
    # =========================================================

    @staticmethod
    def _get_evaluation_status(
        evaluation: AssignmentEvaluation,
    ) -> str:

        if hasattr(
            evaluation.status,
            "value",
        ):
            return evaluation.status.value

        if evaluation.status:
            return str(evaluation.status)

        return "PENDING"

    # =========================================================
    # STUDENT NAME
    # =========================================================

    @staticmethod
    def _get_student_name(
        student_profile: StudentProfile,
    ) -> str:

        if not student_profile.user:
            return ""

        return (
            getattr(
                student_profile.user,
                "full_name",
                None,
            )
            or getattr(
                student_profile.user,
                "name",
                None,
            )
            or ""
        )

    # =========================================================
    # RESULT
    # =========================================================

    def get_assignment_result(
        self,
        assignment_id: str,
        current_user: User,
    ) -> AssignmentResultResponse:

        # -----------------------------------------------------
        # 1. Student
        # -----------------------------------------------------

        student_profile = self._get_student_profile(
            current_user
        )

        # -----------------------------------------------------
        # 2. Assignment
        # -----------------------------------------------------

        assignment = self._get_assignment(
            assignment_id
        )

        # -----------------------------------------------------
        # 3. Enrollment
        # -----------------------------------------------------

        self._validate_active_enrollment(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # -----------------------------------------------------
        # 4. Entitlement
        # -----------------------------------------------------

        self._validate_active_entitlement(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # -----------------------------------------------------
        # 5. Student submission
        # -----------------------------------------------------

        submission = self._get_submission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
        )

        # -----------------------------------------------------
        # 6. Completed evaluation
        # -----------------------------------------------------

        evaluation = self._get_completed_evaluation(
            submission_id=submission.id
        )

        # -----------------------------------------------------
        # 7. Submitted files
        # -----------------------------------------------------

        submitted_files = []

        for submission_file in submission.files:

            file_url = (
                self.s3_service.generate_presigned_url(
                    submission_file.file_url
                )
            )

            submitted_files.append(
                {
                    "file_id": submission_file.id,
                    "file_name": submission_file.file_name,
                    "file_url": file_url,
                    "mime_type": submission_file.mime_type,
                    "file_size": submission_file.file_size,
                }
            )

        # -----------------------------------------------------
        # 8. Feedback
        # -----------------------------------------------------

        feedback = self._convert_feedback(
            evaluation
        )

        # -----------------------------------------------------
        # 9. Score
        # -----------------------------------------------------

        result = AssignmentResultScoreResponse(
            total_marks=evaluation.total_marks,

            marks_obtained=evaluation.marks_obtained,

            percentage=evaluation.percentage,

            status=(
                evaluation.status.value
                if hasattr(
                    evaluation.status,
                    "value",
                )
                else str(evaluation.status)
            ),

            evaluation_summary=(
                evaluation.evaluation_summary
            ),
        )

        # -----------------------------------------------------
        # 10. Response
        # -----------------------------------------------------

        return AssignmentResultResponse(
            submission_id=submission.id,

            assignment_id=assignment.id,

            assignment_name=assignment.title,

            submitted_at=submission.submitted_at,

            submitted_files=submitted_files,

            result=result,

            feedback=feedback,
        )

    # =========================================================
    # DETAILED STUDENT FEEDBACK
    # =========================================================

    def get_student_detailed_feedback(
        self,
        assignment_id: str,
        current_user: User,
    ) -> DetailedFeedbackResponse:

        # -----------------------------------------------------
        # 1. Student
        # -----------------------------------------------------

        student_profile = self._get_student_profile(
            current_user
        )

        # -----------------------------------------------------
        # 2. Assignment
        # -----------------------------------------------------

        assignment = self._get_assignment(
            assignment_id
        )

        # -----------------------------------------------------
        # 3. Enrollment
        # -----------------------------------------------------

        self._validate_active_enrollment(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # -----------------------------------------------------
        # 4. Entitlement
        # -----------------------------------------------------

        self._validate_active_entitlement(
            student_profile_id=student_profile.id,
            course_id=assignment.course_id,
        )

        # -----------------------------------------------------
        # 5. Student submission
        # -----------------------------------------------------

        submission = self._get_submission(
            assignment_id=assignment.id,
            student_profile_id=student_profile.id,
        )

        # -----------------------------------------------------
        # 6. Completed evaluation
        # -----------------------------------------------------

        evaluation = self._get_completed_evaluation(
            submission_id=submission.id
        )

        # -----------------------------------------------------
        # 7. Feedback
        # -----------------------------------------------------

        feedback = self._get_feedback(
            evaluation_id=evaluation.id
        )

        # -----------------------------------------------------
        # 8. Student
        # -----------------------------------------------------

        student_name = self._get_student_name(
            student_profile
        )

        # -----------------------------------------------------
        # 9. Score
        # -----------------------------------------------------

        (
            score_obtained,
            maximum_score,
            percentage,
        ) = self._calculate_score(
            evaluation
        )

        # -----------------------------------------------------
        # 10. Evaluation status
        # -----------------------------------------------------

        evaluation_status = (
            self._get_evaluation_status(
                evaluation
            )
        )

        # -----------------------------------------------------
        # 11. Overall summary
        # -----------------------------------------------------

        summary = (
            evaluation.evaluation_summary
            if evaluation.evaluation_summary
            else (
                feedback.feedback_text
                if feedback
                and feedback.feedback_text
                else ""
            )
        )

        # -----------------------------------------------------
        # 12. Feedback lists
        # -----------------------------------------------------

        strengths = self._to_string_list(
            feedback.strengths
            if feedback
            else None
        )

        areas_to_improve = self._to_string_list(
            feedback.areas_to_improve
            if feedback
            else None
        )

        improvement_suggestions = (
            self._to_string_list(
                feedback.improvement_suggestions
                if feedback
                else None
            )
        )

        # -----------------------------------------------------
        # 13. Question-by-question analysis
        # -----------------------------------------------------

        question_analysis = (
            feedback.question_analysis
            if feedback
            and feedback.question_analysis
            else []
        )

        # -----------------------------------------------------
        # 14. Response
        # -----------------------------------------------------

        return DetailedFeedbackResponse(
            evaluation_id=str(
                evaluation.id
            ),

            student={
                "id": str(
                    student_profile.id
                ),
                "name": student_name,
            },

            assignment={
                "id": str(
                    assignment.id
                ),
                "title": assignment.title,
            },

            overall_score={
                "obtained": score_obtained,
                "maximum": maximum_score,
                "percentage": percentage,
            },

            evaluation_status=evaluation_status,

            summary=summary,

            feedback={
                "feedback_text": summary,
                "strengths": strengths,
                "areas_to_improve": areas_to_improve,
                "improvement_suggestions": (
                    improvement_suggestions
                ),
            },

            question_analysis=question_analysis,

            key_areas_to_improve=areas_to_improve,

            recommended_actions=(
                improvement_suggestions
            ),
        )