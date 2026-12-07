from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status
from app.models.course_model import Course
from app.models.course_visibility_model import (
    CourseVisibility,
    CourseVisibilityType,
)
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
)
from app.models.student_profile_model import StudentProfile

from app.schemas.course_visibility_schema import (
    UpdateCourseVisibilitySchema,
    CourseVisibilityResponseSchema,
    AssignedStudentSchema,
)


def _has_student_course_assessment_table(db: Session) -> bool:
    try:
        return inspect(db.bind).has_table(
            StudentCourseAssessment.__tablename__
        )
    except SQLAlchemyError:
        return False


def _get_student_profile_ids_for_visibility(
    db: Session,
    payload: UpdateCourseVisibilitySchema,
) -> list[str]:
    if payload.visibility_type != CourseVisibilityType.ASSIGNED_ONLY:
        return []

    student_profile_ids = [
        student_id
        for student_id in payload.student_profile_ids
        if student_id
    ]

    if not student_profile_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please select at least one student.")

    valid_student_ids = {
        student.id
        for student in (
            db.query(StudentProfile.id)
            .filter(StudentProfile.id.in_(student_profile_ids))
            .all()
        )
    }

    invalid_student_ids = set(student_profile_ids) - valid_student_ids

    if invalid_student_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Invalid student profile IDs.",
                "invalid_student_profile_ids": list(invalid_student_ids),
            },
        )

    return student_profile_ids



def get_course_visibility(
        db: Session,
        course_id: str,
    ):

        course = (
            db.query(Course)
            .options(
                joinedload(Course.visibility),
            )
            .filter(Course.id == course_id)
            .first()
        )

        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

        assigned_students = []
        
        visibility = course.visibility

        if visibility is None:
            return CourseVisibilityResponseSchema(
                course_id=course.id,
                visibility_type=CourseVisibilityType.ASSIGNED_ONLY,
                assigned_students=[],
            )

        if (
            visibility.visibility_type == CourseVisibilityType.ASSIGNED_ONLY
            and _has_student_course_assessment_table(db)
        ):

            assigned_students = [
                AssignedStudentSchema(
                    id=assessment.student.id,
                    name=assessment.student.user.full_name,
                )
                for assessment in (
                    db.query(StudentCourseAssessment)
                    .options(
                        joinedload(StudentCourseAssessment.student)
                        .joinedload(StudentProfile.user)
                    )
                    .filter(StudentCourseAssessment.course_id == course.id)
                    .all()
                )
            ]

        return CourseVisibilityResponseSchema(
            course_id=course.id,
            visibility_type=course.visibility.visibility_type,
            assigned_students=assigned_students,
        )

def update_course_visibility(
        db: Session,
        course_id: str,
        current_user_id: str,
        payload: UpdateCourseVisibilitySchema,
    ):

        course = (
            db.query(Course)
            .options(joinedload(Course.visibility))
            .filter(Course.id == course_id)
            .first()
        )

        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

        student_profile_ids = _get_student_profile_ids_for_visibility(
            db,
            payload,
        )
        has_assignment_table = _has_student_course_assessment_table(db)

        if (
            payload.visibility_type == CourseVisibilityType.ASSIGNED_ONLY
            and not has_assignment_table
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Assigned-student visibility is unavailable because "
                    "the student course assignment table is missing."
                ),
            )

        visibility = course.visibility

        if visibility is None:

            visibility = CourseVisibility(
                course_id=course.id,
                visibility_type=payload.visibility_type,
            )

            db.add(visibility)

        else:

            visibility.visibility_type = payload.visibility_type

        if has_assignment_table:
            (
                db.query(StudentCourseAssessment)
                .filter(
                    StudentCourseAssessment.course_id == course.id
                )
                .delete(
                    synchronize_session=False
                )
            )

        if student_profile_ids and has_assignment_table:
            assessments = [
                StudentCourseAssessment(
                    student_profile_id=student_id,
                    course_id=course.id,
                    assigned_by=current_user_id,
                )
                for student_id in student_profile_ids
            ]
            db.bulk_save_objects(assessments)

        db.commit()

        return {
            "message": "Course visibility updated successfully."
        }
