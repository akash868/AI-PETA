from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.enums import AIGenerationSource, LearningPathItemStatus
from app.models.assessment_model import Assessment
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_result_model import AssessmentResult
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.assessment_topic_performance_model import (
    AssessmentTopicPerformance,
)
from app.models.course_model import Course, CourseStatus
from app.models.course_subject_model import CourseSubject
from app.models.coursemodule_model import CourseModule
from app.models.course_progress_model import CourseProgress
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.lesson_topic_mapping_model import LessonTopic
from app.models.module_topic_mapping_model import ModuleTopic
from app.models.student_interest_subjects import StudentInterestSubject
from app.models.subject_model import Subject
from app.models.topic_model import Topic
from app.repository.student_course_access_repository import (
    get_assigned_courses_by_student_id,
)
from app.schemas.learning_path_schema import (
    LearningPathCategory,
    LearningPathResponse,
    LearningPathSummarySchema,
    LearningPathTopicSchema,
    LessonContentSchema,
    LessonSchema,
    MarkLessonCompleteResponse,
    ModuleLessonSummarySchema,
    ModuleLessonsResponse,
    TopicModuleSchema,
    TopicModulesResponse,
)
from app.services.content_url_service import resolve_secure_content_url


# Topic score (percent) below which a topic goes to the front of the path.
FOCUS_THRESHOLD = 50.0
# Topic score (percent) at or above which a topic counts as mastered.
MASTERY_THRESHOLD = 80.0
# How many not-yet-accessible interest courses to suggest at the end.
MAX_EXPLORE_COURSES = 3

# Display order of the path. A lower index means the student should do it sooner.
CATEGORY_ORDER = [
    LearningPathCategory.FOCUS,
    LearningPathCategory.CONTINUE,
    LearningPathCategory.REINFORCE,
    LearningPathCategory.UP_NEXT,
    LearningPathCategory.MASTERED,
    LearningPathCategory.EXPLORE,
]


def _ensure_course_topics(
    db: Session, courses: list[Course]
) -> list[Topic]:
    """
    Returns the topics of the given courses in course/module order.

    Course-builder content can exist before AI has tagged topics, so a module
    with lessons but no topic gets one named after the module, with all of its
    lessons mapped to it. Modules with exactly one topic also get newly added
    lessons mapped, so auto-created topics stay complete as courses grow.
    """
    modules = [
        module
        for course in courses
        for module in sorted(course.modules, key=lambda m: m.display_order)
    ]
    if not modules:
        return []

    module_topic_rows = (
        db.query(ModuleTopic)
        .filter(ModuleTopic.module_id.in_([module.id for module in modules]))
        .order_by(ModuleTopic.display_order)
        .all()
    )
    topics_by_module_id: dict[str, list[Topic]] = {}
    for row in module_topic_rows:
        topics_by_module_id.setdefault(row.module_id, []).append(row.topic)

    changed = False
    ordered_topics: list[Topic] = []

    for module in modules:
        lessons = sorted(module.lessons, key=lambda lesson: lesson.display_order)
        if not lessons:
            continue

        module_topics = topics_by_module_id.get(module.id, [])

        if not module_topics:
            topic = Topic(
                course_id=module.course_id,
                name=module.module_name,
                description=module.description,
                display_order=module.display_order,
                is_active=True,
            )
            db.add(topic)
            db.flush()
            db.add(
                ModuleTopic(
                    module_id=module.id,
                    topic_id=topic.id,
                    display_order=module.display_order,
                )
            )
            module_topics = [topic]
            changed = True

        if len(module_topics) == 1:
            topic = module_topics[0]
            mapped_lesson_ids = {
                row.lesson_id
                for row in db.query(LessonTopic.lesson_id)
                .filter(LessonTopic.topic_id == topic.id)
                .all()
            }
            for lesson in lessons:
                if lesson.id not in mapped_lesson_ids:
                    db.add(LessonTopic(lesson_id=lesson.id, topic_id=topic.id))
                    changed = True

        ordered_topics.extend(module_topics)

    if changed:
        db.commit()

    seen: set[str] = set()
    unique_topics = []
    for topic in ordered_topics:
        if topic.id in seen or not topic.is_active:
            continue
        seen.add(topic.id)
        unique_topics.append(topic)
    return unique_topics


