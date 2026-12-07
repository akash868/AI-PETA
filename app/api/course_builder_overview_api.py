from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.orm import selectinload
from app.core.enums import LearningItemType
# Change this import only if your dependency file is elsewhere.
from app.core.dependencies import get_current_active_teacher
from app.models.course_builder_model import CourseBuilder
from app.core.database import get_db
from app.models.user_model import User
from app.schemas.course_builder_overview_schema import (
    CourseBuilderOverviewResponse,GetCourseBuilderResponse,CourseLandingPageResponse,CourseStructureResponse,
    CourseFilmEditResponse,CourseCaptionsResponse,CourseAccessibilityResponse,CoursePricingResponse
    ,CoursePromotionsResponse,CourseMessagesResponse,CourseWorkflowResponse,IntendedLearnersResponse,
)
from app.services.course_builder_overview_service import (
    get_course_builder_overview_service,
)


router = APIRouter(
    prefix="/course-builders",
    tags=["Course Builder - Overview"],
)


@router.get(
    "/{course_builder_id}/overview",
    response_model=CourseBuilderOverviewResponse,
)
def get_course_builder_overview(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return get_course_builder_overview_service(
        db,
        current_teacher,
        course_builder_id,
    )

@router.get(
    "/{course_builder_id}",
    response_model=GetCourseBuilderResponse,
)
def get_course_details(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(get_current_active_teacher),
):
    course_builder = (
        db.query(CourseBuilder)
        .options(
            selectinload(CourseBuilder.learning_items)
        )
        .filter(
            CourseBuilder.id == course_builder_id,
        )
        .first()
    )

    if not course_builder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    return GetCourseBuilderResponse(
        course_landing_page=CourseLandingPageResponse(
            course_builder_id=course_builder.id,
            course_title=course_builder.course_title,
            course_subtitle=course_builder.course_subtitle,
            course_description=course_builder.course_description,
            language=course_builder.language,
            level=course_builder.level,
            category_id=course_builder.category_id,
            thumbnail_url=course_builder.thumbnail_url,
        ),

        course_structure=CourseStructureResponse(
            course_outline=course_builder.course_outline,
            course_format=course_builder.course_format,
            estimated_duration=course_builder.estimated_duration,
            planned_sections=course_builder.planned_sections,
        ),

        film_and_edit=CourseFilmEditResponse(
            intro_video_url=course_builder.intro_video_url,
            raw_footage_url=course_builder.raw_footage_url,
            video_resolution=course_builder.video_resolution,
        ),

        captions=CourseCaptionsResponse(
            caption_file_url=course_builder.caption_file_url,
            caption_language=course_builder.caption_language,
            auto_generate_caption=course_builder.auto_generate_caption,
        ),

        accessibility=CourseAccessibilityResponse(
            audio_description=course_builder.audio_description,
            keyboard_navigation=course_builder.keyboard_navigation,
            high_contrast=course_builder.high_contrast,
            image_alt_text_guidelines=course_builder.image_alt_text_guidelines,
        ),

        pricing=CoursePricingResponse(
            pricing_type=course_builder.pricing_type,
            custom_price=course_builder.custom_price,
            free_preview=course_builder.free_preview,
        ),

        promotions=CoursePromotionsResponse(
            coupon_code=course_builder.coupon_code,
            discount_percentage=course_builder.discount_percentage,
            expiry_date=course_builder.expiry_date,
            affiliate_link=course_builder.affiliate_link,
        ),

        course_messages=CourseMessagesResponse(
            welcome_message=course_builder.welcome_message,
            completion_message=course_builder.completion_message,
        ),
        intended_learners = IntendedLearnersResponse(
                objectives=[
                    item.content
                    for item in course_builder.learning_items
                    if item.item_type == LearningItemType.LEARNING_OBJECTIVE
                ],
                requirements=[
                    item.content
                    for item in course_builder.learning_items
                    if item.item_type == LearningItemType.PREREQUISITE
                ],
                audience=[
                    item.content
                    for item in course_builder.learning_items
                    if item.item_type == LearningItemType.LEARNING_OUTCOME
                ],
        ),
        workflow=CourseWorkflowResponse(
            progress_percentage=course_builder.progress_percentage,
            current_step=course_builder.current_step,
            status=course_builder.status,
            is_submitted=course_builder.is_submitted,
            is_published=course_builder.is_published,
            submitted_at=course_builder.submitted_at,
            published_at=course_builder.published_at,
        ),
    )