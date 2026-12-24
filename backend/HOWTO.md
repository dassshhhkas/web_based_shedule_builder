# Backend / Week 1

## What is done
- FastAPI app skeleton: `backend/app/main.py`
- Config via env vars: `backend/app/config.py`
- SQLite + SQLAlchemy models: `backend/app/db.py`, `backend/app/models.py`
- API contract (OpenAPI) with routers for semesters/wishes/catalog/runs/board
- Catalog, wish read/import, run create/status/artifacts, board read endpoints

## Run locally
From repo root (in an activated venv):

```bash
python -m pip install -e ".[dev,web]"
redis-server --daemonize yes
python -m uvicorn backend.app.main:app --reload --port 8000
python -m arq backend.app.worker.WorkerSettings
```

Open:
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json
- Health: http://127.0.0.1:8000/health

On startup the API creates the default semester and, if that semester has no questionnaires yet, imports `seed-data/semester-2026-27/wishes/teacher-wishes-spring.xlsx`.

## Environment
- `DATABASE_URL` (default: `sqlite:///.../runs/web_mvp.sqlite3`)
- `STORAGE_DIR` (default: `runs/web_storage`)
- `REDIS_URL` (default: `redis://127.0.0.1:6379/0`)
- `CORS_ORIGINS` (default: `http://localhost:5173,http://127.0.0.1:5173`)

## Notes
- All related entities include `semester_id` (`wish_entries.semester_id`, `runs.semester_id`).
- DB tables are auto-created on app startup for MVP bootstrap.
- Week 2 stubs still return `501`: wish create/update/export, board check/place/move/export.
- A full institute run needs the longer worker timeout (`job_timeout = 3600`). On this machine parsing the seed Excel took about 9 minutes and about 1.1 GB of worker memory; the solver then ran for about 465 seconds and placed 2130 lessons with 1057 unplaced.
