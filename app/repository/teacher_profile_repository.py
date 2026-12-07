from sqlalchemy.orm import Session
from app.models.course_progress_model import CourseProgress
from app.models.subject_model import Subject
from app.models.course_model import Course
from app.models.teacher_profile_model import TeacherProfile
from app.models.teacher_subject_model import TeacherSubject
from app.models.coursemodule_model import CourseModule
from app.models.lesson_model import Lesson
from sqlalchemy import case, func, update
def get_teacher_profile_by_user_id(db: Session,user_id: str,) -> TeacherProfile | None:
    return (
        db.query(TeacherProfile)
        .filter(TeacherProfile.user_id == user_id)
        .first())

def replace_teacher_subjects(
    db: Session,
    teacher_profile_id: str,
    subject_ids: list[str],
):
    db.query(TeacherSubject).filter(
        TeacherSubject.teacher_profile_id == teacher_profile_id
    ).delete()

    for subject_id in subject_ids:
        db.add(
            TeacherSubject(
                teacher_profile_id=teacher_profile_id,
                subject_id=subject_id,
            )
        )

def get_subjects_by_ids(
    db: Session,
    subject_ids: list[str],
):
    return (
        db.query(Subject)
        .filter(
            Subject.id.in_(subject_ids)
        )
        .all()
    )

def get_course_by_id(course_id:str,db:Session):
    return ( db.query(Course).filter(Course.id==course_id).first()
    )


def is_module_name_exist(module_name:str,course_id:int,db:Session):
    return ( db.query(CourseModule).filter(CourseModule.course_id==course_id,CourseModule.module_name==module_name).first()
    )
    

def module_exist(module_id:str,db:Session):
    return ( db.query(CourseModule).filter(CourseModule.id==module_id).first()
    )
    

def module_belongs_teacher(course_id:str,teacher_profile_id:str,db:Session):
    return ( db.query(Course).filter(Course.id==course_id,Course.instructor_teacher_profile_id==teacher_profile_id).first()
    )
   
def lesson_found(module_id:str,db:Session):
    return ( db.query(Lesson).filter(Lesson.module_id==module_id).first()
    )


def get_last_module (course_id:str,db:Session):
    return (
        db.query(CourseModule).filter(CourseModule.course_id==course_id).order_by(CourseModule.display_order.desc()).first()
    )

def get_last_lesson(module_id: str, db: Session):
    return ( db.query(Lesson).filter(Lesson.module_id==module_id).order_by(Lesson.display_order.desc()).first()
    )
    

def lesson_title_exists(module_id:str,lesson_title:str,db:Session):
    return ( db.query(Lesson).filter(Lesson.lesson_title==lesson_title,Lesson.module_id==module_id).first()
    )
    

def get_all_lessons(module_id:str,db:Session):
    return (
        db.query(Lesson).filter(Lesson.module_id==module_id).order_by(Lesson.display_order).all()
        )
    
def module_lesson_exist(module_id:str,lesson_id:str,db:Session):
    return (
        db.query(Lesson).filter(Lesson.id==lesson_id,Lesson.module_id==module_id).first()
    )

def get_lessons_by_display_order(module_id:str,db:Session):
    return (
        db.query(Lesson).filter(Lesson.module_id==module_id).order_by(Lesson.display_order.asc()).all()
    )


def course_exist(course_id:str,db:Session):
    return (
        db.query(Course).filter(Course.id==course_id).first()
    )

def get_course_modules(course_id: str, db: Session):
    return (
        db.query(CourseModule)
        .filter(CourseModule.course_id == course_id)
        .order_by(CourseModule.display_order)
        .all())



def reorder_lessons_after_delete(module_id: str,deleted_order: int,db: Session,):
    (
        db.query(Lesson).filter(
            Lesson.module_id == module_id,
            Lesson.display_order > deleted_order,)
        .update(
            {Lesson.display_order:
            Lesson.display_order - 1},
            synchronize_session=False,))
    
def reorder_modules_after_delete(course_id: str,deleted_order: int,db: Session,):
    (db.query(CourseModule)
        .filter(
            CourseModule.course_id == course_id,
            CourseModule.display_order > deleted_order,)
        .update(
            {CourseModule.display_order:
            CourseModule.display_order - 1},
            synchronize_session=False,))


def get_teacher_dashboard_stats(
    db: Session,
    teacher_profile_id: str,
):
    return (
        db.query(
            func.count(
                func.distinct(Course.id),
            ).label("courses_created"),

            func.count(
                CourseProgress.id,
            ).label("total_students"),

            func.sum(
                case(
                    (
                        CourseProgress.progress_percentage >= 80,
                        1,
                    ),
                    else_=0,
                )
            ).label("students_above_80"),
        )
        .outerjoin(
            CourseProgress,
            CourseProgress.course_id == Course.id,
        )
        .filter(
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
            Course.is_active.is_(True),
        )
        .first()
    )    

