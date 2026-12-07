from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user_model import User
from app.repository.student_overdue_assessment_repository import (
    get_student_profile_by_user_id,
    get_overdue_assessments,
    get_overdue_assessment_for_view,
    get_questions_for_overdue_assessment,
)
from app.core.time import local_now
from app.schemas.student_overdue_assessment_schema import (
    OverdueAssessmentListResponse,
    OverdueAssessmentListItem,
    OverdueAssessmentViewResponse,
    OverdueQuestionResponse,
    OverdueQuestionOptionResponse,
)


class StudentOverdueAssessmentService:

    def get_overdue_assessments(
        self,
        db: Session,
        current_user: User,
    ) -> OverdueAssessmentListResponse:

        student_profile = get_student_profile_by_user_id(
            db,
            current_user.id,
        )

        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )

        current_time = local_now()

        assessments = get_overdue_assessments(
            db=db,
            student_profile_id=student_profile.id,
            current_time=current_time,
        )

        assessment_items = []

        for assessment, instructor in assessments:

            overdue_days = (
                current_time.date()
                - assessment.due_date.date()
            ).days

            assessment_items.append(
                OverdueAssessmentListItem(
                    id=assessment.id,
                    title=assessment.title,
                    assessment_type=(
                        assessment.assessment_type.value
                    ),
                    subject_id=assessment.subject_id,
                    course_id=assessment.course_id,
                    course_title=(
                        assessment.course.title
                        if assessment.course
                        else None
                    ),
                    subject_name=(
                        assessment.subject.name
                        if assessment.subject
                        else None
                    ),
                    due_date=assessment.due_date,
                    total_marks=(
                        float(assessment.total_marks)
                        if assessment.total_marks is not None
                        else None
                    ),
                    instructor_name=instructor.full_name,
                    overdue_days=overdue_days,
                )
            )

        return OverdueAssessmentListResponse(
            total=len(assessment_items),
            assessments=assessment_items,
        )

    def view_overdue_assessment(
        self,
        db: Session,
        current_user: User,
        assessment_id: str,
    ) -> OverdueAssessmentViewResponse:

        student_profile = get_student_profile_by_user_id(
            db,
            current_user.id,
        )

        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )

        current_time = local_now()

        result = get_overdue_assessment_for_view(
            db=db,
            assessment_id=assessment_id,
            student_profile_id=student_profile.id,
            current_time=current_time,
        )

        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "Overdue Assessment not found or "
                    "you are not allowed to view it."
                ),
            )

        assessment, instructor = result

        overdue_days = (
            current_time.date()
            - assessment.due_date.date()
        ).days

        questions = get_questions_for_overdue_assessment(
            db,
            assessment.id,
        )

        question_items = []

        for question in questions:

            option_items = []

            for option in question.options:

                option_items.append(
                    OverdueQuestionOptionResponse(
                        id=option.id,
                        option_text=option.option_text,
                        display_order=option.display_order,
                        is_correct=option.is_correct,
                    )
                )

            question_items.append(
                OverdueQuestionResponse(
                    id=question.id,
                    display_order=question.display_order,
                    question=question.question,
                    question_type=(
                        question.question_type.value
                        if question.question_type
                        else None
                    ),
                    marks=float(question.marks),
                    options=option_items,
                )
            )

        return OverdueAssessmentViewResponse(
            id=assessment.id,
            title=assessment.title,
            description=assessment.description,
            instructions=assessment.instructions,
            assessment_type=(
                assessment.assessment_type.value
            ),
            evaluation_method=(
                assessment.evaluation_method.value
            ),
            subject_id=assessment.subject_id,
            course_id=assessment.course_id,
            duration_minutes=assessment.duration_minutes,
            passing_score=(
                float(assessment.passing_score)
                if assessment.passing_score is not None
                else None
            ),
            max_attempts=assessment.max_attempts,
            due_date=assessment.due_date,
            total_marks=(
                float(assessment.total_marks)
                if assessment.total_marks is not None
                else None
            ),
            instructor_name=instructor.full_name,
            overdue_days=overdue_days,
            read_only=True,
            questions=question_items,
        )
