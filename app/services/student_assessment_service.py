from datetime import datetime, timedelta
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_model import AssessmentStatus
from app.models.assessment_question_model import AssessmentQuestionType
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.user_model import User
from app.core.enums import AINotificationType
from app.services.ai_notification_service import notify_teacher
from app.repository import student_assessment_repository as repo
from app.core.time import local_now
from app.schemas.student_assessment_schema import (
    AssessmentDetailResponse,
    AssessmentListItemResponse,
    AttemptDetailsResponse,
    AttemptReviewResponse,
    QuestionItemResponse,
    QuestionListResponse,
    QuestionOptionResponse,
    ReviewQuestionStatus,
    SaveAnswerRequest,
    SaveAnswerResponse,
    SavedAnswerResponse,
    StartAttemptResponse,
    SubmitAssessmentResponse,
)


class StudentAssessmentService:

    def _get_student_profile(self, db: Session, current_user: User):
        student_profile = repo.get_student_profile_by_user_id(db, current_user.id)
        if not student_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )
        return student_profile

    def _check_and_auto_submit(self, db: Session, submission: AssessmentSubmission) -> bool:
        """
        Server-authoritative timer check.
        If submission is IN_PROGRESS and current server time exceeds expires_at,
        transition status to AUTO_SUBMITTED and freeze attempt.
        Returns True if expired/auto-submitted, False otherwise.
        """
        if (
            submission.status == AssessmentSubmissionStatus.IN_PROGRESS
            and submission.expires_at is not None
        ):
            now = datetime.utcnow()
            if now >= submission.expires_at:
                repo.update_submission(
                    db=db,
                    submission=submission,
                    status=AssessmentSubmissionStatus.AUTO_SUBMITTED,
                    submitted_at=submission.expires_at,
                )
                return True
        return False

    def _calculate_remaining_seconds(self, submission: AssessmentSubmission) -> int:
        if submission.status != AssessmentSubmissionStatus.IN_PROGRESS:
            return 0
        if not submission.expires_at:
            return 0
        now = datetime.utcnow()
        remaining = int((submission.expires_at - now).total_seconds())
        return max(0, remaining)

    def _is_empty_timer_submission(self, submission: AssessmentSubmission) -> bool:
        return (
            submission.status
            in (
                AssessmentSubmissionStatus.AUTO_SUBMITTED,
                AssessmentSubmissionStatus.GRADED,
                AssessmentSubmissionStatus.FAILED,
            )
            and not submission.answers
            and submission.submitted_at is not None
            and submission.expires_at is not None
            and submission.submitted_at == submission.expires_at
        )

    def _counted_submissions(
        self, submissions: list[AssessmentSubmission]
    ) -> list[AssessmentSubmission]:
        return [
            submission
            for submission in submissions
            if not self._is_empty_timer_submission(submission)
        ]

    def _is_before_start_date(self, assessment, now: datetime | None = None) -> bool:
        if assessment is None or assessment.start_date is None:
            return False

        # start_date is stored as local wall-clock, so compare in the same
        # zone: utcnow() made a future local date look already started/past.
        current_time = now or local_now()
        return current_time.date() < assessment.start_date.date()

    def _ensure_assessment_started(self, assessment) -> None:
        if self._is_before_start_date(assessment):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment is not available until its start date.",
            )

    def get_available_assessments(
        self, db: Session, current_user: User
    ) -> list[AssessmentListItemResponse]:
        student_profile = self._get_student_profile(db, current_user)
        enrolled_course_ids = repo.get_student_enrolled_course_ids(
            db, student_profile.id
        )

        # Fetch only assessments from courses actively assigned/enrolled
        # to this student. An empty enrollment list must return no work.
        assessments = repo.get_available_assessments(
            db, course_ids=enrolled_course_ids
        )

        result: list[AssessmentListItemResponse] = []
        now = local_now()

        for a in assessments:
            submissions = repo.get_student_submissions_for_assessment(
                db, a.id, student_profile.id
            )
            counted_submissions = self._counted_submissions(submissions)
            attempts_used = len(counted_submissions)
            active_submission = None
            latest_submission = (
                counted_submissions[-1] if counted_submissions else None
            )
            latest_status = None

            for s in submissions:
                # auto-submit if expired
                self._check_and_auto_submit(db, s)
                if s.status == AssessmentSubmissionStatus.IN_PROGRESS:
                    active_submission = s
                if not self._is_empty_timer_submission(s):
                    latest_status = s.status.value if s.status else None

            is_available = True
            if self._is_before_start_date(a, now):
                is_available = False
            if a.due_date and now > a.due_date:
                is_available = False
            if a.max_attempts and attempts_used >= a.max_attempts and not active_submission:
                is_available = False

            result.append(
                AssessmentListItemResponse(
                    id=a.id,
                    title=a.title,
                    description=a.description,
                    course_id=a.course_id,
                    course_title=a.course.title if a.course else None,
                    subject_id=a.subject_id,
                    subject_name=a.subject.name if a.subject else None,
                    difficulty=a.difficulty.value if a.difficulty else None,
                    assessment_type=a.assessment_type.value if a.assessment_type else None,
                    duration_minutes=a.duration_minutes,
                    total_marks=float(a.total_marks),
                    passing_score=float(a.passing_score) if a.passing_score is not None else None,
                    max_attempts=a.max_attempts,
                    start_date=a.start_date,
                    due_date=a.due_date,
                    attempts_used=attempts_used,
                    is_available=is_available,
                    active_attempt_id=active_submission.id if active_submission else None,
                    latest_attempt_id=latest_submission.id if latest_submission else None,
                    latest_submission_status=latest_status,
                )
            )

        return result

    def get_assessment_details(
        self, db: Session, assessment_id: str, current_user: User
    ) -> AssessmentDetailResponse:
        student_profile = self._get_student_profile(db, current_user)
        assessment = repo.get_assessment_by_id(db, assessment_id)

        if not assessment or assessment.status != AssessmentStatus.PUBLISHED:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found or is not available.",
            )

        if not repo.student_has_active_course_assessment(
            db, student_profile.id, assessment.course_id
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found or is not available.",
            )

        submissions = repo.get_student_submissions_for_assessment(
            db, assessment.id, student_profile.id
        )
        counted_submissions = self._counted_submissions(submissions)
        attempts_used = len(counted_submissions)
        active_submission = None
        for s in submissions:
            self._check_and_auto_submit(db, s)
            if s.status == AssessmentSubmissionStatus.IN_PROGRESS:
                active_submission = s

        now = local_now()
        can_start = True
        if self._is_before_start_date(assessment, now):
            can_start = False
        if assessment.due_date and now > assessment.due_date:
            can_start = False
        if assessment.max_attempts and attempts_used >= assessment.max_attempts and not active_submission:
            can_start = False

        total_questions = len(assessment.questions) if assessment.questions else 0

        return AssessmentDetailResponse(
            id=assessment.id,
            title=assessment.title,
            description=assessment.description,
            instructions=assessment.instructions,
            course_id=assessment.course_id,
            course_title=assessment.course.title if assessment.course else None,
            subject_id=assessment.subject_id,
            subject_name=assessment.subject.name if assessment.subject else None,
            difficulty=assessment.difficulty.value if assessment.difficulty else None,
            assessment_type=assessment.assessment_type.value if assessment.assessment_type else None,
            duration_minutes=assessment.duration_minutes,
            total_marks=float(assessment.total_marks),
            passing_score=float(assessment.passing_score) if assessment.passing_score is not None else None,
            max_attempts=assessment.max_attempts,
            start_date=assessment.start_date,
            due_date=assessment.due_date,
            total_questions=total_questions,
            attempts_used=attempts_used,
            can_start=can_start,
            active_attempt_id=active_submission.id if active_submission else None,
        )

    def start_assessment_attempt(
        self, db: Session, assessment_id: str, current_user: User
    ) -> StartAttemptResponse:
        student_profile = self._get_student_profile(db, current_user)
        assessment = repo.get_assessment_by_id(db, assessment_id)

        if not assessment or assessment.status != AssessmentStatus.PUBLISHED:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found or is not available.",
            )

        if not repo.student_has_active_course_assessment(
            db, student_profile.id, assessment.course_id
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found or is not available.",
            )

        now = local_now()
        self._ensure_assessment_started(assessment)

        if assessment.due_date and now > assessment.due_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment due date has passed.",
            )

        if not assessment.duration_minutes or assessment.duration_minutes <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment duration must be greater than zero.",
            )

        total_questions = len(assessment.questions) if assessment.questions else 0
        if total_questions == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot start an assessment with no questions.",
            )

        # Check existing submissions
        submissions = repo.get_student_submissions_for_assessment(
            db, assessment.id, student_profile.id
        )

        for s in submissions:
            # Check if there is an active IN_PROGRESS attempt
            if s.status == AssessmentSubmissionStatus.IN_PROGRESS:
                if self._check_and_auto_submit(db, s):
                    continue  # Expired, continue checking
                # Resume existing active attempt
                remaining_sec = self._calculate_remaining_seconds(s)
                return StartAttemptResponse(
                    attempt_id=s.id,
                    assessment_id=assessment.id,
                    attempt_number=s.attempt_number,
                    status=s.status.value,
                    started_at=s.started_at,
                    expires_at=s.expires_at,
                    duration_minutes=assessment.duration_minutes,
                    remaining_seconds=remaining_sec,
                    total_questions=total_questions,
                )

        counted_submissions = self._counted_submissions(submissions)
        attempts_used = len(counted_submissions)
        if assessment.max_attempts and attempts_used >= assessment.max_attempts:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You have reached the maximum number of attempts for this assessment.",
            )

        started_at = datetime.utcnow()
        expires_at = started_at + timedelta(minutes=assessment.duration_minutes)
        attempt_number = (
            max((submission.attempt_number for submission in submissions), default=0)
            + 1
        )

        new_submission = AssessmentSubmission(
            assessment_id=assessment.id,
            student_profile_id=student_profile.id,
            attempt_number=attempt_number,
            started_at=started_at,
            expires_at=expires_at,
            status=AssessmentSubmissionStatus.IN_PROGRESS,
        )

        created_sub = repo.create_submission(db, new_submission)
        remaining_sec = self._calculate_remaining_seconds(created_sub)

        return StartAttemptResponse(
            attempt_id=created_sub.id,
            assessment_id=assessment.id,
            attempt_number=created_sub.attempt_number,
            status=created_sub.status.value,
            started_at=created_sub.started_at,
            expires_at=created_sub.expires_at,
            duration_minutes=assessment.duration_minutes,
            remaining_seconds=remaining_sec,
            total_questions=total_questions,
        )

    def get_attempt_details(
        self, db: Session, attempt_id: str, current_user: User
    ) -> AttemptDetailsResponse:
        student_profile = self._get_student_profile(db, current_user)
        submission = repo.get_submission_by_id(db, attempt_id)

        if not submission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        if submission.student_profile_id != student_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this assessment attempt.",
            )

        self._ensure_assessment_started(submission.assessment)

        self._check_and_auto_submit(db, submission)
        remaining_sec = self._calculate_remaining_seconds(submission)
        is_expired = submission.status == AssessmentSubmissionStatus.AUTO_SUBMITTED

        total_questions = (
            len(submission.assessment.questions)
            if submission.assessment and submission.assessment.questions
            else 0
        )
        answered_questions = len(submission.answers) if submission.answers else 0

        return AttemptDetailsResponse(
            attempt_id=submission.id,
            assessment_id=submission.assessment_id,
            assessment_title=submission.assessment.title if submission.assessment else "",
            attempt_number=submission.attempt_number,
            status=submission.status.value,
            started_at=submission.started_at,
            expires_at=submission.expires_at,
            remaining_seconds=remaining_sec,
            is_expired=is_expired,
            total_questions=total_questions,
            answered_questions=answered_questions,
        )

    def get_attempt_questions(
        self, db: Session, attempt_id: str, current_user: User
    ) -> QuestionListResponse:
        student_profile = self._get_student_profile(db, current_user)
        submission = repo.get_submission_by_id(db, attempt_id)

        if not submission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        if submission.student_profile_id != student_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this assessment attempt.",
            )

        self._ensure_assessment_started(submission.assessment)

        self._check_and_auto_submit(db, submission)
        remaining_sec = self._calculate_remaining_seconds(submission)

        questions = repo.get_assessment_questions_for_attempt(
            db, submission.assessment_id
        )

        # Build map of answers by question_id
        answers_map = {}
        for ans in submission.answers:
            selected_ids = [
                opt.assessment_question_option_id
                for opt in (ans.selected_options or [])
            ]
            answers_map[ans.question_id] = SavedAnswerResponse(
                selected_option_id=ans.selected_option_id,
                selected_option_ids=selected_ids if selected_ids else None,
                answer_text=ans.answer_text,
                is_answered=bool(ans.selected_option_id or selected_ids or ans.answer_text),
            )

        question_items: list[QuestionItemResponse] = []
        for q in questions:
            # SANITIZATION: Never include is_correct in options response
            options_resp = [
                QuestionOptionResponse(
                    id=opt.id,
                    option_text=opt.option_text,
                    display_order=opt.display_order,
                )
                for opt in sorted(q.options, key=lambda o: o.display_order)
            ]

            saved_ans = answers_map.get(q.id)
            is_ans = saved_ans.is_answered if saved_ans else False

            question_items.append(
                QuestionItemResponse(
                    id=q.id,
                    display_order=q.display_order,
                    question_type=q.question_type.value if q.question_type else None,
                    difficulty=q.difficulty.value if q.difficulty else None,
                    marks=float(q.marks),
                    question=q.question,
                    options=options_resp,
                    saved_answer=saved_ans,
                    is_answered=is_ans,
                )
            )

        return QuestionListResponse(
            attempt_id=submission.id,
            assessment_id=submission.assessment_id,
            status=submission.status.value,
            remaining_seconds=remaining_sec,
            total_questions=len(question_items),
            questions=question_items,
        )

    def save_attempt_answer(
        self,
        db: Session,
        attempt_id: str,
        question_id: str,
        answer_data: SaveAnswerRequest,
        current_user: User,
    ) -> SaveAnswerResponse:
        student_profile = self._get_student_profile(db, current_user)
        submission = repo.get_submission_by_id(db, attempt_id)

        if not submission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        if submission.student_profile_id != student_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this assessment attempt.",
            )

        self._ensure_assessment_started(submission.assessment)

        # Check server timer expiry
        if self._check_and_auto_submit(db, submission):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment time has expired and cannot accept answer changes.",
            )

        if submission.status != AssessmentSubmissionStatus.IN_PROGRESS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot save answer. Attempt status is {submission.status.value}.",
            )

        # Validate question belongs to the attempt's Assessment
        question = repo.get_question_by_id(db, question_id)
        if not question or question.assessment_id != submission.assessment_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Question does not belong to this assessment.",
            )

        # Validate option IDs belong to this question
        valid_option_ids = {opt.id for opt in question.options}
        if answer_data.selected_option_id:
            if answer_data.selected_option_id not in valid_option_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid selected option ID for this question.",
                )

        if answer_data.selected_option_ids:
            for opt_id in answer_data.selected_option_ids:
                if opt_id not in valid_option_ids:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid option ID {opt_id} for this question.",
                    )

        # Upsert answer
        repo.save_or_update_answer(
            db=db,
            submission_id=submission.id,
            question_id=question.id,
            selected_option_id=answer_data.selected_option_id,
            selected_option_ids=answer_data.selected_option_ids,
            answer_text=answer_data.answer_text,
            time_taken_seconds=answer_data.time_taken_seconds,
        )

        return SaveAnswerResponse(
            saved=True,
            server_timestamp=datetime.utcnow(),
            message="Answer saved successfully.",
        )

    def get_attempt_review(
        self, db: Session, attempt_id: str, current_user: User
    ) -> AttemptReviewResponse:
        student_profile = self._get_student_profile(db, current_user)
        submission = repo.get_submission_by_id(db, attempt_id)

        if not submission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        if submission.student_profile_id != student_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this assessment attempt.",
            )

        self._ensure_assessment_started(submission.assessment)

        self._check_and_auto_submit(db, submission)
        remaining_sec = self._calculate_remaining_seconds(submission)

        questions = repo.get_assessment_questions_for_attempt(
            db, submission.assessment_id
        )

        answered_question_ids = set()
        for ans in submission.answers:
            has_single_opt = ans.selected_option_id is not None
            has_multi_opt = bool(ans.selected_options)
            has_text = ans.answer_text is not None and ans.answer_text.strip() != ""
            if has_single_opt or has_multi_opt or has_text:
                answered_question_ids.add(ans.question_id)

        review_items: list[ReviewQuestionStatus] = []
        for q in questions:
            is_ans = q.id in answered_question_ids
            review_items.append(
                ReviewQuestionStatus(
                    question_id=q.id,
                    display_order=q.display_order,
                    question_type=q.question_type.value if q.question_type else None,
                    marks=float(q.marks),
                    is_answered=is_ans,
                    status="ANSWERED" if is_ans else "NOT_ANSWERED",
                )
            )

        answered_count = len(answered_question_ids)
        total_q = len(questions)
        unanswered_count = max(0, total_q - answered_count)

        return AttemptReviewResponse(
            attempt_id=submission.id,
            assessment_id=submission.assessment_id,
            assessment_title=submission.assessment.title if submission.assessment else "",
            status=submission.status.value,
            remaining_seconds=remaining_sec,
            total_questions=total_q,
            answered_count=answered_count,
            unanswered_count=unanswered_count,
            questions=review_items,
        )

    def submit_assessment_attempt(
        self, db: Session, attempt_id: str, current_user: User
    ) -> SubmitAssessmentResponse:
        student_profile = self._get_student_profile(db, current_user)
        submission = repo.get_submission_by_id(db, attempt_id)

        if not submission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        if submission.student_profile_id != student_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this assessment attempt.",
            )

        self._ensure_assessment_started(submission.assessment)

        if submission.status in (
            AssessmentSubmissionStatus.SUBMITTED,
            AssessmentSubmissionStatus.AUTO_SUBMITTED,
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment has already been submitted.",
            )

        now = datetime.utcnow()
        final_status = AssessmentSubmissionStatus.SUBMITTED
        submitted_at = now

        # Check if already expired at submission time
        if submission.expires_at and now >= submission.expires_at:
            final_status = AssessmentSubmissionStatus.AUTO_SUBMITTED
            submitted_at = submission.expires_at

        # Calculate time taken in seconds (capped at duration if available)
        time_taken_seconds = None
        if submission.started_at:
            time_taken_seconds = int((submitted_at - submission.started_at).total_seconds())
            if submission.assessment and submission.assessment.duration_minutes:
                max_seconds = submission.assessment.duration_minutes * 60
                time_taken_seconds = min(time_taken_seconds, max_seconds)

        updated_submission = repo.update_submission(
            db=db,
            submission=submission,
            status=final_status,
            submitted_at=submitted_at,
        )

        assessment = updated_submission.assessment
        if assessment is not None:
            notify_teacher(
                db,
                assessment.created_by,
                AINotificationType.ASSESSMENT_COMPLETED,
                "Assessment Completed",
                f'Student {current_user.full_name} completed "{assessment.title}".',
                target_route=(
                    f"/teacher/assessments/{assessment.id}/submissions/{updated_submission.id}"
                ),
            )

        total_questions = (
            len(updated_submission.assessment.questions)
            if updated_submission.assessment and updated_submission.assessment.questions
            else 0
        )
        answered_questions = len(updated_submission.answers) if updated_submission.answers else 0

        return SubmitAssessmentResponse(
            attempt_id=updated_submission.id,
            assessment_id=updated_submission.assessment_id,
            status=updated_submission.status.value,
            submitted_at=updated_submission.submitted_at,
            time_taken_seconds=time_taken_seconds,
            total_questions=total_questions,
            answered_questions=answered_questions,
            message="Assessment submitted successfully.",
        )
