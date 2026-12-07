from sqlalchemy.orm import Session

from app.models.student_interest_subjects import (
    StudentInterestSubject,
)


def get_student_learning_interests(
    db: Session,
    student_profile_id: int,
) -> list[StudentInterestSubject]:
    """Return all learning interests for a student."""
    return (
        db.query(StudentInterestSubject)
        .filter(
            StudentInterestSubject.student_profile_id
            == student_profile_id
        )
        .all()
    )


def get_student_learning_interest_ids(
    db: Session,
    student_profile_id: int,
) -> list[int]:
    """Return only subject IDs for a student."""
    interests = get_student_learning_interests(
        db,
        student_profile_id,
    )

    return [
        interest.subject_id
        for interest in interests
    ]


def delete_student_learning_interests(
    db: Session,
    student_profile_id: int,
) -> None:
    """Delete all learning interests for a student."""
    (
        db.query(StudentInterestSubject)
        .filter(
            StudentInterestSubject.student_profile_id
            == student_profile_id
        )
        .delete(synchronize_session=False)
    )


def add_student_learning_interests(
    db: Session,
    student_profile_id: int,
    subject_ids: list[int],
) -> None:
    """Add learning interests for a student."""

    if not subject_ids:
        return

    interests = [
        StudentInterestSubject(
            student_profile_id=student_profile_id,
            subject_id=subject_id,
        )
        for subject_id in subject_ids
    ]

    db.add_all(interests)


def replace_student_learning_interests(
    db: Session,
    student_profile_id: int,
    subject_ids: list[int],
) -> None:
    """Replace all learning interests for a student."""

    delete_student_learning_interests(
        db,
        student_profile_id,
    )

    add_student_learning_interests(
        db,
        student_profile_id,
        subject_ids,
    )