def _get_completed_lesson_ids(
    db: Session, student_profile_id: str, lesson_ids: list[str]
) -> set[str]:
    """
    Returns the subset of lesson_ids that the student has completed,
    per the LessonProgress table (the actual source of truth for
    completion — not browser localStorage).
    """
    if not lesson_ids:
        return set()

    rows = (
        db.query(LessonProgress.lesson_id)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.lesson_id.in_(lesson_ids),
            LessonProgress.is_completed.is_(True),
        )
        .all()
    )
    return {row.lesson_id for row in rows}


def _build_modules_by_topic_id(
    db: Session,
    student_id: str,
    topic_ids: list[str],
) -> dict[str, list[TopicModuleSchema]]:
    if not topic_ids:
        return {}

    module_topic_rows = (
        db.query(ModuleTopic)
        .filter(ModuleTopic.topic_id.in_(topic_ids))
        .all()
    )

    module_ids = list({row.module_id for row in module_topic_rows})

    lesson_rows_all: list[Lesson] = []
    lessons_by_module_id: dict[str, list[Lesson]] = {}
    if module_ids:
        lesson_rows_all = (
            db.query(Lesson)
            .filter(Lesson.module_id.in_(module_ids))
            .order_by(Lesson.display_order)
            .all()
        )
        for lesson in lesson_rows_all:
            lessons_by_module_id.setdefault(lesson.module_id, []).append(lesson)

    completed_lesson_ids = _get_completed_lesson_ids(
        db, student_id, [lesson.id for lesson in lesson_rows_all]
    )

    lesson_topic_rows = (
        db.query(LessonTopic)
        .filter(LessonTopic.topic_id.in_(topic_ids))
        .all()
    )

    lesson_ids_by_topic_id: dict[str, set[str]] = {}
    for row in lesson_topic_rows:
        lesson_ids_by_topic_id.setdefault(row.topic_id, set()).add(row.lesson_id)

    modules_by_topic_id: dict[str, list[TopicModuleSchema]] = {}
    for row in module_topic_rows:
        allowed_lesson_ids = lesson_ids_by_topic_id.get(row.topic_id, set())
        module_lessons = [
            ModuleLessonSummarySchema(
                lesson_id=lesson.id,
                lesson_title=lesson.lesson_title,
                display_order=lesson.display_order,
                is_completed=lesson.id in completed_lesson_ids,
            )
            for lesson in lessons_by_module_id.get(row.module_id, [])
            if lesson.id in allowed_lesson_ids
        ]
        modules_by_topic_id.setdefault(row.topic_id, []).append(
            TopicModuleSchema(
                module_id=row.module.id,
                module_name=row.module.module_name,
                display_order=row.display_order,
                lessons=module_lessons,
            )
        )

    return {
        topic_id: sorted(modules, key=lambda module: module.display_order)
        for topic_id, modules in modules_by_topic_id.items()
    }


