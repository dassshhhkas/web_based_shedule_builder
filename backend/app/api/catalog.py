from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..schemas import CatalogOut

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("", response_model=CatalogOut)
def get_catalog(semester_id: str = Query(..., description="Semester ID")) -> CatalogOut:
    # Owned by Backend 2 (week 1/2). Contract is fixed here for frontend integration.
    raise HTTPException(
        status_code=501,
        detail="Not implemented yet (Backend 2): catalog endpoint is defined in API contract.",
    )
