from pathlib import Path
from typing import Final
from uuid import UUID

from pypdf import PdfReader

from buildsight.ingestion.drawing_inspector import _resolve_drawing_path
from buildsight.ingestion.schemas import (
    DrawingPageText,
    DrawingTextExtractionResponse,
)

MAX_PDF_PAGES: Final[int] = 20
MAX_CHARS_PER_PAGE: Final[int] = 20_000
MAX_TOTAL_CHARS: Final[int] = 200_000


class DrawingTextExtractionError(Exception):
    """Raised when native drawing text extraction fails."""


def _extract_page_text(
    page,
    page_number: int,
    remaining_characters: int,
) -> tuple[DrawingPageText, int]:
    """Extract bounded text from one PDF page."""

    try:
        extracted_text = page.extract_text() or ""
    except Exception as exc:
        raise DrawingTextExtractionError(
            f"Unable to extract text from PDF page {page_number}."
        ) from exc

    page_limit = min(MAX_CHARS_PER_PAGE, remaining_characters)
    truncated = len(extracted_text) > page_limit
    bounded_text = extracted_text[:page_limit]

    result = DrawingPageText(
        page_number=page_number,
        text=bounded_text,
        character_count=len(bounded_text),
        is_empty=not bounded_text.strip(),
        truncated=truncated,
    )

    return result, len(bounded_text)


def extract_drawing_text(
    file_id: UUID,
) -> DrawingTextExtractionResponse:
    """Extract native text from an uploaded PDF without modifying it."""

    source_path, extension = _resolve_drawing_path(file_id)

    if extension != ".pdf":
        raise DrawingTextExtractionError("Native text extraction is supported for PDF files only.")

    try:
        reader = PdfReader(source_path, strict=True)

        if reader.is_encrypted:
            raise DrawingTextExtractionError("Password-protected PDFs are not supported.")

        page_count = len(reader.pages)

        if page_count == 0:
            raise DrawingTextExtractionError("PDF contains no pages.")

        if page_count > MAX_PDF_PAGES:
            raise DrawingTextExtractionError(
                f"PDF exceeds the {MAX_PDF_PAGES}-page extraction limit."
            )

        extracted_pages: list[DrawingPageText] = []
        total_characters = 0
        any_truncated = False

        for index, page in enumerate(reader.pages, start=1):
            remaining = MAX_TOTAL_CHARS - total_characters

            page_result, character_count = _extract_page_text(
                page,
                index,
                remaining,
            )

            extracted_pages.append(page_result)
            total_characters += character_count
            any_truncated = any_truncated or page_result.truncated

        return DrawingTextExtractionResponse(
            file_id=file_id,
            filename=Path(source_path).name,
            page_count=page_count,
            pages=extracted_pages,
            total_characters=total_characters,
            truncated=any_truncated,
        )

    except DrawingTextExtractionError:
        raise
    except Exception as exc:
        raise DrawingTextExtractionError(
            "PDF text extraction failed. The document may be corrupted."
        ) from exc
