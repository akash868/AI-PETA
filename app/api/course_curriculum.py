from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_active_teacher,get_current_user,required_role
from app.models.user_model import User
from app.schemas.teacher_profile_schema import (TeacherModuleRequest,
                                                TeacherModuleResponse,TeacherModuleUpdate,TeacherLessonRequest,TeacherLessonResponse,TeacherCurriculumResponse,
                                                TeacherLessonUpdate,TeacherLessonEditRequest)
from starlette import status
from app.core.database import get_db
from app.services.course_curriculum_service import (create_module_teacher_admin,update_module_teacher_admin,
                                                  delete_module_teacher_admin,create_lesson_teacher_admin,update_lesson_teacher_admin,delete_lesson_teacher_admin,
                                                  get_all_curriculum,update_lesson_details_teacher_admin)

router = APIRouter(tags=["Course Curriculum Management"])



@router.post("/create-module",status_code=status.HTTP_201_CREATED,response_model=TeacherModuleResponse, name="Create Module")
def create_teacher_admin_module(create_module:TeacherModuleRequest,
                  current_user:User=Depends(get_current_user),
                  db:Session=Depends(get_db)):
    return create_module_teacher_admin(create_module,current_user,db)

@router.patch("/update-module/{module_id}",status_code=status.HTTP_200_OK,response_model=TeacherModuleResponse, name="Update Module")
def update_teacher_admin_module(module_id:str,
                          update_module:TeacherModuleUpdate,
                          current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return update_module_teacher_admin(module_id,update_module,current_user,db)

@router.delete("/delete-module/{module_id}",status_code=status.HTTP_200_OK,name="Delete Module")
def delete_teacher_admin_module(module_id:str,
                          current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return delete_module_teacher_admin(module_id,current_user,db)

@router.post("/create-lesson/{module_id}",status_code=status.HTTP_201_CREATED,response_model=TeacherLessonResponse,name="Create Lesson")
def create_teacher_admin_lesson(module_id:str,create_lesson:TeacherLessonRequest,
                          current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return create_lesson_teacher_admin(module_id,create_lesson,current_user,db)

@router.patch("/modules/{module_id}/reorder",name="Reorder Lessons")
def update_teacher_admin_lesson(module_id:str,lesson_order:TeacherLessonUpdate,
                          current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return update_lesson_teacher_admin(module_id,lesson_order,current_user,db)
    
@router.delete("/modules/{module_id}/lessons/{lesson_id}",status_code=status.HTTP_200_OK,name="Delete Lesson")
def delete_teacher_admin_lesson(module_id:str,lesson_id:str,
                          current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return delete_lesson_teacher_admin(module_id,lesson_id,current_user,db)

@router.get("/courses/{course_id}/curriculum",status_code=status.HTTP_200_OK,response_model=TeacherCurriculumResponse,name="Get Curriculum")
def get_curriculum(course_id:str,current_user:User=Depends(get_current_user),
                          db:Session=Depends(get_db)):
    return get_all_curriculum(course_id,current_user,db)

@router.patch(
    "/modules/{module_id}/lessons/{lesson_id}",
    status_code=status.HTTP_200_OK,
    response_model=TeacherLessonResponse,
    name="Update Lesson"
)
def update_teacher_admin_lesson_details(
    module_id: str,
    lesson_id: str,
    lesson_data: TeacherLessonEditRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_lesson_details_teacher_admin(
        module_id,
        lesson_id,
        lesson_data,
        current_user,
        db,
    )