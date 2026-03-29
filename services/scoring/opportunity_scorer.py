"""
Elite Opportunity Scoring Engine
Scores each tender 0-100 for each user's private profile.
Score = weighted sum of: budget, competition, fit, dept_history, timing
"""
from __future__ import annotations
import logging
import math
from dataclasses import dataclass, field
from typing import Optional

from sentence_transformers import SentenceTransformer, util

logger = logging.getLogger(__name__)

# Lazy-load embedding model (only when fit_score is needed)
_embed_model: SentenceTransformer | None = None

def _get_embedder() -> SentenceTransformer:
    global _embed_model
    if _embed_model is None:
        _embed_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embed_model


# ─── User Profile ─────────────────────────────────────────────────

@dataclass
class UserProfile:
    user_id: str
    company: str
    sectors: list[str] = field(default_factory=list)
    states_of_interest: list[str] = field(default_factory=list)
    min_budget_inr: float = 500_000
    preferred_departments: list[str] = field(default_factory=list)
    capability_keywords: list[str] = field(default_factory=list)
    competitor_watchlist: list[str] = field(default_factory=list)
    # Scoring weights — can be tuned per user
    weights: dict = field(default_factory=lambda: {
        "budget": 0.25,
        "competition": 0.30,
        "fit": 0.25,
        "dept_history": 0.10,
        "timing": 0.10,
    })


# ─── Score Breakdown ─────────────────────────────────────────────

@dataclass
class ScoreBreakdown:
    budget: float = 0.0
    competition: float = 0.0
    fit: float = 0.0
    dept_history: float = 0.0
    timing: float = 0.0
    total: float = 0.0
    label: str = "❌ Skip"


# ─── Score Components ─────────────────────────────────────────────

def score_budget(budget_inr: Optional[float]) -> float:
    """Higher budget → higher score (0–10)."""
    if not budget_inr:
        return 2.0
    if budget_inr >= 10_00_00_000:   # ≥ 10 Cr
        return 10.0
    if budget_inr >= 1_00_00_000:    # ≥ 1 Cr
        return 7.0 + (math.log10(budget_inr / 1_00_00_000)) * 3
    if budget_inr >= 25_00_000:      # ≥ 25 L
        return 5.0
    return 2.0


def score_competition(num_past_bidders: int, corrigendum_count: int) -> float:
    """Fewer bidders + more deadline extensions = higher score (0–10)."""
    base = max(0.0, 10.0 - num_past_bidders * 1.5)
    # Each deadline extension signals low competition
    bonus = min(2.0, corrigendum_count * 0.7)
    return min(10.0, base + bonus)


def score_fit(
    tender_sectors: list[str],
    tender_keywords: list[str],
    tender_state: Optional[str],
    user_profile: UserProfile,
) -> float:
    """Semantic + keyword fit between tender and user capability (0–10)."""
    # Sector overlap
    sector_overlap = len(set(tender_sectors or []) & set(user_profile.sectors))
    sector_score = min(5.0, sector_overlap * 2.5)

    # State preference
    state_bonus = 1.0 if tender_state in user_profile.states_of_interest else 0.0

    # Semantic similarity of keywords → user capability
    keyword_score = 0.0
    if tender_keywords and user_profile.capability_keywords:
        try:
            embedder = _get_embedder()
            t_emb = embedder.encode(" ".join(tender_keywords), convert_to_tensor=True)
            u_emb = embedder.encode(" ".join(user_profile.capability_keywords), convert_to_tensor=True)
            sim = float(util.cos_sim(t_emb, u_emb))
            keyword_score = sim * 4.0  # scale to 0–4
        except Exception as e:
            logger.warning(f"Embedding error: {e}")

    return min(10.0, sector_score + state_bonus + keyword_score)


def score_dept_history(department: Optional[str], user_wins_in_dept: int) -> float:
    """User's past wins in this department/authority (0–10)."""
    return min(10.0, user_wins_in_dept * 2.5)


def score_timing(days_to_deadline: Optional[int], detection_lag_hours: float = 0.0) -> float:
    """Earlier detection + more time remaining = higher score (0–10)."""
    if days_to_deadline is None:
        return 5.0
    if days_to_deadline >= 21 and detection_lag_hours <= 3:
        return 10.0
    if days_to_deadline >= 14:
        return 7.0
    if days_to_deadline >= 7:
        return 4.0
    if days_to_deadline >= 3:
        return 2.0
    return 0.5  # deadline too close


def label_from_score(score: float) -> str:
    if score >= 75:
        return "🔥 High Opportunity"
    if score >= 50:
        return "⚠️ Competitive"
    if score >= 25:
        return "🔵 Low Priority"
    return "❌ Skip"


# ─── Main Scorer ──────────────────────────────────────────────────

class OpportunityScorer:
    """Compute full opportunity score for a (tender, user) pair."""

    def score(
        self,
        tender: dict,
        user_profile: UserProfile,
        num_past_bidders: int = 0,
        user_wins_in_dept: int = 0,
        days_to_deadline: Optional[int] = None,
        detection_lag_hours: float = 0.0,
    ) -> ScoreBreakdown:
        w = user_profile.weights
        components = {
            "budget": score_budget(tender.get("budget_inr")),
            "competition": score_competition(num_past_bidders, tender.get("corrigendum_count", 0)),
            "fit": score_fit(
                [tender.get("sector", "")],
                tender.get("keywords", []),
                tender.get("state"),
                user_profile,
            ),
            "dept_history": score_dept_history(tender.get("department"), user_wins_in_dept),
            "timing": score_timing(days_to_deadline, detection_lag_hours),
        }

        total_raw = sum(components[k] * w[k] for k in components)
        total_score = (total_raw / sum(w.values())) * 10  # scale to 0-100

        return ScoreBreakdown(
            budget=round(components["budget"], 2),
            competition=round(components["competition"], 2),
            fit=round(components["fit"], 2),
            dept_history=round(components["dept_history"], 2),
            timing=round(components["timing"], 2),
            total=round(total_score, 1),
            label=label_from_score(total_score),
        )
