from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.enums import AIGenerationSource, SkillGapClassification
from app.models.skill_gap_analysis_model import SkillGapAnalysis
from app.models.skill_gap_item_model import SkillGapItem
from app.models.topic_model import Topic
from app.repository.skill_gap_repository import (
    get_active_topics_for_courses,
    get_analysis_history_for_student,
    get_answers_for_submissions,
    get_assessed_topic_ids,
    get_engaged_course_ids_for_student,
    get_latest_analysis_for_student,
    get_latest_graded_submissions_for_student,
    get_lesson_ids_by_topic,
    get_lesson_progress_for_student,
    get_questions_for_assessments,
    get_student_profile_by_id,
    get_total_lesson_duration_seconds_for_topic,
)
from app.schemas.skill_gap_schema import (
    HistoryAnalysisItem,
    HistoryReportDetail,
    HistoryTopicMastery,
    ImprovementPlanItem,
    ImprovementPlanScreenResponse,
    MasteryProgressPoint,
    SkillBreakdownItem,
    SkillGapAnalysisScreenResponse,
    SkillGapCourseOption,
    SkillGapHistoryScreenResponse,
)

QUIZ_WEIGHT = 0.7
LESSON_WEIGHT = 0.3

WEAK_MASTERY_THRESHOLD = 60.0
STRONG_MASTERY_THRESHOLD = 75.0


ESTIMATED_HOURS_FACTOR = 0.08


def _estimated_hours_for_topic(db: Session, topic_id: str, mastery: float) -> float:
    total_seconds = get_total_lesson_duration_seconds_for_topic(db, topic_id)

    if total_seconds > 0:
        return round(total_seconds / 3600, 1)

    return round((100 - mastery) * ESTIMATED_HOURS_FACTOR, 1)

def _require_student_profile(db: Session, student_id: str):
    student_profile = get_student_profile_by_id(db, student_id)

    if student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found.",
        )

    return student_profile


# ------------------------------------------------------------------
# Computing the analysis
# ------------------------------------------------------------------

@dataclass
class TopicMastery:
    topic: Topic
    mastery: float


def _classify(mastery: float) -> SkillGapClassification:
    if mastery >= STRONG_MASTERY_THRESHOLD:
        return SkillGapClassification.STRONG
    if mastery >= WEAK_MASTERY_THRESHOLD:
        return SkillGapClassification.DEVELOPING
    return SkillGapClassification.WEAK


def _assessment_scores_by_topic(
    db: Session,
    student_id: str,
    course_ids: set[str],
    topic_ids: set[str],
) -> dict[str, float]:
    """Percentage of marks earned per topic, over the latest graded attempt
    of every assessment. Unanswered questions count as zero marks."""
    submissions = get_latest_graded_submissions_for_student(
        db, student_id, course_ids
    )

    questions_by_assessment: dict[str, list] = {}
    for question in get_questions_for_assessments(
        db, {submission.assessment_id for submission in submissions}
    ):
        questions_by_assessment.setdefault(question.assessment_id, []).append(
            question
        )

    answers = {
        (answer.submission_id, answer.question_id): answer
        for answer in get_answers_for_submissions(
            db, [submission.id for submission in submissions]
        )
    }

    earned: dict[str, float] = {}
    possible: dict[str, float] = {}

    for submission in submissions:
        for question in questions_by_assessment.get(submission.assessment_id, []):
            marks = float(question.marks or 0)

            if question.topic_id not in topic_ids or marks <= 0:
                continue

            possible[question.topic_id] = possible.get(question.topic_id, 0) + marks

            answer = answers.get((submission.id, question.id))
            if answer is None:
                continue

            if answer.marks_obtained is not None:
                awarded = min(max(float(answer.marks_obtained), 0.0), marks)
            else:
                awarded = marks if answer.is_correct else 0.0

            earned[question.topic_id] = earned.get(question.topic_id, 0) + awarded

    return {
        topic_id: earned.get(topic_id, 0) / total * 100
        for topic_id, total in possible.items()
    }


