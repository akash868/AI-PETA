
from typing import Union

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette import status

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_student,
)
from app.models.user_model import User

from app.schemas.student_progress_schema import (
    RecommendedCourseResponse,
    StudentLearningProgressResponse,
    StudentCourseProgressResponse,
    StudentActivityResponse,
    StudentSkillGrowthResponse,
    AIRecommendedStepsResponse,
    StudentLearningHistoryResponse,
    AIRecommendedStepsResponse,
    ContinueLearningResponse,
    StudentCurriculumResponse,
    RecommendedTopicResponse
)
from app.services.student_progress_service import (
    StudentProgressService,
)
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/student/progress",tags=["Student Progress"],)
service = StudentProgressService()

@router.get("/overview",status_code=status.HTTP_200_OK,response_model=StudentLearningProgressResponse,name="Get My Learning Progress Overview",)
def get_my_learning_progress(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_my_learning_progress(current_user,db)

@router.get("/courses",status_code=status.HTTP_200_OK,response_model=StudentCourseProgressResponse,name="Get My Course Progress")
def get_my_course_progress(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_my_course_progress(current_user,db)

@router.get("/continue-learning",status_code=status.HTTP_200_OK,response_model=ContinueLearningResponse | None,name="Continue Learning")
def continue_learning(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_continue_learning(current_user,db)

@router.get("/curriculum/{course_id}",status_code=status.HTTP_200_OK,response_model=StudentCurriculumResponse,name="Get My Course Curriculum")
def get_my_curriculum(course_id: str,current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_my_curriculum(current_user,course_id,db)



@router.get(
    "/recommended-course/{course_id}",
)
def get_recommended_course_details(
    course_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):

    return service.get_recommended_course_details(
        course_id=course_id,
        current_user=current_user,
        db=db,
    )

@router.get(
    "/recommended/{type}/{id}",
    status_code=status.HTTP_200_OK,
        response_model=Union[
        RecommendedTopicResponse,
        RecommendedCourseResponse,
    ],
    name="Get Recommended Topic Details",
)
def get_recommended_topic_details(
    id: str,
    type: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return service.get_recommended_topic_details(
        current_user,
        id,
        type,
        db,
    )

@router.get("/activity",status_code=status.HTTP_200_OK,response_model=StudentActivityResponse,name="Get My Learning Activity",)
def get_my_activity(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_my_activity(current_user,db)



@router.get(
    "/skill-growth",
    status_code=status.HTTP_200_OK,
    response_model=StudentSkillGrowthResponse,
    name="Get My Skill Growth",
)
def get_my_skill_growth(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return service.get_my_skill_growth(
        current_user,
        db,
    )

@router.get(
    "/ai-recommended-steps",
    status_code=status.HTTP_200_OK,
    response_model=AIRecommendedStepsResponse,
    name="Get My AI Recommended Next Steps",
)
def get_my_ai_recommended_steps(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return service.get_my_ai_recommended_steps(
        current_user,
        db,
    )

@router.patch(
    "/ai-recommended-steps/{recommendation_id}/complete",
    status_code=status.HTTP_200_OK,
    name="Complete My AI Recommended Next Step",
)
def complete_my_ai_recommended_step(
    recommendation_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return service.complete_ai_recommended_step(
        recommendation_id,
        current_user,
        db,
    )


@router.get(
    "/learning-history",
    status_code=status.HTTP_200_OK,
    response_model=StudentLearningHistoryResponse,
    name="Get My Learning History",
)
def get_my_learning_history(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return service.get_my_learning_history(
        current_user,
        db,
    )

@router.get(
    "/learning-history/download",
    name="Download My Learning History",
)
def download_my_learning_history(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    csv_file = service.download_my_learning_history(
        current_user,
        db,
    )

    return StreamingResponse(
        csv_file,
        media_type="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=learning_history.csv"
        },
    )