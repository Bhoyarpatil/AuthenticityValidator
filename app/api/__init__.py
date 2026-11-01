"""API router package."""
from app.api.health import router as health_router
from app.api.report import router as report_router
from app.api.templates import router as templates_router
from app.api.verify import router as verify_router

__all__ = ["health_router", "report_router", "templates_router", "verify_router"]
