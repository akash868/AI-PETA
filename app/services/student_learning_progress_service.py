from datetime import date, timedelta
 
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
 
from app.models.user_model import User
 
from app.repository.student_profile_repository import (
    get_student_profile_by_user_id,
)
 
from app.repository.student_learning_progress_repository import (
    get_student_overall_progress,
    get_student_total_learning_time,
    get_student_activity_dates,
)
 
from app.schemas.learning_path_schema import (
    StudentLearningProgressResponse,
)
 
 
class StudentLearningProgressService:
 
    def get_my_learning_progress(
        self,
        current_user: User,
        db: Session,
    ):
 
        student_profile = (
            get_student_profile_by_user_id(
                db,
                current_user.id,
            )
        )
 
        if not student_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student profile not found.",
            )
 
        
        progress = get_student_overall_progress(
            db,
            student_profile.id,
        )
 
        completed_lessons = (
            progress.completed_lessons or 0
        )
 
        total_lessons = (
            progress.total_lessons or 0
        )
 
        overall_progress = (
            round(
                (
                    completed_lessons
                    / total_lessons
                ) * 100
            )
            if total_lessons > 0
            else 0
        )
 
        
        total_seconds = (
            get_student_total_learning_time(
                db,
                student_profile.id,
            )
        )
 
        total_learning_time = (
            self._format_learning_time(
                total_seconds
            )
        )
 
    
        activity_dates = (
            get_student_activity_dates(
                db,
                student_profile.id,
            )
        )
 
        learning_streak = (
            self._calculate_learning_streak(
                activity_dates
            )
        )
 
        return StudentLearningProgressResponse(
            overall_progress=overall_progress,
            # ponytail: skill gap is not modelled yet, so this stays 0 rather
            # than inventing a number. Wire it up when the skill-gap service lands.
            skill_gap=0,
            total_learning_time=total_learning_time,
            learning_streak=learning_streak,
            completed_lessons=completed_lessons,
            total_lessons=total_lessons,
        )
 
    @staticmethod
    def _format_learning_time(
        total_seconds: int,
    ) -> str:
 
        total_seconds = max(0, total_seconds or 0)
        hours = total_seconds // 3600
        remaining_minutes = (total_seconds % 3600) // 60
        remaining_seconds = total_seconds % 60
 
        parts = []
 
        if hours > 0:
            parts.append(f"{hours} Hrs")
 
        if remaining_minutes > 0:
            parts.append(f"{remaining_minutes} Min")
 
        if remaining_seconds > 0 or not parts:
            parts.append(f"{remaining_seconds} Sec")

        return " ".join(parts)
 
    @staticmethod
    def _calculate_learning_streak(
        activity_dates: set[date],
    ) -> int:
 
        if not activity_dates:
            return 0
 
        today = date.today()
        yesterday = today - timedelta(days=1)
 
        if (
            today not in activity_dates
            and yesterday not in activity_dates
        ):
            return 0
 
        current_date = (
            today
            if today in activity_dates
            else yesterday
        )
 
        streak = 0
 
        while current_date in activity_dates:
            streak += 1
            current_date -= timedelta(days=1)
 
        return streak
 
