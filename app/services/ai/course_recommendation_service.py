from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from math import ceil

from app.core.enums import (
    AIGenerationSource,
    AIRecommendationStatus,
    AIRecommendationType,
)

from app.models.ai_recommendation_model import AIRecommendation
from app.models.assessment_model import Assessment
from app.models.assessment_result_model import AssessmentResult
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.assessment_topic_performance_model import (
    AssessmentTopicPerformance,
)
from app.models.course_model import Course, CourseStatus
from app.models.course_progress_model import CourseProgress
from app.models.course_subject_model import CourseSubject
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.lesson_model import Lesson
from app.models.subject_model import Subject
from app.models.topic_model import Topic
# from app.models.coursemodule_model import CourseModule
# from app.models.module_topic_mapping_model import ModuleTopic
# from app.models.skill_gap_analysis_model import SkillGapAnalysis
# from app.models.skill_gap_item_model import SkillGapItem
from app.models.student_profile_model import StudentProfile
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
)

from app.services.ai.llama_service import LlamaService
from app.services.course_purchase_service import (
    CoursePurchaseError,
    _get_course_price,
)


LEVEL_ORDER = ["BEGINNER", "INTERMEDIATE", "ADVANCED"]

# Assessment score thresholds (percentage)
WEAK_SCORE = 60
STRONG_SCORE = 80

# Max candidate courses sent to Llama
MAX_CANDIDATES = 25


