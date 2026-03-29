"""
Insight Generator — uses Gemini to produce plain-English insights
for each tender based on historical context and competitor data.
"""
from __future__ import annotations
import json
import logging
import os
from pathlib import Path

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

_model = genai.GenerativeModel(
    "gemini-1.5-pro-latest",
    generation_config=genai.GenerationConfig(temperature=0.4),
)


INSIGHT_PROMPT = """
You are a procurement intelligence analyst. Based on the following context, 
generate exactly 3-5 sharp, actionable insights for an elite bidder evaluating this tender.

Each insight should be:
- One plain-English sentence
- Specific (mention numbers, names, dates where available)
- Strategic (actionable, not obvious)
- Tagged with a type: competition | historical | timing | budget | pattern

Return ONLY a JSON array:
[
  {"type": "competition", "text": "Only 2 vendors have historically bid for solar EPC tenders under SECI in Rajasthan."},
  {"type": "historical", "text": "A similar ₹6.5 Cr NTPC rooftop tender was won by SunMax EPC at 12% below estimate."}
]

TENDER:
Title: {title}
Authority: {authority}
Budget: {budget}
Deadline: {deadline}
Sector: {sector}

HISTORICAL SIMILAR TENDERS:
{similar_tenders}

PREDICTED COMPETITORS:
{competitors}

CORRIGENDUM COUNT: {corrigendum_count}
DETECTION LAG: {detection_lag} hours after publication
DAYS TO DEADLINE: {days_to_deadline}
"""


class InsightGenerator:

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=2, max=10))
    def generate(
        self,
        tender: dict,
        similar_tenders: list[dict] | None = None,
        competitors: list[dict] | None = None,
        days_to_deadline: int | None = None,
        detection_lag_hours: float = 0.0,
    ) -> list[dict]:
        """Generate 3-5 insights for a tender. Returns list of {type, text}."""
        similar_str = json.dumps(similar_tenders or [], indent=2)[:2000]
        comp_str = json.dumps(competitors or [], indent=2)[:1500]

        prompt = INSIGHT_PROMPT.format(
            title=tender.get("title", ""),
            authority=tender.get("authority", ""),
            budget=f"₹{tender.get('budget_inr', 0):,.0f}" if tender.get("budget_inr") else "Not specified",
            deadline=tender.get("deadline", "Not specified"),
            sector=tender.get("sector", ""),
            similar_tenders=similar_str,
            competitors=comp_str,
            corrigendum_count=tender.get("corrigendum_count", 0),
            detection_lag=f"{detection_lag_hours:.1f}",
            days_to_deadline=days_to_deadline or "Unknown",
        )

        response = _model.generate_content(prompt)
        raw = response.text.strip()

        # Strip markdown ```json ``` wrapper if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        insights = json.loads(raw)
        logger.info(f"Generated {len(insights)} insights for: {tender.get('title', '')[:50]}")
        return insights
