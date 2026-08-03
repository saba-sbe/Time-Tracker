# Time Tracker Backend

The Django 5.2 + Django REST Framework backend of the Time Tracker platform. It
exposes a JWT-protected REST API for a multi-tenant, workspace-first time
tracking domain, backed by Celery + Redis for asynchronous notification
processing and Server-Sent Events for realtime delivery.

> High-level product context, frontend, and architecture diagrams live in the
> root [`README.md`](../README.md). This document is the **technical backend
> reference** — it goes deeper into backend design decisions, code
> organization, and the engineering techniques used.

---

# Overview

The backend is responsible for:

- **Identity & authentication** — a custom `User` model keyed on mobile number,
  authenticated with rotating JWT tokens and blacklist-on-logout.
- **Multi-tenant data** — every domain object is scoped to a `Workspace`;
  visibility is derived from active, non-deleted `WorkspaceMembership` rows.
- **Time tracking domain** — clients, projects, tags, and `TimeEntry` records
  with start/stop semantics, a single-running-entry invariant, and a grouped
  timesheet view.
- **Notifications** — a `Notification` model and `create_notification` service
  used by multiple apps to inform members of lifecycle events; async delivery via
  Celery tasks and a streaming SSE endpoint.
- **Cross-cutting infrastructure** — soft-delete base model, versioned per-user
  response caching, global & scope-specific throttling, pagination, and an
  Unfold-styled admin with soft-delete actions.

**Architectural goals**

1. **Domain-driven app layout** — one Django app per bounded context under
   `apps/`, with shared infra in `core/` and project wiring in `config/`.
2. **Fat querysets, thin views** — domain visibility rules live on custom
   `QuerySet` classes (`visible_to(user)`, `running()`, `not_archived()`), so
  views stay declarative.
3. **Invariants in the database** — conditional `UniqueConstraint`s enforce
  business rules (unique active names, single running timer) at the DB level,
  not just in Python.
4. **Graceful degradation** — Celery imports are wrapped in fallback shims so
  the project runs even when Celery is not installed; development settings run
  tasks eagerly.

---

# Tech Stack

| Layer | Technology | Version |
|-------|------------|---------|
| Framework | Django | `>=5.2,<5.3` |
| REST API | Django REST Framework | `>=3.16,<3.17` |
| Auth | `djangorestframework-simplejwt` | `>=5.5,<5.6` |
| CORS | `django-cors-headers` | `>=4.7,<4.8` |
| Admin UI | `django-unfold` | `>=0.56,<1.0` |
| Forms | `django-crispy-forms` + `crispy-bootstrap5` | `2.4` / `2025.6` |
| Images | `Pillow` | `>=11.2,<11.3` |
| Async tasks | Celery | `>=5.4,<5.5` |
| Broker / backend | Redis (`redis` client) | `>=5.0,<6.0` |
| Database | SQLite (default; Postgres-ready) | — |
| Testing | Django `APITestCase` + pytest discovery | — |
| Python | 3.12+ | — |

`requirements/base.txt` pins an upper bound per package. `requirements.txt`
just re-exports `base.txt`.

---

# Architecture

```text
backend/
├── apps/          # One Django app per bounded context (domain + API)
│   └── <app>/
│       ├── models.py
│       ├── api/            # views.py, serializers.py, urls.py, permissions.py, throttles.py
│       ├── checks/         # per-app test modules (*_tests.py)
│       ├── admin.py
│       └── apps.py
├── config/        # Project wiring: settings, Celery, root URLconf, ASGI/WSGI
│   ├── settings/          # base.py / development.py / test.py
│   ├── celery.py           # Celery app with fallback shim
│   ├── checks/             # project-level config tests
│   ├── urls.py             # mounts auth + per-app API routers
│   ├── asgi.py / wsgi.py
│   └── __init__.py         # exports `celery_app`
├── core/          # Shared, app-agnostic infrastructure
│   ├── models/base.py     # TimestampedModel + SoftDeleteManager/QuerySet
│   ├── cache.py           # versioned per-user cache-key helpers
│   ├── pagination.py      # DefaultPagination (LimitOffset, max 100)
│   ├── admins/            # SoftDeleteAdmin + SoftDeleteListFilter
│   └── checks/            # infra-level tests (pagination)
├── templates/     # Server-rendered pages: landing, status, about, dashboard
├── tests/         # project-level structural tests
├── requirements/  # base.txt
├── manage.py
└── pyproject.toml  # pytest config
```