class CourseRecommendationService:

    def __init__(
        self,
        db: Session,
    ):
        self.db = db
        self._llama: LlamaService | None = None

    # Built on first use so the data-gathering paths don't need LLM config.
    @property
    def llama(self) -> LlamaService:
        if self._llama is None:
            self._llama = LlamaService()
        return self._llama

    # STUDENT CONTEXT

    def get_student_context(
        self,
        student_profile_id: str,
    ) -> dict:

        student = self.db.scalar(
            select(StudentProfile)
            .options(
                selectinload(
                    StudentProfile.interest_subjects
                ),
                #selectinload(
                #    StudentProfile.course_assessments
                #),
            )
            .where(
                StudentProfile.id
                == student_profile_id
            )
        )

        if not student:
            raise ValueError(
                "Student profile not found."
            )

        # Get student interests
       
        interests = []

        for item in student.interest_subjects:

            if item.subject:

                interests.append(
                    item.subject.name
                )

        return {
            "grade": student.grade,

            "school_name": (
                student.school_name
                or ""
            ),

            "workplace": (
                student.workplace
                or ""
            ),

            "preferred_learning_style": (
                student.preferred_learning_style
                or ""
            ),

            "interests": interests,
        }

    # ENROLLED COURSES
    #
    # A course counts as enrolled when it is assigned,
    # purchased (active entitlement) or already started.

    def get_enrolled_course_ids(
        self,
        student_profile_id: str,
    ) -> set[str]:

        assigned = self.db.scalars(
            select(StudentCourseAssessment.course_id)
            .where(
                StudentCourseAssessment.student_profile_id
                == student_profile_id
            )
        ).all()

        purchased = self.db.scalars(
            select(Entitlement.course_id)
            .where(
                Entitlement.student_id == student_profile_id,
                Entitlement.status == EntitlementStatus.ACTIVE,
            )
        ).all()

        started = self.db.scalars(
            select(CourseProgress.course_id)
            .where(
                CourseProgress.student_profile_id
                == student_profile_id
            )
        ).all()

        return {
            str(course_id)
            for course_id in [*assigned, *purchased, *started]
        }

    # ELIGIBLE COURSES
    #
    # Every published course the student is not enrolled in
    # and that has pricing configured, so it can be bought.

    def get_eligible_course_ids(
        self,
        student_profile_id: str,
    ) -> set[str]:

        enrolled_course_ids = self.get_enrolled_course_ids(
            student_profile_id
        )

        eligible = set()

        for course in self.db.scalars(
            select(Course)
            .options(selectinload(Course.course_builder))
            .where(
                Course.status == CourseStatus.PUBLISHED,
                Course.is_active.is_(True),
            )
        ).all():

            course_id = str(course.id)

            if course_id in enrolled_course_ids:
                continue

            try:
                _get_course_price(course)
            except CoursePurchaseError:
                continue

            eligible.add(course_id)

        return eligible

    # LEARNING HISTORY
    #
    # Enrolled course progress + assessment performance.

    def get_enrolled_courses(
        self,
        student_profile_id: str,
        enrolled_course_ids: set[str],
    ) -> list[dict]:

        if not enrolled_course_ids:
            return []

        courses = self.db.scalars(
            select(Course)
            .options(
                selectinload(
                    Course.course_subjects
                ).selectinload(
                    CourseSubject.subject
                ),
            )
            .where(
                Course.id.in_(enrolled_course_ids)
            )
        ).all()

        progress_map = {
            str(progress.course_id): progress
            for progress in self.db.scalars(
                select(CourseProgress)
                .where(
                    CourseProgress.student_profile_id
                    == student_profile_id
                )
            ).all()
        }

        assignment_status_map = {
            str(assignment.course_id): assignment.enrollment_status.value
            for assignment in self.db.scalars(
                select(StudentCourseAssessment)
                .where(
                    StudentCourseAssessment.student_profile_id
                    == student_profile_id
                )
            ).all()
        }

        enrolled = []

        for course in courses:

            course_id = str(course.id)
            progress = progress_map.get(course_id)

            progress_percentage = (
                progress.progress_percentage
                if progress
                else 0
            )

            if assignment_status_map.get(course_id) == "DROPPED":
                status = "DROPPED"
            elif (
                (progress and progress.is_completed)
                or assignment_status_map.get(course_id) == "COMPLETED"
            ):
                status = "COMPLETED"
            elif progress_percentage > 0:
                status = "IN_PROGRESS"
            else:
                status = "NOT_STARTED"

            enrolled.append(
                {
                    "title": course.title,
                    "level": course.difficulty_level.value,
                    "subjects": [
                        course_subject.subject.name
                        for course_subject in course.course_subjects
                        if course_subject.subject
                    ],
                    "progress_percentage": progress_percentage,
                    "status": status,
                }
            )

        return enrolled

    def get_assessment_performance(
        self,
        student_profile_id: str,
    ) -> dict:

        results = self.db.execute(
            select(
                Assessment.title,
                Assessment.difficulty,
                Subject.name,
                AssessmentResult.percentage,
                AssessmentResult.passed,
            )
            .join(
                AssessmentSubmission,
                AssessmentSubmission.id
                == AssessmentResult.submission_id,
            )
            .join(
                Assessment,
                Assessment.id == AssessmentSubmission.assessment_id,
            )
            .join(
                Subject,
                Subject.id == Assessment.subject_id,
            )
            .where(
                AssessmentSubmission.student_profile_id
                == student_profile_id
            )
            .order_by(
                AssessmentResult.evaluated_at.desc()
            )
            .limit(50)
        ).all()

        # Per subject averages

        subject_scores: dict[str, list[float]] = {}

        for _, _, subject_name, percentage, _ in results:
            subject_scores.setdefault(
                subject_name, []
            ).append(float(percentage))

        subject_performance = [
            {
                "subject": subject_name,
                "attempts": len(scores),
                "average_score": round(
                    sum(scores) / len(scores), 1
                ),
            }
            for subject_name, scores in subject_scores.items()
        ]

        all_scores = [
            float(percentage)
            for _, _, _, percentage, _ in results
        ]

        overall_average = (
            round(sum(all_scores) / len(all_scores), 1)
            if all_scores
            else None
        )

        recent_assessments = [
            {
                "title": title,
                "subject": subject_name,
                "difficulty": getattr(difficulty, "value", difficulty),
                "score": float(percentage),
                "passed": passed,
            }
            for title, difficulty, subject_name, percentage, passed
            in results[:10]
        ]

        # Per topic averages

        topic_rows = self.db.execute(
            select(
                Topic.name,
                AssessmentTopicPerformance.mastery_percentage,
                AssessmentTopicPerformance.performance_percentage,
            )
            .join(
                AssessmentSubmission,
                AssessmentSubmission.id
                == AssessmentTopicPerformance.submission_id,
            )
            .join(
                Topic,
                Topic.id == AssessmentTopicPerformance.topic_id,
            )
            .where(
                AssessmentSubmission.student_profile_id
                == student_profile_id
            )
            .order_by(
                AssessmentTopicPerformance.evaluated_at.desc()
            )
            .limit(200)
        ).all()

        topic_scores: dict[str, list[float]] = {}

        for topic_name, mastery, performance in topic_rows:
            score = mastery if mastery is not None else performance
            topic_scores.setdefault(
                topic_name, []
            ).append(float(score))

        topic_averages = {
            topic_name: sum(scores) / len(scores)
            for topic_name, scores in topic_scores.items()
        }

        weak_topics = sorted(
            (
                name for name, score in topic_averages.items()
                if score < WEAK_SCORE
            ),
            key=lambda name: topic_averages[name],
        )[:10]

        strong_topics = sorted(
            (
                name for name, score in topic_averages.items()
                if score >= STRONG_SCORE
            ),
            key=lambda name: -topic_averages[name],
        )[:10]

        return {
            "overall_average_score": overall_average,
            "subject_performance": subject_performance,
            "recent_assessments": recent_assessments,
            "weak_topics": weak_topics,
            "strong_topics": strong_topics,
        }

    def get_learning_history(
        self,
        student_profile_id: str,
        enrolled_course_ids: set[str],
    ) -> dict:

        enrolled_courses = self.get_enrolled_courses(
            student_profile_id,
            enrolled_course_ids,
        )

        performance = self.get_assessment_performance(
            student_profile_id
        )

        weak_subjects = [
            item["subject"]
            for item in performance["subject_performance"]
            if item["average_score"] < WEAK_SCORE
        ]

        strong_subjects = [
            item["subject"]
            for item in performance["subject_performance"]
            if item["average_score"] >= STRONG_SCORE
        ]

        # Subjects the student is actively engaged with

        engaged_subjects = sorted(
            {
                subject
                for course in enrolled_courses
                if course["status"] in ("IN_PROGRESS", "COMPLETED")
                for subject in course["subjects"]
            }
        )

        return {
            "enrolled_courses": enrolled_courses,
            "engaged_subjects": engaged_subjects,
            "weak_subjects": weak_subjects,
            "strong_subjects": strong_subjects,
            "target_level": self.get_target_level(
                enrolled_courses,
                performance["overall_average_score"],
            ),
            **performance,
        }

    def get_target_level(
        self,
        enrolled_courses: list[dict],
        overall_average_score: float | None,
    ) -> str | None:

        # Highest level the student has completed or
        # made real progress in

        levels_reached = [
            LEVEL_ORDER.index(course["level"])
            for course in enrolled_courses
            if course["level"] in LEVEL_ORDER
            and (
                course["status"] == "COMPLETED"
                or course["progress_percentage"] >= 50
            )
        ]

        if not levels_reached and overall_average_score is None:
            # No history; let the profile (grade) decide
            return None

        level = max(levels_reached) if levels_reached else 0

        has_completed_at_level = any(
            course["status"] == "COMPLETED"
            and course["level"] == LEVEL_ORDER[level]
            for course in enrolled_courses
        )

        if overall_average_score is not None:

            if (
                overall_average_score >= STRONG_SCORE
                and has_completed_at_level
            ):
                level += 1

            elif overall_average_score < WEAK_SCORE:
                level -= 1

        level = max(0, min(level, len(LEVEL_ORDER) - 1))

        return LEVEL_ORDER[level]

    # CANDIDATE SCORING

    def score_candidate(
        self,
        course: dict,
        student: dict,
        history: dict,
    ) -> tuple[int, list[str]]:

        score = 0
        signals = []

        subjects = set(course["subjects"])

        for subject in subjects & set(student["interests"]):
            score += 3
            signals.append(f"matches your interest in {subject}")

        for subject in subjects & set(history["weak_subjects"]):
            score += 3
            signals.append(
                f"helps strengthen {subject}, where your "
                "assessment scores are low"
            )

        for subject in subjects & set(history["engaged_subjects"]):
            score += 2
            signals.append(
                f"continues your current learning in {subject}"
            )

        for subject in subjects & set(history["strong_subjects"]):
            score += 1
            signals.append(
                f"builds on your strong performance in {subject}"
            )

        course_text = " ".join(
            [course["title"], course["description"], *course["topics"]]
        ).lower()

        weak_topic_matches = [
            topic for topic in history["weak_topics"]
            if topic.lower() in course_text
        ][:3]

        for topic in weak_topic_matches:
            score += 2
            signals.append(f"covers {topic}, a topic to improve")

        target_level = history["target_level"]

        if target_level and course["level"] in LEVEL_ORDER:

            gap = (
                LEVEL_ORDER.index(course["level"])
                - LEVEL_ORDER.index(target_level)
            )

            if gap == 0:
                score += 2
                signals.append(
                    f"{course['level'].lower()} level fits your "
                    "current progress"
                )
            elif gap >= 2 or (
                gap == 1
                and subjects & set(history["weak_subjects"])
            ):
                # Too advanced
                score -= 3
            elif gap <= -2:
                # Too easy
                score -= 1

        return score, signals

    # CANDIDATE COURSES

    def get_candidate_courses(
        self,
        excluded_course_ids: set[str],
    ) -> list[dict]:

        # Get published courses

        courses = self.db.scalars(
    select(Course)
    .options(
        selectinload(
            Course.course_subjects
        ).selectinload(
            CourseSubject.subject
        ),
        selectinload(
            Course.topics
        ),
    )
    .where(
        Course.status == CourseStatus.PUBLISHED,
        Course.is_active.is_(True),
    )
).all()

        candidates = []

        for course in courses:

            course_id = str(
                course.id
            )

            # Don't recommend courses the student is enrolled in

            if course_id in excluded_course_ids:
                continue

            # Only recommend courses the student can buy

            try:
                price = float(_get_course_price(course))
            except CoursePurchaseError:
                continue

            # Course subjects

            subjects = []

            for course_subject in (
                course.course_subjects
            ):

                if course_subject.subject:

                    subjects.append(
                        course_subject.subject.name
                    )

            # ------------------------------------------------
            # Course topics
            #
            # Course
            #   ↓
            # CourseModule
            #   ↓
            # ModuleTopic
            #   ↓
            # Topic
            # ------------------------------------------------

            #topics = []

            #for module in course.modules:

            #    for module_topic in (
            #        module.module_topics
            #    ):
            #
            #        topic = module_topic.topic
            #
            #        if topic and topic.is_active:
            #
            #            if topic.name not in topics:
            #
            #                topics.append(
            #                    topic.name
            #                )


            # course duration calculation
            
            total_seconds = sum(
                    lesson.duration_seconds or 0
                    for module in course.modules
                    for lesson in module.lessons
                )
            minutes = ceil(total_seconds / 60) if total_seconds else 0


            candidates.append(
                {
                    "id": course_id,

                    "title": course.title,

                    "description": (
                        course.description
                        or ""
                    ),

                    "level": (
                        course.difficulty_level.value
                    ),

                    "subjects": subjects,

                    "minutes": minutes,

                    "price": price,

                    "topics": [
                        topic.name
                        for topic in course.topics
                        if topic.is_active
                    ][:15],
                }
            )

        return candidates

    # LATEST SKILL GAPS

    # def get_latest_skill_gaps(
    #     self,
    #     student_profile_id: str,
    # ) -> list[dict]:

    #     analysis = self.db.scalar(
    #         select(SkillGapAnalysis)
    #         .options(
    #             selectinload(
    #                 SkillGapAnalysis.items
    #             ).selectinload(
    #                 SkillGapItem.topic
    #             )
    #         )
    #         .where(
    #             SkillGapAnalysis.student_profile_id
    #             == student_profile_id
    #         )
    #         .order_by(
    #             SkillGapAnalysis.generated_at.desc()
    #         )
    #     )

    #     if not analysis:

    #         return []

    #     skill_gaps = []

    #     for item in analysis.items:

    #         skill_gaps.append(
    #             {
    #                 "topic_id": str(
    #                     item.topic_id
    #                 ),

    #                 "topic_name": (
    #                     item.topic.name
    #                     if item.topic
    #                     else ""
    #                 ),

    #                 "mastery_percentage": float(
    #                     item.mastery_percentage
    #                 ),

    #                 "classification": (
    #                     item.classification.value
    #                 ),
    #             }
    #         )

    #     return skill_gaps

    # VALIDATE LLAMA RESPONSE

    def validate_recommendations(
        self,
        result: dict,
        candidates: list[dict],
    ) -> list[dict]:

        candidate_map = {
            str(course["id"]): course
            for course in candidates
        }

        validated = []

        ai_recommendations = result.get(
            "recommendations",
            [],
        )

        for item in ai_recommendations:

            course_id = str(
                item.get(
                    "course_id",
                    "",
                )
            )

            # Make sure Llama recommended an actual
            # candidate course, once

            if course_id not in candidate_map or any(
                picked["course_id"] == course_id
                for picked in validated
            ):

                continue

            course = candidate_map[
                course_id
            ]

            priority = item.get(
                "priority",
                len(validated) + 1,
            )

            try:

                priority = int(
                    priority
                )

            except (
                TypeError,
                ValueError,
            ):

                priority = (
                    len(validated) + 1
                )

            validated.append(
                {
                    "course_id": course_id,

                    "title": course["title"],

                    "reason": (
                        item.get("reason")
                        or
                        "Recommended based on your learning interests and profile."
                    ),

                    "priority": priority,

                    "level": course["level"],

                    "minutes": course["minutes"]
                }
            )

        validated.sort(
            key=lambda item: item["priority"]
        )

        for priority, item in enumerate(validated, start=1):
            item["priority"] = priority

        return validated


    def fallback_recommendations(
        self,
        candidates: list[dict],
    ) -> list[dict]:

        fallback = []

        # Candidates are already sorted by match_score

        for priority, course in enumerate(
            candidates,
            start=1,
        ):

            signals = course.get("match_signals") or []

            fallback.append(
                {
                    "course_id": course["id"],
                    "title": course["title"],
                    "reason": (
                        "Recommended because it "
                        + " and ".join(signals[:2])
                        + "."
                        if signals
                        else
                        "Recommended from the available "
                        "published courses for your profile."
                    ),
                    "priority": priority,
                    "level": course["level"],
                    "minutes": course["minutes"],
                }
            )

        return fallback

    def expire_pending_recommendations(
        self,
        student_profile_id: str,
    ) -> None:

        self.db.query(
            AIRecommendation
        ).filter(
            AIRecommendation.student_profile_id
            == student_profile_id,

            AIRecommendation.recommendation_type
            == AIRecommendationType.COURSE,

            AIRecommendation.status
            == AIRecommendationStatus.PENDING,
        ).update(
            {
                AIRecommendation.status: (
                    AIRecommendationStatus.EXPIRED
                )
            },
            synchronize_session=False,
        )

    # GENERATE RECOMMENDATIONS

    def generate_recommendations(
        self,
        student_profile_id: str,
    ) -> list[dict]:

        # 1. Student context

        student = self.get_student_context(
            student_profile_id
        )

        # ----------------------------------------------------
        # 2. Learning history
        #    (enrolled course progress + assessment scores)
        # ----------------------------------------------------

        enrolled_course_ids = self.get_enrolled_course_ids(
            student_profile_id
        )

        history = self.get_learning_history(
            student_profile_id,
            enrolled_course_ids,
        )

        # ----------------------------------------------------
        # 3. Candidate courses, ranked by match score
        # ----------------------------------------------------

        courses = self.get_candidate_courses(
            enrolled_course_ids
        )

        if not courses:

            # Clear the old list so enrolled or unpublished
            # courses don't keep showing.
            self.expire_pending_recommendations(
                student_profile_id
            )
            self.db.commit()

            return []

        for course in courses:

            score, signals = self.score_candidate(
                course,
                student,
                history,
            )

            course["match_score"] = score
            course["match_signals"] = signals

        courses.sort(
            key=lambda course: course["match_score"],
            reverse=True,
        )

        # Only the best matches go to Llama; every other
        # eligible course is still listed after its picks.

        top_courses = courses[:MAX_CANDIDATES]

        # ----------------------------------------------------
        # 4. Call Llama
        # ----------------------------------------------------

        try:

            result = self.llama.recommend_courses(
                student=student,
                learning_history=history,
                courses=top_courses,
            )

        except Exception:

            result = {
                "recommendations": []
            }

        # ----------------------------------------------------
        # 5. Validate Llama response
        # ----------------------------------------------------

        recommendations = (
            self.validate_recommendations(
                result=result,
                candidates=top_courses,
            )
        )

        # ----------------------------------------------------
        # 6. List every remaining eligible course after
        #    Llama's picks, best scored first.
        # ----------------------------------------------------

        picked = {item["course_id"] for item in recommendations}

        for item in self.fallback_recommendations(
            [c for c in courses if c["id"] not in picked]
        ):
            item["priority"] = len(recommendations) + 1
            recommendations.append(item)

        # ----------------------------------------------------
        # 7. Expire previous pending recommendations
        #
        # This prevents duplicate records every time
        # POST /generate is called. Expire rather than
        # delete: ai_notifications / ai_recommendation_updates
        # hold foreign keys to these rows, so a DELETE fails
        # and the refresh silently never happens.
        # ----------------------------------------------------

        self.expire_pending_recommendations(
            student_profile_id
        )

        # ----------------------------------------------------
        # 8. Save recommendations
        # ----------------------------------------------------

        saved = []

        for item in recommendations:

            recommendation = (
                AIRecommendation(
                    student_profile_id=(
                        student_profile_id
                    ),

                    recommendation_type=(
                        AIRecommendationType.COURSE
                    ),

                    course_id=(
                        item["course_id"]
                    ),

                    title=(
                        item["title"]
                    ),

                    reason=(
                        item["reason"]
                    ),

                    priority=(
                        item["priority"]
                    ),

                    status=(
                        AIRecommendationStatus.PENDING
                    ),

                    generation_source=(
                        AIGenerationSource.AI
                    ),

                    generated_at=(
                        datetime.utcnow()
                    ),
                )
            )

            self.db.add(
                recommendation
            )

            saved.append(
                recommendation
            )

        # ----------------------------------------------------
        # 9. Commit
        # ----------------------------------------------------

        self.db.commit()

        # ----------------------------------------------------
        # 10. Refresh
        # ----------------------------------------------------

        for recommendation in saved:

            self.db.refresh(
                recommendation
            )

        # ----------------------------------------------------
        # 11. Return clean response
        # ----------------------------------------------------

        recommendation_map = {
            item["course_id"]: item
            for item in recommendations
        }

        return [
            {
                "id": str(
                    recommendation.id
                ),

                "course_id": str(
                    recommendation.course_id
                ),

                "title": (
                    recommendation.title
                ),

                "reason": (
                    recommendation.reason
                ),

                "priority": (
                    recommendation.priority
                ),

                "level":next(
                    item["level"]
                    for item in recommendations
                    if item["course_id"]
                    == str(recommendation.course_id)
                ),

                "minutes": next(
                    item["minutes"]
                    for item in recommendations
                    if item["course_id"] == str(recommendation.course_id)
                ),

                "status": (
                    recommendation.status.value
                ),

                "generation_source": (
                    recommendation
                    .generation_source.value
                ),

                "generated_at": (
                    recommendation.generated_at
                ),
            }
            for recommendation in saved
        ]
