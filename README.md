# Time Tracker

**English** | [فارسی](README.fa.md)

A workspace-based time tracking app. People create workspaces with their team, organize work into clients, projects and tags, track time with a timer or manual entries, and review it in a daily and weekly timesheet.

> **My part:** the whole backend (REST API, database design, permissions, background jobs, tests, Docker setup).
> **Not my part:** the frontend. It is the open Qlockify React client, which I connected to my API. See [Credits](#credits).

![Timesheet](docs/screenshots/08-timesheet.png)

## How it works

A walkthrough of the app. The captions explain what the backend does behind each screen.

### 1. Sign in

![Landing page](docs/screenshots/01-landing.png)

The landing page of the frontend.

![Sign in](docs/screenshots/02-login.png)

Users register and sign in with a mobile number and a password. The API returns a short-lived access token and a refresh token (JWT). Refresh tokens are blacklisted on logout, and the login endpoint is rate limited.

### 2. Create a workspace and invite people

![Create workspace](docs/screenshots/03-workspace-create.png)

Everything in the app lives inside a workspace. When creating one, you give it a name, a description and a thumbnail, and you find other users by their mobile number. The user search is rate limited and returns only a few public fields of active users.

![Workspace roles](docs/screenshots/04-workspace-roles.png)

Each member gets a role: **Owner**, **Admin** or **Member**. The API checks the role on every request. Only an owner can assign the owner role.

### 3. Set up clients, tags and projects

![Clients](docs/screenshots/05-clients.png)

**Clients** have a name, notes and an optional image. The list supports search, sorting and pagination. Creating clients and projects is limited to admins and owners.

![Tags](docs/screenshots/06-tags.png)

**Tags** have a color and are used to label time entries. Any member can create tags.

![Projects](docs/screenshots/07-projects.png)

**Projects** belong to a client. You can filter them by client and archive the ones that are finished (archived projects are hidden unless you switch the toggle).

Every time a client, tag or project is created, the API creates a notification for the workspace members through a Celery task (see step 5).

### 4. Track time

![Timesheet](docs/screenshots/08-timesheet.png)

Start a timer from the top bar (description, project, tags), or add an entry by hand. The timesheet below it can be searched and filtered by date, client, project and tags. The API groups entries by day and returns the total time per day and for the week.

![Timer stopped](docs/screenshots/09-timer-stopped.png)

Stopping the timer saves the entry. A user can have only one running timer at a time. This is enforced by a database constraint, so it also holds when two requests arrive together.

### 5. Notifications and the admin panel

![Admin: notifications](docs/screenshots/11-admin-notifications.png)

Events such as "New client added", "New tag added" and "New project added" are stored as notifications, with a read or unread state for every user. The frontend receives new ones live over Server-Sent Events (SSE). This screenshot is the Django admin, which shows the data the API created.

![Admin: time entries](docs/screenshots/10-admin-time-entries.png)

The time entries from the timesheet are stored in PostgreSQL with their workspace, user, project, start time and end time. The admin panel is useful for checking the data and for support work.

## Features

- **Auth:** register, login, token refresh and logout (JWT). Tokens are blacklisted on logout. Login and user search are rate limited.
- **Workspaces and roles:** every workspace has an owner, admins and members. Permissions are checked on each endpoint.
- **Clients, projects, tags:** scoped to a workspace, with search, sorting, pagination and soft delete. Projects can be archived.
- **Time tracking:** start and stop a timer, or add entries manually.
- **Timesheet:** entries grouped by day and week, with search and filters by date, client, project and tags.
- **Notifications:** created by Celery tasks and delivered live with Server-Sent Events (SSE). A Celery beat job removes old read notifications every hour.
- **Tests:** 178 automated tests (pytest). They pass on SQLite and on PostgreSQL.

## Architecture

```mermaid
flowchart LR
  Browser --> Frontend["React app (nginx)"]
  Frontend -->|REST + JWT| API["Django REST API"]
  API --> DB[("PostgreSQL")]
  API --> Redis[("Redis: cache + broker")]
  Redis --> Worker["Celery worker + beat"]
  Worker --> DB
  API -.->|SSE| Browser
```

Code layout:

```
backend/
  apps/      users, workspaces, clients, projects, tags, time_entries, notifications
  config/    settings (development / base / test) and Celery setup
  core/      shared helpers: pagination, cache keys, permissions
frontend/    Qlockify React client (not my code)
docker-compose.yml    db, redis, web, worker, beat, frontend
```

## Design decisions

- **One running timer per user, enforced by the database.** A partial unique constraint (`end_time IS NULL`, not deleted) guarantees it even when two requests arrive at the same time. The API turns the database error into a clean `400` instead of a `500`.
- **Indexes for the hot queries.** Composite indexes on time entries `(user, workspace, start_time)`, on notifications `(user, is_read)` and on active memberships.
- **Cached timesheet, but never the running timer.** The grouped timesheet is cached in Redis with hashed keys. A running timer is excluded because the frontend starts its live clock from the server time in that response.
- **SSE instead of WebSockets.** Notifications only flow from server to browser, so SSE is simpler. Browsers cannot send an `Authorization` header with `EventSource`, so the API issues a short-lived stream token first.
- **Roles with clear rules.** Owner, admin and member. Only an owner can assign the owner role. Members can create tags but not clients or projects. An item cannot be moved to another workspace after it is created.
- **Real validation on uploads.** Profile pictures go through `ImageField`, so a text file renamed to `.png` is rejected. Passwords go through Django's validators, including similarity to the user's own data.
- **Rate limiting.** Separate throttles for authentication and for user search (to make user enumeration harder). The `Retry-After` header is exposed to the frontend through CORS.

## Run it with Docker


```bash
git clone https://github.com/saba-sbe/Time-Tracker.git
cd Time-Tracker
cp .env.example .env     
docker compose up --build
```

Then open:

| What | Address |
|------|---------|
| App | http://localhost:3000 |
| API | http://localhost:8000/api/ |
| Admin | http://localhost:8000/admin/ |


## Known limitations

- The SSE stream checks the database every 2 seconds for about 25 seconds, then the browser reconnects. Redis pub/sub would push events instantly and use fewer resources.
- In Docker, Django serves uploaded files itself. This is fine for a demo; production should use object storage (S3) or nginx.
- There is no hosted demo. The project runs locally with Docker.

## Tech stack

Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, PostgreSQL 16, Redis, Celery, gunicorn, pytest, Docker Compose.
Frontend: React, TypeScript, Vite, nginx.

## Credits

The frontend comes from the [Qlockify](https://git.amiirkhl.ir/Qlockify/qlockify-frontend-deployment) project. Its original description is in [`frontend/README.md`](frontend/README.md). I only changed small things (build setup and the feature-stage default) so it works with my backend.