**Why this split**

- `apps/` keeps each domain model, serializer, viewset, permissions and tests
  in one place — easy to reason about and to extend.
- `core/` holds reusable building blocks (soft-delete, cache, pagination, admin
  mixins) that several apps depend on but that have no domain meaning of their
  own.
- `config/` is the only place that knows how the project is wired together
  (settings, Celery, root URLconf). Settings are split per environment so dev
  and test never accidentally ship to production.

---

# Application Modules

### `users`
- **Responsibility**: identity and authentication.
- **Models**: `User` — a custom user extending `AbstractBaseUser` +
  `PermissionsMixin` with `mobile` as `USERNAME_FIELD`, a custom `UserManager`,
  profile fields (name, email, birth date, description, profile picture) and a
  derived `full_name` property.
- **API**: register (returns access + refresh), login, refresh, logout
  (blacklists the refresh token), `me` (retrieve/update), profile-picture
  upload/delete via `MultiPartParser`, password change, and a user-by-mobile
  search endpoint used for inviting members.
- **Throttling**: `AuthRateThrottle` (`scope = "auth"`, `10/min`) guards
  register and login.

### `workspaces`
- **Responsibility**: the tenancy root and role-based access control.
- **Models**: `Workspace` (owned by a `User`) and `WorkspaceMembership`
  (`workspace × user` with `role ∈ {owner, admin, member}`, `is_active`,
  `joined_at`). A `post_save` signal auto-creates an owner membership when a
  workspace is created.
- **Permissions**: `apps/workspaces/permissions.py` exposes
  `get_workspace_role(user, workspace)` and `has_workspace_role(user, workspace,
  minimum_role)` backed by a `ROLE_RANK` map — the building block for
  object-level authorization across the API.
- **API**: `WorkspaceViewSet` (CRUD, `my_role` action, search + ordering) and
  `WorkspaceMembershipViewSet` (CRUD gated by admin role; mutating operations
  emit notifications to the affected user).

### `clients`
- **Responsibility**: client records inside a workspace.
- **Models**: `Client` — workspace-scoped, unique name per workspace
  (conditional `UniqueConstraint`), optional thumbnail.
- **API**: `ClientViewSet` (CRUD, search/ordering/workspace filter). Create and
  delete fan-out a notification to all active members of the workspace.

### `projects`
- **Responsibility**: projects within a workspace, optionally linked to a
  client.
- **Models**: `Project` — workspace-scoped, nullable `client` (with a `clean()`
  invariant: client must belong to the same workspace), `color`, `thumbnail`,
  `is_archived` flag.
- **API**: `ProjectViewSet` (CRUD, archive/unarchive/restore custom actions,
  filters by workspace/client/clients/is_archived, search, ordering). Create and
  delete notify workspace members.

### `tags`
- **Responsibility**: workspace-scoped labels applied to time entries.
- **Models**: `Tag` — unique name per workspace, `color` field.
- **API**: `TagViewSet` (CRUD, search/ordering/workspace filter). Create and
  delete notify workspace members.

### `time_entries`
- **Responsibility**: the core time tracking logic and the grouped timesheet.
- **Models**: `TimeEntry` — workspace × user × (optional) project × M2M `tags`,
  `start_time`, nullable `end_time`, auto-computed `duration`, `is_billable`.
  A partial `UniqueConstraint` enforces **at most one running entry
  (`end_time IS NULL`) per `(workspace, user)`**. `save()` derives `duration`,
  `stop()` finalizes the entry, and `clean()` validates time ordering and
  project workspace consistency.
