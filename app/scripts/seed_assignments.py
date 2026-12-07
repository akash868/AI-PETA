from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.database import SessionLocal

from app.models.user_model import User
from app.models.course_model import Course
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile

from app.models.assignment_model import (
    Assignment,
    AssignmentStatus,
)
from app.models.assignment_resource_model import (
    AssignmentResource,
    AssignmentResourceType,
)
from app.models.group_model import Group
from app.models.group_member_model import GroupMember
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.assignment_submission_file_model import (
    AssignmentSubmissionFile,
)
from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)
from app.models.assignment_feedback_model import (
    AssignmentFeedback,
)
from app.models.assignment_similarity_result_model import (
    AssignmentSimilarityResult,
)
from app.models.assignment_teacher_review_model import (
    AssignmentTeacherReview,
    AssignmentTeacherReviewAction,
)


# ============================================================
# HELPER
# ============================================================

def get_or_create_group(
    db: Session,
    *,
    name: str,
    description: str,
    course_id: str,
    created_by: str,
) -> Group:

    group = (
        db.query(Group)
        .filter(Group.name == name)
        .first()
    )

    if group:
        return group

    group = Group(
        name=name,
        description=description,
        course_id=course_id,
        created_by=created_by,
        is_active=True,
    )

    db.add(group)
    db.flush()

    return group


def get_or_create_assignment(
    db: Session,
    *,
    title: str,
    created_by: str,
    course_id: str,
) -> Assignment:

    assignment = (
        db.query(Assignment)
        .filter(Assignment.title == title)
        .first()
    )

    if assignment:
        return assignment

    now = datetime.now()

    assignment = Assignment(
        created_by=created_by,
        course_id=course_id,
        title=title,
        description=(
            "Sample mathematics assignment used for "
            "testing the Sprint 7 assignment workflow."
        ),
        instructions="[\"Answer all questions.\", \"Show your calculation steps.\", \"Submit the assignment before the due date.\"]",
        due_at=now + timedelta(days=7),
        status=AssignmentStatus.PUBLISHED,
        published_at=now,
    )

    db.add(assignment)
    db.flush()

    return assignment


# ============================================================
# MAIN SEED
# ============================================================