def _get_topic_assessment_scores(
    db: Session, student_id: str
) -> dict[str, dict[str, float | int]]:
    """
    Per-topic score from the student's evaluated assessments, using the best
    attempt of each assessment. Returns {topic_id: {"score", "assessments"}}.

    Topic-level marks come from AssessmentTopicPerformance when the evaluator
    produced them. Otherwise the overall percentage is credited to each topic
    the assessment's questions cover, or to every topic of its course.
    """
    rows = (
        db.query(AssessmentSubmission, AssessmentResult, Assessment)
        .join(
            AssessmentResult,
            AssessmentResult.submission_id == AssessmentSubmission.id,
        )
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .filter(AssessmentSubmission.student_profile_id == student_id)
        .all()
    )
    if not rows:
        return {}

    best_by_assessment_id: dict[str, tuple] = {}
    for submission, result, assessment in rows:
        current = best_by_assessment_id.get(assessment.id)
        key = (float(result.percentage or 0), submission.attempt_number or 0)
        if current is None or key > current[0]:
            best_by_assessment_id[assessment.id] = (key, submission, result, assessment)

    best = list(best_by_assessment_id.values())
    submission_ids = [submission.id for _, submission, _, _ in best]
    assessment_ids = [assessment.id for _, _, _, assessment in best]

    performances_by_submission_id: dict[str, list[AssessmentTopicPerformance]] = {}
    for performance in (
        db.query(AssessmentTopicPerformance)
        .filter(AssessmentTopicPerformance.submission_id.in_(submission_ids))
        .all()
    ):
        performances_by_submission_id.setdefault(
            performance.submission_id, []
        ).append(performance)

    question_topic_ids_by_assessment_id: dict[str, set[str]] = {}
    for assessment_id, topic_id in (
        db.query(AssessmentQuestion.assessment_id, AssessmentQuestion.topic_id)
        .filter(
            AssessmentQuestion.assessment_id.in_(assessment_ids),
            AssessmentQuestion.topic_id.isnot(None),
        )
        .distinct()
        .all()
    ):
        question_topic_ids_by_assessment_id.setdefault(assessment_id, set()).add(
            topic_id
        )

    stats: dict[str, dict] = {}

    def credit(topic_id: str, marks: float, total: float, assessment_id: str):
        entry = stats.setdefault(
            topic_id, {"marks": 0.0, "total": 0.0, "assessments": set()}
        )
        entry["marks"] += marks
        entry["total"] += total
        entry["assessments"].add(assessment_id)

    for _, submission, result, assessment in best:
        performances = performances_by_submission_id.get(submission.id)
        if performances:
            for performance in performances:
                credit(
                    performance.topic_id,
                    float(performance.marks_obtained or 0),
                    float(performance.total_marks or 0),
                    assessment.id,
                )
            continue

        topic_ids = question_topic_ids_by_assessment_id.get(assessment.id)
        if not topic_ids:
            topic_ids = {
                topic_id
                for (topic_id,) in db.query(Topic.id)
                .filter(
                    Topic.course_id == assessment.course_id,
                    Topic.is_active.is_(True),
                )
                .all()
            }

        for topic_id in topic_ids:
            credit(topic_id, float(result.percentage or 0), 100.0, assessment.id)

    return {
        topic_id: {
            "score": round(entry["marks"] / entry["total"] * 100, 2),
            "assessments": len(entry["assessments"]),
        }
        for topic_id, entry in stats.items()
        if entry["total"] > 0
    }


def _get_interest_subjects(db: Session, student_id: str) -> dict[str, str]:
    """Returns {subject_id: subject_name} for the student's learning interests."""
    rows = (
        db.query(Subject.id, Subject.name)
        .join(
            StudentInterestSubject,
            StudentInterestSubject.subject_id == Subject.id,
        )
        .filter(StudentInterestSubject.student_profile_id == student_id)
        .all()
    )
    return {row.id: row.name for row in rows}


def _get_matched_interest_by_course_id(
    db: Session, course_ids: list[str], interests: dict[str, str]
) -> dict[str, str]:
    """Returns {course_id: name of the first interest subject it covers}."""
    if not course_ids or not interests:
        return {}

    matched: dict[str, str] = {}
    for course_id, subject_id in (
        db.query(CourseSubject.course_id, CourseSubject.subject_id)
        .filter(
            CourseSubject.course_id.in_(course_ids),
            CourseSubject.subject_id.in_(list(interests.keys())),
        )
        .all()
    ):
        matched.setdefault(course_id, interests[subject_id])
    return matched


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _format_score(score: float) -> str:
    return f"{score:g}%"


