"""Multi-format document ingestion engine (R1, P1)."""
import io
import threading
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from PIL import Image

from app.config import settings
from app.core.logging import logger
from app.core.signing import compute_sha256
from app.models.page import DocumentBundle, Page

# Configure PIL safe decompression limit
Image.MAX_IMAGE_PIXELS = settings.MAX_PIXELS
_PDFIUM_LOCK = threading.Lock()


def ingest_pdf(bundle: DocumentBundle) -> None:
    """Ingest a PDF document using pypdfium2 with pypdf fallback."""
    # Attempt pypdfium2 first (protected with thread lock for thread safety)
    with _PDFIUM_LOCK:
        try:
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(bundle.raw_bytes)
            num_pages = len(pdf)
            if num_pages > settings.MAX_PDF_PAGES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"PDF page count ({num_pages}) exceeds maximum allowed ({settings.MAX_PDF_PAGES})."
                )

            for i in range(num_pages):
                page_obj = pdf[i]
                width, height = page_obj.get_size()

                # Extract native text
                textpage = page_obj.get_textpage()
                text = textpage.get_text_range()

                # Render page image (scale 2.0 = 144 dpi for clear visual analysis)
                pil_image = None
                try:
                    pil_image = page_obj.render(scale=2.0).to_pil().convert("RGB")
                except Exception as e:
                    logger.debug(f"Failed to render page {i+1} to image: {e}")

                bundle.pages.append(
                    Page(
                        page_number=i + 1,
                        width=float(width),
                        height=float(height),
                        text=text or "",
                        image=pil_image,
                    )
                )
            return
        except ImportError:
            logger.warning("pypdfium2 not installed; attempting pypdf fallback.")
        except Exception as exc:
            if isinstance(exc, HTTPException):
                raise
            logger.warning(f"pypdfium2 error: {exc}. Trying fallback.")

    # Fallback to pypdf
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(bundle.raw_bytes))
        num_pages = len(reader.pages)
        if num_pages > settings.MAX_PDF_PAGES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"PDF page count ({num_pages}) exceeds limit ({settings.MAX_PDF_PAGES})."
            )
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            box = page.mediabox
            bundle.pages.append(
                Page(
                    page_number=i + 1,
                    width=float(box.width if box else 612),
                    height=float(box.height if box else 792),
                    text=text,
                    image=None,
                )
            )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse PDF document: {exc}"
        ) from exc


def ingest_image(bundle: DocumentBundle) -> None:
    """Ingest a raster image document (PNG, JPG, JPEG)."""
    try:
        with Image.open(io.BytesIO(bundle.raw_bytes)) as img:
            # Check decompression bomb limits
            if img.width * img.height > settings.MAX_PIXELS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Image resolution exceeds safety limits (decompression bomb protection)."
                )

            # Extract EXIF if available
            exif_data: dict[str, Any] = {}
            try:
                raw_exif = img.getexif()
                if raw_exif:
                    for k, v in raw_exif.items():
                        exif_data[str(k)] = str(v)
            except Exception:
                pass

            bundle.metadata["exif"] = exif_data
            rgb_image = img.convert("RGB")

            bundle.pages.append(
                Page(
                    page_number=1,
                    width=float(img.width),
                    height=float(img.height),
                    text="",
                    image=rgb_image,
                    metadata={"exif": exif_data}
                )
            )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to process image: {exc}"
        ) from exc


def ingest_docx(bundle: DocumentBundle) -> None:
    """Ingest a Word (.docx) document."""
    try:
        import docx
        doc = docx.Document(io.BytesIO(bundle.raw_bytes))

        # Extract text from paragraphs
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

        # Extract text from tables
        table_texts = []
        for table in doc.tables:
            for row in table.rows:
                row_str = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_str:
                    table_texts.append(row_str)

        full_text = "\n".join(paragraphs + table_texts)

        # Extract core document properties
        props = doc.core_properties
        bundle.metadata["docx_properties"] = {
            "author": props.author,
            "created": str(props.created) if props.created else None,
            "modified": str(props.modified) if props.modified else None,
            "last_modified_by": props.last_modified_by,
            "revision": props.revision,
            "title": props.title,
        }

        bundle.pages.append(
            Page(
                page_number=1,
                width=612.0,
                height=792.0,
                text=full_text,
                image=None,
                metadata={"docx_properties": bundle.metadata["docx_properties"]}
            )
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse DOCX document: {exc}"
        ) from exc


def ingest_document(
    raw_bytes: bytes,
    filename: str,
    extension: str,
    mime_type: str,
    temp_path: Path | None = None,
) -> DocumentBundle:
    """Ingest any supported document into a unified DocumentBundle (R1)."""
    sha256 = compute_sha256(raw_bytes)
    bundle = DocumentBundle(
        filename=filename,
        extension=extension,
        mime_type=mime_type,
        raw_bytes=raw_bytes,
        sha256=sha256,
        file_size_bytes=len(raw_bytes),
        temp_path=temp_path,
    )

    if extension == ".pdf":
        ingest_pdf(bundle)
    elif extension in (".png", ".jpg", ".jpeg"):
        ingest_image(bundle)
    elif extension == ".docx":
        ingest_docx(bundle)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format: '{extension}'"
        )

    return bundle
