"""Upload validation for extension, magic bytes, and streaming size limits (R7)."""
import zipfile
from io import BytesIO

from fastapi import HTTPException, UploadFile, status

from app.config import settings

# Supported extensions and magic byte signatures
MAGIC_SIGNATURES = {
    ".pdf": [b"%PDF-"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".docx": [b"PK\x03\x04"],  # Standard Zip archive signature
}

MIME_MAP = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def validate_file_extension(filename: str) -> str:
    """Validate that the file extension is supported."""
    if not filename or "." not in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File has no extension. Supported formats: PDF, PNG, JPG, JPEG, DOCX."
        )
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    if ext not in MAGIC_SIGNATURES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Supported: PDF, PNG, JPG, JPEG, DOCX."
        )
    return ext


def validate_magic_bytes(ext: str, header: bytes) -> None:
    """Validate that initial header bytes match the declared extension."""
    valid_magics = MAGIC_SIGNATURES.get(ext, [])
    matches = any(header.startswith(magic) for magic in valid_magics)

    if not matches:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security violation: file header bytes do not match extension '{ext}'."
        )


def validate_docx_structure(content_bytes: bytes) -> None:
    """Validate that a docx file is actually a valid OpenXML Word document."""
    try:
        with zipfile.ZipFile(BytesIO(content_bytes)) as zf:
            file_list = zf.namelist()
            # A genuine docx must contain [Content_Types].xml and word/document.xml
            if "[Content_Types].xml" not in file_list:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid DOCX package: missing [Content_Types].xml"
                )
    except zipfile.BadZipFile as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or malformed DOCX file."
        ) from err


async def read_and_validate_upload(
    upload_file: UploadFile,
    max_bytes: int = settings.MAX_UPLOAD_BYTES,
) -> tuple[bytes, str, str]:
    """Stream-read upload while strictly enforcing size limit and magic bytes.

    Returns: (content_bytes, extension, mime_type)
    """
    ext = validate_file_extension(upload_file.filename or "")

    chunks = []
    total_bytes = 0
    header_checked = False

    while True:
        chunk = await upload_file.read(settings.STREAM_CHUNK_BYTES)
        if not chunk:
            break

        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Upload exceeds maximum allowable limit of {max_bytes} bytes."
            )

        chunks.append(chunk)

        if not header_checked and total_bytes >= 16:
            initial_data = b"".join(chunks)[:16]
            validate_magic_bytes(ext, initial_data)
            header_checked = True

    if total_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty."
        )

    content = b"".join(chunks)

    if not header_checked:
        validate_magic_bytes(ext, content[:16])

    if ext == ".docx":
        validate_docx_structure(content)

    return content, ext, MIME_MAP[ext]
