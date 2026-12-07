from __future__ import annotations

import uuid

from app.services.s3_service import S3Service


LESSON_FOLDER_BY_TYPE = {
    "video": "videos",
    "document": "documents",
    "audio": "audio",
    "image": "images",
}


def stored_filename(extension: str) -> str:
    return f"{uuid.uuid4().hex}{extension}"


def profile_photo_key(role_name: str, profile_id: str, extension: str) -> tuple[str, str]:
    role_folder = {
        "student": "students",
        "teacher": "teachers",
        "parent": "parents",
        "admin": "admins",
    }.get(role_name)
    if role_folder is None:
        role_folder = "users"

    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key(
        "profiles",
        role_folder,
        profile_id,
        "profile",
        filename,
    )


def course_thumbnail_key(course_id: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key(
        "courses",
        "thumbnails",
        course_id,
        filename,
    )


def course_resource_key(course_id: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key("courses", "resources", course_id, filename)


def module_resource_key(module_id: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key("courses", "resources", "modules", module_id, filename)


def lesson_file_key(lesson_id: str, file_type: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    folder = LESSON_FOLDER_BY_TYPE[file_type]
    return filename, S3Service.build_s3_key("lessons", folder, lesson_id, filename)


def assessment_attachment_key(assessment_id: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key(
        "assessments",
        "attachments",
        assessment_id,
        filename,
    )


def assessment_submission_key(
    assessment_id: str,
    student_id: str,
    extension: str,
) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key(
        "assessments",
        "submissions",
        assessment_id,
        student_id,
        filename,
    )


def quiz_attachment_key(quiz_id: str, extension: str) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key("quizzes", "attachments", quiz_id, filename)


def certificate_key(
    student_id: str,
    certificate_id: str,
    extension: str = ".pdf",
) -> tuple[str, str]:
    filename = stored_filename(extension)
    return filename, S3Service.build_s3_key(
        "certificates",
        student_id,
        certificate_id,
        filename,
    )
