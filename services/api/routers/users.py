"""
User profile router.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from database.mongo import get_db
from auth import get_current_user

router = APIRouter()


class UserWeights(BaseModel):
    budget: float = 0.25
    competition: float = 0.30
    fit: float = 0.25
    dept_history: float = 0.10
    timing: float = 0.10


class UserProfileUpdate(BaseModel):
    sectors: list[str] = None
    states_of_interest: list[str] = None
    min_budget_inr: float = None
    preferred_departments: list[str] = None
    capability_keywords: list[str] = None
    competitor_watchlist: list[str] = None
    weights: UserWeights = None


@router.get("/me")
async def get_my_profile(current_user=Depends(get_current_user)):
    """Get the full user profile including tuned scoring weights."""
    return current_user


@router.patch("/me")
async def update_my_profile(
    update: UserProfileUpdate,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Update profile preferences which immediately affects the scoring engine.
    """
    update_data = update.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No updates provided")
        
    await db.user_profiles.update_one(
        {"user_id": current_user["user_id"]},
        {"$set": update_data}
    )
    return {"status": "updated", "fields": list(update_data.keys())}