def calculate_topic_masteries(
    db: Session,
    student_id: str,
) -> list[TopicMastery]:
    """Mastery of every topic in the student's courses.

    mastery = QUIZ_WEIGHT * assessment score + LESSON_WEIGHT * lesson completion

    - A topic covered by published assessments the student has not taken yet
      scores 0 on the assessment part: the skill has not been demonstrated.
    - A topic no assessment covers is measured on lesson completion alone,
      and one with no lessons on assessment score alone.
    - Returns [] when the student has no graded assessment and no lesson
      activity, so no analysis is produced from nothing.
    """
    course_ids = get_engaged_course_ids_for_student(db, student_id)
    topics = get_active_topics_for_courses(db, course_ids)

    if not topics:
        return []

    topic_ids = [topic.id for topic in topics]

    lessons_by_topic = get_lesson_ids_by_topic(db, topic_ids)
    progress_by_lesson = get_lesson_progress_for_student(
        db,
        student_id,
        set().union(*lessons_by_topic.values()),
    )
    assessed_topic_ids = get_assessed_topic_ids(db, topic_ids)
    assessment_scores = _assessment_scores_by_topic(
        db, student_id, course_ids, set(topic_ids)
    )

    has_lesson_activity = any(
        progress.is_completed or (progress.watch_percentage or 0) > 0
        for progress in progress_by_lesson.values()
    )

    if not assessment_scores and not has_lesson_activity:
        return []

    results: list[TopicMastery] = []

    for topic in topics:
        lesson_ids = lessons_by_topic.get(topic.id, set())

        completion = None
        if lesson_ids:
            credit = 0.0
            for lesson_id in lesson_ids:
                progress = progress_by_lesson.get(lesson_id)
                if progress is None:
                    continue
                if progress.is_completed:
                    credit += 1
                else:
                    credit += min(progress.watch_percentage or 0, 100) / 100
            completion = credit / len(lesson_ids) * 100

        assessment = assessment_scores.get(topic.id)
        if assessment is None and topic.id in assessed_topic_ids:
            assessment = 0.0

        if assessment is not None and completion is not None:
            mastery = QUIZ_WEIGHT * assessment + LESSON_WEIGHT * completion
        elif assessment is not None:
            mastery = assessment
        elif completion is not None:
            mastery = completion
        else:
            continue

        results.append(TopicMastery(topic=topic, mastery=round(mastery, 2)))

    return results


def refresh_skill_gap_analysis(
    db: Session,
    student_id: str,
) -> SkillGapAnalysis | None:
    """Recalculate the student's analysis from their current assessment
    results and lesson completion.

    One report is kept per day: recalculating on the same day updates
    today's report, the first recalculation on a new day starts a new one,
    so the history screen shows how mastery changes over time.
    """
    masteries = calculate_topic_masteries(db, student_id)

    if not masteries:
        return get_latest_analysis_for_student(db, student_id)

    overall = round(sum(m.mastery for m in masteries) / len(masteries), 2)
    now = datetime.utcnow()

    analysis = get_latest_analysis_for_student(db, student_id)

    if analysis is None or analysis.generated_at.date() != now.date():
        analysis = SkillGapAnalysis(student_profile_id=student_id)
        db.add(analysis)

    analysis.overall_mastery_percentage = overall
    analysis.skill_gap_percentage = round(100 - overall, 2)
    analysis.generation_source = AIGenerationSource.STATIC
    analysis.generated_at = now
    analysis.items = [
        SkillGapItem(
            topic_id=m.topic.id,
            mastery_percentage=m.mastery,
            classification=_classify(m.mastery),
        )
        for m in masteries
    ]

    db.commit()
    db.expire_all()

    return get_latest_analysis_for_student(db, student_id)


def _require_refreshed_analysis(db: Session, student_id: str) -> SkillGapAnalysis:
    analysis = refresh_skill_gap_analysis(db, student_id)

    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No analysis has been run for this student yet.",
        )

    return analysis


def _progress_label(mastery: float) -> str:
    if mastery >= 70:
        return "Good"
    if mastery >= 60:
        return "Medium"
    return "Average"

