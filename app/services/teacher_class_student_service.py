from app.models.user_model import User

from app.repository.teacher_class_student_repository import (
    get_group_by_id,
    verify_course_owner,
    get_available_students_list,
    get_enrolled_student_profile_ids
)

from app.schemas.teacher_class_student_schema import (
    AvailableStudentResponse,
    AvailableStudentsResponse,
    AddStudentsResponse,
)
from datetime import datetime
from zoneinfo import ZoneInfo
from app.core.config import settings
from sqlalchemy.orm import Session
from fastapi import HTTPException,status
from starlette import status
from app.models.group_member_model import GroupMember
from app.models.assessment_model import Assessment
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.coursemodule_model import CourseModule
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.assignment_model import Assignment
from app.models.assignment_submission_model import AssignmentSubmission
from sqlalchemy import func, distinct
from app.models.group_model import Group
from app.models.group_member_model import GroupMember
from app.models.student_profile_model import StudentProfile
from app.services.content_url_service import resolve_secure_content_url

class TeacherClass:

    def get_available_students_list(self, group_id: str,search:str|None, current_user: User, db: Session):

        group = get_group_by_id(group_id, db)

        if not group:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

        if not group.course_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course not assigned to this Class")

        course = verify_course_owner(group.course_id, current_user, db)

        if not course:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not authorized to access this course")

        students = get_available_students_list(group_id,group.course_id,db,search)

        available_students = []

        for student_profile, user in students:
            available_students.append(
                AvailableStudentResponse(
                    student_profile_id=student_profile.id,
                    full_name=user.full_name,
                    email=user.email,
                    phone_number=user.phone_number,
                    profile_image_url=resolve_secure_content_url(user.profile_image_url),
                )
            )

        return AvailableStudentsResponse(
            group_id=group.id,
            group_name=group.name,
            total_available=len(available_students),
            students=available_students,
        )

    def add_students_to_group(self, group_id: str, student_profile_ids: list[str], current_user: User, db: Session):
        try:

            group = get_group_by_id(group_id, db)
            if not group:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

            if not group.course_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course not assigned to this Class")

            course = verify_course_owner(group.course_id, current_user, db)
            if not course:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not authorized to access this course")

            if not student_profile_ids:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select at least one student")

            # Remove duplicate student IDs
            student_profile_ids = list(dict.fromkeys(student_profile_ids))

            # Validate enrollment
            enrolled_students = get_enrolled_student_profile_ids(group.course_id, student_profile_ids, db)

            if len(enrolled_students) != len(student_profile_ids):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Some students are not enrolled in this course")

            added_student_ids = []

            for student_profile_id in student_profile_ids:

                existing_member = db.query(GroupMember).filter(
                    GroupMember.group_id == group_id,
                    GroupMember.student_profile_id == student_profile_id,
                ).first()

                if existing_member:
                    if existing_member.is_active:
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f"Student {student_profile_id} is already added to this group")
                    else:
                        existing_member.is_active = True
                        existing_member.joined_at=datetime.now(ZoneInfo(settings.APP_TIMEZONE)).replace(tzinfo=None)
                        added_student_ids.append(student_profile_id)
                else:
                    group_member = GroupMember(
                        group_id=group_id,
                        student_profile_id=student_profile_id,
                        joined_at=datetime.now(ZoneInfo(settings.APP_TIMEZONE)).replace(tzinfo=None),
                        is_active=True,
                    )
                    db.add(group_member)
                    added_student_ids.append(student_profile_id)

            db.commit()

            return AddStudentsResponse(
                group_id=group.id,
                message="Students added successfully",
                total_added=len(added_student_ids),
                student_profile_ids=added_student_ids,
            )
        except HTTPException:
            raise
        except Exception:
            db.rollback()
            raise
        
    def get_teacher_group_students_service(self,
        db,
        group_id: str,
        current_user
    ):
    
        # 1. Validate teacher profile
    
        teacher_profile = current_user.teacher_profile
    
        if not teacher_profile:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teacher profile not found"
            )
    
        # 2. Fetch group
    
        group = (
            db.query(Group)
            .filter(Group.id == group_id)
            .first()
        )
    
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found"
            )
    
        # 3. Validate course and teacher ownership
    
        if (
            not group.course
            or group.course.instructor_teacher_profile_id
            != teacher_profile.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this group"
            )
    
        course_id = group.course_id
    
        # 4. Fetch active group schedules
    
        schedules = [
            {
                "day_of_week": (
                    schedule.day_of_week.value
                    if hasattr(schedule.day_of_week, "value")
                    else str(schedule.day_of_week)
                ),
                "start_time": str(schedule.start_time),
                "end_time": str(schedule.end_time),
                "timezone": schedule.timezone
            }
            for schedule in group.schedules
            if schedule.is_active
        ]
    
        # 5. Fetch group members and student details
    
        members = (
            db.query(GroupMember, StudentProfile, User)
            .join(
                StudentProfile,
                GroupMember.student_profile_id == StudentProfile.id
            )
            .join(
                User,
                StudentProfile.user_id == User.id
            )
            .filter(
                GroupMember.group_id == group_id,
                GroupMember.is_active==True
            )
            .all()
        )
    
        # 6. Handle group with no students
    
        if not members:
            return {
                "group_id": str(group.id),
                "group_name": group.name,
                "course_name": group.course.title,
                "schedules": schedules,
                "enrolled_count": 0,
                "students": []
            }
    
        student_profile_ids = [
            student.id
            for member, student, user in members
        ]
    
        # 7. Calculate total published tests
    
        tests_total = (
            db.query(func.count(Assessment.id))
            .filter(
                Assessment.course_id == course_id,
                Assessment.status == "PUBLISHED"
            )
            .scalar()
            or 0
        )
    
        # 8. Calculate total lessons
    
        lessons_total = (
            db.query(func.count(Lesson.id))
            .join(
                CourseModule,
                Lesson.module_id == CourseModule.id
            )
            .filter(
                CourseModule.course_id == course_id
            )
            .scalar()
            or 0
        )
    
        # 9. Calculate total published assignments
    
        assignments_total = (
            db.query(func.count(Assignment.id))
            .filter(
                Assignment.course_id == course_id,
                Assignment.status == "PUBLISHED"
            )
            .scalar()
            or 0
        )
    
        # 10. Calculate completed tests per student
    
        tests_completed_rows = (
            db.query(
                AssessmentSubmission.student_profile_id,
                func.count(
                    distinct(AssessmentSubmission.assessment_id)
                )
            )
            .join(
                Assessment,
                AssessmentSubmission.assessment_id == Assessment.id
            )
            .filter(
                Assessment.course_id == course_id,
                AssessmentSubmission.student_profile_id.in_(
                    student_profile_ids
                ),
                AssessmentSubmission.status.in_([
                    "SUBMITTED",
                    "GRADED",
                    "AUTO_SUBMITTED"
                ])
            )
            .group_by(
                AssessmentSubmission.student_profile_id
            )
            .all()
        )
    
        tests_completed_map = {
            student_id: count
            for student_id, count in tests_completed_rows
        }
    
        # 11. Calculate completed lessons per student
    
        lessons_completed_rows = (
            db.query(
                LessonProgress.student_profile_id,
                func.count(LessonProgress.id)
            )
            .join(
                Lesson,
                LessonProgress.lesson_id == Lesson.id
            )
            .join(
                CourseModule,
                Lesson.module_id == CourseModule.id
            )
            .filter(
                CourseModule.course_id == course_id,
                LessonProgress.student_profile_id.in_(
                    student_profile_ids
                ),
                LessonProgress.is_completed.is_(True)
            )
            .group_by(
                LessonProgress.student_profile_id
            )
            .all()
        )
    
        lessons_completed_map = {
            student_id: count
            for student_id, count in lessons_completed_rows
        }
    
        # 12. Calculate completed assignments per student
    
        assignments_completed_rows = (
            db.query(
                AssignmentSubmission.student_profile_id,
                func.count(
                    distinct(AssignmentSubmission.assignment_id)
                )
            )
            .join(
                Assignment,
                AssignmentSubmission.assignment_id == Assignment.id
            )
            .filter(
                Assignment.course_id == course_id,
                AssignmentSubmission.student_profile_id.in_(
                    student_profile_ids
                ),
                AssignmentSubmission.status.in_([
                    "SUBMITTED",
                    "LATE",
                    "EVALUATED"
                ])
            )
            .group_by(
                AssignmentSubmission.student_profile_id
            )
            .all()
        )
    
        assignments_completed_map = {
            student_id: count
            for student_id, count in assignments_completed_rows
        }
    
        # 13. Build student response
    
        students = []
    
        for member, student, user in members:
    
            student_id = student.id
    
            # Determine primary contact information
            if user.email:
                contact_value = user.email
                contact_type = "EMAIL"
    
            elif user.phone_number:
                contact_value = user.phone_number
                contact_type = "PHONE"
    
            else:
                contact_value = None
                contact_type = None
    
            students.append({
                "student_id": str(student_id),
                "student_name": user.full_name,
                "email": user.email,
                "phone_number": user.phone_number,
    
                "contact_value": contact_value,
                "contact_type": contact_type,
    
                "profile_image_url": resolve_secure_content_url(user.profile_image_url),
    
                "tests_completed": tests_completed_map.get(
                    student_id, 0
                ),
                "tests_total": tests_total,
    
                "lessons_completed": lessons_completed_map.get(
                    student_id, 0
                ),
                "lessons_total": lessons_total,
    
                "assignments_completed": assignments_completed_map.get(
                    student_id, 0
                ),
                "assignments_total": assignments_total,
    
                "status": (
                    "ACTIVE"
                    # if member.is_active
                    # else "INACTIVE"
                )
            })
    
        # 14. Return final response
    
        return {
            "group_id": str(group.id),
            "group_name": group.name,
            "course_name": group.course.title,
            "schedules": schedules,
            "enrolled_count": len(students),
            "students": students
        }
