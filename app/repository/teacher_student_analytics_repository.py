from typing import Dict, List, Tuple

from sqlalchemy import distinct, func, or_
from sqlalchemy.orm import Session

from app.models.assessment_model import Assessment, AssessmentStatus
from app.models.assessment_result_model import AssessmentResult
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)
from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.coursemodule_model import CourseModule
from app.models.group_member_model import GroupMember
from app.models.group_model import Group
from app.models.lesson_model import Lesson
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
)
from app.models.lesson_progress_model import LessonProgress
from app.models.student_profile_model import StudentProfile
from app.models.subject_model import Subject
from app.models.user_model import User

# Only published/closed items count in the "x / y" totals (drafts are hidden from students)
COUNTED_ASSESSMENT_STATUSES = (AssessmentStatus.PUBLISHED, AssessmentStatus.CLOSED)
COUNTED_ASSIGNMENT_STATUSES = (AssignmentStatus.PUBLISHED, AssignmentStatus.CLOSED)

# Submission statuses that count as "completed"
ASSESSMENT_DONE_STATUSES = (
    AssessmentSubmissionStatus.SUBMITTED,
    AssessmentSubmissionStatus.EVALUATING,
    AssessmentSubmissionStatus.GRADED,
    AssessmentSubmissionStatus.AUTO_SUBMITTED,
    AssessmentSubmissionStatus.LATE_SUBMITTED,
)
ASSIGNMENT_DONE_STATUSES = (
    AssignmentSubmissionStatus.SUBMITTED,
    AssignmentSubmissionStatus.LATE,
    AssignmentSubmissionStatus.EVALUATING,
    AssignmentSubmissionStatus.EVALUATED,
)


# --------------------------------------------------------------------------
# Class dropdown (groups)
# --------------------------------------------------------------------------
def get_teacher_groups(db: Session, user_id: str) -> List[Group]:
    return (
        db.query(Group)
        .filter(Group.created_by == user_id, Group.is_active.is_(True))
        .order_by(Group.name)
        .all()
    )


def get_teacher_group(db: Session, user_id: str, group_id: str):
    return (
        db.query(Group)
        .filter(
            Group.id == group_id,
            Group.created_by == user_id,
            Group.is_active.is_(True),
        )
        .first()
    )


# --------------------------------------------------------------------------
# Students in the class
# --------------------------------------------------------------------------
def get_group_members(
    db: Session, group_id: str
) -> List[Tuple[StudentProfile, User, bool]]:
   
    return (
        db.query(StudentProfile, User, GroupMember.is_active)
        .join(User, User.id == StudentProfile.user_id)
        .join(GroupMember, GroupMember.student_profile_id == StudentProfile.id)
        .filter(GroupMember.group_id == group_id)
        .all()
    )


def get_group_names_by_student(
    db: Session, user_id: str, student_profile_ids: List[str]
) -> Dict[str, List[str]]:
   
    if not student_profile_ids:
        return {}
    rows = (
        db.query(GroupMember.student_profile_id, Group.name)
        .join(Group, Group.id == GroupMember.group_id)
        .filter(
            GroupMember.student_profile_id.in_(student_profile_ids),
            GroupMember.is_active.is_(True),
            Group.created_by == user_id,
            Group.is_active.is_(True),
        )
        .order_by(Group.name)
        .all()
    )
    result: Dict[str, List[str]] = {}
    for sid, name in rows:
        result.setdefault(sid, []).append(name)
    return result


# --------------------------------------------------------------------------
# Tests (assessments)
# --------------------------------------------------------------------------
def count_total_assessments(db: Session, course_id: str) -> int:
    return (
        db.query(func.count(Assessment.id))
        .filter(
            Assessment.course_id == course_id,
            Assessment.status.in_(COUNTED_ASSESSMENT_STATUSES),
        )
        .scalar()
        or 0
    )


def get_tests_completed_by_student(db: Session, course_id: str) -> Dict[str, int]:
    rows = (
        db.query(
            AssessmentSubmission.student_profile_id,
            func.count(distinct(AssessmentSubmission.assessment_id)),
        )
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .filter(
            Assessment.course_id == course_id,
            Assessment.status.in_(COUNTED_ASSESSMENT_STATUSES),
            AssessmentSubmission.status.in_(ASSESSMENT_DONE_STATUSES),
        )
        .group_by(AssessmentSubmission.student_profile_id)
        .all()
    )
    return {sid: count for sid, count in rows}


def get_avg_score_by_student(db: Session, course_id: str) -> Dict[str, float]:
   
    totals: Dict[str, List[float]] = {}  # student_profile_id -> [sum, count]

    def add(student_id: str, value) -> None:
        if value is None:
            return
        entry = totals.setdefault(student_id, [0.0, 0])
        entry[0] += float(value)
        entry[1] += 1

    # Assessments
    assessment_rows = (
        db.query(AssessmentSubmission.student_profile_id, AssessmentResult.percentage)
        .join(AssessmentResult, AssessmentResult.submission_id == AssessmentSubmission.id)
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .filter(Assessment.course_id == course_id)
        .all()
    )
    for student_id, percentage in assessment_rows:
        add(student_id, percentage)

    # Assignments: latest COMPLETED evaluation per submission
    evaluation_rows = (
        db.query(
            AssignmentSubmission.id,
            AssignmentSubmission.student_profile_id,
            AssignmentEvaluation.percentage,
        )
        .join(
            AssignmentEvaluation,
            AssignmentEvaluation.submission_id == AssignmentSubmission.id,
        )
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(
            Assignment.course_id == course_id,
            Assignment.status.in_(COUNTED_ASSIGNMENT_STATUSES),
            AssignmentEvaluation.status == AssignmentEvaluationStatus.COMPLETED,
            AssignmentEvaluation.percentage.isnot(None),
        )
        .order_by(AssignmentEvaluation.created_at)
        .all()
    )
    latest_by_submission: Dict[str, Tuple[str, float]] = {}
    for submission_id, student_id, percentage in evaluation_rows:
        latest_by_submission[submission_id] = (student_id, percentage)  # later rows overwrite
    for student_id, percentage in latest_by_submission.values():
        add(student_id, percentage)

    return {sid: total / count for sid, (total, count) in totals.items() if count}