- **API**: `TimeEntryViewSet` with rich query support (workspace, project,
  client, search across description/project/tag names, status `running|ended`,
  `started_after`/`started_before`, tag ids, ordering) plus custom actions
  `start`, `running`, `stop`, and `grouped`. The `list` action is overridden to
  return the **grouped timesheet payload** (entries grouped by date with
  `total_ms` per group and `server_now_ms` hints) — this is the payload consumed
  by the frontend.
- **Caching**: this is the only app that uses the versioned per-user cache. The
  cache version is **bumped on every mutation** (create / update / destroy /
  start / stop) so stale grouped responses are invalidated.

### `notifications`
- **Responsibility**: in-app notifications, async delivery, and realtime SSE.
- **Models**: `Notification` — per-user, `event_type`, `meta` (JSONField),
  `title`, `body`, `is_read`.
- **Service**: `create_notification(user, title, body, event_type, meta)` —
  used by `workspaces`, `clients`, `projects`, and `tags` to emit lifecycle
  notifications.
- **Celery tasks**: `create_notification_task(user_id, title, body)` and
  `cleanup_read_notifications(days=30)` (soft-deletes read notifications older
  than `days`; scheduled hourly via Beat).
- **API**: `NotificationViewSet` (read-only with `mark_read`, `mark_all_read`,
  `unread_count` actions), plus older list/seen endpoints, and the SSE pair:
  `stream-token/` (issues a short-lived random token cached for 5 minutes) and
  `stream/` (`StreamingHttpResponse` emitting `event: notification` /
  `event: ping` frames).

### `contact_notes`
- **Responsibility**: public contact-form submissions.
- **Models**: `ContactNote` — `name`, `email`, `message`, `is_reviewed`.
- **Form**: `ContactNoteForm` enforces a minimum message length (≥10 chars).
- **Admin**: reviewed via a `SoftDeleteAdmin` with a `is_reviewed` filter.
- This app has no REST API — it backs the server-rendered "About" page.

---

# Core Features

| Feature | Where | Notes |
|---------|-------|-------|
| Custom user model | `apps/users/models.py` | Mobile-as-username, custom `UserManager`, profile fields. |
| JWT auth (rotate + blacklist) | `config/settings/base.py` (`SIMPLE_JWT`) + `apps/users/api/views.py` | `ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`; logout blacklists the refresh token. |
| Auth throttling | `apps/users/api/throttles.py` | `AuthRateThrottle` (`scope="auth"`, `10/min`) on register/login. |
| Global throttling | `config/settings/base.py` | anon `60/min`, user `240/min`. |
| Workspace roles & permissions | `apps/workspaces/permissions.py`, `apps/workspaces/api/permissions.py` | `ROLE_RANK` map + `has_workspace_role(minimum_role)`; `CanManageWorkspace` DRF permission. |
| Workspace-based access control | every domain `QuerySet.visible_to(user)` | Filters through active, non-deleted memberships. |
| CRUD APIs | `ModelViewSet` per resource | Workspaces, memberships, clients, projects, tags, time entries. |
| Time tracking invariants | `apps/time_entries/models.py` | Partial `UniqueConstraint` for one running timer; `save()` computes `duration`; `stop()` finalizes. |
| Grouped timesheet | `TimeEntryViewSet.list` / `.grouped()` | Returns `{ groups: [{ key, total_ms, days: [...] }] }` + `server_now_ms`. |
| Notifications | `apps/notifications/` | Model + service + Celery tasks; emitted on membership, client/project/tag create/delete. |
| Server-Sent Events | `apps/notifications/api/views.py` | Token-gated `StreamingHttpResponse` at `/api/notifications/stream/`. |
| Celery background tasks | `apps/notifications/tasks.py` | `create_notification_task`, `cleanup_read_notifications`. |
| Celery Beat | `config/settings/base.py` (`CELERY_BEAT_SCHEDULE`) | `cleanup-read-notifications` runs every 3600s. |
| Per-user versioned cache | `core/cache.py` + `TimeEntryViewSet` | Cache key = `user:namespace:<version>:<sorted-query>`; `bump_user_cache_version` invalidates on writes. |
| Soft delete | `core/models/base.py` | `TimestampedModel` with `is_deleted`/`deleted_at`, `SoftDeleteManager` (excludes deleted by default), `hard_delete()`/`restore()`. |
| Pagination | `core/pagination.py` | `LimitOffsetPagination`-based; default limit 10, max 100. |
| Filtering | each `get_queryset` | Per-view query params (`workspace`, `search`, `ordering`, `status`, `client`, `tags`, `started_after/before`, …). |
| Admin customization | `core/admins/` + per-app `admin.py` | `SoftDeleteAdmin` with soft-delete/restore/hard-delete bulk actions and a `SoftDeleteListFilter`; Unfold-styled. |

