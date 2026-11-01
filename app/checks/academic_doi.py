"""Academic DOI and citation verification via Crossref public API (R3, P4)."""
import re
from typing import Any

import httpx
from rapidfuzz import fuzz

from app.checks.base import BaseCheck
from app.config import settings
from app.core.logging import logger
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

RE_DOI = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")


def query_crossref(doi: str) -> dict[str, Any]:
    """Query Crossref public API for a DOI.

    Returns a dict with 'status' ('found', 'not_found', 'error') and metadata.
    """
    url = f"https://api.crossref.org/works/{doi}"
    headers = {"User-Agent": f"AuthenticityValidator/1.0 (mailto:{settings.CROSSREF_MAILTO or 'support@validator.local'})"}

    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                message = data.get("message", {})
                title = message.get("title", [""])[0]
                authors = [a.get("family", "") for a in message.get("author", []) if a.get("family")]
                year = None
                created_parts = message.get("created", {}).get("date-parts", [[]])[0]
                if created_parts:
                    year = created_parts[0]
                return {
                    "status": "found",
                    "title": title,
                    "authors": authors,
                    "year": year,
                }
            elif resp.status_code == 404:
                return {"status": "not_found"}
            else:
                return {"status": "error", "code": resp.status_code}
    except Exception as exc:
        logger.debug(f"Crossref request failed: {exc}")
        return {"status": "network_unavailable", "error": str(exc)}


class AcademicDoiCheck(BaseCheck):
    """Forensic check extracting and verifying academic DOIs against public registries (R3)."""

    id = "academic_doi"
    name = "Academic Citation & DOI Verification"
    category = "semantic"
    weight = 1.0
    applies_to = ["*"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        full_text = bundle.full_text

        # Extract DOIs
        found_dois = list(set(RE_DOI.findall(full_text)))
        if not found_dois:
            findings.append(
                self.create_finding(
                    "no_doi",
                    "No Academic DOIs Detected",
                    Severity.INFO,
                    "Document does not reference academic DOI identifiers.",
                )
            )
            return findings

        # Check each extracted DOI
        for doi in found_dois:
            # R3 & R8: Network checks disabled by default
            if not settings.ENABLE_NETWORK_CHECKS:
                findings.append(
                    self.create_finding(
                        f"doi_offline_{doi[:15]}",
                        "DOI Verification Skipped (Offline Mode)",
                        Severity.INFO,
                        f"Detected academic DOI '{doi}'. Public Crossref registry verification is "
                        "UNVERIFIABLE in offline mode (set ENABLE_NETWORK_CHECKS=true to enable).",
                        metadata={"doi": doi, "unverifiable": True}
                    )
                )
                continue

            # Network enabled: query Crossref
            result = query_crossref(doi)
            st = result.get("status")

            if st == "found":
                title = result.get("title", "")
                authors = result.get("authors", [])

                # Compare title similarity if document contains title-like strings
                similarity = fuzz.partial_ratio(title.lower(), full_text.lower())
                if similarity < 40 and len(title) > 10:
                    findings.append(
                        self.create_finding(
                            f"doi_mismatch_{doi[:15]}",
                            "DOI Title Mismatch Detected",
                            Severity.HIGH,
                            f"DOI '{doi}' registered as '{title}', but document text does not match "
                            f"the registered academic work (similarity: {similarity:.1f}%).",
                            metadata={"doi": doi, "registered_title": title}
                        )
                    )
                else:
                    findings.append(
                        self.create_finding(
                            f"doi_verified_{doi[:15]}",
                            "Academic DOI Verified via Crossref",
                            Severity.INFO,
                            f"DOI '{doi}' successfully verified on Crossref: '{title}' "
                            f"by {', '.join(authors[:3]) or 'Unknown'}.",
                            metadata={"doi": doi, "title": title}
                        )
                    )

            elif st == "not_found":
                findings.append(
                    self.create_finding(
                        f"doi_404_{doi[:15]}",
                        "DOI Not Found in Crossref Registry",
                        Severity.MEDIUM,
                        f"Academic DOI '{doi}' was not found in the Crossref public database.",
                        metadata={"doi": doi}
                    )
                )

            else:
                # Network error => UNVERIFIABLE, NEVER fabricated (R3)
                findings.append(
                    self.create_finding(
                        f"doi_unverifiable_{doi[:15]}",
                        "Crossref Registry Unavailable",
                        Severity.INFO,
                        f"DOI '{doi}' could not be verified due to external network/service error. "
                        "Status: UNVERIFIABLE.",
                        metadata={"doi": doi, "unverifiable": True}
                    )
                )

        return findings
