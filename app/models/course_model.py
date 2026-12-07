from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base_model import BaseModel
from app.core.database import Base
if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.teacher_profile_model import TeacherProfile
    from app.models.subject_model import Subject
    from app.models.coursemodule_model import CourseModule
    from app.models.course_visibility_model import CourseVisibility
    from app.models.student_course_assessment_model import StudentCourseAssessment
    from app.models.course_progress_model import CourseProgress
    from app.models.course_subject_model import CourseSubject
    from app.models.course_category_model import CourseCategory
    from app.models.topic_model import Topic
    from app.models.ai_recommendation_model import AIRecommendation
    from app.models.file_attachment_model import FileAttachment
    from app.models.assessment_model import Assessment
    from app.models.entitlement_model import Entitlement
    from app.models.invoice_model import Invoice
    from app.models.order_model import Order
    from app.models.live_class_model import LiveClass


class CourseDifficulty(
    str,
    PyEnum
):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class CourseStatus(
    str,
    PyEnum
):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    UNPUBLISHED = "UNPUBLISHED"


class Course(
    Base,
    BaseModel
):
    __tablename__ = "courses"

    created_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    instructor_teacher_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_profiles.id"),
        nullable=True,
    )
    
    category_id: Mapped[str] = mapped_column(
    ForeignKey("course_categories.id"),
    nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    thumbnail_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    difficulty_level: Mapped[CourseDifficulty] = mapped_column(
        Enum(CourseDifficulty),
        nullable=False,
    )

    status: Mapped[CourseStatus] = mapped_column(
        Enum(CourseStatus),
        default=CourseStatus.DRAFT,
        nullable=False,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # Relationships

    creator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by],
        back_populates="created_courses",
    )

    instructor: Mapped["TeacherProfile"] = relationship(
        "TeacherProfile",
        foreign_keys=[instructor_teacher_profile_id],
        back_populates="courses",
    )
    
    course_subjects: Mapped[list["CourseSubject"]] = relationship(
    "CourseSubject",
    back_populates="course",
    cascade="all, delete-orphan",
    )

    modules: Mapped[list["CourseModule"]] = relationship(
        "CourseModule",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    visibility: Mapped["CourseVisibility"] = relationship(
        "CourseVisibility",
        back_populates="course",
        uselist=False,
        cascade="all, delete-orphan",
    )

    student_assessments: Mapped[list["StudentCourseAssessment"]] = relationship(
        "StudentCourseAssessment",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    course_progress: Mapped[list["CourseProgress"]] = relationship(
        "CourseProgress",
        back_populates="course",
        cascade="all, delete-orphan",
    )
    
    category: Mapped["CourseCategory"] = relationship(
    "CourseCategory",
    back_populates="courses",
    )

    course_builder = relationship(
    "CourseBuilder",
    back_populates="production_course",
    uselist=False,
    )

    topics: Mapped[list["Topic"]] = relationship(
    "Topic",
    back_populates="course",
    cascade="all, delete-orphan",
    order_by="Topic.display_order",
   )

    ai_recommendations: Mapped[list["AIRecommendation"]] = relationship(
    "AIRecommendation",
    back_populates="course",
    )

    file_attachments: Mapped[list["FileAttachment"]] = relationship(
        "FileAttachment",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    assessments = relationship(
        "Assessment",
        back_populates="course",
        cascade="all, delete-orphan"
    )

    entitlements: Mapped[list["Entitlement"]] = relationship(
        "Entitlement",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    invoices: Mapped[list["Invoice"]] = relationship(
        "Invoice",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    orders: Mapped[list["Order"]] = relationship(
        "Order",
        back_populates="course",
        cascade="all, delete-orphan",
    )

    assignments = relationship(
    "Assignment",
    back_populates="course",
    )

    live_classes: Mapped[list["LiveClass"]] = relationship(
    "LiveClass",
    back_populates="course",
    )