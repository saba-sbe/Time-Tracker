# Time Tracker

A workspace-first, multi-tenant time-tracking platform built on **Django 5.2** and
**Django REST Framework**. Teams organize work inside workspaces, manage clients
and projects, tag time entries, and review a timesheet grouped by day with running
totals. The backend is a JWT-protected REST API backed by **Celery + Redis** for
async notifications and **Server-Sent Events** for realtime streaming, with a
per-user versioned caching layer. The frontend is a React 19 + TypeScript SPA
that consumes the API.

---

## Project Overview

Time Tracker solves the problem of tracking time **across multiple teams and
projects** under a single multi-tenant model. A user authenticates with a
mobile-number account, joins or owns workspaces, and within each workspace can
create clients and projects, define tags, start/stop time entries (with a single
running entry enforced per user per workspace), review a grouped timesheet, and
receive realtime notifications for membership and lifecycle events over SSE.

This project demonstrates **end-to-end backend engineering**: a custom user
model, role-based authorization, soft-delete data modeling, unique constraints
for business invariants, async task processing, cache invalidation strategies,
a custom realtime transport, and a layered test suite — all wired into a clean
Django app structure.

---

## Key Backend Highlights

> Backend engineering skills demonstrated in this repository. Each item maps to
> real code in `backend/`.

| Area | What's implemented |
|------|--------------------|
| **Django architecture** | Split settings (`base` / `development` / `test`), app-per-domain layout under `apps/`, shared `core/` package for reusable model bases, pagination, cache helpers and admin mixins. |
| **DRF REST API** | `ModelViewSet`-based resources for workspaces, memberships, clients, projects, tags, time entries and notifications, each with filtering, search, ordering and custom actions. |
| **Custom user model** | `apps.users.User` extends `AbstractBaseUser` + `PermissionsMixin` with **mobile number as `USERNAME_FIELD`** and a custom `UserManager`. |
| **JWT authentication** | `djangorestframework-simplejwt` with **rotating refresh tokens** + **blacklist on logout** (`ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`). |
| **Throttling** | Global anon `60/min` and user `240/min`, plus an `auth` scope at `10/min` on register/login via a custom `AuthRateThrottle`. |
| **Database modeling** | Soft-delete `TimestampedModel` base (`is_deleted` + `deleted_at`), custom `SoftDeleteManager` / `SoftDeleteQuerySet`, conditional `UniqueConstraint`s to enforce business invariants. |
| **Permissions & roles** | Workspace roles `owner / admin / member` with a `ROLE_RANK` helper and `has_workspace_role(user, workspace, minimum_role)` for object-level authorization. |
| **Multi-tenant design** | Every domain model is workspace-scoped; querysets expose `.visible_to(user)` which filters through active, non-deleted memberships. |
| **Time tracking logic** | `TimeEntry` auto-computes `duration` on save, a single running entry is enforced by a partial `UniqueConstraint`, and `stop()` + `full_clean()` guard invariant consistency. |
| **Background jobs** | Celery 5.4 + Redis: `create_notification_task` and `cleanup_read_notifications`, with a graceful fallback when Celery is unavailable. |
| **Scheduled tasks** | Celery Beat schedule runs `cleanup_read_notifications` hourly (`CELERY_BEAT_SCHEDULE`). |
| **Redis usage** | Celery broker + result backend (`redis://localhost:6379/0` and `/1`); also used implicitly for the SSE token cache. |
| **Notifications** | A `Notification` model + `create_notification` service used across workspaces, clients, projects and tags to inform active members of lifecycle events. |
| **Realtime (SSE)** | `StreamingHttpResponse` notification stream at `/api/notifications/stream/` gated by a short-lived (5 min) random token, emitting `event: notification` and `event: ping`. |
| **Caching strategy** | Per-user **versioned cache keys** (`core.cache`) keyed by namespace + sorted query params; `bump_user_cache_version` invalidates the timesheet on every write/stop/start/destroy. |
| **Testing** | Django test runner + pytest discovery (`pyproject.toml`), per-app `checks/` test modules covering auth, throttling, workspaces, time tracking, timesheet filters, notifications, SSE, Celery beat and cache. |

---

## Features

### Backend Features

