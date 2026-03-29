"""
Tenders router — the core intelligence endpoint.
Returns scored, filtered tenders ranked by opportunity score.
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from database.mongo import get_db
from auth import get_current_user

router = APIRouter()


@router.get("/")
async def list_tenders(
    min_score: float = Query(50.0, description="Minimum opportunity score"),
    sector: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    label: Optional[str] = Query(None, description="🔥 High Opportunity | ⚠️ Competitive | 🔵 Low Priority"),
    limit: int = Query(20, le=100),
    skip: int = Query(0),
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Return tenders filtered and ordered by opportunity score.
    This is the core use-case: show only high-value, relevant tenders.
    """
    query: dict = {
        "status": "active",
        "opportunity_score": {"$gte": min_score},
    }
    if sector:
        query["sector"] = sector
    if state:
        query["state"] = state
    if label:
        query["score_label"] = label

    cursor = (
        db.tenders
        .find(query, {"raw_html": 0, "raw_text": 0})  # exclude large fields
        .sort("opportunity_score", -1)
        .skip(skip)
        .limit(limit)
    )
    results = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        results.append(doc)

    total = await db.tenders.count_documents(query)
    return {"total": total, "tenders": results}


@router.get("/{tender_id}")
async def get_tender(
    tender_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get full tender detail including insights and competitors."""
    doc = await db.tenders.find_one({"tender_id": tender_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Tender not found")
    doc["_id"] = str(doc["_id"])
    return doc


@router.get("/{tender_id}/competitors")
async def get_competitors(
    tender_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Return predicted competitor list for a specific tender."""
    doc = await db.tenders.find_one({"tender_id": tender_id}, {"competitors": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Tender not found")
    return {"tender_id": tender_id, "competitors": doc.get("competitors", [])}


@router.get("/{tender_id}/insights")
async def get_insights(
    tender_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Return AI-generated insights for a tender."""
    doc = await db.tenders.find_one({"tender_id": tender_id}, {"insights": 1, "title": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Tender not found")
    return {"tender_id": tender_id, "title": doc.get("title"), "insights": doc.get("insights", [])}


@router.post("/search")
async def search_tenders(
    body: dict,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Full-text + semantic search across tenders.
    Delegates to Elasticsearch for relevance ranking.
    """
    from database.elasticsearch import get_es
    es = get_es()
    q = body.get("q", "")
    resp = await es.search(
        index="tenders",
        body={
            "query": {
                "multi_match": {
                    "query": q,
                    "fields": ["title^3", "authority^2", "eligibility", "keywords"],
                }
            },
            "sort": [{"opportunity_score": "desc"}, "_score"],
            "_source": {"excludes": ["raw_text", "raw_html"]},
            "size": body.get("limit", 20),
        },
    )
    hits = [
        {**h["_source"], "es_score": h["_score"]}
        for h in resp["hits"]["hits"]
    ]
    return {"total": resp["hits"]["total"]["value"], "results": hits}
