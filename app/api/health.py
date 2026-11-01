"""Health and system capabilities endpoint (P0)."""
import shutil
import subprocess

from fastapi import APIRouter

from app.config import settings
from app.models.schemas import HealthResponse

router = APIRouter(prefix="/v1", tags=["Health"])


def check_tesseract() -> tuple[bool, list[str]]:
    """Detect if Tesseract OCR is available on the host and list installed languages."""
    cmd = settings.TESSERACT_CMD or shutil.which("tesseract")
    if not cmd:
        return False, []

    try:
        proc = subprocess.run(
            [cmd, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False
        )
        if proc.returncode == 0:
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            # First line is typically "List of available languages (X):"
            langs = [lang for lang in lines if not lang.startswith("List of") and not lang.startswith("Found")]
            return True, langs
    except Exception:
        pass
    return False, []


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
