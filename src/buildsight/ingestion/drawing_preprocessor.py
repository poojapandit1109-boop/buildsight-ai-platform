from pathlib import Path
from typing import Final
from uuid import UUID

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, UnidentifiedImageError

from buildsight.core.config import PROJECT_ROOT
from buildsight.ingestion.drawing_inspector import (
    _resolve_drawing_path,
)

PROCESSED_DIRECTORY: Final[Path] = PROJECT_ROOT / "data" / "processed"

MAX_PDF_PAGES: Final[int] = 20
DEFAULT_DPI: Final[int] = 150
MIN_DPI: Final[int] = 72
MAX_DPI: Final[int] = 200
MAX_IMAGE_DIMENSION: Final[int] = 8_000
MAX_IMAGE_PIXELS: Final[int] = 40_000_000


class DrawingPreprocessingError(Exception):
    """Raised when drawing preprocessing fails."""


def _resize_image(image: np.ndarray) -> np.ndarray:
    """Resize an image to stay within configured resource limits."""

    height, width = image.shape[:2]

    if height <= 0 or width <= 0:
        raise DrawingPreprocessingError("Invalid image dimensions.")

    scale = min(
        1.0,
        MAX_IMAGE_DIMENSION / max(width, height),
        (MAX_IMAGE_PIXELS / (width * height)) ** 0.5,
    )

    if scale < 1.0:
        new_width = max(1, int(width * scale))
        new_height = max(1, int(height * scale))

        image = cv2.resize(
            image,
            (new_width, new_height),
            interpolation=cv2.INTER_AREA,
        )

    return image


def _deskew(image: np.ndarray) -> np.ndarray:
    """Correct small rotation angles using foreground pixels."""

    inverted = cv2.bitwise_not(image)
    coordinates = cv2.findNonZero(inverted)

    if coordinates is None or len(coordinates) < 10:
        return image

    angle = cv2.minAreaRect(coordinates)[-1]

    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    # Avoid aggressive rotation when the estimate is unreliable.
    if abs(angle) < 0.15 or abs(angle) > 15:
        return image

    height, width = image.shape[:2]
    center = (width // 2, height // 2)

    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)

    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )


def _process_image(image: Image.Image) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Normalize an image and generate grayscale and binary versions."""

    try:
        normalized_image = image.convert("RGB")
        try:
            rgb = np.asarray(normalized_image).copy()
        finally:
            normalized_image.close()

        rgb = _resize_image(rgb)

        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

        denoised = cv2.medianBlur(gray, 3)

        deskewed = _deskew(denoised)

        if min(deskewed.shape[:2]) < 31:
            _, binary = cv2.threshold(
                deskewed,
                0,
                255,
                cv2.THRESH_BINARY | cv2.THRESH_OTSU,
            )
        else:
            binary = cv2.adaptiveThreshold(
                deskewed,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                31,
                11,
            )

        normalized_rgb = cv2.cvtColor(
            cv2.cvtColor(deskewed, cv2.COLOR_GRAY2BGR),
            cv2.COLOR_BGR2RGB,
        )

        return normalized_rgb, deskewed, binary

    except DrawingPreprocessingError:
        raise
    except (cv2.error, ValueError, MemoryError) as exc:
        raise DrawingPreprocessingError("Unable to preprocess drawing image.") from exc


def _save_page(
    image: Image.Image,
    output_directory: Path,
    page_number: int,
) -> list[Path]:
    """Process and save three derived image representations."""

    normalized, grayscale, binary = _process_image(image)

    outputs = [
        (f"page_{page_number:03d}.png", normalized),
        (f"page_{page_number:03d}_gray.png", grayscale),
        (f"page_{page_number:03d}_binary.png", binary),
    ]

    saved_paths: list[Path] = []

    for filename, array in outputs:
        destination = output_directory / filename

        if not cv2.imwrite(str(destination), array):
            raise DrawingPreprocessingError("Unable to save processed drawing.")

        saved_paths.append(destination)

    return saved_paths


def _preprocess_pdf(
    source_path: Path,
    output_directory: Path,
    dpi: int,
) -> list[Path]:
    """Render and preprocess PDF pages within resource limits."""

    saved_paths: list[Path] = []

    try:
        document = pdfium.PdfDocument(str(source_path))

        try:
            page_count = len(document)

            if page_count == 0:
                raise DrawingPreprocessingError("PDF contains no pages.")

            if page_count > MAX_PDF_PAGES:
                raise DrawingPreprocessingError(
                    f"PDF exceeds the {MAX_PDF_PAGES}-page preprocessing limit."
                )

            for index in range(page_count):
                page = document[index]

                try:
                    width_points = page.get_width()
                    height_points = page.get_height()

                    if width_points <= 0 or height_points <= 0:
                        raise DrawingPreprocessingError("PDF page dimensions are invalid.")

                    scale = dpi / 72.0

                    estimated_width = width_points * scale
                    estimated_height = height_points * scale

                    scale = min(
                        scale,
                        MAX_IMAGE_DIMENSION / estimated_width,
                        MAX_IMAGE_DIMENSION / estimated_height,
                        (MAX_IMAGE_PIXELS / (estimated_width * estimated_height)) ** 0.5,
                    )

                    bitmap = page.render(scale=scale)

                    try:
                        image = bitmap.to_pil()
                        saved_paths.extend(_save_page(image, output_directory, index + 1))
                        image.close()
                    finally:
                        bitmap.close()

                finally:
                    page.close()

        finally:
            document.close()

    except DrawingPreprocessingError:
        raise
    except Exception as exc:
        raise DrawingPreprocessingError("PDF rendering or preprocessing failed.") from exc

    return saved_paths


def _preprocess_image(
    source_path: Path,
    output_directory: Path,
) -> list[Path]:
    """Load and preprocess a PNG or JPEG drawing."""

    try:
        with Image.open(source_path) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise DrawingPreprocessingError("Unsupported image format.")

            width, height = image.size

            if width <= 0 or height <= 0 or width * height > 100_000_000:
                raise DrawingPreprocessingError("Source image exceeds the allowed dimensions.")

            image.load()

            return _save_page(image, output_directory, 1)

    except DrawingPreprocessingError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, MemoryError) as exc:
        raise DrawingPreprocessingError("Image loading or preprocessing failed.") from exc


def preprocess_drawing(
    file_id: UUID,
    dpi: int = DEFAULT_DPI,
) -> list[Path]:
    """Preprocess an uploaded drawing without modifying its original file."""

    if not MIN_DPI <= dpi <= MAX_DPI:
        raise DrawingPreprocessingError(f"DPI must be between {MIN_DPI} and {MAX_DPI}.")

    source_path, extension = _resolve_drawing_path(file_id)

    output_root = PROCESSED_DIRECTORY.resolve()
    output_directory = PROCESSED_DIRECTORY / str(file_id)

    try:
        PROCESSED_DIRECTORY.mkdir(parents=True, exist_ok=True)
        output_directory.mkdir(parents=True, exist_ok=True)

        resolved_output = output_directory.resolve()

        if resolved_output.parent != output_root or not resolved_output.is_dir():
            raise DrawingPreprocessingError("Invalid processed drawing storage location.")

        if extension == ".pdf":
            return _preprocess_pdf(
                source_path,
                resolved_output,
                dpi,
            )

        return _preprocess_image(
            source_path,
            resolved_output,
        )

    except DrawingPreprocessingError:
        raise
    except OSError as exc:
        raise DrawingPreprocessingError("Unable to access processed drawing storage.") from exc
