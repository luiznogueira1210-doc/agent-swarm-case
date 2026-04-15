from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from app.api.chat import chat_router
from app.core.startup import run_startup_ingest

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up — checking knowledge base...")
    run_startup_ingest()
    yield
    logger.info("Shutting down.")


app = FastAPI(title="Agent Swarm API", lifespan=lifespan)
app.include_router(chat_router, prefix="")
