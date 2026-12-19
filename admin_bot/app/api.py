from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_db
from .schemas import (
    EventCreate,
    EventUpdate,
    EventOut,
    CategorizedEventsResponse,
    TemplateOut,
    TemplateCreate,
    TemplateUpdate,
    SeriesCreate,
    SeriesUpdate,
    SeriesOut,
    AnnouncementCreate,
    AnnouncementUpdate,
    AnnouncementOut,
    AdminAuthRequest,
    AdminAuthResponse,
)
from .auth import require_admin, validate_telegram_init_data, is_user_admin, is_dev_token
from . import crud, series as series_service


router = APIRouter(prefix="/api", tags=["events"])

@router.get("/health")
async def health_check():
    return {"status": "ok", "app": "REC Church TMA API"}

# --- Templates ---

@router.get("/templates", response_model=List[TemplateOut])
async def get_templates(db: AsyncSession = Depends(get_db)):
    return await crud.get_templates(db)

@router.post("/templates", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: TemplateCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    if await crud.get_template_by_id(db, payload.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Шаблон с таким id уже существует")
    return await crud.create_template(db, payload)

@router.put("/templates/{template_id}", response_model=TemplateOut)
async def update_template(
    template_id: str,
    payload: TemplateUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    template = await crud.get_template_by_id(db, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден")
    return await crud.update_template(db, template, payload)

@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    template = await crud.get_template_by_id(db, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден")
    await crud.delete_template(db, template)
    return None

# --- Recurring series ---

@router.get("/schedule", response_model=List[SeriesOut])
async def get_schedule(db: AsyncSession = Depends(get_db)):
    return await series_service.list_series(db, active_only=True)

@router.get("/series", response_model=List[SeriesOut])
async def list_series(
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    return await series_service.list_series(db)

@router.post("/series", response_model=SeriesOut, status_code=status.HTTP_201_CREATED)
async def create_series(
    payload: SeriesCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    return await series_service.create_series(db, payload)

@router.put("/series/{series_id}", response_model=SeriesOut)
async def update_series(
    series_id: int,
    payload: SeriesUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    series = await series_service.get_series(db, series_id)
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Серия не найдена")
    changes = payload.model_dump(exclude_unset=True)
    start = changes.get("start_date", series.start_date)
    end = changes.get("end_date", series.end_date)
    if end and start and end < start:
        raise HTTPException(status_code=422, detail="end_date раньше start_date")
    return await series_service.update_series(db, series, payload)

@router.delete("/series/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
    series_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    series = await series_service.get_series(db, series_id)
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Серия не найдена")
    await series_service.delete_series(db, series)
    return None

# --- Events ---

@router.get("/events", response_model=CategorizedEventsResponse)
async def list_events(db: AsyncSession = Depends(get_db)):
    # Materialize upcoming series occurrences for current calendar day
    await series_service.ensure_materialized(db)
    categorized = await crud.get_categorized_events(db)
    return categorized

@router.get("/events/{event_id}", response_model=EventOut)
async def get_event(event_id: int, db: AsyncSession = Depends(get_db)):
    event = await crud.get_event_by_id(db, event_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Событие не найдено")
    return event

@router.post("/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: EventCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    return await crud.create_event(db, payload)

@router.put("/events/{event_id}", response_model=EventOut)
async def update_event(
    event_id: int,
    payload: EventUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    event = await crud.get_event_by_id(db, event_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Событие не найдено")
    return await crud.update_event(db, event, payload)

@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    event = await crud.get_event_by_id(db, event_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Событие не найдено")
    await crud.delete_event(db, event)
    return None

# --- Announcements Endpoints ---

@router.get("/announcements", response_model=List[AnnouncementOut])
async def list_active_announcements(db: AsyncSession = Depends(get_db)):
    """Public endpoint: returns all active announcements sorted by priority and date."""
    return await crud.get_active_announcements(db)

@router.get("/announcements/all", response_model=List[AnnouncementOut])
async def list_all_announcements(
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Admin endpoint: returns all announcements (both active and hidden)."""
    return await crud.get_all_announcements(db)

@router.post("/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
async def create_announcement(
    payload: AnnouncementCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Admin endpoint: create a new announcement."""
    return await crud.create_announcement(db, payload)

@router.put("/announcements/{announcement_id}", response_model=AnnouncementOut)
async def update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Admin endpoint: update an announcement or toggle active status."""
    announcement = await crud.get_announcement_by_id(db, announcement_id)
    if not announcement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Объявление не найдено")
    return await crud.update_announcement(db, announcement, payload)

@router.delete("/announcements/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_announcement(
    announcement_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Admin endpoint: delete an announcement."""
    announcement = await crud.get_announcement_by_id(db, announcement_id)
    if not announcement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Объявление не найдено")
    await crud.delete_announcement(db, announcement)
    return None

@router.post("/auth/verify-admin", response_model=AdminAuthResponse)
async def verify_admin(payload: AdminAuthRequest):
    if is_dev_token(payload.dev_token):
        return AdminAuthResponse(
            ok=True,
            is_admin=True,
            user={"id": 1, "username": "dev_admin", "first_name": "Dev Administrator"},
        )

    if payload.init_data:
        is_valid, user = validate_telegram_init_data(payload.init_data)
        if is_valid and is_user_admin(user):
            return AdminAuthResponse(ok=True, is_admin=True, user=user)
        return AdminAuthResponse(ok=False, is_admin=False, error="Недостаточно прав администратора")

    return AdminAuthResponse(ok=False, is_admin=False, error="Не переданы данные авторизации")
