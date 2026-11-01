"""FastAPI Application Main Entry Point."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.report import router as report_router
from app.api.templates import router as templates_router
from app.api.verify import router as verify_router
from app.config import settings
from app.core.logging import logger
from app.core.security import SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup and shutdown."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Offline Mode: {not settings.ENABLE_NETWORK_CHECKS}")
    logger.info(f"Data Masking: {settings.ENABLE_DATA_MASKING}")
    yield
    logger.info("Shutting down Authenticity Validator")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Universal document authenticity and information verification service",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# 1. Security Headers Middleware (R7)
app.add_middleware(SecurityHeadersMiddleware)

# 2. CORS Middleware from settings (R7)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# 3. Include API Routers
app.include_router(health_router)
app.include_router(verify_router)
app.include_router(report_router)
app.include_router(templates_router)

# 4. Frontend static files setup
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"message": "Authenticity Validator API is operational."}