> Note: there is no `drf-spectacular`/OpenAPI, no `django-filter` (filtering is
> manual), and no Redis `CACHES` backend configured — the cache currently uses
> Django's default local-memory backend. See **Future Improvements**.

---

# Database Design

The domain model is organized around **workspaces as the tenancy root**.
Everything a user can see is reachable through an active, non-deleted membership.

```text
User ──< WorkspaceMembership >── Workspace ──< Client
                                   │    └──< Project ── (optional client FK)
                                   └──< Tag
                                   └──< TimeEntry >── (optional project FK, M2M tags)
User ──< Notification
ContactNote (standalone)
```

Key relationships and invariants:

- **User → Workspace**: indirect, via `WorkspaceMembership`. The owner is also
  stored directly on `Workspace` (`owner FK`) and an owner membership is
  auto-created by a `post_save` signal.
- **WorkspaceMembership**: unique on `(workspace, user)` where `is_deleted=False`
  — a user can have at most one active membership per workspace.
- **Workspace/Client/Project/Tag**: each enforce a unique `name` per `workspace`
  via a *conditional* `UniqueConstraint` (only among non-deleted rows), so
  soft-deleted records don't block name reuse.
- **Project → Client**: nullable, `SET_NULL` on delete; `Project.clean()` and
  the serializer both validate that the client belongs to the same workspace.
- **TimeEntry**: scoped to `(workspace, user)`; nullable `project` (`SET_NULL`);
  M2M `tags`. A partial `UniqueConstraint` enforces at most one running entry per
  `(workspace, user)` where `end_time IS NULL AND is_deleted=False`.
- **Soft delete**: every domain model extends `TimestampedModel`, so all tables
  carry `created_at`, `updated_at`, `is_deleted`, `deleted_at`. The default
  manager hides deleted rows; `all_objects` exposes them (used by the admin).
- **Notification**: keyed by `user` (recipient); `event_type` + `meta` (JSON)
  describe the lifecycle event that produced it.

---

# API Design

**Architecture**: REST over DRF `ModelViewSet`s, registered with `DefaultRouter`
per app and mounted under `/api/<resource>/` in `config/urls.py`. Auth endpoints
live under `/api/users/` (and legacy session auth under `/auth/`).

**Authentication flow**: clients obtain `access` + `refresh` JWTs from
`/api/users/register/` or `/api/users/login/`, send `Authorization: Bearer
<access>`, refresh at `/api/users/token/refresh/` (rotation enabled, old refresh
blacklisted), and logout at `/api/users/logout/` (blacklists the supplied
refresh token).

**Serializers**: per-app `api/serializers.py`. Several serializers customize
`to_internal_value` to accept both `pk` and `pk_id` style fields
(`workspace`/`workspace_id`, `client`/`client_id`), provide `AbsoluteImageField`
to emit fully-qualified media URLs, and embed nested details
(`project_details`, `tag_details`, `client` summary) for the frontend.

