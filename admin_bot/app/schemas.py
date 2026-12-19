from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field, ConfigDict, model_validator

DATE_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"
TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,49}$"

class TemplateBase(BaseModel):
    category: str = "standard"
    title_ru: str
    title_en: str = ""
    description_ru: str = ""
    description_en: str = ""
    default_time: str = Field("11:00", pattern=TIME_PATTERN)
    location_ru: str = ""
    location_en: str = ""
    speaker: Optional[str] = None
    chat_url: Optional[str] = None
    stream_url: Optional[str] = None

class TemplateCreate(TemplateBase):
    id: str = Field(..., pattern=SLUG_PATTERN)

class TemplateUpdate(BaseModel):
    category: Optional[str] = None
    title_ru: Optional[str] = None
    title_en: Optional[str] = None
    description_ru: Optional[str] = None
    description_en: Optional[str] = None
    default_time: Optional[str] = Field(None, pattern=TIME_PATTERN)
    location_ru: Optional[str] = None
    location_en: Optional[str] = None
    speaker: Optional[str] = None
    chat_url: Optional[str] = None
    stream_url: Optional[str] = None

class TemplateOut(TemplateBase):
    id: str

    model_config = ConfigDict(from_attributes=True)

class SeriesContent(BaseModel):
    template_id: Optional[str] = None
    category: str = "standard"
    title_ru: str
    title_en: str = ""
    description_ru: str = ""
    description_en: str = ""
    location_ru: str = ""
    location_en: str = ""
    speaker: Optional[str] = None
    stream_url: Optional[str] = None
    chat_url: Optional[str] = None
    registration_url: Optional[str] = None
    image_url: Optional[str] = None
    weekday: int = Field(..., ge=0, le=6, description="0 = Monday … 6 = Sunday")
    time: str = Field(..., pattern=TIME_PATTERN)
    end_date: Optional[str] = Field(None, pattern=DATE_PATTERN)
    is_active: bool = True

class SeriesCreate(SeriesContent):
    start_date: Optional[str] = Field(None, pattern=DATE_PATTERN, description="Defaults to today")

    @model_validator(mode="after")
    def check_range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self

class SeriesUpdate(BaseModel):
    template_id: Optional[str] = None
    category: Optional[str] = None
    title_ru: Optional[str] = None
    title_en: Optional[str] = None
    description_ru: Optional[str] = None
    description_en: Optional[str] = None
    location_ru: Optional[str] = None
    location_en: Optional[str] = None
    speaker: Optional[str] = None
    stream_url: Optional[str] = None
    chat_url: Optional[str] = None
    registration_url: Optional[str] = None
    image_url: Optional[str] = None
    weekday: Optional[int] = Field(None, ge=0, le=6)
    time: Optional[str] = Field(None, pattern=TIME_PATTERN)
    start_date: Optional[str] = Field(None, pattern=DATE_PATTERN)
    end_date: Optional[str] = Field(None, pattern=DATE_PATTERN)
    is_active: Optional[bool] = None

class SeriesOut(SeriesContent):
    id: int
    start_date: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class EventBase(BaseModel):
    template_id: Optional[str] = None
    category: str = "standard"
    title_ru: str
    title_en: Optional[str] = ""
    description_ru: str = ""
    description_en: Optional[str] = ""
    date: str = Field(..., pattern=DATE_PATTERN, description="Date in YYYY-MM-DD format")
    time: str = Field(..., pattern=TIME_PATTERN, description="Time in HH:MM format")
    location_ru: str = ""
    location_en: Optional[str] = ""
    speaker: Optional[str] = None
    stream_url: Optional[str] = None
    chat_url: Optional[str] = None
    registration_url: Optional[str] = None
    image_url: Optional[str] = None

class EventCreate(EventBase):
    pass

class EventUpdate(BaseModel):
    template_id: Optional[str] = None
    category: Optional[str] = None
    title_ru: Optional[str] = None
    title_en: Optional[str] = None
    description_ru: Optional[str] = None
    description_en: Optional[str] = None
    date: Optional[str] = Field(None, pattern=DATE_PATTERN)
    time: Optional[str] = Field(None, pattern=TIME_PATTERN)
    location_ru: Optional[str] = None
    location_en: Optional[str] = None
    speaker: Optional[str] = None
    stream_url: Optional[str] = None
    chat_url: Optional[str] = None
    registration_url: Optional[str] = None
    image_url: Optional[str] = None

class EventOut(EventBase):
    id: int
    series_id: Optional[int] = None
    is_cancelled: bool
    is_customized: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class CategorizedEventsResponse(BaseModel):
    week: List[EventOut]
    month: List[EventOut]
    archive: List[EventOut]
    total_active: int
    total_archive: int

class AdminAuthRequest(BaseModel):
    init_data: Optional[str] = None
    dev_token: Optional[str] = None

class AdminAuthResponse(BaseModel):
    ok: bool
    is_admin: bool
    user: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class AnnouncementBase(BaseModel):
    category: str = "info"  # team, baptism, urgent, info
    badge_ru: str = "Важное"
    badge_en: str = "Notice"
    title_ru: str
    title_en: Optional[str] = ""
    text_ru: str = ""
    text_en: Optional[str] = ""
    action_type: str = "none"  # 'team', 'url', 'event', 'none'
    action_url: Optional[str] = None
    action_label_ru: Optional[str] = None
    action_label_en: Optional[str] = None
    is_active: bool = True
    priority: int = 0

class AnnouncementCreate(AnnouncementBase):
    pass

class AnnouncementUpdate(BaseModel):
    category: Optional[str] = None
    badge_ru: Optional[str] = None
    badge_en: Optional[str] = None
    title_ru: Optional[str] = None
    title_en: Optional[str] = None
    text_ru: Optional[str] = None
    text_en: Optional[str] = None
    action_type: Optional[str] = None
    action_url: Optional[str] = None
    action_label_ru: Optional[str] = None
    action_label_en: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = None

class AnnouncementOut(AnnouncementBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

