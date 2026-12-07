from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.core.config import settings


BUCKET_NAME = "ai-tutoring-app"

FOLDER_PREFIXES = [
    "profiles/",
    "profiles/students/",
    "profiles/students/{student_id}/",
    "profiles/students/{student_id}/profile/",
    "profiles/teachers/",
    "profiles/teachers/{teacher_id}/",
    "profiles/teachers/{teacher_id}/profile/",
    "profiles/parents/",
    "profiles/parents/{parent_id}/",
    "profiles/parents/{parent_id}/profile/",
    "profiles/admins/",
    "profiles/admins/{admin_id}/",
    "profiles/admins/{admin_id}/profile/",
    "courses/",
    "courses/{course_id}/",
    "courses/{course_id}/thumbnail/",
    "courses/{course_id}/modules/",
    "courses/{course_id}/modules/{module_id}/",
    "courses/{course_id}/modules/{module_id}/module-info/",
    "courses/{course_id}/modules/{module_id}/lessons/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/pdf/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/videos/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/audio/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/images/",
    "courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/documents/",
    "courses/{course_id}/metadata/",
    "assessments/",
    "assessments/{course_id}/",
    "assessments/{course_id}/{assessment_id}/",
    "assessments/{course_id}/{assessment_id}/attachments/",
    "assessments/{course_id}/{assessment_id}/submissions/",
    "assessments/{course_id}/{assessment_id}/submissions/{student_id}/",
    "quizzes/",
    "quizzes/{course_id}/",
    "quizzes/{course_id}/{module_id}/",
    "quizzes/{course_id}/{module_id}/{quiz_id}/",
    "quizzes/{course_id}/{module_id}/{quiz_id}/questions/",
    "quizzes/{course_id}/{module_id}/{quiz_id}/submissions/",
    "quizzes/{course_id}/{module_id}/{quiz_id}/submissions/{student_id}/",
    "student-data/",
    "student-data/{student_id}/",
    "student-data/{student_id}/notes/",
    "student-data/{student_id}/homework/",
    "student-data/{student_id}/certificates/",
    "student-data/{student_id}/progress/",
    "ai-generated/",
    "ai-generated/{student_id}/",
    "ai-generated/{student_id}/summaries/",
    "ai-generated/{student_id}/flashcards/",
    "ai-generated/{student_id}/study-plans/",
    "ai-generated/{student_id}/recommendations/",
    "ai-generated/{student_id}/reports/",
]


def main() -> int:
    try:
        import boto3
    except ImportError:
        print("FAILED: boto3 is required.")
        return 1

    client_kwargs = {"region_name": settings.AWS_REGION}
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        client_kwargs.update(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        if settings.AWS_SESSION_TOKEN:
            client_kwargs["aws_session_token"] = settings.AWS_SESSION_TOKEN
    elif settings.AWS_ACCESS_KEY_ID or settings.AWS_SECRET_ACCESS_KEY:
        print("FAILED: AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set together.")
        return 1

    s3 = boto3.client("s3", **client_kwargs)

    created = []
    for prefix in FOLDER_PREFIXES:
        s3.put_object(Bucket=BUCKET_NAME, Key=prefix, Body=b"")
        created.append(prefix)

    print(f"Bucket: {BUCKET_NAME}")
    print(f"Created folder placeholders: {len(created)}")
    for prefix in created:
        print(prefix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
