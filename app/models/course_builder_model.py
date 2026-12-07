from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Boolean,
    ForeignKey,
    DateTime,
    Enum,
    DECIMAL,
)
from sqlalchemy.orm import relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import (
    CourseBuilderStatus,
    CourseFormat,
    VideoResolution,
    CourseLevel,
    PricingType,
)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.models.course_category_model import CourseCategory
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

class CourseBuilder(Base, BaseModel):
    __tablename__ = "course_builders"

    # ==========================================================
    # Teacher
    # ==========================================================

    teacher_profile_id = Column(
    String(36),
    ForeignKey(
        "teacher_profiles.id",
        ondelete="CASCADE",
    ),
    nullable=False,
    index=True,
    )

    course_id = Column(
    String(36),
    ForeignKey(
        "courses.id",
        ondelete="SET NULL",
    ),
    nullable=True,
    unique=True,
    index=True,
    )

    # ==========================================================
    # Landing Page
    # ==========================================================

    course_title = Column(String(200), nullable=True)

    course_subtitle = Column(String(300), nullable=True)

    course_description = Column(Text, nullable=True)

    language = Column(String(50), nullable=True)

    level = Column(
        Enum(CourseLevel),
        nullable=True,
    )

    category_id: Mapped[str] = mapped_column(
    ForeignKey("course_categories.id"),
    nullable=True,
    index=True,
    )

    thumbnail_url = Column(String(500), nullable=True)

    # ==========================================================
    # Course Structure
    # ==========================================================

    course_outline = Column(Text, nullable=True)

    course_format = Column(
        Enum(CourseFormat),
        nullable=True,
    )

    estimated_duration = Column(String(50), nullable=True)

    #planned_sections = Column(Integer, default=0)
    planned_sections = Column(String(20),nullable=True,)

    # ==========================================================
    # Film & Edit
    # ==========================================================

    intro_video_url = Column(String(500), nullable=True)

    raw_footage_url = Column(String(500), nullable=True)

    video_resolution = Column(
        Enum(VideoResolution),
        nullable=True,
    )

    # ==========================================================
    # Captions
    # ==========================================================

    caption_file_url = Column(String(500), nullable=True)

    caption_language = Column(String(50), nullable=True)

    auto_generate_caption = Column(
        Boolean,
        default=False,
    )

    # ==========================================================
    # Accessibility
    # ==========================================================

    audio_description = Column(
        Boolean,
        default=False,
    )

    keyboard_navigation = Column(
        Boolean,
        default=False,
    )

    high_contrast = Column(
        Boolean,
        default=False,
    )

    image_alt_text_guidelines = Column(
        Text,
        nullable=True,
    )

    # ==========================================================
    # Pricing
    # ==========================================================

    pricing_type = Column(
        Enum(PricingType),
        nullable=True,
    )

    custom_price = Column(
        DECIMAL(10, 2),
        nullable=True,
    )

    free_preview = Column(
        Boolean,
        default=False,
    )

    # ==========================================================
    # Promotions
    # ==========================================================

    coupon_code = Column(
        String(100),
        nullable=True,
    )

    discount_percentage = Column(
        Integer,
        nullable=True,
    )

    expiry_date = Column(
        DateTime,
        nullable=True,
    )

    affiliate_link = Column(
        String(500),
        nullable=True,
    )

    # ==========================================================
    # Course Messages
    # ==========================================================

    welcome_message = Column(
        Text,
        nullable=True,
    )

    completion_message = Column(
        Text,
        nullable=True,
    )

    # ==========================================================
    # Workflow
    # ==========================================================

    progress_percentage = Column(
        Integer,
        default=0,
    )

    current_step = Column(
        String(100),
        nullable=True,
    )

    status = Column(
        Enum(CourseBuilderStatus),
        default=CourseBuilderStatus.DRAFT,
        nullable=False,
    )

    is_submitted = Column(
        Boolean,
        default=False,
    )

    is_published = Column(
        Boolean,
        default=False,
    )

    submitted_at = Column(
        DateTime,
        nullable=True,
    )

    published_at = Column(
        DateTime,
        nullable=True,
    )

    # ==========================================================
    # Relationships
    # ==========================================================

    teacher_profile = relationship(
    "TeacherProfile",
    back_populates="course_builders",
    )

    learning_items = relationship(
        "CourseBuilderLearningItem",
        back_populates="course_builder",
        cascade="all, delete-orphan",
    )

    sections = relationship(
        "CourseBuilderSection",
        back_populates="course_builder",
        cascade="all, delete-orphan",
    )

    production_course = relationship(
    "Course",
    back_populates="course_builder",
    )

    step_progress_records = relationship(
    "CourseBuilderStepProgress",
    back_populates="course_builder",
    cascade="all, delete-orphan",
    )
    
    category: Mapped["CourseCategory"] = relationship(
    "CourseCategory",
    back_populates="course_builders",
    )