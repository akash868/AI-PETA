from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import (
    String,
    Boolean,
    Integer,
    DateTime,
    Enum,
    ForeignKey,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
 
from app.core.database import Base
from app.core.base_model import BaseModel
from app.core.enums import SecurityQuestion
if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.file_attachment_model import FileAttachment
    from app.models.address_model import Address
    from app.models.ai_notification_model import AINotification
 
 
class User(Base, BaseModel):
    __tablename__ = "users"
 
    __table_args__ = (
        UniqueConstraint("country_id", "phone_number", name="uq_user_country_phone"),
        Index("ix_user_country_phone", "country_id", "phone_number"),
    )
 
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
 
    email: Mapped[str | None] = mapped_column(
        String(255), unique=True, index=True, nullable=True
    )
    
    reference_email: Mapped[str | None] = mapped_column(
        String(255), unique=True, index=True, nullable=True
    ) 
 
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    
    reference_phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
 
    country_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("countries.id"), nullable=True, index=True
    )
 
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
 
    role_id: Mapped[str | None] = mapped_column(
        ForeignKey("roles.id"),
        nullable=True
    )
     
    security_question: Mapped[SecurityQuestion] = mapped_column(
        Enum(SecurityQuestion), nullable=True
    )
 
    security_answer_hash: Mapped[str] = mapped_column(String(255), nullable=True)
 
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
 
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
 
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    
    agree_to_terms: Mapped[bool] = mapped_column(Boolean, default=False)
    
    profile_image_url: Mapped[str | None] = mapped_column(
    String(500),
    nullable=True
    )

    preferred_language: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    email_notifications: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    sms_notifications: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )  

    registration_number: Mapped[str | None] = mapped_column(
        String(30),
        unique=True,
        nullable=True,
        index=True
    )
    
    profile_completed: Mapped[bool] = mapped_column(Boolean, default=False)
 
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
 
    blocked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
 
    otps = relationship(
        "OTPVerification", back_populates="user", cascade="all, delete-orphan"
    )

    password_history = relationship(
        "PasswordHistory", back_populates="user", cascade="all, delete-orphan"
    )
 
    sessions = relationship(
        "UserSession", back_populates="user", cascade="all, delete-orphan"
    )
 
    student_profile = relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
 
    teacher_profile = relationship(
        "TeacherProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
 
    parent_profile = relationship(
        "ParentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
 

    country = relationship("Country", back_populates="users")
    

    refresh_tokens = relationship(
    "RefreshToken",
    back_populates="user",
    cascade="all, delete-orphan"
    )
    
    role = relationship(
    "Role",
    back_populates="users"
    )
    
    user_permissions = relationship(
    "UserPermission",
    back_populates="user",
    cascade="all, delete-orphan"
    )
    
    created_courses: Mapped[list["Course"]] = relationship(
    "Course",
    foreign_keys="Course.created_by",
    back_populates="creator",
    )
    
    course_assessments = relationship(
    "StudentCourseAssessment",
    foreign_keys="StudentCourseAssessment.assigned_by",
    back_populates="assigned_user",
    cascade="all, delete-orphan"
    )

    uploaded_file_attachments: Mapped[list["FileAttachment"]] = relationship(
        "FileAttachment",
        back_populates="uploader",
    )

    addresses: Mapped[list["Address"]] = relationship(
    "Address",
    back_populates="user",
    cascade="all, delete-orphan",
    )

    notifications: Mapped[list["AINotification"]] = relationship(
    "AINotification",
    back_populates="user",
    passive_deletes=True,
    )
