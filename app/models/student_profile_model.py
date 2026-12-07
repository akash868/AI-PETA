from typing import TYPE_CHECKING

from sqlalchemy import (
    String,
    ForeignKey,
    Text
)
# from sqlalchemy import UUID
from sqlalchemy.orm import relationship, Mapped, mapped_column

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.lesson_progress_model import LessonProgress
    from app.models.course_progress_model import CourseProgress
    from app.models.student_course_assessment_model import StudentCourseAssessment
    from app.models.ai_conversation_model import AIConversation
    from app.models.student_interest_subjects import StudentInterestSubject
    from app.models.learning_activity_model import LearningActivity
    from app.models.learning_path_model import LearningPath
    from app.models.skill_gap_analysis_model import SkillGapAnalysis
    from app.models.ai_recommendation_model import AIRecommendation
    from app.models.adaptive_learning_record_model import AdaptiveLearningRecord
    from app.models.ai_notification_model import AINotification
    from app.models.ai_recommendation_update_model import AIRecommendationUpdate
    from app.models.student_adaptive_profile_model import StudentAdaptiveProfile
    from app.models.student_video_upload_model import StudentVideoUpload
    from app.models.file_attachment_model import FileAttachment
    from app.models.assessment_submission_model import AssessmentSubmission
    from app.models.entitlement_model import Entitlement
    from app.models.order_model import Order
    from app.models.invoice_model import Invoice
    from app.models.live_class_participant_model import LiveClassParticipant
    from app.models.live_class_reminder_model import LiveClassReminder
    from app.models.student_report_model import StudentReport


class StudentProfile(Base, BaseModel):
    __tablename__ = "student_profiles"

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        unique=True,
        nullable=False,
    )

    grade: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    school_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    workplace: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    preferred_learning_style: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="student_profile",
    )
    
    course_assessments: Mapped[list["StudentCourseAssessment"]] = relationship(
    "StudentCourseAssessment",
    back_populates="student",
    cascade="all, delete-orphan",
    )

    lesson_progress: Mapped[list["LessonProgress"]] = relationship(
        "LessonProgress",
        back_populates="student",
        cascade="all, delete-orphan",
    )

    course_progress: Mapped[list["CourseProgress"]] = relationship(
        "CourseProgress",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    
    ai_conversations: Mapped[list["AIConversation"]] = relationship(
    "AIConversation",
    back_populates="student",
    cascade="all, delete-orphan",
    )

    interest_subjects: Mapped[list["StudentInterestSubject"]] = relationship(
    "StudentInterestSubject",
    back_populates="student",
    cascade="all, delete-orphan",
    )

    learning_activities: Mapped[list["LearningActivity"]] = relationship(
    "LearningActivity",
    back_populates="student_profile",
    )

    learning_paths: Mapped[list["LearningPath"]] = relationship(
    "LearningPath",
    back_populates="student_profile",
    cascade="all, delete-orphan",
    )

    skill_gap_analyses: Mapped[list["SkillGapAnalysis"]] = relationship(
    "SkillGapAnalysis",
    back_populates="student_profile",
    cascade="all, delete-orphan",
    )

    ai_recommendations: Mapped[list["AIRecommendation"]] = relationship(
    "AIRecommendation",
    back_populates="student_profile",
    )

    adaptive_learning_records: Mapped[
       list["AdaptiveLearningRecord"]
    ] = relationship(
    "AdaptiveLearningRecord",
    back_populates="student_profile",
    cascade="all, delete-orphan",
    )

    ai_recommendation_updates: Mapped[
        list["AIRecommendationUpdate"]
    ] = relationship(
        "AIRecommendationUpdate",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    ai_notifications: Mapped[
        list["AINotification"]
    ] = relationship(
        "AINotification",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    adaptive_profile: Mapped["StudentAdaptiveProfile | None"] = relationship(
        "StudentAdaptiveProfile",
        back_populates="student_profile",
        uselist=False,
        cascade="all, delete-orphan",
    )

    video_uploads: Mapped[list["StudentVideoUpload"]] = relationship(
        "StudentVideoUpload",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    file_attachments: Mapped[list["FileAttachment"]] = relationship(
        "FileAttachment",
        back_populates="student_profile",
    )

    assessment_submissions = relationship(
    "AssessmentSubmission",
    back_populates="student"
    )

    orders: Mapped[list["Order"]] = relationship(
        "Order",    
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    entitlements: Mapped[list["Entitlement"]] = relationship(
        "Entitlement",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    invoices: Mapped[list["Invoice"]] = relationship(
        "Invoice",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )

    live_class_participants: Mapped[list["LiveClassParticipant"]] = relationship(
    "LiveClassParticipant",
    back_populates="student_profile",
    cascade="all, delete-orphan",
    )

    live_class_reminders: Mapped[list["LiveClassReminder"]] = relationship(
    "LiveClassReminder",
    back_populates="student_profile",
    cascade="all, delete-orphan",
    )

    # Sprint 10 - Student Reports
    reports: Mapped[list["StudentReport"]] = relationship(
        "StudentReport",
        back_populates="student_profile",
        cascade="all, delete-orphan",
    )