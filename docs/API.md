# REC API contract (v2)

Single source of truth between `admin_bot` (FastAPI) and `web_app` (React). All paths are under `/api`.
Dates are `YYYY-MM-DD`, times `HH:MM`, both in church local time (Europe/Minsk, UTC+3).
`weekday` uses Python convention: **0 = Monday … 6 = Sunday**.

## Auth

Admin endpoints accept either header:
- `X-Telegram-Init-Data: <Telegram.WebApp.initData>` (inside Telegram; user must be in `ADMIN_TELEGRAM_IDS`)
- `Authorization: Bearer <DEV_ADMIN_TOKEN>` (local dev outside Telegram)

`POST /auth/verify-admin` body `{init_data?: string, dev_token?: string}` →
`{ok: bool, is_admin: bool, user?: object, error?: string}`. Inside Telegram the web app calls this
automatically with `init_data`; the dev-token form is only shown outside Telegram.

Errors: `{detail: string}` or FastAPI validation `{detail: [{loc, msg, type}]}` (422).

## Events (concrete dated occurrences)

`Event`:
```
id: int
series_id: int | null        # set when generated from a recurring series
template_id: str | null
category: str                 # sunday_service | home_group | prayer | youth | men | holiday | standard
title_ru, title_en, description_ru, description_en, location_ru, location_en: str
date: "YYYY-MM-DD", time: "HH:MM"
speaker, stream_url, chat_url, registration_url, image_url: str | null
is_cancelled: bool            # public lists never include cancelled events
is_customized: bool           # occurrence edited by admin; series regeneration leaves it alone
created_at: datetime
```

- `GET /events` (public) → `{week: Event[], month: Event[], archive: Event[], total_active, total_archive}`
  - week: today … today+7, month: > today+7 (any future), archive: past 7 days (most recent first).
  - Recurring series are materialized ahead (at least 42 days) before this responds.
- `GET /events/{id}` (public) → Event | 404 (cancelled events return 404)
- `POST /events` (admin) → 201 Event — one-off event
- `PUT /events/{id}` (admin) partial update → Event. Editing a series occurrence sets `is_customized=true`.
- `DELETE /events/{id}` (admin) → 204. One-off: deleted. Series occurrence: marked `is_cancelled` so it is not regenerated.

## Recurring series

`Series`:
```
id: int
template_id: str | null
category, title_ru, title_en, description_ru, description_en, location_ru, location_en: str
speaker, stream_url, chat_url, registration_url, image_url: str | null
weekday: 0..6, time: "HH:MM"
start_date: "YYYY-MM-DD", end_date: "YYYY-MM-DD" | null
is_active: bool
created_at: datetime
```

- `GET /schedule` (public) → active Series[] sorted by weekday (Mon→Sun) then time. Powers the home "weekly schedule".
- `GET /series` (admin) → all Series[] (including inactive)
- `POST /series` (admin) → 201 Series (immediately materializes occurrences)
- `PUT /series/{id}` (admin) partial → Series. Future, non-customized, non-cancelled occurrences are regenerated;
  past occurrences are untouched.
- `DELETE /series/{id}` (admin) → 204. Deletes the series and its future non-customized occurrences; past ones stay.

## Templates (presets for the admin form, stored in DB)

`Template`: `{id: str (slug), category, title_ru, title_en, description_ru, description_en, default_time,
location_ru, location_en, speaker?, chat_url?, stream_url?}`

- `GET /templates` (public) → Template[]
- `POST /templates` (admin) → 201 · `PUT /templates/{id}` (admin) → Template · `DELETE /templates/{id}` (admin) → 204

## Announcements (unchanged)

`GET /announcements` (public, active only), `GET /announcements/all` (admin), `POST /announcements`,
`PUT /announcements/{id}`, `DELETE /announcements/{id}` (admin). Fields: `id, category (info|team|baptism|urgent),
badge_ru, badge_en, title_ru, title_en, text_ru, text_en, action_type (none|team|url|event), action_url,
action_label_ru, action_label_en, is_active, priority, created_at`.

## Misc

- `GET /health` → `{status: "ok", ...}`