def seed_assignments() -> None:

    db: Session = SessionLocal()

    try:

        # ----------------------------------------------------
        # 1. EXISTING TEACHER
        # ----------------------------------------------------

        teacher_profile = (
            db.query(TeacherProfile)
            .first()
        )

        if not teacher_profile:
            raise RuntimeError(
                "No teacher profile found. "
                "Create a teacher profile before running this seed."
            )

        teacher_user = (
            db.query(User)
            .filter(
                User.id == teacher_profile.user_id
            )
            .first()
        )

        if not teacher_user:
            raise RuntimeError(
                "Teacher user not found."
            )

        # ----------------------------------------------------
        # 2. EXISTING COURSE
        # ----------------------------------------------------

        course = (
            db.query(Course)
            .first()
        )

        if not course:
            raise RuntimeError(
                "No course found. "
                "Create a course before running this seed."
            )

        # ----------------------------------------------------
        # 3. EXISTING STUDENTS
        # ----------------------------------------------------

        students = (
            db.query(StudentProfile)
            .limit(3)
            .all()
        )

        if not students:
            raise RuntimeError(
                "No student profiles found. "
                "Create student profiles before running this seed."
            )

        now = datetime.now()

        # ----------------------------------------------------
        # 4. GROUP
        # ----------------------------------------------------

        group = get_or_create_group(
            db=db,
            name="Class 10 - Mathematics",
            description=(
                "Sample mathematics class for Sprint 7 "
                "assignment testing."
            ),
            course_id=str(course.id),
            created_by=str(teacher_user.id),
        )

        # Add students to group
        for student in students:

            existing_member = (
                db.query(GroupMember)
                .filter(
                    GroupMember.group_id == group.id,
                    GroupMember.student_profile_id == student.id,
                )
                .first()
            )

            if not existing_member:

                db.add(
                    GroupMember(
                        group_id=group.id,
                        student_profile_id=student.id,
                        joined_at=now,
                        is_active=True,
                    )
                )

        db.flush()

        # ----------------------------------------------------
        # 5. ASSIGNMENT
        # ----------------------------------------------------

        assignment = get_or_create_assignment(
            db=db,
            title="Mathematics - Algebra Practice",
            created_by=str(teacher_user.id),
            course_id=str(course.id),
        )

        # ----------------------------------------------------
        # 6. ASSIGNMENT RESOURCES
        # ----------------------------------------------------

        resource_exists = (
            db.query(AssignmentResource)
            .filter(
                AssignmentResource.assignment_id == assignment.id
            )
            .first()
        )

        if not resource_exists:

            db.add_all(
                [
                    AssignmentResource(
                        assignment_id=assignment.id,
                        resource_type=AssignmentResourceType.PDF,
                        name="Algebra Practice Sheet",
                        file_key="assignments/algebra-practice.pdf",
                        resource_url=None,
                        mime_type="application/pdf",
                        file_size=245760,
                    ),
                    AssignmentResource(
                        assignment_id=assignment.id,
                        resource_type=AssignmentResourceType.LINK,
                        name="Algebra Reference",
                        file_key=None,
                        resource_url="https://example.com/algebra",
                        mime_type=None,
                        file_size=None,
                    ),
                ]
            )

        db.flush()

        # ----------------------------------------------------
        # 7. ASSIGNMENT RECIPIENT
        # ----------------------------------------------------

        group_recipient = (
            db.query(AssignmentRecipient)
            .filter(
                AssignmentRecipient.assignment_id == assignment.id,
                AssignmentRecipient.group_id == group.id,
            )
            .first()
        )

        if not group_recipient:

            db.add(
                AssignmentRecipient(
                    assignment_id=assignment.id,
                    student_profile_id=None,
                    group_id=group.id,
                    assigned_at=now,
                )
            )

        db.flush()

        # ----------------------------------------------------
        # 8. SUBMISSIONS
        # ----------------------------------------------------

        submissions = {}

        for index, student in enumerate(students):

            submission = (
                db.query(AssignmentSubmission)
                .filter(
                    AssignmentSubmission.assignment_id
                    == assignment.id,
                    AssignmentSubmission.student_profile_id
                    == student.id,
                )
                .first()
            )

            if not submission:

                submission = AssignmentSubmission(
                    assignment_id=assignment.id,
                    student_profile_id=student.id,
                    status=AssignmentSubmissionStatus.EVALUATED
                    if index == 0
                    else AssignmentSubmissionStatus.SUBMITTED,
                    submission_comment=(
                        "Please evaluate my assignment."
                    ),
                    submitted_at=now - timedelta(hours=6 + index),
                    is_late=False,
                )

                db.add(submission)
                db.flush()

            submissions[str(student.id)] = submission

        # ----------------------------------------------------
        # 9. SUBMISSION FILES
        # ----------------------------------------------------

        first_student = students[0]
        first_submission = submissions[str(first_student.id)]

        submission_file_exists = (
            db.query(AssignmentSubmissionFile)
            .filter(
                AssignmentSubmissionFile.submission_id
                == first_submission.id
            )
            .first()
        )

        if not submission_file_exists:

            db.add(
                AssignmentSubmissionFile(
                    submission_id=first_submission.id,
                    file_name="john_assignment.pdf",
                    file_url=(
                        "https://example.com/files/"
                        "john_assignment.pdf"
                    ),
                    mime_type="application/pdf",
                    file_size=158432,
                )
            )

        db.flush()

        # ----------------------------------------------------
        # 10. AI EVALUATION
        # ----------------------------------------------------

        evaluation = (
            db.query(AssignmentEvaluation)
            .filter(
                AssignmentEvaluation.submission_id
                == first_submission.id
            )
            .first()
        )

        if not evaluation:

            evaluation = AssignmentEvaluation(
                submission_id=first_submission.id,
                status=AssignmentEvaluationStatus.COMPLETED,
                total_marks=100,
                marks_obtained=78,
                percentage=78,
                evaluation_summary=(
                    "The student demonstrated a good understanding "
                    "of basic algebra concepts. Most answers were "
                    "correct, with some mistakes in multi-step "
                    "calculations."
                ),
                processed_at=now,
            )

            db.add(evaluation)
            db.flush()

        # ----------------------------------------------------
        # 11. AI FEEDBACK
        # ----------------------------------------------------

        feedback = (
            db.query(AssignmentFeedback)
            .filter(
                AssignmentFeedback.evaluation_id
                == evaluation.id
            )
            .first()
        )

        if not feedback:

            feedback = AssignmentFeedback(
                evaluation_id=evaluation.id,
                feedback_text=(
                    "Good understanding of algebra fundamentals. "
                    "The student should focus on calculation "
                    "accuracy and multi-step equations."
                ),
                strengths=[
                    "Good understanding of basic algebra",
                    "Correct approach in most questions",
                    "Answers are generally clear",
                ],
                areas_to_improve=[
                    "Calculation accuracy",
                    "Multi-step equations",
                    "Showing complete working steps",
                ],
                improvement_suggestions=[
                    "Practice additional algebra problems",
                    "Review incorrect calculations",
                    "Show each calculation step clearly",
                ],
                question_analysis=[
                    {
                        "question": "What is 15% of 200?",
                        "status": "CORRECT",
                        "marks": 5,
                        "max_marks": 5,
                        "student_answer": "30",
                        "correct_answer": "30",
                        "ai_feedback": (
                            "Correct answer with accurate calculation."
                        ),
                    },
                    {
                        "question": "Solve: 2x + 5 = 15",
                        "status": "CORRECT",
                        "marks": 5,
                        "max_marks": 5,
                        "student_answer": "x = 5",
                        "correct_answer": "x = 5",
                        "ai_feedback": (
                            "Correct solution and final answer."
                        ),
                    },
                    {
                        "question": "Calculate 125 × 24",
                        "status": "INCORRECT",
                        "marks": 3,
                        "max_marks": 5,
                        "student_answer": "2500",
                        "correct_answer": "3000",
                        "ai_feedback": (
                            "The final answer is incorrect. "
                            "Review the multiplication steps."
                        ),
                    },
                    {
                        "question": "Solve: x² - 5x + 6 = 0",
                        "status": "CORRECT",
                        "marks": 10,
                        "max_marks": 10,
                        "student_answer": "x = 2, 3",
                        "correct_answer": "x = 2, 3",
                        "ai_feedback": (
                            "Correct factorization and roots."
                        ),
                    },
                ],
            )

            db.add(feedback)

        # ----------------------------------------------------
        # 12. SIMILARITY RESULT
        # ----------------------------------------------------

        similarity = (
            db.query(AssignmentSimilarityResult)
            .filter(
                AssignmentSimilarityResult.evaluation_id
                == evaluation.id
            )
            .first()
        )

        if not similarity:

            db.add(
                AssignmentSimilarityResult(
                    evaluation_id=evaluation.id,
                    similarity_percentage=18.50,
                    threshold_percentage=70.00,
                    is_flagged=False,
                    details=(
                        "No significant similarity detected "
                        "with existing student submissions."
                    ),
                    checked_at=now,
                )
            )

        db.flush()

        # ----------------------------------------------------
        # 13. TEACHER REVIEW
        # ----------------------------------------------------

        teacher_review = (
            db.query(AssignmentTeacherReview)
            .filter(
                AssignmentTeacherReview.evaluation_id
                == evaluation.id,
                AssignmentTeacherReview.teacher_id
                == teacher_profile.id,
            )
            .first()
        )

        if not teacher_review:

            db.add(
                AssignmentTeacherReview(
                    evaluation_id=evaluation.id,
                    teacher_id=teacher_profile.id,
                    teacher_marks=82,
                    teacher_comments=(
                        "The AI evaluation is generally accurate. "
                        "I adjusted the score after reviewing the "
                        "student's working steps."
                    ),
                    action=AssignmentTeacherReviewAction.MODIFY,
                    reviewed_at=now,
                )
            )

        db.commit()

        # ----------------------------------------------------
        # RESULT
        # ----------------------------------------------------

        print()
        print("=" * 60)
        print("SPRINT 7 ASSIGNMENT SEED COMPLETED")
        print("=" * 60)

        print(f"Teacher ID       : {teacher_user.id}")
        print(f"Course ID        : {course.id}")
        print(f"Group ID         : {group.id}")
        print(f"Assignment ID    : {assignment.id}")
        print(f"Submission ID    : {first_submission.id}")
        print(f"Evaluation ID    : {evaluation.id}")
        print(f"Teacher Profile  : {teacher_profile.id}")

        print()
        print("Sample AI Score  : 78 / 100")
        print("Teacher Score    : 82 / 100")
        print("Review Action    : MODIFY")
        print()
        print("You can now test Assignment Submissions,")
        print("Detailed Feedback and Teacher Review.")
        print("=" * 60)

    except Exception as exception:

        db.rollback()

        print()
        print("=" * 60)
        print("SPRINT 7 ASSIGNMENT SEED FAILED")
        print("=" * 60)
        print(exception)
        print("=" * 60)

        raise

    finally:

        db.close()


if __name__ == "__main__":
    seed_assignments()