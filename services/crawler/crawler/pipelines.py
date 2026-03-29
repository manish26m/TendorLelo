"""
Kafka producer pipeline — sends scraped items to the right Kafka topic.
"""
import json
import hashlib
import logging
import os
from datetime import datetime, timezone

from confluent_kafka import Producer
from scrapy import signals
from scrapy.exceptions import DropItem

from crawler.items import TenderItem, VendorItem, PDFItem

logger = logging.getLogger(__name__)

TOPIC_TENDERS = os.getenv("KAFKA_TOPIC_RAW_TENDERS", "raw.tenders.scraped")
TOPIC_VENDORS = os.getenv("KAFKA_TOPIC_RAW_VENDORS", "raw.vendors.scraped")
TOPIC_PDFS = os.getenv("KAFKA_TOPIC_RAW_PDFS", "raw.pdfs.downloaded")
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")


def _delivery_report(err, msg):
    if err:
        logger.error(f"Kafka delivery failed: {err}")
    else:
        logger.debug(f"Delivered to {msg.topic()} [{msg.partition()}] @ offset {msg.offset()}")


# ─── Validation Pipeline ──────────────────────────────────────────

class ValidationPipeline:
    REQUIRED_TENDER_FIELDS = {"title", "source_url", "source"}

    def process_item(self, item, spider):
        if isinstance(item, TenderItem):
            missing = self.REQUIRED_TENDER_FIELDS - {k for k, v in item.items() if v}
            if missing:
                raise DropItem(f"Missing required fields {missing} in {item.get('source_url', '?')}")
        return item


# ─── Deduplication Pipeline ───────────────────────────────────────

class DeduplicationPipeline:
    """In-memory bloom filter (process-level). Redis-backed dedup happens in the consumer."""

    def __init__(self):
        self._seen: set[str] = set()

    def process_item(self, item, spider):
        fp = self._fingerprint(item)
        if fp in self._seen:
            raise DropItem(f"Duplicate item: {fp}")
        self._seen.add(fp)
        return item

    def _fingerprint(self, item) -> str:
        if isinstance(item, TenderItem):
            key = f"{item.get('title', '')}|{item.get('authority', '')}|{item.get('deadline', '')}"
        elif isinstance(item, VendorItem):
            key = item.get("website", item.get("vendor_name", ""))
        else:
            key = item.get("pdf_url", "")
        return hashlib.sha256(key.encode()).hexdigest()


# ─── Kafka Producer Pipeline ─────────────────────────────────────

class KafkaProducerPipeline:

    def __init__(self):
        self.producer = Producer({"bootstrap.servers": BOOTSTRAP})
        logger.info(f"KafkaProducerPipeline connected to {BOOTSTRAP}")

    @classmethod
    def from_crawler(cls, crawler):
        instance = cls()
        crawler.signals.connect(instance.spider_closed, signal=signals.spider_closed)
        return instance

    def process_item(self, item, spider):
        topic, payload = self._route(item)
        payload["_scraped_at"] = datetime.now(timezone.utc).isoformat()
        self.producer.produce(
            topic,
            key=payload.get("source_url", "").encode(),
            value=json.dumps(payload, ensure_ascii=False).encode(),
            callback=_delivery_report,
        )
        self.producer.poll(0)   # non-blocking flush trigger
        return item

    def _route(self, item) -> tuple[str, dict]:
        if isinstance(item, TenderItem):
            return TOPIC_TENDERS, dict(item)
        elif isinstance(item, VendorItem):
            return TOPIC_VENDORS, dict(item)
        elif isinstance(item, PDFItem):
            return TOPIC_PDFS, dict(item)
        else:
            logger.warning(f"Unknown item type: {type(item)}")
            return TOPIC_TENDERS, dict(item)

    def spider_closed(self, spider):
        remaining = self.producer.flush(timeout=30)
        if remaining:
            logger.warning(f"{remaining} messages not delivered on spider close")
