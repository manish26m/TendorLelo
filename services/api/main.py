"""
FastAPI application entry point — TendorLelo Elite Backend
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from config import settings
from database.mongo import connect_mongo, close_mongo
from database.elasticsearch import connect_es, close_es
from routers import tenders, vendors, alerts, graph, users

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("Starting TendorLelo API...")
    await connect_mongo()
    await connect_es()
    logger.info("All database connections established.")
    yield
    logger.info("Shutting down...")
    await close_mongo()
    await close_es()


app = FastAPI(
    title="TendorLelo Elite API",
    description="Private Procurement Intelligence System for India",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS ────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Prometheus metrics endpoint ─────────────────────────────────
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

# ─── Routers ─────────────────────────────────────────────────────
app.include_router(tenders.router, prefix="/api/tenders", tags=["Tenders"])
app.include_router(vendors.router, prefix="/api/vendors", tags=["Vendors"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["Alerts"])
app.include_router(graph.router, prefix="/api/graph", tags=["Knowledge Graph"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])


@app.get("/health")
async def health():
    return {"status": "ok", "service": "tendorlelo-api"}
