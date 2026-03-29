"""
Competitor Predictor — uses Neo4j to find likely competitors for a tender
based on historical bid/win patterns in similar tenders.
"""
from __future__ import annotations
import logging
import os

from neo4j import GraphDatabase

logger = logging.getLogger(__name__)

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASS = os.getenv("NEO4J_PASSWORD", "tendorlelo123")


class CompetitorPredictor:

    def __init__(self):
        self._driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))

    def close(self):
        self._driver.close()

    def predict(self, tender: dict, top_n: int = 5) -> list[dict]:
        """
        Find top_n likely competitors for a tender by traversing similar past tenders.
        Returns list of competitor profiles with threat level.
        """
        sector = tender.get("sector", "")
        budget = tender.get("budget_inr") or 0
        budget_min = budget * 0.3
        budget_max = budget * 3.0

        with self._driver.session() as session:
            result = session.run(
                """
                // Find similar past tenders in same sector + budget range
                MATCH (similar:Tender)-[:BELONGS_TO]->(s:Sector {name: $sector})
                WHERE similar.budget_inr >= $budget_min AND similar.budget_inr <= $budget_max
                  AND similar.id <> $tender_id

                // Find vendors who bid on those similar tenders
                MATCH (v:Vendor)-[:BID_FOR]->(similar)

                // Count bids and wins
                WITH v,
                     count(DISTINCT similar) AS bid_count,
                     sum(CASE WHEN (v)-[:WON]->(similar) THEN 1 ELSE 0 END) AS wins

                // Order by threat (wins weighted more than bids)
                ORDER BY (wins * 2 + bid_count) DESC
                LIMIT $top_n

                // Pull vendor detail
                OPTIONAL MATCH (v)-[:OPERATES_IN]->(sec:Sector)
                OPTIONAL MATCH (v)-[:WON]->(wt:Tender)-[:ISSUED_BY]->(d:Department)
                RETURN v.name AS name,
                       v.gstin AS gstin,
                       bid_count,
                       wins,
                       CASE WHEN bid_count > 0 THEN toFloat(wins) / bid_count ELSE 0 END AS win_rate,
                       collect(DISTINCT sec.name) AS sectors,
                       collect(DISTINCT d.name) AS departments
                """,
                sector=sector,
                budget_min=budget_min,
                budget_max=budget_max,
                tender_id=tender.get("tender_id", ""),
                top_n=top_n,
            )

            competitors = []
            for row in result:
                win_rate = row["win_rate"]
                bid_count = row["bid_count"]

                if win_rate >= 0.4 or bid_count >= 5:
                    threat = "HIGH"
                elif win_rate >= 0.2 or bid_count >= 3:
                    threat = "MEDIUM"
                else:
                    threat = "LOW"

                competitors.append({
                    "vendor_name": row["name"],
                    "threat_level": threat,
                    "win_rate": f"{win_rate * 100:.0f}%",
                    "bid_count": bid_count,
                    "wins": row["wins"],
                    "typical_sectors": row["sectors"],
                    "typical_departments": row["departments"],
                })

            logger.info(f"Predicted {len(competitors)} competitors for tender {tender.get('tender_id')}")
            return competitors

    def get_vendor_depth(self, vendor_id: str) -> list[dict]:
        """Return vendor's win history grouped by department."""
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (v:Vendor {id: $vid})-[:WON]->(t:Tender)-[:ISSUED_BY]->(d:Department)
                RETURN d.name AS dept, count(t) AS wins, sum(t.budget_inr) AS total_value
                ORDER BY total_value DESC
                """,
                vid=vendor_id,
            )
            return [dict(r) for r in result]