def _categorize_topic(
    score: float | None, completed_lessons: int, total_lessons: int
) -> LearningPathCategory:
    if score is not None and score < FOCUS_THRESHOLD:
        return LearningPathCategory.FOCUS
    if score is not None and score < MASTERY_THRESHOLD:
        return LearningPathCategory.REINFORCE
    if score is not None or (
        total_lessons > 0 and completed_lessons >= total_lessons
    ):
        return LearningPathCategory.MASTERED
    if completed_lessons > 0:
        return LearningPathCategory.CONTINUE
    return LearningPathCategory.UP_NEXT


def _status_for(
    category: LearningPathCategory, completed_lessons: int
) -> LearningPathItemStatus:
    if category == LearningPathCategory.MASTERED:
        return LearningPathItemStatus.COMPLETED
    if completed_lessons > 0 or category == LearningPathCategory.REINFORCE:
        return LearningPathItemStatus.IN_PROGRESS
    return LearningPathItemStatus.PENDING


def _reason_for(
    category: LearningPathCategory,
    score: float | None,
    assessment_count: int,
    completed_lessons: int,
    total_lessons: int,
    course_title: str | None,
    interest: str | None,
) -> str:
    in_course = f" in {course_title}" if course_title else ""
    evidence = (
        f"You scored {_format_score(score)} across "
        f"{_plural(assessment_count, 'assessment')}"
        if score is not None
        else ""
    )

    if category == LearningPathCategory.FOCUS:
        return f"{evidence}. Revisit this topic before moving on."
    if category == LearningPathCategory.REINFORCE:
        return f"{evidence}. A short review will lock this in."
    if category == LearningPathCategory.MASTERED:
        if score is not None:
            return f"{evidence}. You've mastered this topic."
        return f"All {_plural(total_lessons, 'lesson')} completed{in_course}."
    if category == LearningPathCategory.CONTINUE:
        return (
            f"{completed_lessons} of {_plural(total_lessons, 'lesson')} "
            f"done{in_course}. Pick up where you left off."
        )
    if interest:
        return f"Next{in_course}. Matches your interest in {interest}."
    return f"Next{in_course}."


