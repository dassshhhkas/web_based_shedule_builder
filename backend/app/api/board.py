from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..schemas import (
    BoardGridOut,
    ConflictCheckRequest,
    ConflictCheckResponse,
    PlacementRequest,
    PlacementResponse,
)

router = APIRouter(prefix="/board", tags=["board"])


@router.get("/{run_id}", response_model=BoardGridOut)
def get_board(
    run_id: str,
    group_id: str | None = Query(None),
    teacher_id: str | None = Query(None),
    room_id: str | None = Query(None),
    day: str | None = Query(None),
) -> BoardGridOut:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): get board.")


@router.get("/{run_id}/unplaced")
def get_unplaced(run_id: str) -> dict:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): get unplaced.")


@router.post("/{run_id}/check", response_model=ConflictCheckResponse)
def check_placement(run_id: str, payload: ConflictCheckRequest) -> ConflictCheckResponse:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): check placement.")


@router.post("/{run_id}/place", response_model=PlacementResponse)
def place_lesson(run_id: str, payload: PlacementRequest) -> PlacementResponse:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): place lesson.")


@router.post("/{run_id}/move", response_model=PlacementResponse)
def move_lesson(run_id: str, payload: PlacementRequest) -> PlacementResponse:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): move lesson.")


@router.post("/{run_id}/export")
def export_board(run_id: str) -> dict:
    # Owned by Backend 4.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): export board.")
