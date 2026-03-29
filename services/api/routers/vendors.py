"""
Vendors router — explore competitors and top players.
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from database.mongo import get_db
from auth import get_current_user

router = APIRouter()


@router.get("/")
async def list_vendors(
    sector: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    limit: int = Query(20, le=100),
    skip: int = Query(0),
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """List scraped vendor profiles."""
    query = {}
    if sector:
        query["sectors"] = sector
    if state:
        query["states_of_operation"] = state

    cursor = db.vendors.find(query, {"raw_html": 0, "raw_text": 0}).skip(skip).limit(limit)
    results = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        results.append(doc)

    total = await db.vendors.count_documents(query)
    return {"total": total, "vendors": results}


@router.get("/{vendor_id}")
async def get_vendor(
    vendor_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get full vendor profile."""
    doc = await db.vendors.find_one({"vendor_id": vendor_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Vendor not found")
    doc["_id"] = str(doc["_id"])
    return doc


@router.get("/{vendor_id}/history")
async def vendor_history(
    vendor_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get vendor's win/bid history.
    This routes to the Neo4j graph traversal layer via the graph service.
    """
    from services.scoring.competitor_predictor import CompetitorPredictor
    
    predictor = CompetitorPredictor()
    try:
        depth = predictor.get_vendor_depth(vendor_id)
        return {"vendor_id": vendor_id, "department_depth": depth}
    finally:
        predictor.close()
