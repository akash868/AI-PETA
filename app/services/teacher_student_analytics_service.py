from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.repository import teacher_student_analytics_repository as repo
from app.schemas.teacher_student_analytics_schema import (
    AnalyticsClassListResponse,
    AnalyticsClassOption,
    CompletionCount,
    DailyScore,
    RecentAssessment,
    RemoveStudentResponse,
    StudentAnalyticsResponse,
    StudentAnalyticsRow,
    StudentAnalyticsSummary,
    StudentProfileResponse,
    SubjectScore,
)

AT_RISK_SCORE_THRESHOLD = 50.0  # avg score below this => at risk
VALID_STATUS_FILTERS = {"all", "active", "at_risk", "inactive"}



def _derive_status(
    member_is_active: bool,
    avg_score: Optional[float],
    has_activity: bool,
) -> str:
    if not member_is_active or not has_activity:
        return "inactive"  
    if avg_score is not None and avg_score < AT_RISK_SCORE_THRESHOLD:
        return "at_risk"
    return "active"


def get_classes(db: Session, user_id: str) -> AnalyticsClassListResponse:
    groups = repo.get_teacher_groups(db, user_id)
    return AnalyticsClassListResponse(
        classes=[AnalyticsClassOption(id=g.id, name=g.name) for g in groups]
    )


def get_student_analytics(
    db: Session,
    teacher_id: str,
    class_id: str,
    search: Optional[str] = None,
    status: str = "all",
) -> StudentAnalyticsResponse:
    if status not in VALID_STATUS_FILTERS:
        raise HTTPException(status_code=400, detail="Invalid status filter")

    group = repo.get_teacher_group(db, teacher_id, class_id)
    if not group:
        raise HTTPException(status_code=404, detail="Class not found")

    members = repo.get_group_members(db, group.id)
    course_id = group.course_id  # nullable: a group may not be linked to a course

    if course_id:
        total_tests = repo.count_total_assessments(db, course_id)
        total_lessons = repo.count_total_lessons(db, course_id)
        total_assignments = repo.count_total_assignments(db, course_id)
        tests_done = repo.get_tests_completed_by_student(db, course_id)
        lessons_done = repo.get_lessons_completed_by_student(db, course_id)
        assignments_done = repo.get_assignments_completed_by_student(db, course_id)
        avg_scores = repo.get_avg_score_by_student(db, course_id)
        total_live_classes = repo.count_completed_live_classes(db, course_id)
        live_classes_attended = repo.get_live_classes_attended_by_student(db, course_id)
    else:
        total_tests = total_lessons = total_assignments = 0
        tests_done, lessons_done, assignments_done, avg_scores = {}, {}, {}, {}
        total_live_classes = 0
        live_classes_attended = {}

    class_names = repo.get_group_names_by_student(
        db, teacher_id, [profile.id for profile, _, _ in members]
    )

    rows = []
    for profile, user, member_is_active in members:
        t = tests_done.get(profile.id, 0)
        l = lessons_done.get(profile.id, 0)
        a = assignments_done.get(profile.id, 0)
        avg_score = avg_scores.get(profile.id)
        attended = live_classes_attended.get(profile.id, 0)
        attendance = (
            round(attended / total_live_classes * 100, 1) if total_live_classes else 0.0
        )
        rows.append(
            StudentAnalyticsRow(
                student_id=profile.id,
                name=user.full_name,
                email=user.email,
                phone_number=user.phone_number,
                classes=class_names.get(profile.id, []),
                avg_score=round(avg_score, 1) if avg_score is not None else None,
                tests_completed=CompletionCount(completed=t, total=total_tests),
                lessons_completed=CompletionCount(completed=l, total=total_lessons),
                attendance=attendance,
                assignments=CompletionCount(completed=a, total=total_assignments),
                status=_derive_status(member_is_active, avg_score, (t + l + a) > 0),
            )
        )

    # Summary cards cover the whole class, before search/status filters
    scores = [r.avg_score for r in rows if r.avg_score is not None]
    summary = StudentAnalyticsSummary(
        total_students=len(rows),
        active=sum(1 for r in rows if r.status == "active"),
        at_risk=sum(1 for r in rows if r.status == "at_risk"),
        in_active=sum(1 for r in rows if r.status == "inactive"),
        avg_score=round(sum(scores) / len(scores), 1) if scores else None,
    )

    if search:
        term = search.strip().lower()
        rows = [
            r for r in rows
            if any(
                term in (value or "").lower()
                for value in [r.name, r.email, r.phone_number, *r.classes]
            )
        ]
    if status != "all":
        rows = [r for r in rows if r.status == status]

    rows.sort(key=lambda r: r.name.lower())

    return StudentAnalyticsResponse(
        class_id=group.id,
        class_name=group.name,
        summary=summary,
        students=rows,
    )


