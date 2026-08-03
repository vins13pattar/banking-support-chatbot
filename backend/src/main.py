"""FastAPI Application Entrypoint."""

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.agent_proxy import router as agent_proxy_router
from src.api.routes import router
from src.config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events."""
    logger.info("Starting Banking Support Chatbot API...")
    security_errors = settings.production_security_errors()
    if security_errors:
        missing = ", ".join(sorted(security_errors))
        raise RuntimeError(f"Production identity boundary is not configured: {missing}")
    app.state.graph_client = httpx.AsyncClient(
        base_url=settings.langgraph_api_url.rstrip("/"),
        timeout=httpx.Timeout(settings.bff_upstream_timeout_seconds),
    )
    try:
        yield
    finally:
        await app.state.graph_client.aclose()
        logger.info("Shutting down API...")


app = FastAPI(
    title="Banking Support Chatbot API",
    description="Custom backend for admin dashboard and HITL workflows",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Last-Event-ID"],
)

# Include routes
app.include_router(router, prefix="/api/v1")
app.include_router(agent_proxy_router, prefix="/api/v1/agent")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("src.main:app", host=settings.api_host, port=settings.api_port, reload=True)
