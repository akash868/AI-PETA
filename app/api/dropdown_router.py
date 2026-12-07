from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.country_model import Country
from app.utils.user_utils import get_state_names
from app.core.dependencies import required_role
from app.schemas.dropdown_schema import (
    CourseCategoryDropdownResponse,
    DropdownResponse,
    CountryDropdownResponse,
    StudentDetailsListResponse,
    TopicDropdownResponse,
    GroupListResponse
)
from app.services.dropdown_service import get_course_categories_service, get_course_subjects, get_student_details,get_group_list
from app.services.dropdown_service import (
    get_roles,
    get_subjects,
    get_countries,
    get_topics,
)

router = APIRouter(
    prefix="/dropdowns",
    tags=["Dropdowns"]
)


@router.get(
    "/roles",
    response_model=List[DropdownResponse]
)
def get_roles_dropdown(
    db: Session = Depends(get_db)
):
    return get_roles(db)


@router.get(
    "/subjects",
    response_model=List[DropdownResponse]
)
def get_subjects_dropdown(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return get_subjects(db, search=search)


@router.get(
    "/course-subjects",
    response_model=List[DropdownResponse]
)
def get_course_subjects_dropdown(
    course_id: str,
    db: Session = Depends(get_db)
):
    return get_course_subjects(db, course_id=course_id)


@router.get(
    "/countries",
    response_model=List[CountryDropdownResponse]
)
def get_countries_dropdown(
    db: Session = Depends(get_db)
):
    return get_countries(db)


@router.get("/states", response_model=List[str])
def get_states_dropdown(
    country_id: str = Query(...),
    db: Session = Depends(get_db)
):
    country = db.get(Country, country_id)
    return list(get_state_names(country.iso_code)) if country else []

@router.get("/student-details", response_model=List[StudentDetailsListResponse])
def get_student_details_list(db: Session = Depends(get_db),get_current_user=Depends(required_role(["admin", "teacher"]))):
    return get_student_details(db)

@router.get("/course-categories", response_model=List[CourseCategoryDropdownResponse])
def get_course_categories(db: Session = Depends(get_db)):
    return get_course_categories_service(db)

@router.get("/topics", response_model=List[TopicDropdownResponse])
def get_topics_dropdown(
    search: Optional[str] = Query(None),
    course_id: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return get_topics(db, search=search, course_id=course_id)

@router.get(
    "/groups",
    response_model=List[GroupListResponse],
)
def get_groups(
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["admin", "teacher"])),
):
    return get_group_list(db)