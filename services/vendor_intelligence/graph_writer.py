"""
Knowledge Graph Writer — consumes from Kafka (processed.tenders and processed.vendors)
and updates nodes and edges in Neo4j.
"""
import json
import logging
import os

from confluent_kafka import Consumer, KafkaError
from neo4j import GraphDatabase

logger = logging.getLogger(__name__)

# ─── Config ──────────────────────────────────────────────────────
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC_TENDERS = os.getenv("KAFKA_TOPIC_PROCESSED_TENDERS", "processed.tenders")
TOPIC_VENDORS = os.getenv("KAFKA_TOPIC_PROCESSED_VENDORS", "processed.vendors")
GROUP_ID = os.getenv("KAFKA_GROUP_GRAPH_WRITER", "graph-writer")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASS = os.getenv("NEO4J_PASSWORD", "tendorlelo123")


class GraphWriter:

    def __init__(self):
        self._driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
        self._init_constraints()

    def _init_constraints(self):
        """Ensure uniqueness constraints for Neo4j nodes."""
        with self._driver.session() as session:
            try:
                session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (v:Vendor) REQUIRE v.id IS UNIQUE")
                session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (t:Tender) REQUIRE t.id IS UNIQUE")
                session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (d:Department) REQUIRE d.name IS UNIQUE")
                session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (s:Sector) REQUIRE s.name IS UNIQUE")
            except Exception as e:
                logger.warning(f"Constraint creation failed (may already exist): {e}")

    def close(self):
        self._driver.close()

    def process_tender(self, tender: dict):
        """Upsert Tender node and link to Department and Sector."""
        with self._driver.session() as session:
            session.run(
                """
                // Upsert Tender
                MERGE (t:Tender {id: $tender_id})
                SET t.title = $title,
                    t.budget_inr = $budget,
                    t.deadline = $deadline

                // Upsert Sector and link
                MERGE (s:Sector {name: $sector})
                MERGE (t)-[:BELONGS_TO]->(s)

                // Upsert Department and link
                MERGE (d:Department {name: $department})
                MERGE (t)-[:ISSUED_BY]->(d)
                """,
                tender_id=tender.get("tender_id"),
                title=tender.get("title", ""),
                budget=tender.get("budget_inr", 0),
                deadline=tender.get("deadline", ""),
                sector=tender.get("sector", "unknown"),
                department=tender.get("department", "unknown"),
            )
        logger.info(f"Graph: Upserted tender {tender.get('tender_id')}")

    def process_vendor(self, vendor: dict):
        """Upsert Vendor node and link to Sectors, and history info."""
        with self._driver.session() as session:
            session.run(
                """
                // Upsert Vendor
                MERGE (v:Vendor {id: $vendor_id})
                SET v.name = $company_name,
                    v.gstin = $gstin

                // Link to Sectors
                WITH v
                UNWIND $sectors as sec
                MERGE (s:Sector {name: sec})
                MERGE (v)-[:OPERATES_IN]->(s)
                """,
                vendor_id=vendor.get("vendor_id"),
                company_name=vendor.get("company_name", ""),
                gstin=vendor.get("gstin", ""),
                sectors=vendor.get("sectors", []),
            )
        logger.info(f"Graph: Upserted vendor {vendor.get('vendor_id')}")

        # Also link to past projects if available
        for proj in vendor.get("projects", []):
            if proj.get("name") and proj.get("client"):
                # Rough linkage representing past work
                with self._driver.session() as session:
                    session.run(
                        """
                        MATCH (v:Vendor {id: $vendor_id})
                        MERGE (d:Department {name: $client})
                        MERGE (t:Tender {id: $proj_id})
                        SET t.title = $proj_name, t.budget_inr = $proj_value
                        MERGE (v)-[:WON]->(t)
                        MERGE (t)-[:ISSUED_BY]->(d)
                        """,
                        vendor_id=vendor.get("vendor_id"),
                        client=proj.get("client"),
                        proj_id=f"proj_{vendor.get('vendor_id')}_{proj.get('name')[:10]}",
                        proj_name=proj.get("name"),
                        proj_value=proj.get("value_inr", 0),
                    )


# ─── Kafka Consumer Loop ─────────────────────────────────────────

def run():
    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    writer = GraphWriter()
    consumer.subscribe([TOPIC_TENDERS, TOPIC_VENDORS])
    logger.info("Knowledge Graph Writer started.")

    try:
        while True:
            msg = consumer.poll(timeout=2.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    logger.error(f"Kafka error: {msg.error()}")
                continue

            try:
                topic = msg.topic()
                event = json.loads(msg.value().decode("utf-8"))

                if topic == TOPIC_TENDERS:
                    writer.process_tender(event)
                elif topic == TOPIC_VENDORS:
                    writer.process_vendor(event)

                consumer.commit(asynchronous=False)
            except Exception as exc:
                logger.exception(f"Failed to process message for graph: {exc}")
                consumer.commit(asynchronous=False)
    finally:
        consumer.close()
        writer.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
