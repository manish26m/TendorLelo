"""
OCR Service — converts PDFs to text using Tesseract (local) or AWS Textract (cloud).
Runs as a Kafka consumer on the raw.pdfs.downloaded topic.
"""
import base64
import io
import json
import logging
import os
import tempfile
from pathlib import Path

import pytesseract
from PIL import Image
from pdf2image import convert_from_bytes
import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

TESSERACT_CMD = os.getenv("TESSERACT_CMD", "tesseract")
TESSERACT_LANG = os.getenv("TESSERACT_LANG", "eng+hin")
USE_TEXTRACT = os.getenv("USE_TEXTRACT", "false").lower() == "true"

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


# ─── Engines ──────────────────────────────────────────────────────

def extract_with_pymupdf(pdf_bytes: bytes) -> str:
    """Fast text extraction for text-based PDFs (no OCR needed)."""
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text = "\n".join(page.get_text() for page in doc)
        doc.close()
        return text.strip()
    except Exception as e:
        logger.warning(f"PyMuPDF failed: {e}")
        return ""


def extract_with_tesseract(pdf_bytes: bytes) -> str:
    """OCR for scanned/image PDFs using Tesseract (Hindi + English)."""
    try:
        images = convert_from_bytes(pdf_bytes, dpi=200)
        pages_text = []
        for i, img in enumerate(images):
            text = pytesseract.image_to_string(
                img,
                lang=TESSERACT_LANG,
                config="--oem 3 --psm 6",  # LSTM + uniform block
            )
            pages_text.append(text)
            logger.debug(f"OCR page {i + 1}: {len(text)} chars")
        return "\n\n".join(pages_text)
    except Exception as e:
        logger.error(f"Tesseract OCR failed: {e}")
        return ""


def extract_with_textract(pdf_bytes: bytes) -> str:
    """AWS Textract for complex layouts / tables."""
    import boto3
    client = boto3.client("textract", region_name=os.getenv("AWS_REGION", "ap-south-1"))
    try:
        response = client.detect_document_text(Document={"Bytes": pdf_bytes})
        lines = [
            block["Text"]
            for block in response["Blocks"]
            if block["BlockType"] == "LINE"
        ]
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"Textract failed: {e}")
        return ""


def process_pdf(pdf_bytes: bytes) -> str:
    """
    Extraction strategy:
    1. Try PyMuPDF (fast, text-based)
    2. If output is empty/short → Tesseract OCR
    3. If USE_TEXTRACT and still poor → AWS Textract
    """
    text = extract_with_pymupdf(pdf_bytes)
    if len(text.strip()) > 200:
        logger.info(f"PyMuPDF succeeded: {len(text)} chars")
        return text

    logger.info("PyMuPDF returned sparse text — falling back to Tesseract")
    text = extract_with_tesseract(pdf_bytes)
    if len(text.strip()) > 200:
        return text

    if USE_TEXTRACT:
        logger.info("Tesseract fallback failed — using AWS Textract")
        text = extract_with_textract(pdf_bytes)

    return text


# ─── Kafka Consumer ───────────────────────────────────────────────

def run():
    from confluent_kafka import Consumer, Producer, KafkaError

    BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    TOPIC_IN = os.getenv("KAFKA_TOPIC_RAW_PDFS", "raw.pdfs.downloaded")
    TOPIC_OUT = os.getenv("KAFKA_TOPIC_RAW_TENDERS", "raw.tenders.scraped")

    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": os.getenv("KAFKA_GROUP_OCR", "ocr-workers"),
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    producer = Producer({"bootstrap.servers": BOOTSTRAP})
    consumer.subscribe([TOPIC_IN])
    logger.info(f"OCR Service started. {TOPIC_IN} → {TOPIC_OUT}")

    while True:
        msg = consumer.poll(timeout=2.0)
        if msg is None:
            continue
        if msg.error():
            if msg.error().code() != KafkaError._PARTITION_EOF:
                logger.error(f"Kafka error: {msg.error()}")
            continue

        try:
            event = json.loads(msg.value().decode())
            pdf_b64 = event.get("file_content_b64")
            if not pdf_b64:
                consumer.commit(asynchronous=False)
                continue

            pdf_bytes = base64.b64decode(pdf_b64)
            text = process_pdf(pdf_bytes)

            if text:
                # Feed back into tender extraction pipeline
                out_event = {
                    "source_url": event.get("pdf_url", ""),
                    "source": event.get("source", "pdf"),
                    "tender_id": event.get("source_tender_id", ""),
                    "raw_text": text,
                    "_pdf_source": True,
                }
                producer.produce(
                    TOPIC_OUT,
                    key=out_event["source_url"].encode(),
                    value=json.dumps(out_event, ensure_ascii=False).encode(),
                )
                producer.poll(0)

            consumer.commit(asynchronous=False)
        except Exception as e:
            logger.exception(f"OCR processing failed: {e}")
            consumer.commit(asynchronous=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