# --------------------------------------------------------------------------
# Lessons
# --------------------------------------------------------------------------
def count_total_lessons(db: Session, course_id: str) -> int:
    return (
        db.query(func.count(Lesson.id))
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .filter(CourseModule.course_id == course_id)
        .scalar()
        or 0
    )


def get_lessons_completed_by_student(db: Session, course_id: str) -> Dict[str, int]:
    rows = (
        db.query(
            LessonProgress.student_profile_id,
            func.count(distinct(LessonProgress.lesson_id)),
        )
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .filter(
            CourseModule.course_id == course_id,
            LessonProgress.is_completed.is_(True),
        )
        .group_by(LessonProgress.student_profile_id)
        .all()
    )
    return {sid: count for sid, count in rows}


# --------------------------------------------------------------------------
# Assignments
# --------------------------------------------------------------------------
def count_total_assignments(db: Session, course_id: str) -> int:
    return (
        db.query(func.count(Assignment.id))
        .filter(
            Assignment.course_id == course_id,
            Assignment.status.in_(COUNTED_ASSIGNMENT_STATUSES),
        )
        .scalar()
        or 0
    )


def get_assignments_completed_by_student(db: Session, course_id: str) -> Dict[str, int]:
    rows = (
        db.query(
            AssignmentSubmission.student_profile_id,
            func.count(distinct(AssignmentSubmission.assignment_id)),
        )
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(
            Assignment.course_id == course_id,
            Assignment.status.in_(COUNTED_ASSIGNMENT_STATUSES),
            AssignmentSubmission.status.in_(ASSIGNMENT_DONE_STATUSES),
        )
        .group_by(AssignmentSubmission.student_profile_id)
        .all()
    )
    return {sid: count for sid, count in rows}


# --------------------------------------------------------------------------
# Remove student from class (trash icon)
# --------------------------------------------------------------------------
def get_group_member(db: Session, group_id: str, student_profile_id: str):
  
    return (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == group_id,
            GroupMember.student_profile_id == student_profile_id,
        )
        .first()
    )


def delete_group_member(db: Session, member: GroupMember) -> None:
   
    db.delete(member)


# --------------------------------------------------------------------------
# Attendance (live classes)
# --------------------------------------------------------------------------
def count_completed_live_classes(db: Session, course_id: str) -> int:
    return (
        db.query(func.count(LiveClass.id))
        .filter(
            LiveClass.course_id == course_id,
            LiveClass.status == LiveClassStatus.COMPLETED,
        )
        .scalar()
        or 0
    )


def get_live_classes_attended_by_student(db: Session, course_id: str) -> Dict[str, int]:
   
    rows = (
        db.query(
            LiveClassParticipant.student_profile_id,
            func.count(distinct(LiveClassParticipant.live_class_id)),
        )
        .join(LiveClass, LiveClass.id == LiveClassParticipant.live_class_id)
        .filter(
            LiveClass.course_id == course_id,
            LiveClass.status == LiveClassStatus.COMPLETED,
            LiveClassParticipant.role == LiveClassParticipantRole.STUDENT,
            LiveClassParticipant.student_profile_id.isnot(None),
            or_(
                LiveClassParticipant.is_present.is_(True),
                LiveClassParticipant.joined_at.isnot(None),
            ),
        )
        .group_by(LiveClassParticipant.student_profile_id)
        .all()
    )
    return {sid: count for sid, count in rows}

# --------------------------------------------------------------------------
# Single-student profile (class detail -> student)
# --------------------------------------------------------------------------
def get_student_contact(db: Session, student_profile_id: str):
    return (
        db.query(StudentProfile, User)
        .join(User, User.id == StudentProfile.user_id)
        .filter(StudentProfile.id == student_profile_id)
        .first()
    )


def get_recent_assessments(
    db: Session, course_id: str, student_profile_id: str, limit: int = 5
):
    """Latest completed submissions with their result (marks may be pending)."""
    return (
        db.query(
            Assessment.title,
            Assessment.total_marks,
            AssessmentResult.marks_obtained,
            AssessmentSubmission.status,
            AssessmentSubmission.submitted_at,
        )
        .join(AssessmentSubmission, AssessmentSubmission.assessment_id == Assessment.id)
        .outerjoin(AssessmentResult, AssessmentResult.submission_id == AssessmentSubmission.id)
        .filter(
            Assessment.course_id == course_id,
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentSubmission.status.in_(ASSESSMENT_DONE_STATUSES),
        )
        .order_by(AssessmentSubmission.submitted_at.desc())
        .limit(limit)
        .all()
    )


def get_assessment_scores(
    db: Session, course_id: str, student_profile_id: str, since=None
):
    """(evaluated_at, percentage, subject name) for each graded assessment."""
    query = (
        db.query(AssessmentResult.evaluated_at, AssessmentResult.percentage, Subject.name)
        .join(AssessmentSubmission, AssessmentSubmission.id == AssessmentResult.submission_id)
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .outerjoin(Subject, Subject.id == Assessment.subject_id)
        .filter(
            Assessment.course_id == course_id,
            AssessmentSubmission.student_profile_id == student_profile_id,
        )
    )
    if since is not None:
        query = query.filter(AssessmentResult.evaluated_at >= since)
    return query.all()