def get_personalized_learning_path(
    db: Session, student_id: str
) -> LearningPathResponse:
    """
    Builds the student's path from three signals:

    - assessment performance: weak topics come first, then partial ones;
    - enrolled courses: in-progress topics next, then untouched topics,
      favoring courses already started;
    - learning interests: interest-matched courses rank ahead of others,
      and interest courses the student cannot access yet are suggested
      at the end.
    """
    enrolled_courses = list(
        {
            course.id: course
            for course in get_assigned_courses_by_student_id(db, student_id)
        }.values()
    )
    enrolled_course_ids = {course.id for course in enrolled_courses}

    interests = _get_interest_subjects(db, student_id)
    scores = _get_topic_assessment_scores(db, student_id)

    course_topics = _ensure_course_topics(db, enrolled_courses)

    # Assessed topics outside the enrolled courses are still weak or strong
    # areas for this student, so they stay on the path.
    known_topic_ids = {topic.id for topic in course_topics}
    extra_topic_ids = [tid for tid in scores if tid not in known_topic_ids]
    extra_topics = (
        db.query(Topic).filter(Topic.id.in_(extra_topic_ids)).all()
        if extra_topic_ids
        else []
    )
    topics = course_topics + extra_topics

    course_by_id: dict[str, Course] = {c.id: c for c in enrolled_courses}
    for topic in extra_topics:
        course_by_id.setdefault(topic.course_id, topic.course)

    matched_interest = _get_matched_interest_by_course_id(
        db, list(course_by_id.keys()), interests
    )

    course_progress = {
        row.course_id: row.progress_percentage or 0
        for row in db.query(CourseProgress)
        .filter(
            CourseProgress.student_profile_id == student_id,
            CourseProgress.course_id.in_(list(course_by_id.keys()) or [""]),
        )
        .all()
    }
    course_rank = {course.id: index for index, course in enumerate(enrolled_courses)}

    modules_by_topic_id = _build_modules_by_topic_id(
        db, student_id, [topic.id for topic in topics]
    )

    entries = []
    for position, topic in enumerate(topics):
        modules = modules_by_topic_id.get(topic.id, [])
        lesson_completion = {
            lesson.lesson_id: lesson.is_completed
            for module in modules
            for lesson in module.lessons
        }
        total_lessons = len(lesson_completion)
        completed_lessons = sum(lesson_completion.values())

        score_entry = scores.get(topic.id)
        score = score_entry["score"] if score_entry else None
        assessment_count = score_entry["assessments"] if score_entry else 0

        course = course_by_id.get(topic.course_id)
        course_title = course.title if course else None
        interest = matched_interest.get(topic.course_id)

        category = _categorize_topic(score, completed_lessons, total_lessons)

        if category in (LearningPathCategory.FOCUS, LearningPathCategory.REINFORCE):
            sort_key = (score, 0 if interest else 1, -assessment_count)
        elif category == LearningPathCategory.CONTINUE:
            sort_key = (-completed_lessons / total_lessons, 0 if interest else 1)
        elif category == LearningPathCategory.UP_NEXT:
            sort_key = (
                0 if interest else 1,
                -course_progress.get(topic.course_id, 0),
                course_rank.get(topic.course_id, len(course_rank)),
                position,
            )
        else:
            sort_key = (position,)

        entries.append(
            (
                CATEGORY_ORDER.index(category),
                sort_key,
                LearningPathTopicSchema(
                    id=topic.id,
                    name=topic.name,
                    status=_status_for(category, completed_lessons),
                    order=0,
                    modules=modules,
                    performance_percentage=score,
                    assessment_count=assessment_count,
                    recommended_reason=_reason_for(
                        category,
                        score,
                        assessment_count,
                        completed_lessons,
                        total_lessons,
                        course_title,
                        interest,
                    ),
                    category=category,
                    course_id=topic.course_id,
                    course_title=course_title,
                    completed_lessons=completed_lessons,
                    total_lessons=total_lessons,
                    matches_interest=interest is not None,
                ),
            )
        )

    entries.sort(key=lambda entry: (entry[0], entry[1]))
    path_topics = [entry[2] for entry in entries]
    path_topics.extend(
        _build_explore_items(db, interests, enrolled_course_ids)
    )

    for index, item in enumerate(path_topics, start=1):
        item.order = index

    return LearningPathResponse(
        goal="Personalized Learning Path",
        source=AIGenerationSource.STATIC,
        topics=path_topics,
        summary=LearningPathSummarySchema(
            enrolled_course_count=len(enrolled_courses),
            assessed_topic_count=len(scores),
            average_score=(
                round(
                    sum(entry["score"] for entry in scores.values()) / len(scores),
                    2,
                )
                if scores
                else None
            ),
            interests=sorted(interests.values()),
        ),
    )


def _build_explore_items(
    db: Session, interests: dict[str, str], enrolled_course_ids: set[str]
) -> list[LearningPathTopicSchema]:
    """
    Suggests published courses covering the student's interests that they
    cannot access yet. Each item's id is the course id, since the student
    opens the course page, not a topic.
    """
    if not interests:
        return []

    query = (
        db.query(Course, Subject.name)
        .join(CourseSubject, CourseSubject.course_id == Course.id)
        .join(Subject, Subject.id == CourseSubject.subject_id)
        .filter(
            CourseSubject.subject_id.in_(list(interests.keys())),
            Course.status == CourseStatus.PUBLISHED,
            Course.is_active.is_(True),
        )
    )
    if enrolled_course_ids:
        query = query.filter(Course.id.notin_(list(enrolled_course_ids)))

    items: list[LearningPathTopicSchema] = []
    seen: set[str] = set()
    for course, subject_name in query.order_by(Course.published_at.desc()).all():
        if course.id in seen:
            continue
        seen.add(course.id)
        items.append(
            LearningPathTopicSchema(
                id=course.id,
                name=course.title,
                status=LearningPathItemStatus.PENDING,
                order=0,
                recommended_reason=(
                    f"Matches your interest in {subject_name}. "
                    "Enroll to add it to your path."
                ),
                category=LearningPathCategory.EXPLORE,
                course_id=course.id,
                course_title=course.title,
                matches_interest=True,
            )
        )
        if len(items) >= MAX_EXPLORE_COURSES:
            break
    return items


