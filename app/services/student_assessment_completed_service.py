from fastapi import HTTPException, status
from sqlalchemy.orm import Session
 
from app.models.user_model import User
from app.repository.student_assessment_completed_repository import (
    get_completed_assessments_for_student,
)
from app.schemas.student_assessment_completed_schema import (
    CompletedAssessmentResponse,
    CompletedAssessmentsResponse,
    CompletedAssessmentQuestionResponse,
    CompletedAssessmentDetailResponse,
    CompletedAssessmentOptionResponse,
    CompletedExamQuestionResponse,
    CompletedExamAssessmentDetailResponse,
    FailedAssessmentDetailResponse,
)
from fastapi.responses import Response
 
from app.repository.student_assessment_completed_repository import (
    get_pending_assessment_count,
    get_overdue_assessment_count,
    get_completed_assessment_count,
    get_student_profile,
    get_completed_assessment_details
   
)
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
 
from app.models.assessment_model import AssessmentType
 
 
 
 
 
class StudentAssessmentService:
 
    def calculate_grade(self,percentage: float) -> str:
        if percentage >= 90 and percentage <= 100:
            return "A"
 
        if percentage >= 85 and percentage < 90:
            return "A-"
 
        if percentage >= 80 and percentage < 85:
            return "B+"
 
        if percentage >= 75 and percentage < 80:
            return "B"
 
        if percentage >= 70 and percentage < 75:
            return "B-"
 
        if percentage >= 65 and percentage < 70:
            return "C+"
 
        if percentage >= 60 and percentage < 65:
            return "C"
 
        if percentage >= 55 and percentage < 60:
            return "C-"
 
        return "D"
 
    def get_completed_assessments(
        self,
        current_user: User,
        db: Session,
    ) -> CompletedAssessmentsResponse:
 
        student_profile = current_user.student_profile
 
        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )
 
        assessments = get_completed_assessments_for_student(
            db=db,
            student_profile_id=student_profile.id,
        )
 
        response = []
 
        for submission, assessment,assessment_result,user, latest_attempt_number in assessments:
 
            if assessment.course is None:
                continue
 
            if assessment.subject is None:
                continue
 
            score = float(assessment_result.marks_obtained or 0)
 
            total_marks = float(assessment_result.total_marks or 0)
 
            percentage = float(assessment_result.percentage or 0)
 
            if assessment_result.passed:
                grade = self.calculate_grade(percentage)
            else:
                grade = "F"
 
 
            reattempt_available = (
                not assessment_result.passed
                and assessment.max_attempts is not None
                and latest_attempt_number < assessment.max_attempts
            )
 
            response.append(
                CompletedAssessmentResponse(
                    attempt_id=submission.id,
                    assessment_id=assessment.id,
                    assessment_name=assessment.title,
                    course_name=assessment.course.title,
                    subject_name=assessment.subject.name,
                    due_date=assessment.due_date,
                    type=assessment.assessment_type,
                    score=score,
                    total_marks=total_marks,
                    percentage=percentage,
                    grade = grade,
                    passed = assessment_result.passed,
                    status="Completed",
                    reattempt_available=reattempt_available,
                    instructor_name = user.full_name,
                    submitted_at = submission.submitted_at
 
 
                )
            )
 
        return CompletedAssessmentsResponse(
            assessments=response
        )
 
 
    def get_assessment_dashboard_counts(self,current_user: User,db: Session) :
 
        student_profile = get_student_profile(current_user,db)
 
        if student_profile is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")
 
        pending_count = get_pending_assessment_count(student_profile.id,db)
 
        overdue_count = get_overdue_assessment_count(student_profile.id,db)
 
        completed_count = get_completed_assessment_count(student_profile.id,db)
 
        return {
            "pending_count": pending_count,
            "overdue_count": overdue_count,
            "completed_count": completed_count,
        }
 
    def get_completed_assessment_details(self,Assessment_id: str,attempt_id: str,current_user: User,db: Session,):
 
        student_profile = get_student_profile(current_user,db)
 
        if student_profile is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")
 
        result = get_completed_assessment_details(Assessment_id,attempt_id,student_profile.id,db)
 
        if result is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Completed assessment not found.")
 
        submission, assessment, user, assessment_result, latest_attempt_number = result
 
        if assessment.course is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found.",
            )
 
        if assessment.subject is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subject not found.",
            )
 
        score = float(
            assessment_result.marks_obtained or 0
        )
 
        total_marks = float(
            assessment_result.total_marks or 0
        )
 
        percentage = float(
            assessment_result.percentage or 0
        )
 
        if assessment_result.passed:
            grade = self.calculate_grade(percentage)
        else:
            grade = "F"
 
        reattempt_available = (
            not assessment_result.passed
            and assessment.max_attempts is not None
            and latest_attempt_number < assessment.max_attempts
        )
 
        correct_questions = assessment_result.correct_answers
 
        total_questions = len(assessment.questions)
 
        question_percentage = (
            (correct_questions / total_questions) * 100
            if total_questions > 0
            else 0
        )
        if reattempt_available:
            return FailedAssessmentDetailResponse(
                attempt_id=submission.id,
                assessment_id=assessment.id,
                assessment_name=assessment.title,
                course_name=assessment.course.title,
                subject_name=assessment.subject.name,
                due_date=assessment.due_date,
                type=assessment.assessment_type,
                status="Completed",
                description=assessment.description,
                grade="F",
                score=score,
                total_marks=total_marks,
                passing_percentage=assessment.passing_score,
                total_attempts=assessment.max_attempts,
                attempts_used=latest_attempt_number,
                reattempt_available=reattempt_available,
                instructor_feedback=assessment_result.feedback,
                time_taken_seconds=assessment_result.time_taken_seconds,
                instructor_name=user.full_name,
                submitted_at=submission.submitted_at,
                correct_questions=correct_questions,
                total_questions=total_questions,
            )
 
        if assessment.assessment_type == AssessmentType.EXAM:
 
            questions = sorted(
                assessment.questions,
                key=lambda question: question.display_order,
            )
 
            answer_by_question_id = {
                answer.question_id: answer
                for answer in submission.answers}
 
            exam_questions = []
 
            for question in questions:
 
                answer = answer_by_question_id.get(
                    question.id
                )
 
                exam_questions.append(
                    CompletedExamQuestionResponse(
                        question_id=question.id,
                        question=question.question,
                        question_type=question.question_type,
                        marks=float(question.marks),
                        marks_obtained=float(
                            answer.marks_obtained
                            if answer
                            else 0
                        ),
                        answer_text=(
                            answer.answer_text
                            if answer
                            else None
                        ),
                        teacher_comment=(
                            answer.teacher_comment
                            if answer
                            else None
                        ),
                    )
                )
 
            return CompletedExamAssessmentDetailResponse(
                attempt_id=submission.id,
                assessment_id=assessment.id,
                assessment_name=assessment.title,
                course_name=assessment.course.title,
                subject_name=assessment.subject.name,
                due_date=assessment.due_date,
                type=assessment.assessment_type,
                score=score,
                total_marks=total_marks,
                percentage=percentage,
                passing_percentage=assessment.passing_score,
                grade=grade,
                passed=assessment_result.passed,
                time_taken_seconds=assessment_result.time_taken_seconds,
                correct_questions=correct_questions,
                total_questions=total_questions,
                question_percentage=question_percentage,
                instructor_feedback=assessment_result.feedback,
                instructor_name=user.full_name,
                submitted_at=submission.submitted_at,
                questions=exam_questions,
            )
 
        # QUIZ / MULTIPLE_QA RESPONSE
 
        questions = sorted(
            assessment.questions,
            key=lambda question: question.display_order,
        )
 
        answer_by_question_id = {
            answer.question_id: answer
            for answer in submission.answers
        }
 
        response_questions = []
 
 
        for question in questions:
 
            answer = answer_by_question_id.get(question.id)
 
            selected_option_ids = set()
 
            if answer and answer.selected_option_id:
 
                selected_option_ids.add(answer.selected_option_id)
 
            if answer:
 
                for selected_option in answer.selected_options:
 
                    selected_option_ids.add(selected_option.assessment_question_option_id)
 
            # Sort options according to display_order
            sorted_options = sorted(
                question.options,
                key=lambda option: option.display_order,
            )
 
            options = [
                CompletedAssessmentOptionResponse(
                    option_id=option.id,
                    option_text=option.option_text,
                    is_correct=option.is_correct,
                    is_selected=(
                        option.id in selected_option_ids
                    ),
                )
                for option in sorted_options
            ]
 
            selected_answers = [
                option.option_text
                for option in sorted_options
                if option.id in selected_option_ids
            ]
 
            correct_answers = [
                option.option_text
                for option in sorted_options
                if option.is_correct
            ]
 
 
            response_questions.append(
                CompletedAssessmentQuestionResponse(
                    question_id=question.id,
                    question=question.question,
                    question_type=question.question_type,
                    marks=float(question.marks),
                    marks_obtained=float(
                        answer.marks_obtained
                        if answer
                        else 0
                    ),
                    options=options,
                    selected_answers=selected_answers,
                    correct_answers=correct_answers,
                    answer_text=(
                        answer.answer_text
                        if answer
                        else None
                    ),
                    is_correct=(
                        answer.is_correct
                        if answer
                        else None
                    ),
                    teacher_comment=(
                        answer.teacher_comment
                        if answer
                        else None
                    ),
                )
            )
 
 
        return CompletedAssessmentDetailResponse(
            attempt_id=submission.id,
            assessment_id=assessment.id,
            assessment_name=assessment.title,
            course_name=assessment.course.title,
            subject_name=assessment.subject.name,
            due_date=assessment.due_date,
            type=assessment.assessment_type,
            score=score,
            total_marks=total_marks,
            percentage=percentage,
            passing_percentage=assessment.passing_score,
            grade=grade,
            passed=assessment_result.passed,
            time_taken_seconds=assessment_result.time_taken_seconds,
            correct_questions=assessment_result.correct_answers,
            total_questions=len(assessment.questions),
            question_percentage=question_percentage,
            instructor_feedback=assessment_result.feedback,
            instructor_name=user.full_name,
            submitted_at=submission.submitted_at,
            questions=response_questions,
        )
 
    def download_completed_assessment(
        self,
        assessment_id: str,
        attempt_id: str,
        current_user: User,
        db: Session,
    ):
        student_profile = get_student_profile(current_user, db)
 
        if student_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )
 
        result = get_completed_assessment_details(
            assessment_id,
            attempt_id,
            student_profile.id,
            db,
        )
 
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Completed assessment not found.",
            )
 
        submission, assessment, user, assessment_result, latest_attempt_number = result
 
        if assessment.assessment_type != AssessmentType.EXAM:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Download is available only for exam submissions.",
            )
 
        questions = sorted(
            assessment.questions,
            key=lambda question: question.display_order,
        )
 
        answer_by_question_id = {
            answer.question_id: answer
            for answer in submission.answers
        }
 
        content = []
 
        for question in questions:
            answer = answer_by_question_id.get(question.id)
 
            content.append(
                answer.answer_text
                if answer and answer.answer_text
                else "No answer submitted."
            )
 
        text_content = "\n\n".join(content)
 
        filename = f"{assessment.title.replace(' ', '_')}.txt"
 
        return Response(
            content=text_content,
            media_type="text/plain",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            },
        )