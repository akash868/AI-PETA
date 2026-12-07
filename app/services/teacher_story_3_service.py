from app.schemas.teacher_profile_schema import TeacherModuleRequest,TeacherModuleUpdate,TeacherLessonRequest,TeacherLessonUpdate
from app.models.user_model import User
from sqlalchemy.orm import Session
from app.repository.teacher_profile_repository import (get_teacher_profile_by_user_id,
                                                       get_course_by_id,is_module_name_exist,
                                                       lesson_title_exists,
                                                       module_exist,module_belongs_teacher,lesson_found,get_last_lesson,get_all_lessons,
                                                       module_lesson_exist,course_exist,get_course_modules,get_last_module,reorder_lessons_after_delete,reorder_modules_after_delete)
from fastapi import HTTPException
from starlette import status
from app.models.coursemodule_model import CourseModule
from app.models.lesson_model import Lesson


def get_lessons_by_display_order(module_id:str,db:Session):
    return db.query(Lesson).filter(Lesson.module_id == module_id).order_by(Lesson.display_order.asc()).all()


def create_module_teacher_admin(create_module:TeacherModuleRequest,
                  current_user:User,
                  db:Session):
    try:

        course = get_course_by_id(create_module.course_id,db)
        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course not found.")
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        print(current_user.id)
        print(current_user.role.name)
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to create modules.")
        module_exist = is_module_name_exist(create_module.module_name.strip(),course.id,db)
        if module_exist:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Module name already exists.")
        # for module in course.modules:
        #     if module.display_order == create_module.display_order:
        #         raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Please choose a different display order.")
        last_module = get_last_module(course.id,db)
        display_order = 1
        if last_module:
            display_order = last_module.display_order+1
        module = CourseModule(
            course_id = course.id,
            module_name = create_module.module_name,
            description = create_module.description,
            display_order = display_order
        )
        db.add(module)
        db.commit()
        db.refresh(module)
        return module
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

def update_module_teacher_admin(module_id:str,update_module:TeacherModuleUpdate,
                          current_user:User,
                          db:Session):
    try:
        module = module_exist(module_id,db)
        if not module:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Module not found.")
        course = get_course_by_id(module.course_id, db)
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        print(current_user.id)
        print(current_user.role.name)
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to update modules.")
        
        if update_module.module_name is not None:
            existing_module = is_module_name_exist(update_module.module_name,module.course_id,db) # if the module name exists and id different(not the current module id which we given)
            if existing_module and existing_module.id != module.id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Module name already exists.")
            module.module_name=update_module.module_name
        if update_module.description is not None:
            module.description = update_module.description
        db.commit()
        db.refresh(module)
        return module
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise



def delete_module_teacher_admin(module_id:str,current_user:User,db:Session):
    try:
    
        module = module_exist(module_id,db)
        if not module:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Module not found.")
        course = get_course_by_id(module.course_id, db)
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to delete modules.")
        # lesson = lesson_found(module.id,db)
        # if lesson:
        #     raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Please delete the lessons in this module first.")
        deleted_order = module.display_order
        db.delete(module)
        db.flush()
        reorder_modules_after_delete(course.id,deleted_order,db,)

        db.commit()
        return {"message": "Module deleted successfully."}

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

def create_lesson_teacher_admin(module_id:str,
                          create_lesson:TeacherLessonRequest,
                          current_user:User,db:Session):
    try:
        module = module_exist(module_id,db)
        if not module:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Module not found.")
        course = get_course_by_id(module.course_id, db)
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to create lessons.")
        lesson_existing = lesson_title_exists(module.id,create_lesson.lesson_title,db)
        if lesson_existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="Lesson title already exists in this module.")
        last_lesson= get_last_lesson(module_id,db)
        display_order = 1
        if last_lesson:
            display_order = last_lesson.display_order + 1
        lesson = Lesson(
            module_id=module.id,
            lesson_title=create_lesson.lesson_title,
            lesson_description=create_lesson.lesson_description,
            lesson_type=create_lesson.lesson_type,
            # duration_minutes=0,
            display_order=display_order,
            is_preview=create_lesson.is_preview)
        db.add(lesson)
        db.commit()
        db.refresh(lesson)

        return lesson
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

def update_lesson_teacher_admin(module_id:str,lesson_order:TeacherLessonUpdate,
                          current_user:User,db:Session):
    try:
        module = module_exist(module_id,db)
        if not module:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Module not found.")
        course = get_course_by_id(module.course_id, db)
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to update lessons.")
        lessons = get_all_lessons(module.id,db)
        if not lessons:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="No lessons found in this module.")
        if len(set(lesson_order.lesson_ids)) != len(lesson_order.lesson_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate lesson IDs are not allowed.")
        if len(lesson_order.lesson_ids) != len(lessons):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="All lesson IDs must be provided.")
        lesson_ids_db = {lesson.id for lesson in lessons}
        for lesson_id in lesson_order.lesson_ids:
            if lesson_id not in lesson_ids_db:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Lesson {lesson_id} does not belong to this module."
                )
        lesson_map = {lesson.id: lesson for lesson in lessons}
        for index, lesson_id in enumerate(lesson_order.lesson_ids, start=1):
            lesson_map[lesson_id].display_order = index
        db.commit()
        return get_lessons_by_display_order(module.id,db)
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise
        
def delete_lesson_teacher_admin(module_id:str,lesson_id:str,
                          current_user:User,db:Session):
    try:
        module = module_exist(module_id,db)
        if not module:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Module not found.")
        course = get_course_by_id(module.course_id, db)
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to delete lessons.")
        lesson = module_lesson_exist(module.id,lesson_id,db)
        if not lesson:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found in this module.")
        deleted_order = lesson.display_order
        db.delete(lesson)
        db.flush()
        reorder_lessons_after_delete(module.id,deleted_order,db,)
        db.commit()
        return { "message": "Lesson deleted successfully."}
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise
        

    

def get_all_curriculum(course_id:str,current_user:User,
                          db:Session):
    try:
        course = course_exist(course_id,db)
        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Course not found.")
        if not course.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Course is inactive.")
        if current_user.role.name == "admin":
            if course.created_by != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        elif current_user.role.name == "teacher":
            teacher_profile = get_teacher_profile_by_user_id(db,current_user.id)
            if not teacher_profile:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Your teacher account is not verified yet.")
            if course.instructor_teacher_profile_id != teacher_profile.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not the owner of this course.")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not allowed to view this curriculum.")
        modules = get_course_modules(course.id, db)
        if not modules:
            return {
                "course_id": course.id,
                "course_title": course.title,
                "modules": []
            }
        module_response = []
        for module in modules:
            lessons = get_all_lessons(module.id, db)
            module_response.append(
                {
                "id": module.id,
                "module_name": module.module_name,
                "description": module.description,
                "display_order": module.display_order,
                "lessons": lessons
                    })
        return {
        "course_id": course.id,
        "course_title": course.title,
        "course_description":course.description,
        "modules": module_response}
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise


    
    
        

    
    
    
    

    
        


    
    

    