def get_skill_gap_analysis_screen_service(
    db: Session,
    student_id: str,
    course_id: str | None = None,
) -> SkillGapAnalysisScreenResponse:

    if student_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student not found.",
            )

    analysis = _require_refreshed_analysis(db, student_id)

    courses = {
        item.topic.course_id: item.topic.course.title
        for item in analysis.items
    }

    if course_id is not None and course_id not in courses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No skill gap data for this course.",
        )

    items = [
        item
        for item in analysis.items
        if course_id is None or item.topic.course_id == course_id
    ]

    if course_id is None:
        overall = float(analysis.overall_mastery_percentage)
    else:
        overall = round(
            sum(float(item.mastery_percentage) for item in items) / len(items),
            2,
        )

    breakdown = sorted(
        items,
        key=lambda item: float(item.mastery_percentage),
        reverse=True,
    )

    return SkillGapAnalysisScreenResponse(
        report_id=analysis.id,
        generated_at=analysis.generated_at,
        course_id=course_id,
        courses=[
            SkillGapCourseOption(id=id_, title=title)
            for id_, title in sorted(courses.items(), key=lambda c: c[1])
        ],
        overall_mastery_percent=overall,
        skill_gap_percent=round(100 - overall, 2),
        weak_topics=[
            item.topic.name
            for item in breakdown
            if item.classification == SkillGapClassification.WEAK
        ],
        strong_topics=[
            item.topic.name
            for item in breakdown
            if item.classification == SkillGapClassification.STRONG
        ],
        skill_breakdown=[
            SkillBreakdownItem(
                topic_id=item.topic_id,
                topic=item.topic.name,
                course_id=item.topic.course_id,
                course_title=item.topic.course.title,
                mastery_percent=float(item.mastery_percentage),
                classification=item.classification,
            )
            for item in breakdown
        ],
    )


def get_improvement_plan_screen_service(
    db: Session,
    student_id: str,
) -> ImprovementPlanScreenResponse:
    _require_student_profile(db, student_id)
    analysis = _require_refreshed_analysis(db, student_id)

    weak_items = sorted(
        (
            item
            for item in analysis.items
        ),
        key=lambda item: float(item.mastery_percentage),
    )

    focus_areas: list[ImprovementPlanItem] = []

    for rank, item in enumerate(weak_items, start=1):
        mastery = float(item.mastery_percentage)

        if rank == 1:
            reason = f"Lowest mastery ({mastery:.0f}%)"
        elif rank == 2:
            reason = f"Active weak topic ({mastery:.0f}%)"
        else:
            reason = "Next learning step"

        focus_areas.append(
            ImprovementPlanItem(
                priority_rank=rank,
                topic=item.topic.name,
                topic_id=item.topic_id,
                mastery_percent=mastery,
                reason=reason,
                estimated_hours=_estimated_hours_for_topic(
                  db, item.topic_id, mastery
                ),
            )
        )

    return ImprovementPlanScreenResponse(
        focus_areas=focus_areas,
    )



def get_skill_gap_history_screen_service(
    db: Session,
    student_id: str,
) -> SkillGapHistoryScreenResponse:
    _require_student_profile(db, student_id)
    refresh_skill_gap_analysis(db, student_id)

    reports = get_analysis_history_for_student(db, student_id)

    if not reports:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No analysis has been run for this student yet.",
        )

    latest_id = reports[-1].id

    analyses = [
        HistoryAnalysisItem(
            id=analysis.id,
            date=analysis.generated_at.strftime("%d-%m-%Y"),
            mastery_per=float(analysis.overall_mastery_percentage),
            gap=float(analysis.skill_gap_percentage),
            report=HistoryReportDetail(
                strong_topics=[
                    item.topic.name
                    for item in analysis.items
                    if item.classification == SkillGapClassification.STRONG
                ],
                weak_topics=[
                    item.topic.name
                    for item in analysis.items
                    if item.classification == SkillGapClassification.WEAK
                ],
                topics=[
                    HistoryTopicMastery(
                        topic=item.topic.name,
                        mastery=float(item.mastery_percentage),
                    )
                    for item in analysis.items

                ],
            ),
        )
        for analysis in reports
    ]


    mastery_progress = [
        MasteryProgressPoint(
            date=report.generated_at.strftime("%d %b"),
            mastery_percent=float(report.overall_mastery_percentage),
            label=_progress_label(float(report.overall_mastery_percentage)),
        )
        for report in reports
    ]

    first_mastery = float(reports[0].overall_mastery_percentage)
    last_mastery = float(reports[-1].overall_mastery_percentage)
    delta = round(last_mastery - first_mastery)
    sign = "+" if delta >= 0 else ""

    improvement_summary = (
        f"Mastery improved {sign}{delta}% across {len(reports)} analyses"
    )

    return SkillGapHistoryScreenResponse(
        analyses=analyses,
        mastery_progress=mastery_progress,
    )
