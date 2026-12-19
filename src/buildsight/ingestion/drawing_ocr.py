import os
import shutil
from pathlib import Path
from typing import Final
from uuid import UUID

import pytesseract
from PIL import Image
from pytesseract import TesseractError
from pytesseract.pytesseract import TesseractNotFoundError

from buildsight.ingestion.drawing_inspector import _resolve_drawing_path
from buildsight.ingestion.drawing_preprocessor import (
    DrawingPreprocessingError,
    preprocess_drawing,
)
from buildsight.ingestion.schemas import (
    DrawingOCRPage,
    DrawingOCRResponse,
)

MAX_OCR_PAGES: Final[int] = 20
MAX_CHARS_PER_PAGE: Final[int] = 20_000
MAX_TOTAL_CHARS: Final[int] = 200_000
OCR_TIMEOUT_SECONDS: Final[int] = 30
OCR_LANGUAGE: Final[str] = "eng"
OCR_CONFIG: Final[str] = "--psm 6"


class DrawingOCRError(Exception):
    """Raised when OCR extraction from a drawing fails."""


def _configure_tesseract() -> None:
    """Configure Tesseract from an environment variable or system PATH."""

    configured_command = os.getenv("TESSERACT_CMD")
    discovered_command = shutil.which("tesseract")

    executable = configured_command or discovered_command

    if not executable:
        raise DrawingOCRError(
            "Tesseract OCR is unavailable. Install Tesseract or configure TESSERACT_CMD."
        )

    pytesseract.pytesseract.tesseract_cmd = executable


def _extract_page_ocr(
    image_path: Path,
    page_number: int,
    remaining_characters: int,
) -> DrawingOCRPage:
    """Run bounded OCR on one preprocessed page image."""

    try:
        with Image.open(image_path) as image:
            extracted_text = pytesseract.image_to_string(
                image,
                lang=OCR_LANGUAGE,
                config=OCR_CONFIG,
                timeout=OCR_TIMEOUT_SECONDS,
            )

    except (TesseractNotFoundError, TesseractError, RuntimeError, OSError) as exc:
        raise DrawingOCRError(f"OCR failed on drawing page {page_number}.") from exc

    page_limit = min(MAX_CHARS_PER_PAGE, remaining_characters)
    bounded_text = extracted_text[:page_limit]
    truncated = len(extracted_text) > page_limit

    return DrawingOCRPage(
        page_number=page_number,
        text=bounded_text,
        character_count=len(bounded_text),
        is_empty=not bounded_text.strip(),
        truncated=truncated,
    )


def extract_drawing_ocr(
    file_id: UUID,
) -> DrawingOCRResponse:
    """Extract bounded OCR text from an uploaded PDF, PNG, or JPEG drawing."""

    source_path, _ = _resolve_drawing_path(file_id)

    try:
        _configure_tesseract()

        processed_paths = preprocess_drawing(file_id)

        binary_paths = sorted(
            (path for path in processed_paths if path.name.endswith("_binary.png")),
            key=lambda path: int(path.stem.split("_")[1]),
        )

        if not binary_paths:
            raise DrawingOCRError("No preprocessed drawing pages are available.")

        if len(binary_paths) > MAX_OCR_PAGES:
            raise DrawingOCRError(f"Drawing exceeds the {MAX_OCR_PAGES}-page OCR limit.")

        extracted_pages: list[DrawingOCRPage] = []
        total_characters = 0
        any_truncated = False

        for image_path in binary_paths:
            page_number = int(image_path.stem.split("_")[1])
            remaining = MAX_TOTAL_CHARS - total_characters

            page_result = _extract_page_ocr(
                image_path,
                page_number,
                remaining,
            )

            extracted_pages.append(page_result)
            total_characters += page_result.character_count
            any_truncated = any_truncated or page_result.truncated

        return DrawingOCRResponse(
            file_id=file_id,
            filename=source_path.name,
            page_count=len(binary_paths),
            pages=extracted_pages,
            total_characters=total_characters,
            truncated=any_truncated,
        )

    except DrawingOCRError:
        raise
    except DrawingPreprocessingError as exc:
        raise DrawingOCRError("Unable to prepare the drawing for OCR.") from exc
    except Exception as exc:
        raise DrawingOCRError("Drawing OCR extraction failed.") from exc
