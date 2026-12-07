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
    priority = 70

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
                        "DOI Verification: Not Performed (Network Checks Disabled)",
                        Severity.INFO,
                        f"Detected academic DOI '{doi}'. Public Crossref registry verification was not performed "
                        "(network checks disabled by configuration: ENABLE_NETWORK_CHECKS=false). Status is UNVERIFIABLE.",
                        metadata={"doi": doi, "unverifiable": True, "not_performed": True}
                    )
                )
                continue

            # Network enabled: query Crossref
            result = query_crossref(doi)
            st = result.get("status")

            if st == "found":
                title = result.get("title", "")
                authors = result.get("authors", [])

                # Compare title against prominent document title candidate lines
                lines = [l.strip() for l in full_text.splitlines() if l.strip() and not l.strip().lower().startswith(("abstract", "doi", "reference", "nature", "http", "vol"))]
                best_similarity = 0.0
                for candidate in lines[:4]:
                    r = fuzz.ratio(title.lower(), candidate.lower())
                    ts = fuzz.token_set_ratio(title.lower(), candidate.lower())
                    best_similarity = max(best_similarity, float(r), float(ts))

                if best_similarity < 45.0 and len(title) > 6:
                    findings.append(
                        self.create_finding(
                            f"doi_mismatch_{doi[:15]}",
                            "DOI Title Mismatch Detected",
                            Severity.HIGH,
                            f"DOI '{doi}' registered as '{title}', but document title does not match "
                            f"the registered academic work (highest similarity: {best_similarity:.1f}%).",
                            metadata={"doi": doi, "registered_title": title, "evidence_strength": 90}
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
                        "Fake or Unregistered Academic DOI Detected",
                        Severity.HIGH,
                        f"Academic DOI '{doi}' was not found in the Crossref public registry (returned 404 Not Found). "
                        "The citation identifier does not exist.",
                        metadata={"doi": doi, "evidence_strength": 90}
                    )
                )

            else:
                # Network error => UNVERIFIABLE, NEVER fabricated (R3)
                findings.append(
                    self.create_finding(
                        f"doi_unverifiable_{doi[:15]}",
                        "Crossref Registry Unavailable (Unverifiable)",
                        Severity.INFO,
                        f"DOI '{doi}' could not be verified due to an external network or service error. "
                        "Status: UNVERIFIABLE (network failure does not indicate the document is fake).",
                        metadata={"doi": doi, "unverifiable": True}
                    )
                )

        return findings
