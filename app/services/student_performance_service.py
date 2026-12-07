from datetime import date, datetime, timedelta
from collections import defaultdict

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from fastapi import HTTPException, status

from app.models.user_model import User
from app.models.group_model import Group
from app.models.group_member_model import GroupMember
from app.models.student_profile_model import StudentProfile
from app.models.course_model import Course
from app.models.coursemodule_model import CourseModule
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.assessment_model import Assessment
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.assessment_result_model import AssessmentResult
from app.models.assignment_model import Assignment
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_submission_model import AssignmentSubmission
from app.models.assignment_evaluation_model import AssignmentEvaluation
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
)

from app.schemas.student_performance_schema import (
    StudentPerformanceResponse,
    StudentPerformanceProfile,
    EnrolledClass,
    CompletionProgress,
    RecentAssessment,
    PerformanceCards,
    WeeklyScore,
    CoursePerformance,
    PerformanceSummary,
)


def percentage(part: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((part / total) * 100, 2)


def calculate_grade(average_score: float) -> str:
    if average_score >= 90:
        return "A+"
    elif average_score >= 80:
        return "A"
    elif average_score >= 70:
        return "B"
    elif average_score >= 60:
        return "C"
    elif average_score >= 50:
        return "D"
    return "F"



def get_student_attendance(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> float:

    total_classes = (
        db.query(func.count(LiveClass.id))
        .filter(
            LiveClass.course_id == course_id,
            LiveClass.status == LiveClassStatus.COMPLETED,
        )
        .scalar()
        or 0
    )

    if not total_classes:
        return 0.0

    attended_classes = (
        db.query(func.count(func.distinct(LiveClass.id)))
        .join(
            LiveClassParticipant,
            LiveClassParticipant.live_class_id == LiveClass.id,
        )
        .filter(
            LiveClass.course_id == course_id,
            LiveClass.status == LiveClassStatus.COMPLETED,
            LiveClassParticipant.student_profile_id == student_profile_id,
            LiveClassParticipant.role == LiveClassParticipantRole.STUDENT,
            LiveClassParticipant.is_present.is_(True),
        )
        .scalar()
        or 0
    )

    return percentage(attended_classes, total_classes)


def get_weekly_score_progress(
    db: Session,
    student_profile_id: str,
    course_id: str | None,
    group_id: str,
) -> list[dict[str, str | float]]:

    today = date.today()
    first_day = today - timedelta(days=6)
    start_datetime = datetime.combine(first_day, datetime.min.time())
    end_datetime = datetime.combine(today + timedelta(days=1), datetime.min.time())

    daily_scores: dict[date, list[float]] = defaultdict(list)

    assessment_query = (
        db.query(AssessmentResult.evaluated_at, AssessmentResult.percentage)
        .join(
            AssessmentSubmission,
            AssessmentSubmission.id == AssessmentResult.submission_id,
        )
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentResult.status == "PUBLISHED",
            AssessmentResult.evaluated_at >= start_datetime,
            AssessmentResult.evaluated_at < end_datetime,
            Assessment.status == "PUBLISHED",
            AssessmentResult.percentage.isnot(None),
        )
    )
    if course_id:
        assessment_query = assessment_query.filter(Assessment.course_id == course_id)
    else:
        assessment_query = assessment_query.filter(Assessment.id.is_(None))

    for evaluated_at, score in assessment_query.all():
        if evaluated_at is not None and score is not None:
            daily_scores[evaluated_at.date()].append(float(score))

    assigned_assignment_ids = [
        row[0]
        for row in (
            db.query(Assignment.id)
            .join(
                AssignmentRecipient,
                AssignmentRecipient.assignment_id == Assignment.id,
            )
            .filter(
                Assignment.status == "PUBLISHED",
                or_(
                    AssignmentRecipient.student_profile_id == student_profile_id,
                    AssignmentRecipient.group_id == group_id,
                ),
            )
            .distinct()
            .all()
        )
    ]

    if assigned_assignment_ids:
        assignment_score_rows = (
            db.query(AssignmentEvaluation.processed_at, AssignmentEvaluation.percentage)
            .join(
                AssignmentSubmission,
                AssignmentSubmission.id == AssignmentEvaluation.submission_id,
            )
            .filter(
                AssignmentSubmission.student_profile_id == student_profile_id,
                AssignmentSubmission.assignment_id.in_(assigned_assignment_ids),
                AssignmentSubmission.status == "EVALUATED",
                AssignmentEvaluation.status == "COMPLETED",
                AssignmentEvaluation.processed_at >= start_datetime,
                AssignmentEvaluation.processed_at < end_datetime,
                AssignmentEvaluation.percentage.isnot(None),
            )
            .all()
        )

        for processed_at, score in assignment_score_rows:
            if processed_at is not None and score is not None:
                daily_scores[processed_at.date()].append(float(score))


    result = []
    for offset in range(7):
        current_day = first_day + timedelta(days=offset)
        scores = daily_scores.get(current_day, [])
        daily_average = round(sum(scores) / len(scores), 2) if scores else 0.0
        result.append({
            "day": current_day.strftime("%A"),
            "percentage": daily_average,
        })

    return result


def get_teacher_student_performance_service(
    db: Session,
    current_user: User,
    group_id: str,
    student_id: str,
) -> StudentPerformanceResponse:
   
    group = (
        db.query(Group)
        .filter(
            Group.id == group_id,
            Group.created_by == current_user.id,
            Group.is_active.is_(True),
        )
        .first()
    )

    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found or you do not have permission to access it.",
        )

    
    membership = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == group_id,
            GroupMember.student_profile_id == student_id,
            GroupMember.is_active.is_(True),
        )
        .first()
    )

    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student is not an active member of this group.",
        )

    
    student = (
        db.query(StudentProfile)
        .filter(StudentProfile.id == student_id)
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found.",
        )

    student_user = (
        db.query(User)
        .filter(User.id == student.user_id)
        .first()
    )

    if not student_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student user account not found.",
        )

    # enrolled classes
   
    enrolled_class_rows = (
        db.query(Group.id, Group.name)
        .join(
            GroupMember,
            GroupMember.group_id == Group.id,
        )
        .filter(
            GroupMember.student_profile_id == student_id,
            GroupMember.is_active.is_(True),
            Group.is_active.is_(True),
        )
        .distinct()
        .all()
    )

    enrolled_classes = [
        EnrolledClass(
            id=row.id,
            name=row.name,
        )
        for row in enrolled_class_rows
    ]

    enrolled_classes_count = len(enrolled_classes)

    course = None

    if group.course_id:
        course = (
            db.query(Course)
            .filter(
                Course.id == group.course_id,
                Course.is_active.is_(True),
            )
            .first()
        )

    course_id = course.id if course else None

    attendance_percentage = (
        get_student_attendance(
            db=db,
            student_profile_id=student_id,
            course_id=course_id,
        )
        if course_id
        else 0.0
    )

    # Tests completed
   
    total_tests = 0
    completed_tests = 0

    if course_id:
        total_tests = (
            db.query(func.count(Assessment.id))
            .filter(
                Assessment.course_id == course_id,
                Assessment.status == "PUBLISHED",
            )
            .scalar()
            or 0
        )

        completed_tests = (
            db.query(
                func.count(func.distinct(AssessmentResult.submission_id))
            )
            .join(
                AssessmentSubmission,
                AssessmentSubmission.id == AssessmentResult.submission_id,
            )
            .join(
                Assessment,
                Assessment.id == AssessmentSubmission.assessment_id,
            )
            .filter(
                Assessment.course_id == course_id,
                Assessment.status == "PUBLISHED",
                AssessmentSubmission.student_profile_id == student_id,
                AssessmentResult.status == "PUBLISHED",
            )
            .scalar()
            or 0
        )

    test_progress = CompletionProgress(
        completed=completed_tests,
        total=total_tests,
        percentage=percentage(completed_tests, total_tests),
    )

  
    total_lessons = 0
    completed_lessons = 0

    if course_id:
        total_lessons = (
            db.query(func.count(Lesson.id))
            .join(
                CourseModule,
                CourseModule.id == Lesson.module_id,
            )
            .filter(CourseModule.course_id == course_id)
            .scalar()
            or 0
        )

        completed_lessons = (
            db.query(func.count(func.distinct(LessonProgress.lesson_id)))
            .join(
                Lesson,
                Lesson.id == LessonProgress.lesson_id,
            )
            .join(
                CourseModule,
                CourseModule.id == Lesson.module_id,
            )
            .filter(
                CourseModule.course_id == course_id,
                LessonProgress.student_profile_id == student_id,
                LessonProgress.is_completed.is_(True),
            )
            .scalar()
            or 0
        )

    lesson_progress = CompletionProgress(
        completed=completed_lessons,
        total=total_lessons,
        percentage=percentage(completed_lessons, total_lessons),
    )

    recent_assessments = []

    assessment_rows = (
        db.query(
            Assessment,
            AssessmentSubmission,
            AssessmentResult,
        )
        .join(
            AssessmentSubmission,
            AssessmentSubmission.assessment_id == Assessment.id,
        )
        .outerjoin(
            AssessmentResult,
            AssessmentResult.submission_id == AssessmentSubmission.id,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_id,
            Assessment.status == "PUBLISHED",
            AssessmentSubmission.status.in_(
                ["SUBMITTED", "EVALUATING", "GRADED",
                 "AUTO_SUBMITTED", "LATE_SUBMITTED"]
            ),
        )
        .order_by(
            AssessmentSubmission.submitted_at.desc()
        )
        .limit(5)
        .all()
    )

    for assessment, submission, result in assessment_rows:

        result_is_published = (
            result is not None
            and result.status == "PUBLISHED"
        )

        recent_assessments.append(
            RecentAssessment(
                assessment_id=assessment.id,
                assessment_name=assessment.title,
                total_marks=float(
                    result.total_marks
                    if result_is_published
                    else assessment.total_marks or 0
                ),
                marks_obtained=(
                    float(result.marks_obtained or 0)
                    if result_is_published
                    else (
                        float(submission.marks_obtained)
                        if submission.marks_obtained is not None
                        else None
                    )
                ),
                status=(
                    "Completed"
                    if result_is_published
                    else submission.status.value
                    if hasattr(submission.status, "value")
                    else str(submission.status)
                ),
                submitted_at=submission.submitted_at,
            )
        )

   
    average_score = 0.0

    average_query = (
        db.query(func.avg(AssessmentResult.percentage))
        .join(
            AssessmentSubmission,
            AssessmentSubmission.id == AssessmentResult.submission_id,
        )
        .join(
            Assessment,
            Assessment.id == AssessmentSubmission.assessment_id,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_id,
            AssessmentResult.status == "PUBLISHED",
            Assessment.status == "PUBLISHED",
        )
    )

    if course_id:
        average_query = average_query.filter(
            Assessment.course_id == course_id
        )
    else:
        average_query = average_query.filter(
            Assessment.id == None
        )

    average_score = round(
        float(average_query.scalar() or 0),
        2,
    )
    grade = calculate_grade(average_score)
    

  
    enrolled_course_rows = (
        db.query(
            Course.id,
            Course.title,
        )
        .join(
            Group,
            Group.course_id == Course.id,
        )
        .join(
            GroupMember,
            GroupMember.group_id == Group.id,
        )
        .filter(
            GroupMember.student_profile_id == student_id,
            GroupMember.is_active.is_(True),
            Group.is_active.is_(True),
            Course.is_active.is_(True),
            Group.course_id.isnot(None),
        )
        .distinct()
        .all()
    )

    enrolled_course_ids = [
        row.id for row in enrolled_course_rows
    ]

    course_score_subquery = (
        db.query(
            Assessment.course_id.label("course_id"),
            func.avg(
                AssessmentResult.percentage
            ).label("average_percentage"),
        )
        .join(
            AssessmentSubmission,
            AssessmentSubmission.assessment_id == Assessment.id,
        )
        .join(
            AssessmentResult,
            AssessmentResult.submission_id == AssessmentSubmission.id,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_id,
            Assessment.status == "PUBLISHED",
            AssessmentResult.status == "PUBLISHED",
        )
        .group_by(
            Assessment.course_id
        )
        .subquery()
    )

    course_score_rows = []

    if enrolled_course_ids:
        course_score_rows = (
            db.query(
                Course.id.label("course_id"),
                Course.title.label("course_name"),
                course_score_subquery.c.average_percentage,
            )
            .outerjoin(
                course_score_subquery,
                course_score_subquery.c.course_id == Course.id,
            )
            .filter(
                Course.id.in_(enrolled_course_ids),
                Course.is_active.is_(True),
            )
            .all()
        )

    course_performance = [
        CoursePerformance(
            course_id=row.course_id,
            course_name=row.course_name,
            score_percentage=round(
                float(row.average_percentage or 0),
                2,
            ),
        )
        for row in course_score_rows
    ]

    assignment_rows = (
    db.query(Assignment)
    .join(
        AssignmentRecipient,
        AssignmentRecipient.assignment_id == Assignment.id
    )
    .filter(
        Assignment.status == "PUBLISHED",
        Assignment.course_id == group.course_id,
        or_(
            AssignmentRecipient.student_profile_id == student_id,
            AssignmentRecipient.group_id == group_id,
        ),
    )
    .distinct()
    .all()
)

    total_assignments = len(assignment_rows)

    assignment_ids = [
        assignment.id for assignment in assignment_rows
    ]

    assignments_completed = 0

    if assignment_ids:
        assignments_completed = (
            db.query(
                func.count(func.distinct(AssignmentSubmission.assignment_id))
            )
            .join(
                AssignmentEvaluation,
                AssignmentEvaluation.submission_id
                == AssignmentSubmission.id,
            )
            .filter(
                AssignmentSubmission.student_profile_id == student_id,
                AssignmentSubmission.assignment_id.in_(assignment_ids),
                AssignmentSubmission.status == "EVALUATED",
                AssignmentEvaluation.status == "COMPLETED",
            )
            .scalar()
            or 0
        )

    assignment_completion_percentage = percentage(
        assignments_completed,
        total_assignments,
    )

  
    performance_cards = PerformanceCards(
        average_score=average_score,
        grade=grade,
        attendance_percentage=attendance_percentage,
        assignments_completed=assignments_completed,
        total_assignments=total_assignments,
        assignment_completion_percentage=(
            assignment_completion_percentage
        ),
        enrolled_classes_count=enrolled_classes_count,
    )

 
    performance_summary = PerformanceSummary(
        attendance_rate=attendance_percentage,
        assignment_completion_percentage=(
            assignment_completion_percentage
        ),
        average_score=average_score,
    )

 
    return StudentPerformanceResponse(
        student=StudentPerformanceProfile(
            id=student.id,
            full_name=student_user.full_name,
            email=student_user.email,
            phone_number=student_user.phone_number,
            profile_image_url=student_user.profile_image_url,
        
            enrollment_date=getattr(student, "created_at", None),
            is_active=student_user.is_active,
        ),
        enrolled_classes=enrolled_classes,
        tests_completed=test_progress,
        lessons_completed=lesson_progress,
        recent_assessments=recent_assessments,
        performance_cards=performance_cards,
        weekly_score_progress=[
            WeeklyScore(**item)
            for item in get_weekly_score_progress(
                db=db,
                student_profile_id=student_id,
                course_id=course_id,
                group_id=group_id,
            )
        ],
        course_performance=course_performance,
        performance_summary=performance_summary,
    )


class StudentPerformanceService:
    @staticmethod
    def get_student_performance(
        db: Session,
        teacher_user: User,
        group_id: str,
        student_id: str,
    ) -> StudentPerformanceResponse:
        return get_teacher_student_performance_service(
            db=db,
            current_user=teacher_user,
            group_id=group_id,
            student_id=student_id,
        )
