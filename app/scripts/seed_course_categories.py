from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.course_category_model import CourseCategory


COURSE_CATEGORIES = [
    {
        "name": "Development",
        "description": "Programming and software development courses",
    },
    {
        "name": "Business",
        "description": "Business, entrepreneurship and management",
    },
    {
        "name": "Finance",
        "description": "Finance, accounting and investment courses",
    },
    {
        "name": "IT & Software",
        "description": "IT & Software",
    },
    {
        "name": "Office Productivity",
        "description": "Office Productivity",
    },
    {
        "name": "Personal Development",
        "description": "Personal Development",
    },
    {
        "name":"Designing",
        "description":"Designing",
    },
    {
        "name": "Marketing",
        "description":"Marketing",
    }
]


def seed_course_categories():
    db: Session = SessionLocal()

    try:
        for category in COURSE_CATEGORIES:
            existing = (
                db.query(CourseCategory)
                .filter(
                    CourseCategory.name == category["name"]
                )
                .first()
            )

            if not existing:
                db.add(
                    CourseCategory(
                        name=category["name"],
                        description=category["description"],
                    )
                )

        db.commit()

    finally:
        db.close()