- **Custom user model** with mobile-number as the username field (`apps/users/models.py`).
- **JWT auth**: rotating refresh tokens, blacklisted on logout, custom register/login/logout/me endpoints.
- **Auth throttling** (`10/min` on auth endpoints) plus global anon `60/min` and user `240/min` throttling.
- **Workspace + membership model** with `owner / admin / member` roles and a role-rank permission helper (`apps/workspaces/permissions.py`).
- **Soft-delete** base model (`core/models/base.py`): `delete()` sets `is_deleted` + `deleted_at`; `hard_delete()` and `restore()` are supported; the default `objects` manager excludes deleted rows.
- **Domain apps**: `users`, `workspaces`, `clients`, `projects`, `tags`, `time_entries`, `notifications`, `contact_notes`.
- **Time tracking**: start/stop a running entry; a single running entry per user per workspace is enforced by a partial `UniqueConstraint`; `duration` is auto-computed on save.
- **Timesheet grouping**: `TimeEntryViewSet.list` returns a grouped payload (entries grouped by day with `total_ms` per group and server-time hints).
- **Notifications service + Celery tasks**: `create_notification_task` and a Beat-scheduled hourly cleanup of read notifications older than 30 days.
- **Server-Sent Events** notification stream with a short-lived token (`/api/notifications/stream/`).
- **API caching**: per-user versioned cache keys (`core/cache.py`) keyed by namespace + sorted query params; the cache version is bumped on every mutating operation so stale pages are invalidated.
- **Unfold admin** styled as "Time Tracker Admin".
- **CORS** configured for the Vite dev server (`localhost:5173`).
- **Settings split** into `base` / `development` / `test`; the test profile enables `MD5PasswordHasher` and eager Celery for speed.

### Frontend Features

- **React 19 + TypeScript + Vite 7** SPA with `react-router-dom` v7.
- **Tailwind CSS v4** (via `@tailwindcss/vite`) with a light/dark theme provider.
- **JWT session management** in `localStorage` with transparent access-token refresh and auto-redirect to `/auth` on failure.
- **Rate-limit handling**: on `429` the client activates a lock and routes to a dedicated `/rate-limit` page.
- **Typed API client** (`src/api/client.ts`) normalizing the backend's custom grouped payload into a standard list response.
- **API modules** per resource: `users`, `workspaces`, `clients`, `tags`, `projects`, `timeEntries`, `notifications` (SSE), `cache`.
- **Context providers**: `AppContext`, `WorkspaceContext`, `NotificationsContext` (SSE consumer), `ThemeProvider`.
- **Feature pages**: Auth, Profile, Workspaces (list/create/detail/edit), Clients, Projects (create/edit), Tags, Timesheet, Notifications, RateLimit, Landing, Terms. Progressive stage gating via `VITE_TIME_TRACKER_STAGE`.
- **Recharts** for charts, **react-multi-date-picker** for the Jalali date picker, **Sonner** for toasts, **Headless UI** primitives, **Lucide** icons.

---

## Architecture Overview

```text
 React SPA  ──HTTP/JWT──▶  REST API (DRF)  ──▶  Django (apps + core)  ──▶  PostgreSQL-capable DB
       │                        │                      │
       │                        │                      ├─▶  Redis  (Celery broker + result backend)
       │                        │                      ├─▶  Celery worker (async notifications)
       │                        │                      ├─▶  Celery Beat (hourly cleanup)
       │                        └──── SSE (stream) ◀───┤
       └──── EventSource ──────────────────────────────┘
```

### Folder structure