def get_topic_modules(
    db: Session, topic_id: str, student_profile_id: str
) -> TopicModulesResponse:

    topic = db.query(Topic).filter(Topic.id == topic_id).first()
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topic not found.",
        )

    module_topic_rows = (
        db.query(ModuleTopic)
        .filter(ModuleTopic.topic_id == topic_id)
        .all()
    )

    module_ids = [row.module_id for row in module_topic_rows]

    lesson_rows_all: list[Lesson] = []
    lessons_by_module_id: dict[str, list[Lesson]] = {}
    if module_ids:
        lesson_rows_all = (
            db.query(Lesson)
            .filter(Lesson.module_id.in_(module_ids))
            .order_by(Lesson.display_order)
            .all()
        )
        for lesson in lesson_rows_all:
            lessons_by_module_id.setdefault(lesson.module_id, []).append(lesson)

    completed_lesson_ids = _get_completed_lesson_ids(
        db, student_profile_id, [lesson.id for lesson in lesson_rows_all]
    )

    lesson_topic_rows = (
        db.query(LessonTopic)
        .filter(LessonTopic.topic_id == topic_id)
        .all()
    )
    allowed_lesson_ids = {row.lesson_id for row in lesson_topic_rows}

    modules = []
    for row in module_topic_rows:
        module_lessons = [
            ModuleLessonSummarySchema(
                lesson_id=lesson.id,
                lesson_title=lesson.lesson_title,
                display_order=lesson.display_order,
                is_completed=lesson.id in completed_lesson_ids,
            )
            for lesson in lessons_by_module_id.get(row.module_id, [])
            if lesson.id in allowed_lesson_ids
        ]
        modules.append(
            TopicModuleSchema(
                module_id=row.module.id,
                module_name=row.module.module_name,
                display_order=row.display_order,
                lessons=module_lessons,
            )
        )

    return TopicModulesResponse(
        topic_id=topic.id,
        topic_name=topic.name,
        modules=sorted(modules, key=lambda m: m.display_order),
    )


def get_lesson_content(db: Session, lesson_id: str) -> LessonContentSchema:

    content = (
        db.query(LessonContent)
        .filter(LessonContent.lesson_id == lesson_id)
        .first()
    )

    if not content:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson content not found.",
        )

    data = LessonContentSchema.model_validate(content)
    data.content_url = resolve_secure_content_url(data.content_url)
    return data


def get_lessons_by_module(
    db: Session, module_id: str, student_profile_id: str
) -> ModuleLessonsResponse:

    module = db.query(CourseModule).filter(CourseModule.id == module_id).first()
    if not module:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Module not found.",
        )

    lessons = (
        db.query(Lesson)
        .filter(Lesson.module_id == module_id)
        .order_by(Lesson.display_order)
        .all()
    )

    progress_by_lesson_id = {}
    if lessons:
        progress_rows = (
            db.query(LessonProgress)
            .filter(
                LessonProgress.student_profile_id == student_profile_id,
                LessonProgress.lesson_id.in_([lesson.id for lesson in lessons]),
            )
            .all()
        )
        progress_by_lesson_id = {row.lesson_id: row for row in progress_rows}

    lesson_schemas = []
    for lesson in lessons:
        schema = LessonSchema.model_validate(lesson)
        progress = progress_by_lesson_id.get(lesson.id)
        schema.is_completed = bool(progress and progress.is_completed)
        lesson_schemas.append(schema)

    return ModuleLessonsResponse(
        module_id=module.id,
        module_name=module.module_name,
        lessons=lesson_schemas,
    )


def _resolve_time_spent_seconds(
    time_spent_seconds: int | None,
) -> int:
    if time_spent_seconds is not None:
        return max(0, time_spent_seconds)

    return 0


