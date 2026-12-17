from pathlib import Path, PurePosixPath
from typing import Annotated, Final
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from buildsight.api.drawing_schemas import DrawingUploadResponse
from buildsight.core.config import PROJECT_ROOT

router = APIRouter(prefix="/drawings", tags=["drawings"])

UPLOAD_DIRECTORY: Final[Path] = PROJECT_ROOT / "data" / "uploads"

MAX_UPLOAD_BYTES: Final[int] = 25 * 1024 * 1024
CHUNK_SIZE: Final[int] = 1024 * 1024

SUPPORTED_FORMATS: Final[dict[str, tuple[str, bytes]]] = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


def _safe_original_filename(filename: str | None) -> str:
    """Extract a safe display filename without trusting client paths."""

    normalized = (filename or "").replace("\\", "/")
    basename = PurePosixPath(normalized).name

    # Remove control characters and restrict the displayed filename length.
    basename = "".join(character for character in basename if character.isprintable()).strip()

    return basename[:255]


@router.post(
    "/upload",
    response_model=DrawingUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an architectural drawing",
    description=(
        "Accepts PDF, PNG, and JPEG drawings up to 25 MB. "
        "Files are validated and stored locally using generated identifiers."
    ),
)
async def upload_drawing(
    file: Annotated[UploadFile, File(description="Architectural PDF, PNG, or JPEG drawing")],
) -> DrawingUploadResponse:
    """Validate and safely store an architectural drawing."""

    original_filename = _safe_original_filename(file.filename)
    extension = Path(original_filename).suffix.lower()

    try:
        format_info = SUPPORTED_FORMATS.get(extension)

        if format_info is None:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported drawing file extension.",
            )

        expected_content_type, expected_signature = format_info

        if file.content_type != expected_content_type:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="File content type does not match its extension.",
            )

        first_chunk = await file.read(CHUNK_SIZE)

        if not first_chunk:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded drawing is empty.",
            )

        if not first_chunk.startswith(expected_signature):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file signature does not match its format.",
            )

        total_size = len(first_chunk)

        if total_size > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Drawing exceeds the maximum allowed upload size.",
            )

        file_id = uuid4()

        UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)

        temporary_path = UPLOAD_DIRECTORY / f"{file_id}.part"
        destination_path = UPLOAD_DIRECTORY / f"{file_id}{extension}"

        try:
            with temporary_path.open("xb") as destination:
                destination.write(first_chunk)

                while True:
                    chunk = await file.read(CHUNK_SIZE)

                    if not chunk:
                        break

                    total_size += len(chunk)

                    if total_size > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Drawing exceeds the maximum allowed upload size.",
                        )

                    destination.write(chunk)

            # Publish only after the entire upload succeeds.
            temporary_path.replace(destination_path)

        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

        return DrawingUploadResponse(
            file_id=file_id,
            filename=original_filename,
            content_type=expected_content_type,
            size_bytes=total_size,
            status="stored",
        )

    finally:
        await file.close()
