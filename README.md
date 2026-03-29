# TendorLelo — Real-Time Tender & Vendor Intelligence Platform 🇮🇳

A production-grade platform providing real-time tender and vendor intelligence across India. Streams data from government portals, e-procurement websites, and newspaper PDFs, powered by an event-driven AI pipeline.

## Architecture

```
Crawlers (Scrapy/Playwright) → Kafka → AI Extractor → MongoDB + Elasticsearch + Neo4j → FastAPI → Next.js
```

Full architecture doc: [docs/architecture.md](docs/architecture.md)

## Services

| Service | Path | Description |
|---|---|---|
| Crawler | `services/crawler/` | Scrapy + Playwright spiders |
| OCR Service | `services/ocr_service/` | PDF → Text (Tesseract + Textract) |
| AI Extractor | `services/ai_extractor/` | LLM-based structured extraction |
| Vendor Intelligence | `services/vendor_intelligence/` | Matching + knowledge graph |
| API | `services/api/` | FastAPI backend |
| Frontend | `frontend/` | Next.js dashboard |

## Quick Start (MVP)

```bash
# 1. Start infrastructure
cp .env.example .env
# Fill in your API keys in .env
docker-compose up -d

# 2. Install Python deps
pip install -r requirements.txt

# 3. Run crawlers
cd services/crawler
scrapy crawl gem

# 4. Start API
cd services/api
uvicorn main:app --reload --port 8000

# 5. Start frontend
cd frontend
npm install && npm run dev
```

## Data Sources Covered

- [GeM Portal](https://gem.gov.in) — Central Govt procurement
- [CPPP](https://eprocure.gov.in/cppp) — Central Public Procurement Portal
- [MahaeTender](https://mahatenders.gov.in) — Maharashtra state
- More portals being added continuously

## Tech Stack

- **Crawlers**: Scrapy, Playwright, 2Captcha
- **Streaming**: Apache Kafka
- **AI**: Google Gemini 1.5 Pro / GPT-4o + LangChain
- **OCR**: Tesseract 5 (Hindi + English), AWS Textract
- **Backend**: FastAPI, Python 3.12
- **DBs**: MongoDB, Elasticsearch, Neo4j, Redis
- **Frontend**: Next.js 14

## Environment Variables

See `.env.example` for all required configuration.

## License

Proprietary — TendorLelo © 2024