```text
time-tracker/
├── README.md                     # this file
├── backend/                      # Django REST API + Celery
│   ├── apps/                     # one app per domain
│   │   ├── users/                # custom user (mobile login), auth API, throttles
│   │   ├── workspaces/           # workspace + membership model, role permissions
│   │   ├── clients/              # clients scoped to a workspace
│   │   ├── projects/            # projects (optionally linked to a client)
│   │   ├── tags/                 # workspace-scoped tags
│   │   ├── time_entries/         # time entries, start/stop, grouped timesheet, cache
│   │   ├── notifications/        # notification model, service, Celery tasks, SSE
│   │   └── contact_notes/        # contact form messages
│   ├── config/                   # project settings, Celery, root URLconf, ASGI/WSGI
│   ├── core/                     # shared base model, cache, pagination, admin mixins
│   ├── templates/                # server-rendered pages (landing, dashboard, etc.)
│   ├── requirements/             # base.txt (requirements.txt includes it)
│   ├── tests/                    # project-level structural tests
│   ├── manage.py
│   └── pyproject.toml            # pytest config (DJANGO_SETTINGS_MODULE=config.settings.test)
└── frontend/                     # React 19 + TypeScript + Vite SPA
    ├── src/
    │   ├── api/                  # typed API client + resource modules
    │   ├── components/           # Navbar, Sidebar, Modal, Pagination, UI primitives
    │   ├── config/               # API base URL + stage gating
    │   ├── context/              # App / Workspace / Notifications providers
    │   ├── hooks/                # useTranslation, etc.
    │   ├── lib/                  # session, rateLimit, cache, queryParams, permissions
    │   ├── locales/              # en.ts
    │   ├── pages/                # route-level screens
    │   ├── types/                # shared TS types
    │   ├── App.tsx               # router + layout
    │   └── main.tsx              # entrypoint
    ├── index.html
    └── vite.config.ts
```

---

## Tech Stack

### Backend (primary)

| Layer | Technology |
|-------|------------|
| Framework | Django 5.2 |
| API | Django REST Framework 3.16 |
| Auth | `djangorestframework-simplejwt` 5.5 (JWT access + rotating refresh, blacklisted on logout) |
| Async | Celery 5.4 |
| Broker / Result backend | Redis 5.x |
| Cache | Django cache framework (Redis-ready) |
| Database | SQLite (default; `db.sqlite3` — swap to PostgreSQL for production) |
| Admin | `django-unfold` |
| Forms / media | `django-crispy-forms` + `crispy-bootstrap5`, `Pillow` |
| CORS | `django-cors-headers` |
| Testing | Django test runner + `pytest`-style discovery, per-app `checks/` modules |

### Frontend

| Layer | Technology |
|-------|------------|
| UI | React 19 |
| Language | TypeScript 5.9 |
| Bundler | Vite 7 |
| Routing | React Router 7 |
| Styling | Tailwind CSS 4 (via `@tailwindcss/vite`) |
| HTTP | Axios |
| Charts | Recharts |
| Dates | react-multi-date-picker |
| Toasts / UI | Sonner, Headless UI, Lucide icons |
| Tooling | ESLint 9 (flat config), PostCSS, `tsc` project references |

---

## Documentation

Detailed documentation lives next to each app:

- **Backend (technical reference, architecture, API, tests):** [`backend/README.md`](./backend/README.md)
- **Frontend (SPA structure, API client, stage gating):** [`frontend/README.md`](./frontend/README.md)

---

## Setup (quick overview)

Detailed instructions are in `backend/README.md` and `frontend/README.md`.

```powershell
# Backend (Django + Celery + Redis)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
cd backend
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # uses mobile as the username
python manage.py runserver         # http://localhost:8000

# Optional Celery worker + beat (Redis required)
celery -A config worker -l info
celery -A config beat  -l info

# Frontend (React + Vite)
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

> In development `CELERY_TASK_ALWAYS_EAGER = True`, so notification tasks run
> inline if a Celery worker is not running. To use the real worker/beat, start
> Redis and run the two `celery` commands above.

---

## Future Improvements

- **Production database** — swap SQLite for PostgreSQL (the models are already Postgres-ready).
- **Externalized configuration** — move `SECRET_KEY`, `DATABASES`, `CACHES`, CORS and Redis URLs to environment variables (e.g. `django-environ`); they are currently in `config/settings/*.py`.
- **Redis cache backend** — set `CACHES` to Redis so SSE tokens and cache versions work across processes/replicas (currently the default local-memory cache).
- **Dockerization** — add a `Dockerfile` and `docker-compose.yml` (web + worker + beat + redis).
- **CI/CD** — add GitHub Actions for backend tests, lint and type checks.
- **API documentation** — enable `drf-spectacular` for OpenAPI/Swagger.
- **Notification delivery for time tracking events** — currently only workspace-membership, client/tag/project create/delete emit notifications.
- **Test coverage** — expand the per-app `checks/` suites and add frontend unit tests (Vitest + Testing Library).
- **Persian localization** — `src/locales/fa.ts` is referenced by `frontend/README.md` but not present in the repo.

---

## License

No license file is present in the repository. All rights are reserved by default.
Add a `LICENSE` file (e.g. MIT) before publishing.
