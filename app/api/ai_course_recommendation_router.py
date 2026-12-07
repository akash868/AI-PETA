import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.enums import (
    AIRecommendationStatus,
    AIRecommendationType,
)
from app.models.ai_recommendation_model import AIRecommendation
from app.models.course_model import Course
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.services.ai.course_recommendation_service import (
    CourseRecommendationService,
)
from app.services.course_purchase_service import (
    CoursePurchaseError,
    _get_course_price,
)

logger = logging.getLogger(__name__)


class CourseRecommendation(BaseModel):
    id: str
    course_id: Optional[str]
    title: str
    reason: str
    priority: int
    status: str
    level: str
    total_duration_seconds: int
    price: Optional[float] = None
    thumbnail_url: Optional[str] = None
    generation_source: str
    generated_at: datetime


class CourseRecommendationListResponse(BaseModel):
    message: str
    student_profile_id: str
    count: int
    recommendations: List[CourseRecommendation]


router = APIRouter(
    prefix="/ai/course-recommendations",
    tags=["AI Course Recommendations"],
)


def get_student_profile(
    db: Session,
    current_user: User,
) -> StudentProfile:
    student_profile = db.scalar(
        select(StudentProfile).where(
            StudentProfile.user_id == current_user.id
        )
    )

    if not student_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return student_profile


def get_course_metadata(
    db: Session,
    course_id: str | None,
) -> tuple[str, int, float | None, str | None]:
    if not course_id:
        return "UNKNOWN", 0, None, None

    course = db.get(Course, course_id)

    if not course:
        return "UNKNOWN", 0, None, None

    total_duration_seconds = sum(
        lesson.duration_seconds or 0
        for module in course.modules
        for lesson in module.lessons
    )

    try:
        price = float(_get_course_price(course))
    except CoursePurchaseError:
        price = None

    return (
        course.difficulty_level.value,
        total_duration_seconds,
        price,
        course.thumbnail_url,
    )


def is_recommendation_stale(
    db: Session,
    student_profile_id: str,
    recommendations: list[AIRecommendation],
) -> bool:
    # Stale unless the list is exactly the published, purchasable
    # courses the student is not enrolled in: a course was published,
    # unpublished, purchased or enrolled in since generation.
    if not recommendations:
        return True

    recommended_course_ids = {
        str(recommendation.course_id)
        for recommendation in recommendations
        if recommendation.course_id
    }

    eligible_course_ids = CourseRecommendationService(
        db=db
    ).get_eligible_course_ids(student_profile_id)

    return recommended_course_ids != eligible_course_ids


def format_recommendation(
    db: Session,
    recommendation: AIRecommendation,
) -> dict:
    course_id = (
        str(recommendation.course_id)
        if recommendation.course_id
        else None
    )

    level, total_duration_seconds, price, thumbnail_url = get_course_metadata(
        db,
        course_id,
    )

    return {
        "id": str(recommendation.id),
        "course_id": course_id,
        "title": recommendation.title,
        "reason": recommendation.reason or "",
        "priority": recommendation.priority,
        "status": (
            recommendation.status.value
            if recommendation.status
            else "PENDING"
        ),
        "level": level,
        "total_duration_seconds": total_duration_seconds,
        "price": price,
        "thumbnail_url": thumbnail_url,
        "generation_source": (
            recommendation.generation_source.value
            if recommendation.generation_source
            else "AI"
        ),
        "generated_at": recommendation.generated_at,
    }


def format_generated_recommendation(
    db: Session,
    recommendation: dict,
) -> dict:
    course_id = recommendation.get("course_id")

    level, total_duration_seconds, price, thumbnail_url = get_course_metadata(
        db,
        str(course_id) if course_id else None,
    )

    return {
        "id": str(recommendation["id"]),
        "course_id": str(course_id) if course_id else None,
        "title": recommendation["title"],
        "reason": recommendation.get("reason") or "",
        "priority": recommendation["priority"],
        "status": recommendation["status"],
        "level": level,
        "total_duration_seconds": total_duration_seconds,
        "price": price,
        "thumbnail_url": thumbnail_url,
        "generation_source": recommendation["generation_source"],
        "generated_at": recommendation["generated_at"],
    }


@router.post(
    "/generate",
    response_model=CourseRecommendationListResponse,
    status_code=status.HTTP_200_OK,
)
def generate_course_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    student_profile = get_student_profile(
        db=db,
        current_user=current_user,
    )

    student_profile_id = str(student_profile.id)

    try:
        service = CourseRecommendationService(db=db)

        generated_recommendations = service.generate_recommendations(
            student_profile_id=student_profile_id
        )

        recommendations = [
            format_generated_recommendation(db, recommendation)
            for recommendation in generated_recommendations
        ]

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    except Exception as exc:
        logger.exception(
            "Course recommendation generation failed "
            "for student_profile_id=%s",
            student_profile_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Failed to generate AI course "
                f"recommendations: {str(exc)}"
            ),
        )

    return {
        "message": "AI course recommendations generated successfully.",
        "student_profile_id": student_profile_id,
        "count": len(recommendations),
        "recommendations": recommendations,
    }


@router.get(
    "",
    response_model=CourseRecommendationListResponse,
    status_code=status.HTTP_200_OK,
)
def get_course_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    student_profile = get_student_profile(
        db=db,
        current_user=current_user,
    )

    recommendations = db.scalars(
        select(AIRecommendation)
        .where(
            AIRecommendation.student_profile_id == student_profile.id,
            AIRecommendation.recommendation_type
            == AIRecommendationType.COURSE,
            AIRecommendation.status == AIRecommendationStatus.PENDING,
        )
        .order_by(
            AIRecommendation.priority.asc(),
            AIRecommendation.generated_at.desc(),
        )
    ).all()

    if recommendations and is_recommendation_stale(
        db,
        str(student_profile.id),
        list(recommendations),
    ):
        try:
            CourseRecommendationService(
                db=db
            ).generate_recommendations(
                student_profile_id=str(student_profile.id)
            )
        except Exception:
            db.rollback()
            logger.exception(
                "Refreshing stale course recommendations failed "
                "for student_profile_id=%s",
                student_profile.id,
            )

        recommendations = db.scalars(
            select(AIRecommendation)
            .where(
                AIRecommendation.student_profile_id == student_profile.id,
                AIRecommendation.recommendation_type
                == AIRecommendationType.COURSE,
                AIRecommendation.status == AIRecommendationStatus.PENDING,
            )
            .order_by(
                AIRecommendation.priority.asc(),
                AIRecommendation.generated_at.desc(),
            )
        ).all()

    result = [
        format_recommendation(db, recommendation)
        for recommendation in recommendations
    ]

    return {
        "message": "Course recommendations fetched successfully.",
        "student_profile_id": str(student_profile.id),
        "count": len(result),
        "recommendations": result,
    }


@router.get(
    "/{recommendation_id}",
    status_code=status.HTTP_200_OK,
)
def get_course_recommendation(
    recommendation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    student_profile = get_student_profile(
        db=db,
        current_user=current_user,
    )

    recommendation = db.scalar(
        select(AIRecommendation).where(
            AIRecommendation.id == recommendation_id,
            AIRecommendation.student_profile_id == student_profile.id,
            AIRecommendation.recommendation_type
            == AIRecommendationType.COURSE,
        )
    )

    if not recommendation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course recommendation not found.",
        )

    return {
        "student_profile_id": str(recommendation.student_profile_id),
        **format_recommendation(db, recommendation),
    }