from pathlib import Path
from fastapi import HTTPException, UploadFile, status
 
 
class FileValidator:
 
    # File size limits
    VIDEO_MAX_SIZE = 100 * 1024 * 1024  
    PDF_MAX_SIZE = 25 * 1024 * 1024     
    TEXT_MAX_SIZE = 25 * 1024 * 1024   
 
    # Allowed file extensions
    VIDEO_EXTENSIONS = {
        ".mp4",
        ".mov",
        ".avi",
        ".mkv",
    }
 
    PDF_EXTENSIONS = {
        ".pdf",
    }
 
    TEXT_EXTENSIONS = {
        ".txt",
    }
 
    # Allowed MIME types
    VIDEO_MIME_TYPES = {
        "video/mp4",
        "video/quicktime",
        "video/x-msvideo",
        "video/x-matroska",
    }
 
    PDF_MIME_TYPES = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
 
    TEXT_MIME_TYPES = {
        "text/plain",
    }
 
    @classmethod
    async def validate_video(
        cls,
        file: UploadFile
    ):
        cls.validate_file_exists(file)
        cls.validate_extension(file, cls.VIDEO_EXTENSIONS)
        cls.validate_mime(file, cls.VIDEO_MIME_TYPES)
        await cls.validate_size(file, cls.VIDEO_MAX_SIZE)
 
    @classmethod
    async def validate_pdf(
        cls,
        file: UploadFile
    ):
        cls.validate_file_exists(file)
        cls.validate_extension(file, cls.PDF_EXTENSIONS)
        cls.validate_mime(file, cls.PDF_MIME_TYPES)
        await cls.validate_size(file, cls.PDF_MAX_SIZE)
 
    @classmethod
    async def validate_text_file(
        cls,
        file: UploadFile
    ):
        cls.validate_file_exists(file)
        cls.validate_extension(file, cls.TEXT_EXTENSIONS)
        cls.validate_mime(file, cls.TEXT_MIME_TYPES)
        await cls.validate_size(file, cls.TEXT_MAX_SIZE)
 
    @staticmethod
    def validate_file_exists(
        file: UploadFile
    ):
        if file is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File is required."
            )
 
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid filename."
            )
 
    @staticmethod
    def validate_extension(
        file: UploadFile,
        allowed_extensions: set
    ):
        extension = Path(file.filename).suffix.lower()
 
        if extension not in allowed_extensions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file extension: {extension}"
            )
 
    @staticmethod
    def validate_mime(
        file: UploadFile,
        allowed_mime_types: set
    ):
        if file.content_type not in allowed_mime_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported MIME type: {file.content_type}"
            )
 
    @classmethod
    async def validate_size(
        cls,
        file: UploadFile,
        max_size: int
    ):
        content = await file.read()
        size = len(content)
 
        if size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty."
            )
 
        if size > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds the maximum allowed limit of {max_size // (1024 * 1024)} MB."
            )
 
        # Reset the file pointer so the file can be read later
        await file.seek(0)
 
    @staticmethod
    def validate_text_content(
        text_content: str
    ):
        if text_content is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text content is required."
            )
 
        if not text_content.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text content cannot be empty."
            )