import uuid
from io import BytesIO
import tempfile

from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError

import cv2
from app.utils.file_conent_storage import FileStorage
from fastapi import (HTTPException,UploadFile,status)
from app.services.content_url_service import build_s3_content_url
from app.services.s3_service import S3ConfigError, S3Service, S3StorageError
from app.services.video_transcript_service import extract_video_transcript_text

UPLOAD_DIR = FileStorage.BASE_UPLOAD_DIR

VIDEO_DIR = UPLOAD_DIR / "videos"
PDF_DIR = UPLOAD_DIR / "pdfs"

VIDEO_DIR.mkdir(parents=True, exist_ok=True)
PDF_DIR.mkdir(parents=True, exist_ok=True)

MAX_VIDEO_SIZE = 100 * 1024 * 1024
MAX_PDF_SIZE = 100 * 1024 * 1024
PDF_SIGNATURE = b"%PDF-"

VIDEO_EXTENSIONS = {
    ".mp4", 
    ".mov"
}


def get_video_duration(video_path: Path):

    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Unable to open video.")
    
    fps = video.get(cv2.CAP_PROP_FPS)
    total_frames = video.get(cv2.CAP_PROP_FRAME_COUNT)
    video.release()

    if fps <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Unable to determine video FPS.",)
    return int(total_frames / fps)


def upload_video_content(
    file: UploadFile,
    course_builder_id: str,
    lecture_id: str,
):

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid filename.")

    extension = Path(file.filename).suffix.lower()

    if extension not in VIDEO_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Only .mp4 and .mov files are allowed.",)

    if (file.content_type is None or not file.content_type.startswith("video/")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid video content type.",)

    content = file.file.read()

    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Uploaded video is empty.")

    if len(content) > MAX_VIDEO_SIZE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Video cannot exceed 100 MB.",)

    filename = f"{uuid.uuid4().hex}{extension}"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        duration_seconds = get_video_duration(temp_path)
        text_content = extract_video_transcript_text(
            temp_path,
            output_stem=f"course_builder_lecture_{lecture_id}",
            video_name=file.filename,
        )

        s3 = S3Service()
        object_key = S3Service.build_s3_key(
            "lessons",
            "videos",
            "course-builders",
            course_builder_id,
            "lectures",
            lecture_id,
            filename,
        )
        s3.upload_fileobj(
            BytesIO(content),
            object_key=object_key,
            content_type=file.content_type,
        )
    except S3ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except S3StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to upload video to secure storage.",
        ) from exc
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()

    return {
        "content_url": build_s3_content_url(s3.bucket_name, object_key),
        "original_file_name": file.filename,
        "file_size": len(content),
        "mime_type": file.content_type,
        "page_count": None,
        "duration_seconds": duration_seconds,
        "text_content": text_content,
    }

# handling the pdf

def upload_pdf_content(
    file: UploadFile,
    course_builder_id: str,
    lecture_id: str,
):

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid filename.",)
    extension = Path(file.filename).suffix.lower()
    if extension != ".pdf":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Only PDF files are allowed.")

    if file.content_type != "application/pdf":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid PDF content type.")

    content = file.file.read()

    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Uploaded PDF is empty.")

    if len(content) > MAX_PDF_SIZE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="PDF cannot exceed 100 MB.")

    if not content.startswith(PDF_SIGNATURE):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Only valid PDF files are allowed.")

    filename = f"{uuid.uuid4().hex}{extension}"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        page_count = len(PdfReader(str(temp_path)).pages)

        s3 = S3Service()
        object_key = S3Service.build_s3_key(
            "lessons",
            "documents",
            "course-builders",
            course_builder_id,
            "lectures",
            lecture_id,
            filename,
        )
        s3.upload_fileobj(
            BytesIO(content),
            object_key=object_key,
            content_type=file.content_type,
        )
        content_url = build_s3_content_url(s3.bucket_name, object_key)
    except PdfReadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Only valid PDF files are allowed.")
    except S3ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except S3StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to upload PDF to secure storage.",
        ) from exc
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()

    return {
        "content_url": content_url,
        "original_file_name": file.filename,
        "file_size": len(content),
        "mime_type": file.content_type,
        "page_count": page_count,
        "duration_seconds": 0,
    }
