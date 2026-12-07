from pydantic import BaseModel, ConfigDict
from app.core.enums import VideoResolution


class FilmEditUpdateSchema(BaseModel):
    """
    Request schema used to update the Film & Edit details.
    """

    video_resolution: VideoResolution


class FilmEditResponseSchema(BaseModel):
    """
    Response schema returned to the frontend.
    """

    intro_video_url: str | None = None
    raw_footage_url: str | None = None
    video_resolution: VideoResolution | None = None

    model_config = ConfigDict(from_attributes=True)