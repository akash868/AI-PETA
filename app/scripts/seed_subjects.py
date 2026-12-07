from sqlalchemy.orm import Session

from sqlalchemy import text

from app.core.database import SessionLocal
from app.models.subject_model import Subject


def _referenced_subject_ids(db: Session) -> set[str]:
    """Subject ids still referenced by a FK, read straight from the DB so it
    works even when the ORM models have drifted from the actual schema."""
    used: set[str] = set()
    for table, column in (("courses", "subject_id"), ("course_subjects", "subject_id")):
        try:
            rows = db.execute(
                text(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL")
            )
            used.update(row[0] for row in rows)
        except Exception:
            db.rollback()  # table/column may not exist; ignore it
    return used

SUBJECTS = [
    # {
    #     "name": "Mathematics",
    #     "description": "Mathematics subject"
    # },
    # {
    #     "name": "Science",
    #     "description": "Science subject"
    # },
    # {
    #     "name": "Physics",
    #     "description": "Physics subject"
    # },
    # {
    #     "name": "Chemistry",
    #     "description": "Chemistry subject"
    # },
    # {
    #     "name": "Biology",
    #     "description": "Biology subject"
    # },
    {
        "name": "English",
        "description": "English language subject"
    },
    {
        "name": "Computer Science",
        "description": "Computer Science subject"
    },
    {
        "name": "Data Analytics",
        "description": "Data Analytics subject"
    },
    {
        "name": "AI Chart Tools",
        "description": "AI Chart Tools subject"
    },
    {
        "name": "Data Science",
        "description": "Data Science subject"
    }
]

def seed_subjects():
    db: Session = SessionLocal()

    try:
        subject_names = {
            subject["name"]
            for subject in SUBJECTS
        }

        # Delete subjects not present in SUBJECTS, but keep any still referenced
        # by a course (the FK constraint would otherwise roll back the whole
        # sync, so newly added subjects would never get committed).
        used_subject_ids = _referenced_subject_ids(db)
        query = db.query(Subject).filter(~Subject.name.in_(subject_names))
        if used_subject_ids:
            query = query.filter(~Subject.id.in_(used_subject_ids))
        deleted_count = query.delete(synchronize_session=False)

        if deleted_count:
            print(
                f"Deleted {deleted_count} obsolete subjects"
            )

        for subject_data in SUBJECTS:

            existing_subject = (
                db.query(Subject)
                .filter(
                    Subject.name == subject_data["name"]
                )
                .first()
            )

            if existing_subject:
                # Optional: update description if changed
                existing_subject.description = (
                    subject_data["description"]
                )

                print(
                    f"Updated subject: {subject_data['name']}"
                )

            else:
                subject = Subject(
                    name=subject_data["name"],
                    description=subject_data["description"]
                )

                db.add(subject)

                print(
                    f"Added subject: {subject_data['name']}"
                )

        db.commit()

        print(
            "Subjects synchronized successfully"
        )

    except Exception as e:
        db.rollback()
        print(
            f"Subject synchronization failed: {e}"
        )
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_subjects()