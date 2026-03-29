"""
Pydantic schemas for structured AI extraction output.
Used by both the AI extractor and the FastAPI API layer.
"""
from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator
import re


# ─── Budget Normalizer ────────────────────────────────────────────

def normalize_budget(raw: str | float | None) -> Optional[float]:
    """Converts '₹5 Cr', '50 Lakh', '5000000' → float INR."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    raw = str(raw).replace(",", "").replace("₹", "").replace("INR", "").strip()
    multipliers = {
        r"crore|cr": 10_000_000,
        r"lakh|lac|l": 100_000,
        r"thousand|k": 1_000,
    }
    for pattern, mult in multipliers.items():
        match = re.search(rf"([\d.]+)\s*(?:{pattern})", raw, re.IGNORECASE)
        if match:
            return float(match.group(1)) * mult
    numbers = re.findall(r"[\d.]+", raw)
    return float(numbers[0]) if numbers else None


# ─── Tender Schema ────────────────────────────────────────────────

class TenderExtracted(BaseModel):
    tender_id: str
    title: str
    authority: str
    department: Optional[str] = None
    ministry: Optional[str] = None
    state: Optional[str] = None
    published_date: Optional[str] = None
    deadline: Optional[str] = None
    budget_raw: Optional[str] = None
    budget_inr: Optional[float] = None
    category: Optional[str] = None   # supply | works | service | consulting
    sector: Optional[str] = None     # solar | infrastructure | health | ...
    location: Optional[str] = None
    eligibility: Optional[str] = None
    summary: Optional[str] = None    # AI-generated 2-line summary
    keywords: list[str] = Field(default_factory=list)
    source: str
    source_url: str
    status: str = "active"
    corrigendum_count: int = 0
    opportunity_score: Optional[float] = None
    score_label: Optional[str] = None
    insights: list[str] = Field(default_factory=list)
    competitors: list[dict] = Field(default_factory=list)
    detected_at: Optional[str] = None

    @field_validator("budget_inr", mode="before")
    @classmethod
    def parse_budget(cls, v, info):
        if v is not None:
            return v
        raw = info.data.get("budget_raw")
        return normalize_budget(raw)


# ─── Vendor Schema ────────────────────────────────────────────────

class VendorProject(BaseModel):
    name: str
    client: Optional[str] = None
    value_raw: Optional[str] = None
    year: Optional[int] = None


class VendorExtracted(BaseModel):
    vendor_id: Optional[str] = None
    company_name: str
    registration_number: Optional[str] = None   # CIN from MCA
    gstin: Optional[str] = None
    pan: Optional[str] = None
    sectors: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    projects: list[VendorProject] = Field(default_factory=list)
    annual_turnover_raw: Optional[str] = None
    employee_count: Optional[str] = None
    founded_year: Optional[int] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None
    states_of_operation: list[str] = Field(default_factory=list)
    website: Optional[str] = None
    source: str = "scraped"
    scraped_at: Optional[str] = None


# ─── Insight Schema ───────────────────────────────────────────────

class TenderInsight(BaseModel):
    type: str           # "competition" | "historical" | "timing" | "budget" | "pattern"
    text: str           # plain-English insight
    confidence: float = 1.0


# ─── Competitor Schema ────────────────────────────────────────────

class CompetitorProfile(BaseModel):
    vendor_name: str
    threat_level: str       # "HIGH" | "MEDIUM" | "LOW"
    win_rate_sector: Optional[str] = None
    avg_bid_value_inr: Optional[float] = None
    typical_departments: list[str] = Field(default_factory=list)
    typical_states: list[str] = Field(default_factory=list)
    last_seen_tender: Optional[str] = None
    weakness: Optional[str] = None
