from fastapi import APIRouter, Depends
from starlette import status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher,get_current_user
from app.models.user_model import User
from app.services.teacher_class_student_service import TeacherClass
from app.schemas.teacher_class_student_schema import (
    AvailableStudentsResponse,AddStudentsRequest,
    AddStudentsResponse,TeacherGroupStudentsResponse)

router = APIRouter(prefix="/teacher",tags=["Teacher Groups"])
service = TeacherClass()

@router.get("/{group_id}/available-students",status_code=status.HTTP_200_OK,response_model=AvailableStudentsResponse)
def get_available_students(group_id: str,search:str|None=None,current_user: User = Depends(get_current_active_teacher),db: Session = Depends(get_db)):
    return service.get_available_students_list(group_id,search,current_user,db)

@router.post("/{group_id}/add-students", status_code=status.HTTP_201_CREATED,response_model=AddStudentsResponse)
def add_students_to_group(group_id: str,request: AddStudentsRequest,current_user: User = Depends(get_current_active_teacher),db: Session = Depends(get_db)):
    return service.add_students_to_group(group_id,request.student_profile_ids,current_user,db)

@router.get(
    "/{group_id}/students",
    status_code=status.HTTP_200_OK,
    response_model=TeacherGroupStudentsResponse
)
def get_teacher_group_students(
    group_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return service.get_teacher_group_students_service(
        db=db,
        group_id=group_id,
        current_user=current_user
    )