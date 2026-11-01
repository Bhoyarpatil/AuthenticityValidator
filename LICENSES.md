# Dependency License Audit (LICENSES.md)

As required by **Requirement R9**, all runtime and testing packages utilized by Authenticity Validator are licensed under permissive open-source licenses (MIT, Apache 2.0, BSD, MPL 2.0, or equivalent). **No AGPL or GPL dependencies are used.**

| Package | License | Category | Use Case |
| :--- | :--- | :--- | :--- |
| `fastapi` | MIT | Permissive | REST API framework |
| `uvicorn` | BSD-3-Clause | Permissive | ASGI server |
| `pydantic` | MIT | Permissive | Data validation & schemas |
| `pydantic-settings` | MIT | Permissive | Environment settings |
| `python-multipart` | Apache-2.0 | Permissive | Multipart form upload parsing |
| `pypdfium2` | Apache-2.0 / BSD-3-Clause | Permissive | Multi-page PDF text and page rasterization |
| `pikepdf` | MPL-2.0 | Permissive | PDF structural forensics and object analysis |
| `pypdf` | BSD-3-Clause | Permissive | PDF incremental revisions and stream checks |
| `pyHanko` | MIT | Permissive | Cryptographic PDF digital signature validation |
| `opencv-python-headless` | Apache-2.0 | Permissive | Barcode/QR decoding, image processing |
| `python-docx` | MIT | Permissive | Microsoft Word document ingestion and metadata |
| `rapidfuzz` | MIT | Permissive | String similarity and fuzzy field matching |
| `imagehash` | BSD-2-Clause | Permissive | Perceptual hashing (Document DNA) |
| `reportlab` | BSD License | Permissive | PDF report generation |
| `cryptography` | Apache-2.0 / BSD-3-Clause | Permissive | Ed25519 signatures, X.509 cert validation |
| `pyyaml` | MIT | Permissive | Configuration and rules parsing |
| `python-dotenv` | BSD-3-Clause | Permissive | `.env` file management |
| `httpx` | BSD-3-Clause | Permissive | Async HTTP client for optional public APIs |
| `pillow` | HPND (permissive) | Permissive | Image loading and EXIF extraction |
| `numpy` | BSD-3-Clause | Permissive | Signal array processing |
| `scipy` | BSD-3-Clause | Permissive | Scientific computing heuristics |
| `pytest` | MIT | Permissive | Automated testing framework |
| `pytest-asyncio` | Apache-2.0 | Permissive | Async test runner |
| `ruff` | MIT / Apache-2.0 | Permissive | Code formatting and linting |

## Explicitly Excluded / Forbidden Packages
- **PyMuPDF (`fitz`)**: Excluded due to AGPL license.
- **Ultralytics / YOLO**: Excluded due to AGPL license.
- **Ghostscript / GPL utilities**: Excluded.

