from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from ..schemas import RunCreateOut, RunListOut, RunOut

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", response_model=RunCreateOut, status_code=201)
async def create_run(
    semester_id: str = Form(...),
    courses_file: UploadFile = File(..., description="courses.xlsx"),
    rooms_file: UploadFile = File(..., description="rooms.xlsx"),
    wishes_file: UploadFile = File(..., description="teacher wishes xlsx/json"),
    pe_file: UploadFile | None = File(None, description="physical-education.xlsx (optional)"),
    strategy: str = Form("two_phase"),
    max_time_sec: float = Form(900.0),
    parse_room_occupancy: bool = Form(False),
) -> RunCreateOut:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): create run.")


@router.get("", response_model=RunListOut)
def list_runs(
    semester_id: str = Query(..., description="Semester ID"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> RunListOut:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): list runs.")


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: str) -> RunOut:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): get run.")


@router.get("/{run_id}/status", response_model=RunOut)
def get_run_status(run_id: str) -> RunOut:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): get run status.")


@router.get("/{run_id}/artifacts/result.json")
def download_result_json(run_id: str) -> None:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): download result.json.")


@router.get("/{run_id}/artifacts/schedule.xlsx")
def download_schedule_xlsx(run_id: str) -> None:
    # Owned by Backend 3.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 3): download schedule.xlsx.")