**Viewsets**: each `get_queryset` starts from `<Model>.objects.visible_to(user)`
and applies manual filters (workspace, search, ordering, status, date ranges,
tag ids, …). `select_related` / `prefetch_related` are used to keep the grouped
timesheet payload N+1-free.

**Permissions**: `IsAuthenticated` is the global default. Workspace mutations
(membership add/update/remove) require `has_workspace_role(user, workspace,
"admin")` and raise `PermissionDenied` otherwise; `CanManageWorkspace` is also
available as a DRF object-level permission. Object visibility is enforced
through `visible_to(user)`, so a user can never reach a workspace they don't
belong to.

**Validation**: cross-field invariants are validated in the serializer's
`validate()` (workspace access, duplicate names per workspace, project/tags
belong to the same workspace, end > start, no second running timer) and mirrored
on the model with `clean()` and conditional `UniqueConstraint`s.

**Pagination**: `core.pagination.DefaultPagination` (limit/offset, default 10,
max 100) is the global default. The `TimeEntryViewSet.list` action **overrides**
pagination to return the grouped timesheet payload instead.

**Filtering**: manual query-param parsing in each viewset (no `django-filter`).
Supported params are stable and enumerated in each viewset's `get_queryset`.

---

# Authentication & Authorization

**Authentication method**: JWT via `djangorestframework-simplejwt`, configured
globally as the only `DEFAULT_AUTHENTICATION_CLASSES`.

**JWT flow**

1. `POST /api/users/register/` → creates the user and returns
   `{ ...user, access, refresh }`.
2. `POST /api/users/login/` → `{ mobile, password }` → `{ access, refresh }`.
3. `POST /api/users/token/refresh/` → issues a new access token and a **rotated**
   refresh token; the old refresh is **blacklisted**.
4. `POST /api/users/logout/` → blacklists the provided refresh token and returns
   `204 No Content`.

**Permissions**: `IsAuthenticated` is the default. Public endpoints
(`register`, `login`, `refresh`) use `AllowAny`.

**Role-based access**: workspace roles `owner / admin / member` are compared
through a `ROLE_RANK` map. Workspace-membership mutations require
`has_workspace_role(..., "admin")`; reading a resource requires being a member
(enforced by `visible_to`). The owner is implicitly the highest role.

---

# Background Processing

**Celery app** (`config/celery.py`): instantiated as `time_tracker`, configured
from `django.conf:settings` under the `CELERY_` namespace, and
`autodiscover_tasks()` picks up `tasks.py` in each app. A fallback `_FallbackCelery`
shim lets the project import when Celery isn't installed (decorated functions run
synchronously via `delay = inner`).

**Tasks** (`apps/notifications/tasks.py`):

| Task | Purpose |
|------|---------|
| `create_notification_task(user_id, title, body)` | Creates a `Notification` for a user asynchronously. |
| `cleanup_read_notifications(days=30)` | Soft-deletes read notifications whose `updated_at` is older than `days`; returns the deletion count. |

**Beat schedule** (`config/settings/base.py` → `CELERY_BEAT_SCHEDULE`): the
`cleanup-read-notifications` task runs every **3600 seconds**, calling
`apps.notifications.tasks.cleanup_read_notifications`.

**Redis**: configured as broker (`redis://localhost:6379/0`) and result backend
(`redis://localhost:6379/1`). In development, `CELERY_TASK_ALWAYS_EAGER=True`
runs tasks inline so the app works without a worker/beat process.

---

# Caching

A **per-user, versioned response cache** is implemented in
`core/cache.py` and used by the timesheet endpoint.

- **Key construction**: `time-tracker:user:<user_id>:<namespace>:v<version>:<sorted-query-params>`.
  Query params are sorted and URL-encoded so the same filter set always hits the
  same key regardless of parameter order (`request_cache_key`).
- **Versioning**: each `(user, namespace)` has a version counter stored in the
  cache. `bump_user_cache_version(user_id, namespace)` increments it on every
  write — so all previously-cached responses for that user become unreachable
  and are effectively invalidated.
