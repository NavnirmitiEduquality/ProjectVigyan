# Project Vigyan

Project Vigyan is a school-programme management system for planning, delivering, and reviewing STEM teaching activities. The repository contains a FastAPI backend, a Vue 3 management web application, and PostgreSQL; it does not contain a mobile application.

## What is implemented

- Authentication, role-based permissions, session management, and school-scoped access.
- Schools, class divisions, students, users, and school teachers.
- Monday-to-Sunday session plans, plan content and attachments, and topic-progress tracking.
- Teaching sessions with attendance, engagement, TLM usage, evidence, and photos.
- Academic years, holidays, calendar views, and weekly planning-compliance checks.
- Aggregate assessment imports, staged review, score correction, submission, and results.
- Classroom observations, STEM inspections, evidence, notifications, exports, and management reports.

## Repository layout

| Path | Purpose |
|---|---|
| `backend/app/` | FastAPI application, API routers, SQLAlchemy models, and domain services |
| `backend/alembic/` | Database schema migrations |
| `backend/tests/` | Backend tests; tests require a guarded local PostgreSQL test database |
| `backend/scripts/` | Database and reference-data scripts |
| `frontend/web/` | Vue 3 + TypeScript management application and Nginx configuration |
| `database/` | Database-related documentation |
| `scripts/` | Repository utility scripts |
| `docs/` | Architecture, product, design, rules, roadmap, and project context |
| `compose.yaml` | Local/container deployment for PostgreSQL, API, and web application |

## Start with Docker Compose

Docker Compose is the recommended way to run the complete application.

1. Copy `.env.compose.example` to `.env.compose`.
2. Set distinct, strong database bootstrap and runtime passwords, plus their URL-encoded values.
3. Ensure the configured TLS certificate and key exist and match `PUBLIC_HTTPS_HOST`.
4. Apply migrations and start the stack:

   ```sh
   docker compose --env-file .env.compose -f compose.yaml --profile tools run --rm migrate
   docker compose --env-file .env.compose -f compose.yaml up --build -d
   ```

The web application is served on the configured HTTP and HTTPS host ports (defaults: `8080` and `8443`). HTTP redirects to HTTPS. The backend health endpoint is available at `http://localhost:8000/health`; FastAPI's interactive API documentation is at `http://localhost:8000/docs`. PostgreSQL is bound to loopback by default on port `5433`.

The frontend routes all `/api/` requests through Nginx to the backend.

Useful Compose commands:

```sh
docker compose --env-file .env.compose -f compose.yaml ps
docker compose --env-file .env.compose -f compose.yaml logs -f backend frontend
docker compose --env-file .env.compose -f compose.yaml down
```

Compose stores the database, photos, reports, and session-plan attachments in named volumes. Do not remove those volumes when stopping the stack unless you intentionally want to delete that data.

## Development checks

Build the web application:

```sh
cd frontend/web
npm ci
npm run build
```

Run the guarded full backend suite:

```sh
cd backend
python scripts/run_backend_tests.py
```

The runner verifies that PostgreSQL is local, `vigyan_test` is separate from `vigyan_compose`, and the test database has migration revision `c2471ad9f602`. It requires `DEMO_USER_PASSWORD` for authenticated fixtures. Never run tests against a production database.

Database schema changes must be made through Alembic migrations in `backend/alembic/versions/`. The backend expects `DATABASE_URL`; see `backend/.env.example` for its format.

## Documentation

- [Architecture](docs/Architecture.md)
- [Design and data domains](docs/Design.md)
- [Product requirements](docs/prd.md)
- [Engineering and privacy rules](docs/Rules.md)
- [Implementation status and follow-up](docs/Tasks.md)
- [Project memory](docs/Memory.md)
- [Current project context](context.md)