def _sync_course_progress(
    db: Session, student_profile_id: str, lesson: Lesson
) -> None:

    course_id = lesson.module.course_id

    course_lessons = (
        db.query(Lesson)
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .filter(CourseModule.course_id == course_id)
        .order_by(CourseModule.display_order, Lesson.display_order)
        .all()
    )

    total_lessons = len(course_lessons)

    completed_lessons = (
        db.query(LessonProgress)
        .join(Lesson, LessonProgress.lesson_id == Lesson.id)
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.is_completed.is_(True),
            CourseModule.course_id == course_id,
        )
        .count()
    )

    progress_percentage = (
        round((completed_lessons / total_lessons) * 100) if total_lessons else 0
    )
    is_course_completed = total_lessons > 0 and completed_lessons >= total_lessons

    next_lesson_id = None
    current_index = next(
        (i for i, l in enumerate(course_lessons) if l.id == lesson.id), None
    )
    if current_index is not None and current_index + 1 < len(course_lessons):
        next_lesson_id = course_lessons[current_index + 1].id

    progress = (
        db.query(CourseProgress)
        .filter(
            CourseProgress.student_profile_id == student_profile_id,
            CourseProgress.course_id == course_id,
        )
        .first()
    )

    now = datetime.utcnow()

    if not progress:
        progress = CourseProgress(
            student_profile_id=student_profile_id,
            course_id=course_id,
            completed_lessons=completed_lessons,
            total_lessons=total_lessons,
            progress_percentage=progress_percentage,
            last_accessed_lesson_id=lesson.id,
            next_lesson_id=next_lesson_id,
            is_completed=is_course_completed,
            completed_at=now if is_course_completed else None,
        )
        db.add(progress)
    else:
        progress.completed_lessons = completed_lessons
        progress.total_lessons = total_lessons
        progress.progress_percentage = progress_percentage
        progress.last_accessed_lesson_id = lesson.id
        progress.next_lesson_id = next_lesson_id
        progress.is_completed = is_course_completed
        if is_course_completed and progress.completed_at is None:
            progress.completed_at = now

    db.commit()


def mark_lesson_complete(
    db: Session,
    module_id: str,
    lesson_id: str,
    student_profile_id: str,
    watch_percentage: int | None = None,
    time_spent_seconds: int | None = None,
) -> MarkLessonCompleteResponse:

    lesson = (
        db.query(Lesson)
        .filter(Lesson.id == lesson_id, Lesson.module_id == module_id)
        .first()
    )
    if not lesson:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson not found in this module.",
        )

    progress = (
        db.query(LessonProgress)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.lesson_id == lesson_id,
        )
        .first()
    )

    now = datetime.utcnow()

    computed_time_spent_seconds = _resolve_time_spent_seconds(
        time_spent_seconds
    )

    if not progress:
        progress = LessonProgress(
            student_profile_id=student_profile_id,
            lesson_id=lesson_id,
            is_completed=True,
            completed_at=now,
            last_accessed_at=now,
            watch_percentage=watch_percentage if watch_percentage is not None else 100,
            time_spent_seconds=computed_time_spent_seconds,
        )
        db.add(progress)
    else:
        progress.is_completed = True
        if progress.completed_at is None:
            progress.completed_at = now
        progress.last_accessed_at = now
        progress.watch_percentage = (
            watch_percentage
            if watch_percentage is not None
            else 100
        )

        progress.time_spent_seconds = max(
            progress.time_spent_seconds or 0,
            computed_time_spent_seconds,
        )

    db.commit()
    db.refresh(progress)

    _sync_course_progress(db, student_profile_id, lesson)

    return MarkLessonCompleteResponse(
        lesson_id=lesson_id,
        module_id=module_id,
        is_completed=progress.is_completed,
        completed_at=progress.completed_at,
        watch_percentage=progress.watch_percentage,
        time_spent_seconds=progress.time_spent_seconds,
    )
