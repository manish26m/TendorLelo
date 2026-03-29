"""
Tender Extractor — Kafka consumer that reads raw tender events,
calls Gemini LLM for structured extraction, validates with Pydantic,
then publishes to processed.tenders topic.
"""
import json
import logging
import os
from pathlib import Path

import google.generativeai as genai
from confluent_kafka import Consumer, Producer, KafkaError
from tenacity import retry, stop_after_attempt, wait_exponential

from schemas import TenderExtracted

logger = logging.getLogger(__name__)

# ─── Config ──────────────────────────────────────────────────────
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC_IN = os.getenv("KAFKA_TOPIC_RAW_TENDERS", "raw.tenders.scraped")
TOPIC_OUT = os.getenv("KAFKA_TOPIC_PROCESSED_TENDERS", "processed.tenders")
GROUP_ID = os.getenv("KAFKA_GROUP_AI_EXTRACTOR", "ai-extractor")

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
_model = genai.GenerativeModel(
    model_name="gemini-1.5-pro-latest",
    generation_config=genai.GenerationConfig(
        response_mime_type="application/json",
        temperature=0.1,    # low temp for structured extraction
    ),
)

PROMPT_TEMPLATE = (
    Path(__file__).parent / "prompts" / "tender_extraction.txt"
).read_text(encoding="utf-8")


# ─── Extraction ───────────────────────────────────────────────────

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=30))
def extract_tender(raw_event: dict) -> TenderExtracted | None:
    """Call Gemini and parse result into TenderExtracted schema."""
    text = raw_event.get("raw_text") or raw_event.get("raw_html", "")
    if not text or len(text) < 100:
        logger.warning(f"Skipping empty tender: {raw_event.get('source_url')}")
        return None

    # Truncate to ~30k chars (Gemini 1.5 Pro handles up to 1M tokens)
    text = text[:30_000]
    prompt = PROMPT_TEMPLATE.replace("{tender_text}", text)

    response = _model.generate_content(prompt)
    raw_json = response.text

    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e} | raw: {raw_json[:500]}")
        raise   # trigger tenacity retry

    # Merge with scraped metadata (source_url, tender_id, etc.)
    merge = {
        "tender_id": raw_event.get("tender_id", ""),
        "source": raw_event.get("source", ""),
        "source_url": raw_event.get("source_url", ""),
        "detected_at": raw_event.get("_scraped_at"),
        "corrigendum_count": raw_event.get("corrigendum_count", 0),
        **data,
    }

    extracted = TenderExtracted(**merge)
    logger.info(f"Extracted tender: {extracted.title[:60]} | ₹{extracted.budget_inr:,.0f}")
    return extracted


# ─── Kafka Consumer Loop ─────────────────────────────────────────

def run():
    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    producer = Producer({"bootstrap.servers": BOOTSTRAP})
    consumer.subscribe([TOPIC_IN])
    logger.info(f"AI Extractor started. Consuming from {TOPIC_IN} → publishing to {TOPIC_OUT}")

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
                raw = json.loads(msg.value().decode("utf-8"))
                extracted = extract_tender(raw)
                if extracted:
                    producer.produce(
                        TOPIC_OUT,
                        key=extracted.source_url.encode(),
                        value=extracted.model_dump_json().encode(),
                    )
                    producer.poll(0)
                consumer.commit(asynchronous=False)
            except Exception as exc:
                logger.exception(f"Failed to process message: {exc}")
                # Still commit to avoid poison pill loop
                consumer.commit(asynchronous=False)
    finally:
        consumer.close()
        producer.flush()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
