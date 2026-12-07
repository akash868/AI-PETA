from pydantic import BaseModel,field_validator,ConfigDict
from app.core.enums import LectureContentType,CourseLevel,CourseFormat
from pydantic import Field

class CourseBuilderSectionCreateRequest(BaseModel):
    course_builder_id: str
    section_title: str
    section_description: str | None = None

    @field_validator("section_title")
    @classmethod
    def validate_section_title(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Section title is required.")
        if len(value) < 3:
            raise ValueError("Section title must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Section title must not exceed 255 characters.")
        return value

    @field_validator("section_description")
    @classmethod
    def validate_section_description(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if value == "":
            return None
        if len(value) < 3:
            raise ValueError("Section description must be at least 3 characters.")
        if len(value) > 500:
            raise ValueError("Section description must not exceed 500 characters.")
        return value

class CourseBuilderSectionResponse(BaseModel):
    id: str
    course_builder_id: str
    section_title: str
    section_description: str | None = None
    display_order: int

    model_config = ConfigDict(from_attributes=True)

# for update

class CourseBuilderSectionUpdateRequest(BaseModel):
    section_title: str
    section_description: str | None = None

    @field_validator("section_title")
    @classmethod
    def validate_section_title(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Section title is required.")
        if len(value) < 3:
            raise ValueError("Section title must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Section title must not exceed 255 characters.")
        return value

    @field_validator("section_description")
    @classmethod
    def validate_section_description(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if value == "":
            return None
        if len(value) < 3:
            raise ValueError("Section description must be at least 3 characters.")
        if len(value) > 500:
            raise ValueError("Section description must not exceed 500 characters.")
        return value


class CourseBuilderSectionUpdateResponse(BaseModel):
    id: str
    course_builder_id: str
    section_title: str
    section_description: str | None = None
    display_order: int

    model_config = ConfigDict(from_attributes=True)



class CourseBuilderLectureCreateRequest(BaseModel):
    lecture_title: str
    lecture_description: str | None = None
    lecture_type: LectureContentType
    is_preview: bool = False

    @field_validator("lecture_title")
    @classmethod
    def validate_lecture_title(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Lecture title is required.")
        if len(value) < 3:
            raise ValueError("Lecture title must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Lecture title must not exceed 255 characters.")
        return value

    @field_validator("lecture_description")
    @classmethod
    def validate_lecture_description(cls, value: str | None):
        if value is None:
            return None
        value = value.strip()
        if value == "":
            return None
        if len(value) < 3:
            raise ValueError("Lecture description must be at least 3 characters.")
        if len(value) > 500:
            raise ValueError("Lecture description must not exceed 500 characters.")
        return value   

class CourseBuilderLectureResponse(BaseModel):
    id: str
    section_id: str
    lecture_title: str
    lecture_description: str | None = None
    lecture_type: LectureContentType
    display_order: int
    duration_seconds: int
    is_preview: bool
    is_published: bool

    model_config = ConfigDict(from_attributes=True)


class CourseBuilderLectureUpdateRequest(BaseModel):
    lecture_title: str
    lecture_description: str | None = None
    lecture_type: LectureContentType
    is_preview: bool

    @field_validator("lecture_title")
    @classmethod
    def validate_lecture_title(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Lecture title is required.")
        if len(value) < 3:
            raise ValueError("Lecture title must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Lecture title must not exceed 255 characters.")
        return value

    @field_validator("lecture_description")
    @classmethod
    def validate_lecture_description(cls, value: str | None):
        if value is None:
            return None
        value = value.strip()
        if value == "":
            return None
        if len(value) < 3:
            raise ValueError("Lecture description must be at least 3 characters.")
        if len(value) > 500:
            raise ValueError("Lecture description must not exceed 500 characters.")
        return value

class CourseBuilderLectureUpdateResponse(BaseModel):
    id: str
    section_id: str
    lecture_title: str
    lecture_description: str | None = None
    lecture_type: LectureContentType
    display_order: int
    duration_seconds: int
    is_preview: bool
    is_published: bool

    model_config = ConfigDict(from_attributes=True)


class CourseBuilderLectureContentResponse(BaseModel):
    id: str
    lecture_id: str
    content_url: str | None = None
    text_content: str | None = None
    original_file_name: str | None = None
    file_size: int | None = None
    mime_type: str | None = None
    page_count: int | None = None
    duration_seconds: int
    thumbnail_url: str | None = None
    is_downloadable: bool

    model_config = ConfigDict(from_attributes=True)


class CourseBuilderLectureTextContentRequest(BaseModel):
    text_content: str

    @field_validator("text_content")
    @classmethod
    def validate_text_content(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Lesson content is required.")
        if len(value) > 5000:
            raise ValueError("Lesson content must not exceed 5000 characters.")
        return value

class CourseBuilderCurriculumLectureResponse(BaseModel):
    id: str
    section_id: str
    lecture_title: str
    lecture_description: str | None = None
    lecture_type: LectureContentType
    display_order: int
    duration_seconds: int
    is_preview: bool
    is_published: bool
    content: CourseBuilderLectureContentResponse | None = None

    model_config = ConfigDict(from_attributes=True)

class CourseBuilderCurriculumSectionResponse(BaseModel):
    id: str
    course_builder_id: str
    section_title: str
    section_description: str | None = None
    display_order: int
    lectures: list[CourseBuilderCurriculumLectureResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

class CourseBuilderCurriculumResponse(BaseModel):
    id: str
    course_title: str | None = None
    course_subtitle: str | None = None
    course_description: str | None = None
    language: str | None = None
    level: CourseLevel | None = None
    category: str | None = None
    thumbnail_url: str | None = None

    course_outline: str | None = None
    course_format: CourseFormat | None = None
    estimated_duration: str | None = None
    category: str | None = None
    planned_sections: str | None = None

    sections: list[CourseBuilderCurriculumSectionResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
