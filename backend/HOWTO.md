# Backend 1 / Week 1 (foundation)

## What is done
- FastAPI app skeleton: `backend/app/main.py`
- Config via env vars: `backend/app/config.py`
- SQLite + SQLAlchemy models: `backend/app/db.py`, `backend/app/models.py`
- API contract (OpenAPI) with routers for semesters/wishes/catalog/runs/board
- Semesters endpoints implemented (B1 scope): list/create/get/activate/update
- B2/B3/B4 endpoints are present as contract stubs (return `501 Not Implemented`) so frontend can rely on paths/schemas.

## Run locally
From repo root (in an activated venv):

```bash
python -m pip install -e ".[dev,web]"
python -m uvicorn backend.app.main:app --reload --port 8000
```

Open:
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json
- Health: http://127.0.0.1:8000/health

## Environment
- `DATABASE_URL` (default: `sqlite:///.../runs/web_mvp.sqlite3`)
- `STORAGE_DIR` (default: `runs/web_storage`)
- `CORS_ORIGINS` (default: `http://localhost:5173,http://127.0.0.1:5173`)

## Notes for other backend tracks
- All related entities include `semester_id` (`wish_entries.semester_id`, `runs.semester_id`).
- DB tables are auto-created on app startup for MVP bootstrap.
- Contract stub endpoints:
  - B2: `/api/catalog`, `/api/wishes*`
  - B3: `/api/runs*`
  - B4: `/api/board*`
