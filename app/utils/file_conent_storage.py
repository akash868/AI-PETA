 
import os
import shutil
import uuid
from pathlib import Path
import math
from docx import Document
 
from fastapi import HTTPException, UploadFile, status
import subprocess
from datetime import timedelta
from pypdf import PdfReader

import cv2
from app.core.config import BASE_DIR
 
 
class FileStorage:
    """
    Handles lesson file storage operations.
    """
 
    BASE_UPLOAD_DIR = BASE_DIR / "uploads"
 
    VIDEO_FOLDER = "videos"
 
    PDF_FOLDER = "pdfs"
 
    TEXT_FOLDER = "texts"
 
    @classmethod
    def save_file(
        cls,
        file: UploadFile,
        lesson_type: str,
    ) -> tuple[str, str]:
        """
        Save uploaded file.
 
        Returns:
            (relative_path, generated_filename)
        """
 
        extension = Path(file.filename).suffix.lower()
 
        filename = cls.generate_filename(extension)
 
        if lesson_type.upper() == "VIDEO":
            folder = cls.VIDEO_FOLDER
 
        elif lesson_type.upper() == "PDF":
            folder = cls.PDF_FOLDER
 
        elif lesson_type.upper() == "TEXT":
            folder = cls.TEXT_FOLDER
 
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid lesson type."
            )
 
        upload_directory = os.path.join(cls.BASE_UPLOAD_DIR, folder)
 
        os.makedirs(upload_directory, exist_ok=True)
 
        file_path = os.path.join(
            upload_directory,
            filename
        )
 
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
 
        relative_path = os.path.join(
            folder,
            filename
        )
 
        return relative_path, filename
 
    @classmethod
    def delete_file(
        cls,
        relative_path: str
    ):
 
        if not relative_path:
            return
 
        absolute_path = os.path.join(cls.BASE_UPLOAD_DIR, relative_path)
 
        if os.path.exists(absolute_path):
            os.remove(absolute_path)
 
    @classmethod
    def replace_file(
        cls,
        old_relative_path: str,
        new_file: UploadFile,
        lesson_type: str,
    ) -> tuple[str, str]:
 
        cls.delete_file(old_relative_path)
 
        return cls.save_file(
            new_file,
            lesson_type
        )
 
    @staticmethod
    def generate_filename(
        extension: str
    ) -> str:
 
        return f"{uuid.uuid4().hex}{extension}"
 
    @classmethod
    def get_absolute_path(
        cls,
        relative_path: str
    ) -> str:
 
        return os.path.join(cls.BASE_UPLOAD_DIR, relative_path)
 
    # @classmethod
    # def get_video_duration(cls, relative_path: str) -> int:
    #     absolute_path = cls.get_absolute_path(relative_path)
 
    #     result = subprocess.run(
    #     [
    #         "ffprobe",
    #         "-v", "error",
    #         "-show_entries", "format=duration",
    #         "-of", "default=noprint_wrappers=1:nokey=1",
    #         absolute_path,
    #     ],
    #     stdout=subprocess.PIPE,
    #     stderr=subprocess.PIPE,
    #     text=True,
    #     check=True,
    # )
 
    #     total_seconds = float(result.stdout.strip())
 
    # # Convert to minutes (rounded up)
    #     total_minutes = math.ceil(total_seconds / 60)
 
 
    #     return total_minutes

    # @classmethod
    # def get_video_duration(cls, relative_path: str) -> int:

    #     absolute_path = cls.get_absolute_path(relative_path)
 
    #     result = subprocess.run(
    #     [
    #         "ffprobe",
    #         "-v", "error",
    #         "-show_entries", "format=duration",
    #         "-of", "default=noprint_wrappers=1:nokey=1",
    #         absolute_path,
    #     ],
    #     stdout=subprocess.PIPE,
    #     stderr=subprocess.PIPE,
    #     text=True,
    #     check=True,
    # )
 
    #     total_seconds = float(result.stdout.strip())
 
    # # Convert to minutes (rounded up)
    #     total_minutes = math.ceil(total_seconds / 60)
 
 
    #     return total_minutes

    

    @classmethod
    def get_pdf_page_count(cls, relative_path: str) -> int:
        absolute_path = cls.get_absolute_path(relative_path)

        reader = PdfReader(absolute_path)

        return len(reader.pages)

    

    @classmethod
    def get_docx_page_count(cls, relative_path: str) -> int:
        absolute_path = cls.get_absolute_path(relative_path)

        document = Document(absolute_path)

        word_count = sum(
            len(paragraph.text.split())
            for paragraph in document.paragraphs
        )

        # Approximate: ~500 words per page
        return max(1, math.ceil(word_count / 500))

    
    @classmethod
    def get_video_duration(cls, relative_path: str) -> int:
        absolute_path = cls.get_absolute_path(relative_path)

        video = cv2.VideoCapture(absolute_path)

        if not video.isOpened():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to open video."
            )

        fps = video.get(cv2.CAP_PROP_FPS)
        total_frames = video.get(cv2.CAP_PROP_FRAME_COUNT)

        video.release()

        if fps <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to determine video FPS."
            )

        duration_seconds = int(total_frames / fps)

        return duration_seconds

        