- **Usage**: `TimeEntryViewSet.grouped()` reads from the cache via
  `get_cached_response` and writes with `set_cached_response` (default
  timeout 60s). The `cache_namespace` is `"timesheet"`, and
  `perform_create` / `perform_update` / `perform_destroy` / `start` / `stop`
  all call `bump_user_cache_version`.

The **SSE token** for the notification stream is also cached (key
`notifications:sse:<token>`, value = user id, TTL 300s).

> The cache backend is currently Django's default **local-memory** cache; for
  multi-process/multi-replica deployments this should be switched to Redis (see
  **Future Improvements**).

---

# Testing

**Approach**: integration-focused `APITestCase` suites that exercise the REST
API end-to-end through the Django test client, plus a few `SimpleTestCase`
modules for pure config/pagination checks. Authenticated requests use
`force_authenticate` or JWT bearer tokens. `cache.clear()` is called in `setUp`
where caching is involved.

**Organization**: tests live in **per-app `checks/` packages**
(e.g. `apps/users/checks/auth_api_tests.py`), plus `core/checks/`,
`config/checks/`, and a `tests/` package for project-level structural checks.
All test files match the `*_tests.py` glob — compatible with pytest discovery
configured in `pyproject.toml`.

**Test settings**: `config/settings/test.py` extends `development`, forces fast
`MD5PasswordHasher` and `CELERY_TASK_ALWAYS_EAGER=True` so Celery tasks run
inline during tests.

**Coverage of suites**

| Suite | Covers |
|-------|--------|
| `auth_api_tests` / `throttling_api_tests` | register, login, refresh, logout, me, profile picture, password change, search, throttle scope & 429 behavior |
| `workspace_api_tests` | workspace creation, membership visibility, role enforcement, notification-on-add |
| `client_api_tests` / `project_api_tests` / `tag_api_tests` | CRUD visibility, duplicate-name rejection, cross-workspace rejection, lifecycle notifications, project archive action |
| `time_tracking_api_tests` | start / running / stop, invalid time range, attaching tags |
| `timesheet_api_tests` / `timesheet_filter_tests` | grouped payload shape, group key, totals, filters (project/search/status/date/ordering) |
| `cache_api_tests` | cached shape, invalidation on create/delete, no cross-user leakage, filtered scope |
| `notification_api_tests` / `notification_task_tests` | service + task creation, list/read/unread_count isolation, eager task delay, unknown-user rejection |
| `sse_api_tests` | token auth, invalid-token rejection, streaming response, `event: notification` frame |
| `celery_beat_tests` | cleanup task soft-deletes old read rows, keeps unread, returns count, beat schedule registration |
| `celery_config_tests` | celery app name, broker/backend URLs, eager mode in development |
| `core/pagination_api_tests` | default/limit/offset/max_limit and response shape |

**Running tests**

```bash
# From the backend/ directory
pytest                                 # pytest discovery (picks up *_tests.py)
python manage.py test apps.users.checks   # Django test runner on a specific path
python manage.py test                     # full suite (won't auto-discover *_tests.py
                                         #   unless added via TEST_RUNNER / custom labels)
```

`pyproject.toml` sets `DJANGO_SETTINGS_MODULE = "config.settings.test"` for
pytest runs.

---

# Local Development

> All commands run from the `backend/` directory.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate                 # Windows PowerShell
# source .venv/bin/activate            # macOS / Linux

# 2. Install dependencies
pip install -r requirements.txt        # re-exports requirements/base.txt

# 3. Apply migrations
python manage.py migrate

# 4. Create a superuser (mobile is the username field)
python manage.py createsuperuser

# 5. Run the development server
python manage.py runserver             # http://localhost:8000
#    Admin:                            http://localhost:8000/admin/
```

**Celery (optional — requires a running Redis)**

```bash
# 6. Start a worker
celery -A config worker -l info

