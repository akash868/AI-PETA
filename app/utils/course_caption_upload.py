from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status


CAPTION_UPLOAD_DIRECTORY = Path(
    "uploads/course-captions"
)

ALLOWED_CAPTION_EXTENSIONS = {
    ".srt",
    ".vtt",
    ".sbv",
}

MAX_CAPTION_FILE_SIZE = 25 * 1024 * 1024


def save_caption_file(
    file: UploadFile,
    course_builder_id: str,
) -> str:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption file is required.",
        )

    file_extension = Path(file.filename).suffix.lower()

    if file_extension not in ALLOWED_CAPTION_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Only .srt, .vtt, and .sbv caption files "
                "are allowed."
            ),
        )

    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size > MAX_CAPTION_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption file must be 25 MB or smaller.",
        )

    CAPTION_UPLOAD_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    saved_file_name = (
        f"{course_builder_id}_{uuid4()}{file_extension}"
    )

    saved_file_path = (
        CAPTION_UPLOAD_DIRECTORY / saved_file_name
    )

    with saved_file_path.open("wb") as output_file:
        output_file.write(file.file.read())

    return f"/uploads/course-captions/{saved_file_name}"


def delete_caption_file(
    caption_file_url: str | None,
) -> None:
    if not caption_file_url:
        return

    file_name = Path(caption_file_url).name

    file_path = CAPTION_UPLOAD_DIRECTORY / file_name

    if file_path.exists():
        file_path.unlink()