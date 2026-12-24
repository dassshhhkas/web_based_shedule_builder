from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from ..schemas import WishEntryCreate, WishEntryOut, WishEntryUpdate, WishListOut

router = APIRouter(prefix="/wishes", tags=["wishes"])


@router.get("", response_model=WishListOut)
def list_wishes(
    semester_id: str = Query(..., description="Semester ID"),
    teacher: str | None = Query(None, description="Filter by teacher name"),
    discipline: str | None = Query(None, description="Filter by discipline"),
) -> WishListOut:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): list wishes.")


@router.get("/{wish_id}", response_model=WishEntryOut)
def get_wish(wish_id: str) -> WishEntryOut:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): get wish.")


@router.post("", response_model=WishEntryOut, status_code=201)
def create_wish(payload: WishEntryCreate) -> WishEntryOut:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): create wish.")


@router.put("/{wish_id}", response_model=WishEntryOut)
def update_wish(wish_id: str, payload: WishEntryUpdate) -> WishEntryOut:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): update wish.")


@router.post("/import", response_model=WishListOut)
async def import_wishes_excel(
    semester_id: str = Query(..., description="Semester ID"),
    file: UploadFile = File(..., description="Spring wishes Excel file"),
) -> WishListOut:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): import wishes.")


@router.get("/export.xlsx")
def export_wishes_excel(semester_id: str = Query(..., description="Semester ID")) -> None:
    # Owned by Backend 2.
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): export wishes.")
