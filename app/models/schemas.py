"""Core Pydantic data models for Authenticity Validator."""
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class RiskLevel(StrEnum):
    """Overall assessment risk level."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNVERIFIABLE = "UNVERIFIABLE"


class Severity(StrEnum):
    """Individual finding severity."""
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class TrustLevel(StrEnum):
    """Trust Ladder hierarchical level (C1)."""
    L0 = "L0"  # Format Sanity
    L1 = "L1"  # Internal Consistency
    L2 = "L2"  # Cryptographic Evidence (digital signature / verifiable QR)
    L3 = "L3"  # Matches Genuine Reference or Template
    L4 = "L4"  # Issuer Confirmed via Connector


class Finding(BaseModel):
    """Granular evidence-based finding item."""
    id: str = Field(..., description="Unique finding identifier")
    title: str = Field(..., description="Short descriptive finding title")
    severity: Severity = Field(..., description="Severity level of the finding")
    evidence: str = Field(..., description="Objective evidence observed")
    source: str = Field(..., description="Check or heuristic source module")
    page: int | None = Field(None, description="Page number where finding occurred (1-indexed)")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Supplementary technical metadata")


class ConfidenceBooster(BaseModel):
    """Actionable advice to raise trust level (C2)."""
    booster_id: str
    target_trust_level: TrustLevel
    recommendation: str
    benefit: str


class DocumentMetadata(BaseModel):
    """High-level document metadata extracted during ingestion."""
    filename: str
    file_size_bytes: int
    sha256: str
    mime_type: str
    page_count: int
    created_at: datetime | None = None
    modified_at: datetime | None = None
    author: str | None = None
    producer: str | None = None
    creator: str | None = None


class EvidencePassport(BaseModel):
    """Evidence Passport for tamper-evident report integrity (C4)."""
    passport_version: str = "1.0"
    document_sha256: str
    report_sha256: str
    signature_ed25519: str
    public_key_hex: str
    signed_at: datetime
    issuer: str = "AuthenticityValidator-PassportService"


class VerificationResult(BaseModel):
    """Complete verification assessment result (R2, C1, C2, C4)."""
    verification_id: str
    timestamp: datetime
    risk_level: RiskLevel
    confidence: float = Field(..., ge=0.0, le=1.0)
    trust_level: TrustLevel
    highest_trust_achieved_reason: str
    why_not_higher_reason: str
    document_metadata: DocumentMetadata
    findings: list[Finding]
    confidence_boosters: list[ConfidenceBooster]
    explanation: str
    passport: EvidencePassport | None = None


class HealthResponse(BaseModel):
    """Service health response."""
    status: str
    version: str
    offline_mode: bool
    tesseract_available: bool
    tesseract_languages: list[str]
    document_dna_enabled: bool
    llm_explanation_enabled: bool


class ReportVerificationRequest(BaseModel):
    """Payload to verify an Evidence Passport offline."""
    report_json: dict[str, Any]
    passport: EvidencePassport


class ReportVerificationResponse(BaseModel):
    """Validation response for an Evidence Passport."""
    valid: bool
    reason: str
    verified_document_sha256: str | None = None
    verified_report_sha256: str | None = None
    signed_at: datetime | None = None