def remove_student_from_class(
    db: Session,
    teacher_id: str,
    class_id: str,
    student_id: str,
) -> RemoveStudentResponse:
   
    group = repo.get_teacher_group(db, teacher_id, class_id)
    if not group:
        raise HTTPException(status_code=404, detail="Class not found")

    member = repo.get_group_member(db, group.id, student_id)
    if not member:
        raise HTTPException(status_code=404, detail="Student not found in this class")

    try:
        repo.delete_group_member(db, member)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not remove student from class")

    return RemoveStudentResponse(
        message="Student removed from class",
        class_id=group.id,
        student_id=student_id,
    )

def get_student_profile(
    db: Session,
    teacher_id: str,
    class_id: str,
    student_id: str,
) -> StudentProfileResponse:
    # Reuse the class view so the profile's numbers always match the table row.
    analytics = get_student_analytics(db, teacher_id, class_id)
    row = next((r for r in analytics.students if r.student_id == student_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Student not found in this class")

    group = repo.get_teacher_group(db, teacher_id, class_id)
    member = repo.get_group_member(db, group.id, student_id)
    contact = repo.get_student_contact(db, student_id)
    user = contact[1] if contact else None

    today = datetime.now(timezone.utc).date()
    week = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    recent, weekly, by_subject = [], [], []

    if group.course_id:
        recent = [
            RecentAssessment(
                title=title,
                total_marks=total,
                marks_obtained=obtained,
                status=str(status.value if hasattr(status, "value") else status),
            )
            for title, total, obtained, status, _ in repo.get_recent_assessments(
                db, group.course_id, student_id
            )
        ]

        # ponytail: weekly + subject scores use graded assessments only
        # (assignments have no subject); fold assignments in if product asks.
        scores = repo.get_assessment_scores(db, group.course_id, student_id)
        per_day: dict = {}
        per_subject: dict = {}
        for evaluated_at, percentage, subject in scores:
            if percentage is None:
                continue
            if evaluated_at and evaluated_at.date() >= week[0]:
                per_day.setdefault(evaluated_at.date(), []).append(float(percentage))
            per_subject.setdefault(subject or "General", []).append(float(percentage))

        mean = lambda values: round(sum(values) / len(values), 1)
        weekly = [DailyScore(date=d, score=mean(per_day[d]) if d in per_day else None) for d in week]
        by_subject = sorted(
            (SubjectScore(subject=s, score=mean(v)) for s, v in per_subject.items()),
            key=lambda item: item.score,
            reverse=True,
        )
    else:
        weekly = [DailyScore(date=d) for d in week]

    return StudentProfileResponse(
        student_id=row.student_id,
        name=row.name,
        email=row.email,
        phone_number=user.phone_number if user else None,
        profile_image_url=user.profile_image_url if user else None,
        class_id=group.id,
        class_name=group.name,
        enrolled_at=member.joined_at if member else None,
        metrics=row,
        recent_assessments=recent,
        weekly_scores=weekly,
        subject_performance=by_subject,
    )
