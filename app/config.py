"""Application configuration and environment settings."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global configuration settings for Authenticity Validator."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Server settings
    APP_NAME: str = "Authenticity Validator"
    APP_VERSION: str = "1.0.0"
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    DEBUG: bool = False
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
    ]

    # Security limits
    MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024  # 20 MB max file size
    MAX_PDF_PAGES: int = 50                  # 50 pages maximum
    STREAM_CHUNK_BYTES: int = 64 * 1024       # 64 KB chunk size for streaming inspection
    MAX_PIXELS: int = 89478485                # PIL decompression bomb limit (approx 300MP safe limit)

    # Privacy & Masking (R6)
    ENABLE_DATA_MASKING: bool = True

    # Cryptography & Passport (C4)
    PASSPORT_SIGNING_KEY_PATH: str | None = None
    PASSPORT_PUBLIC_KEY_PATH: str | None = None
    TRUSTED_CA_CERT_DIR: str | None = None  # folder of trusted root certificates for PDF signature trust (L2)
    AUTO_GENERATE_LOCAL_KEY: bool = True
    LOCAL_KEY_PATH: str = "local_signing_key.pem"

    # Document DNA (C5)
    ENABLE_DOCUMENT_DNA: bool = False
    DOCUMENT_DNA_DB_PATH: str = "dna_registry.sqlite3"

    # External & Network Services (R3, C1)
    ENABLE_NETWORK_CHECKS: bool = False
    CROSSREF_MAILTO: str | None = None
    ENABLE_QR_ISSUER_CONNECTOR: bool = False

    # Optional LLM Explanation Layer (R5)
    ENABLE_LLM_EXPLANATION: bool = False
    LLM_PROVIDER: str | None = None
    LLM_API_KEY: str | None = None
    LLM_MODEL: str | None = None

    # Tesseract OCR path (Optional external binary)
    TESSERACT_CMD: str | None = None

    # Storage paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent


settings = Settings()
