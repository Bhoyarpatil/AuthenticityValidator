"""Health and system capabilities endpoint (P0)."""
from fastapi import APIRouter

from app.config import settings
from app.core.ocr import tesseract_info
from app.models.schemas import HealthResponse

router = APIRouter(prefix="/v1", tags=["Health"])


def check_tesseract() -> tuple[bool, list[str]]:
    """Detect if Tesseract OCR is available on the host and list installed languages (cached)."""
    return tesseract_info()


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return system health status, offline flags, and optional subsystem availability."""
    tess_avail, tess_langs = check_tesseract()
    return HealthResponse(
        status="ok",
        version=settings.APP_VERSION,
        offline_mode=not settings.ENABLE_NETWORK_CHECKS,
        tesseract_available=tess_avail,
        tesseract_languages=tess_langs,
        document_dna_enabled=settings.ENABLE_DOCUMENT_DNA,
        llm_explanation_enabled=settings.ENABLE_LLM_EXPLANATION,
    )
