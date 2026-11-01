# Architecture Decisions & Rationale (DECISIONS.md)

## D1: Permissive License Enforcement (R9)
- **Choice:** Use only MIT, Apache 2.0, and BSD licensed dependencies. Strictly avoid GPL/AGPL packages like PyMuPDF (AGPL) or Ultralytics (AGPL).
- **Alternatives Considered:** PyMuPDF (fitz) has high performance but violates licensing requirements.
- **Decision:** Use `pypdfium2` (Apache 2.0/BSD) for PDF rendering and page text, `pikepdf` (MPL 2.0 / QPDF Apache 2.0) or `pypdf` (BSD) for structure and revisions, `pyHanko` (MIT) for PDF signatures.

## D2: Ephemeral Request Processing & Privacy (R6)
- **Choice:** Documents are never persisted to disk or database. Each request creates an ephemeral unique temporary directory using Python's `tempfile.TemporaryDirectory` with context management ensuring absolute cleanup in `finally` blocks.
- **Privacy Masking:** Pre-regex and format-aware masking replaces sensitive identifiers (12-digit numbers like Aadhaar, PAN patterns, credit card patterns) with masked tokens (e.g. `XXXX-XXXX-1234`) across all logging and user-facing reports unless explicitly disabled via environment configuration.

## D3: Honest Evidence Scoring & Trust Ladder (R2, R5, C1, C2)
- **Choice:** Hard rules (invalid cryptographic signature, failed standard checksum, reference field mismatch) deterministically elevate risk to HIGH. Weak signals (ELA, copy-move heuristics) are strictly capped at MEDIUM and never trigger HIGH alone.
- **Missing Evidence:** Lack of evidence or unconfigured external services (Tesseract missing, Crossref unreachable) always resolves to `UNVERIFIABLE` with clear reasons and Confidence Boosters, never "fabricated" or "fake".
- **LLM Safety:** LLM never decides authenticity; it is an optional rephrasing layer disabled by default.

## D4: Evidence Passport Cryptography (C4)
- **Choice:** Standard Ed25519 digital signatures via the `cryptography` library. Generates verifiable cryptographic attestations for every verification report including the SHA-256 hash of the uploaded document and the report content.
- **Verification:** An offline verification endpoint `/v1/report/verify` and CLI command enable anyone to verify report provenance without external network access.