# 7. Start Beat (scheduled tasks)
celery -A config beat -l info
```

> If Redis/Celery are not running, development settings set
> `CELERY_TASK_ALWAYS_EAGER=True`, so `create_notification_task` /
> `cleanup_read_notifications` run inline. The SSE token and versioned cache
> use Django's default local-memory cache, so they work without Redis in
> single-process development.

**Environment notes**

- `config/settings/development.py` enables `DEBUG`, allows `localhost`,
  `127.0.0.1`, `testserver`, configures CORS for the Vite dev server
  (`http://localhost:5173`, `http://127.0.0.1:5173`), and forces eager Celery.
- `config/settings/test.py` adds a fast `MD5PasswordHasher` and keeps Celery
  eager.

---

# Project Structure

```text
backend/
├── apps/                       # Domain apps (one per bounded context)
│   ├── users/                  #   custom user + auth API + throttles
│   ├ �─ workspaces/             #   workspace + membership, role permissions, signals
│   ├── clients/                #   workspace-scoped clients
│   ├── projects/               #   projects (optional client), archive actions
│   ├── tags/                   #   workspace-scoped tags
│   ├── time_entries/           #   time entries + grouped timesheet + versioned cache
│   ├── notifications/          #   notification model/service/tasks + SSE stream
│   └── contact_notes/          #   public contact form (template-only)
├── config/                     # Project wiring
│   ├── settings/               # base.py / development.py / test.py
│   ├── celery.py               # Celery app (with fallback shim)
│   ├── urls.py                 # mounts admin + auth + /api/* routers
│   ├── asgi.py / wsgi.py
│   └── checks/                 # project-level config tests
├── core/                       # Shared infrastructure
│   ├── models/base.py          # TimestampedModel + SoftDeleteManager/QuerySet
│   ├── cache.py                # versioned per-user cache keys
│   ├── pagination.py           # DefaultPagination (limit/offset, max 100)
│   ├── admins/                 # SoftDeleteAdmin + SoftDeleteListFilter
│   └── checks/                 # pagination tests
├── templates/                  # landing, status, about, dashboard pages
├── tests/                      # project-level structural tests
├── requirements/              # base.txt (single source of pins)
├── manage.py
├── pyproject.toml              # pytest config (config.settings.test)
└── requirements.txt            # re-exports base.txt
```

---

# Future Improvements

Realistic next steps grounded in the current implementation:

- **Switch the cache backend to Redis** — set `CACHES` to a Redis backend so
  the SSE token cache and the versioned timesheet cache work across processes
  and replicas (currently local-memory only).
- **Externalize configuration** — move `SECRET_KEY`, `DATABASES`, `CORS_*`,
  and Celery/Redis URLs to environment variables (e.g. `django-environ`); in
  `base.py` they are hardcoded for local development.
- **Move to PostgreSQL** — the models are already Postgres-ready; only the
  `DATABASES` setting needs swapping.
- **Add `drf-spectacular`** — generate OpenAPI/Swagger from the existing
  viewsets so the API is self-describing.
- **Introduce `django-filter`** — replace the manual query-param parsing in each
  `get_queryset` with declarative `FilterSet`s for consistency and reuse.
- **Expand notification triggers** — currently only workspace-membership and
  client/project/tag create/delete emit notifications; time-entry events
  (e.g. long-running timer, project archived) are natural candidates.
- **Realtime SSE with proper keep-alive** — the current stream emits a fixed
  number of frames then closes; a long-lived connection with periodic pings and
  per-user event fan-out would be more production-grade.
- **Branch coverage in CI** — wire the `checks/` suites into a GitHub Actions
  workflow running `pytest` + `ruff`/`flake8` on every push.
- **Dockerize** — add a `Dockerfile` and `docker-compose.yml` for `web`,
  `worker`, `beat`, and `redis` so the full stack runs with one command.
- **Per-tenant indexes & soft-delete cleanup task** — add a periodic task to
  hard-delete long-soft-deleted rows, and add composite indexes on
  `(workspace_id, is_deleted)` for the most-filtered querysets.
