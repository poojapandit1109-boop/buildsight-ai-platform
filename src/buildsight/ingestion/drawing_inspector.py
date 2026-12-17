from pathlib import Path
from typing import Final
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from buildsight.core.config import PROJECT_ROOT
from buildsight.ingestion.schemas import DrawingInspectionResponse

UPLOAD_DIRECTORY: Final[Path] = PROJECT_ROOT / "data" / "uploads"

SUPPORTED_EXTENSIONS: Final[dict[str, str]] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

MAX_IMAGE_PIXELS: Final[int] = 100_000_000


class DrawingInspectionError(Exception):
    """Raised when an uploaded drawing cannot be inspected."""


class DrawingNotFoundError(Exception):
    """Raised when an uploaded drawing does not exist."""


def _resolve_drawing_path(file_id: UUID) -> tuple[Path, str]:
    """Resolve a stored drawing using its generated UUID."""

    upload_root = UPLOAD_DIRECTORY.resolve()

    for extension in SUPPORTED_EXTENSIONS:
        candidate = UPLOAD_DIRECTORY / f"{file_id}{extension}"

        if not candidate.exists():
            continue

        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise DrawingInspectionError("Unable to access the uploaded drawing.") from exc

        if resolved.parent != upload_root or not resolved.is_file():
            raise DrawingInspectionError("Invalid drawing storage location.")

        return resolved, extension

    raise DrawingNotFoundError("Drawing was not found.")


def _inspect_pdf(
    path: Path,
    file_id: UUID,
    filename: str,
    size_bytes: int,
) -> DrawingInspectionResponse:
    """Inspect PDF structure and extract basic metadata."""

    try:
        reader = PdfReader(path, strict=True)

        if reader.is_encrypted:
            raise DrawingInspectionError("Password-protected PDFs are not supported.")

        page_count = len(reader.pages)

        if page_count == 0:
            raise DrawingInspectionError("PDF contains no pages.")

        metadata: dict[str, str] = {}

        if reader.metadata:
            for key, value in reader.metadata.items():
                if value is not None:
                    metadata[str(key)[:100]] = str(value)[:500]

        return DrawingInspectionResponse(
            file_id=file_id,
            filename=filename,
            content_type="application/pdf",
            size_bytes=size_bytes,
            document_type="pdf",
            page_count=page_count,
            metadata=metadata,
        )

    except DrawingInspectionError:
        raise
    except Exception as exc:
        raise DrawingInspectionError(
            "PDF inspection failed. The document may be corrupted."
        ) from exc


def _inspect_image(
    path: Path,
    file_id: UUID,
    filename: str,
    size_bytes: int,
    extension: str,
) -> DrawingInspectionResponse:
    """Inspect image dimensions, format, and color mode."""

    try:
        with Image.open(path) as image:
            image.verify()

        with Image.open(path) as image:
            image_format = image.format

            expected_format = {
                ".png": "PNG",
                ".jpg": "JPEG",
                ".jpeg": "JPEG",
            }[extension]

            if image_format != expected_format:
                raise DrawingInspectionError("Image format does not match its file extension.")

            width, height = image.size

            if width <= 0 or height <= 0:
                raise DrawingInspectionError("Image dimensions are invalid.")

            if width * height > MAX_IMAGE_PIXELS:
                raise DrawingInspectionError("Image exceeds the maximum allowed pixel count.")

            return DrawingInspectionResponse(
                file_id=file_id,
                filename=filename,
                content_type=SUPPORTED_EXTENSIONS[extension],
                size_bytes=size_bytes,
                document_type="image",
                width=width,
                height=height,
                image_format=image_format,
                color_mode=image.mode,
            )

    except DrawingInspectionError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise DrawingInspectionError(
            "Image inspection failed. The image may be corrupted."
        ) from exc


def inspect_drawing(file_id: UUID) -> DrawingInspectionResponse:
    """Inspect a previously uploaded PDF, PNG, or JPEG drawing."""

    path, extension = _resolve_drawing_path(file_id)

    try:
        size_bytes = path.stat().st_size

        if size_bytes <= 0:
            raise DrawingInspectionError("Drawing file is empty.")

        if extension == ".pdf":
            return _inspect_pdf(path, file_id, path.name, size_bytes)

        return _inspect_image(
            path,
            file_id,
            path.name,
            size_bytes,
            extension,
        )

    except DrawingInspectionError:
        raise
    except OSError as exc:
        raise DrawingInspectionError("Unable to read the uploaded drawing.") from exc
