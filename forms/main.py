import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import settings
from app import storage
from app.content import init_content_storage, router as content_router
from app.submissions import router as submissions_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(storage.initialize_storage)
    await asyncio.to_thread(init_content_storage)
    if not settings.KRAMERIUS_API_URL:
        logger.warning("KRAMERIUS_API_URL is not set: the admin API will answer 503")
    if not settings.SLACK_WEBHOOK_URL:
        logger.info("SLACK_WEBHOOK_URL is not set: submissions are stored but not posted to Slack")
    yield


app = FastAPI(
    title="Podpora ČDK: forms",
    description="Form submissions and curator-edited content of the ČDK support site.",
    version="1.0.0",
    lifespan=lifespan,
)

if settings.CORS_ALLOW_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOW_ORIGINS,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

app.include_router(submissions_router)
app.include_router(content_router)


@app.get("/health", tags=["Health"])
async def health() -> dict:
    try:
        await storage.ping()
    except sqlite3.Error as exc:
        logger.exception("Health check failed")
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc
    return {"ok": True}
