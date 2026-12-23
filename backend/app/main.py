from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import board, catalog, runs, semesters, wishes
from .config import settings
from .db import Base, engine
from . import models  # noqa: F401  (register models with Base.metadata)
from .schemas import HealthOut


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Web MVP API contract for the IENIM schedule builder. "
        "B1 owns foundation/storage/semesters; B2/B3/B4 endpoints are stubbed in the contract."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    # For MVP bootstrap we create tables automatically.
    # Alembic can be added later when schema migrations are needed.
    Base.metadata.create_all(bind=engine)


@app.get("/health", response_model=HealthOut, tags=["health"])
def health() -> HealthOut:
    return HealthOut(status="ok", service="ienim-schedule-api", version="0.1.0")


app.include_router(semesters.router, prefix=settings.api_prefix)
app.include_router(catalog.router, prefix=settings.api_prefix)
app.include_router(wishes.router, prefix=settings.api_prefix)
app.include_router(runs.router, prefix=settings.api_prefix)
app.include_router(board.router, prefix=settings.api_prefix)
