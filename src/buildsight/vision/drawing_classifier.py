"""Deterministic page-level construction drawing classification."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final

import cv2
import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

MAX_IMAGE_WIDTH: Final[int] = 8000
MAX_IMAGE_HEIGHT: Final[int] = 8000
MAX_IMAGE_PIXELS: Final[int] = 40_000_000
MAX_ANALYSIS_DIMENSION: Final[int] = 1600
MAX_OCR_CHARACTERS: Final[int] = 20_000
MAX_HOUGH_LINES: Final[int] = 20_000

MIN_CLASSIFICATION_SCORE: Final[float] = 0.50
MIN_CLASSIFICATION_MARGIN: Final[float] = 0.10


class DrawingClassificationError(ValueError):
    """Raised when drawing classification input is invalid."""


class DrawingPageType(StrEnum):
    """Supported page-level construction drawing categories."""

    FLOOR_PLAN = "floor_plan"
    ELEVATION = "elevation"
    SECTION = "section"
    STRUCTURAL = "structural"
    DETAIL = "detail"
    UNKNOWN = "unknown"


class DrawingPageFeatures(BaseModel):
    """Bounded visual features extracted from one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    width: int = Field(ge=1, le=MAX_IMAGE_WIDTH)
    height: int = Field(ge=1, le=MAX_IMAGE_HEIGHT)
    aspect_ratio: float = Field(gt=0)
    foreground_ratio: float = Field(ge=0, le=1)
    edge_density: float = Field(ge=0, le=1)
    line_count: int = Field(ge=0, le=MAX_HOUGH_LINES)
    horizontal_line_ratio: float = Field(ge=0, le=1)
    vertical_line_ratio: float = Field(ge=0, le=1)
    diagonal_line_ratio: float = Field(ge=0, le=1)


class DrawingPageClassification(BaseModel):
    """Heuristic classification result for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    drawing_type: DrawingPageType
    confidence: float = Field(ge=0, le=1)
    category_scores: dict[str, float]
    evidence: tuple[str, ...]
    features: DrawingPageFeatures
    requires_manual_review: bool
    method: str = "deterministic_heuristic"


# Scores represent evidence strength, not calibrated probabilities.
_KEYWORDS: Final[dict[DrawingPageType, tuple[tuple[str, float], ...]]] = {
    DrawingPageType.FLOOR_PLAN: (
        ("FLOOR PLAN", 1.0),
        ("REFLECTED CEILING PLAN", 1.0),
        ("ROOF PLAN", 0.9),
        ("SITE PLAN", 0.8),
        ("PLAN", 0.55),
        ("ROOM", 0.15),
        ("DOOR", 0.15),
        ("WINDOW", 0.15),
    ),
    DrawingPageType.ELEVATION: (
        ("ELEVATION", 1.0),
        ("FRONT VIEW", 0.6),
        ("SIDE VIEW", 0.5),
        ("REAR VIEW", 0.5),
        ("EXTERIOR VIEW", 0.6),
    ),
    DrawingPageType.SECTION: (
        ("CROSS SECTION", 1.0),
        ("LONGITUDINAL SECTION", 1.0),
        ("SECTION", 1.0),
        ("SECTIONAL VIEW", 0.8),
        ("CUT SECTION", 0.8),
    ),
    DrawingPageType.STRUCTURAL: (
        ("STRUCTURAL", 1.0),
        ("FOUNDATION PLAN", 0.95),
        ("REINFORCEMENT", 0.7),
        ("COLUMN", 0.4),
        ("BEAM", 0.4),
        ("FOOTING", 0.5),
        ("RCC", 0.4),
        ("REBAR", 0.5),
    ),
    DrawingPageType.DETAIL: (
        ("TYPICAL DETAIL", 1.0),
        ("DETAIL DRAWING", 1.0),
        ("ENLARGED DETAIL", 1.0),
        ("DETAIL", 0.9),
        ("CONNECTION", 0.35),
        ("JUNCTION", 0.35),
        ("SECTION DETAIL", 0.65),
    ),
}


def _validate_image(image: NDArray[np.generic]) -> NDArray[np.generic]:
    """Validate an image array without changing the caller's data."""

    if not isinstance(image, np.ndarray):
        raise DrawingClassificationError("Image must be a NumPy array.")

    if image.dtype != np.uint8:
        raise DrawingClassificationError("Image must use uint8 pixel values.")

    if image.ndim == 2:
        height, width = image.shape
    elif image.ndim == 3 and image.shape[2] in (1, 3, 4):
        height, width = image.shape[:2]
    else:
        raise DrawingClassificationError("Image must be grayscale, RGB, or RGBA.")

    if height <= 0 or width <= 0:
        raise DrawingClassificationError("Image dimensions must be positive.")

    if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT:
        raise DrawingClassificationError("Image dimensions exceed the allowed limit.")

    if width * height > MAX_IMAGE_PIXELS:
        raise DrawingClassificationError("Image exceeds the maximum pixel count.")

    return image


def _to_grayscale(image: NDArray[np.generic]) -> NDArray[np.uint8]:
    """Convert a validated image to grayscale."""

    if image.ndim == 2:
        return image

    if image.shape[2] == 1:
        return image[:, :, 0]

    if image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)

    return cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)


def extract_drawing_page_features(
    image: NDArray[np.generic],
) -> DrawingPageFeatures:
    """Extract bounded visual features from a preprocessed drawing page."""

    validated = _validate_image(image)
    height, width = validated.shape[:2]

    grayscale = _to_grayscale(validated)

    scale = min(
        1.0,
        MAX_ANALYSIS_DIMENSION / max(width, height),
    )

    if scale < 1.0:
        analysis_width = max(1, round(width * scale))
        analysis_height = max(1, round(height * scale))

        grayscale = cv2.resize(
            grayscale,
            (analysis_width, analysis_height),
            interpolation=cv2.INTER_AREA,
        )

    _, binary = cv2.threshold(
        grayscale,
        0,
        255,
        cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU,
    )

    foreground_ratio = float(np.count_nonzero(binary) / binary.size)

    edges = cv2.Canny(grayscale, 50, 150)
    edge_density = float(np.count_nonzero(edges) / edges.size)

    minimum_length = max(20, min(grayscale.shape) // 30)

    detected_lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180,
        threshold=30,
        minLineLength=minimum_length,
        maxLineGap=8,
    )

    horizontal = 0
    vertical = 0
    diagonal = 0
    line_count = 0

    if detected_lines is not None:
        lines = detected_lines[:MAX_HOUGH_LINES]

        for line in lines:
            x1, y1, x2, y2 = (int(value) for value in line[0])

            dx = abs(x2 - x1)
            dy = abs(y2 - y1)

            if dx == 0 and dy == 0:
                continue

            angle = float(np.degrees(np.arctan2(dy, dx)))

            if angle <= 10:
                horizontal += 1
            elif angle >= 80:
                vertical += 1
            else:
                diagonal += 1

            line_count += 1

    if line_count:
        horizontal_ratio = horizontal / line_count
        vertical_ratio = vertical / line_count
        diagonal_ratio = diagonal / line_count
    else:
        horizontal_ratio = 0.0
        vertical_ratio = 0.0
        diagonal_ratio = 0.0

    return DrawingPageFeatures(
        width=width,
        height=height,
        aspect_ratio=width / height,
        foreground_ratio=foreground_ratio,
        edge_density=edge_density,
        line_count=line_count,
        horizontal_line_ratio=horizontal_ratio,
        vertical_line_ratio=vertical_ratio,
        diagonal_line_ratio=diagonal_ratio,
    )


def _normalise_ocr_text(text: str) -> str:
    """Validate and normalize OCR text."""

    if not isinstance(text, str):
        raise DrawingClassificationError("OCR text must be a string.")

    if len(text) > MAX_OCR_CHARACTERS:
        raise DrawingClassificationError("OCR text exceeds the allowed character limit.")

    return re.sub(r"\s+", " ", text.upper()).strip()


def _keyword_evidence(
    normalized_text: str,
) -> tuple[dict[DrawingPageType, float], dict[DrawingPageType, list[str]]]:
    """Calculate category evidence from OCR keywords."""

    scores = {category: 0.0 for category in _KEYWORDS}

    evidence = {category: [] for category in _KEYWORDS}

    section_detail_present = (
        re.search(
            r"(?<![A-Z0-9])SECTION DETAIL(?![A-Z0-9])",
            normalized_text,
        )
        is not None
    )

    for category, keywords in _KEYWORDS.items():
        for keyword, weight in keywords:
            if section_detail_present and category == DrawingPageType.SECTION:
                continue
            pattern = r"(?<![A-Z0-9])" + re.escape(keyword) + r"(?![A-Z0-9])"

            if re.search(pattern, normalized_text):
                scores[category] += weight
                evidence[category].append(f"OCR keyword: {keyword}")

    for category in scores:
        scores[category] = min(1.0, scores[category])

    return scores, evidence


def classify_drawing_page(
    image: NDArray[np.generic],
    ocr_text: str = "",
) -> DrawingPageClassification:
    """Classify a construction drawing page using OCR and visual features.

    OCR keyword evidence is the primary classification signal. Visual features
    are reported as supporting evidence and do not independently establish a
    drawing category. Confidence is heuristic evidence strength, not a
    calibrated probability.
    """

    normalized_text = _normalise_ocr_text(ocr_text)
    features = extract_drawing_page_features(image)

    scores, category_evidence = _keyword_evidence(normalized_text)

    visual_evidence: list[str] = []

    if features.line_count >= 12:
        visual_evidence.append("Visual feature: dense linework")

    if features.horizontal_line_ratio >= 0.35:
        visual_evidence.append("Visual feature: horizontal lines detected")

    if features.vertical_line_ratio >= 0.35:
        visual_evidence.append("Visual feature: vertical lines detected")

    if features.diagonal_line_ratio >= 0.35:
        visual_evidence.append("Visual feature: diagonal lines detected")

    if features.edge_density >= 0.08:
        visual_evidence.append("Visual feature: high edge density")

    if features.foreground_ratio >= 0.01:
        visual_evidence.append("Visual feature: drawing foreground detected")

    ranked = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    best_category, best_score = ranked[0]
    second_score = ranked[1][1]

    margin = best_score - second_score

    classified = best_score >= MIN_CLASSIFICATION_SCORE and margin >= MIN_CLASSIFICATION_MARGIN

    if classified:
        drawing_type = best_category
        confidence = min(0.99, best_score)
        evidence = tuple(category_evidence[best_category] + visual_evidence)
    else:
        drawing_type = DrawingPageType.UNKNOWN
        confidence = min(0.99, best_score)
        evidence = tuple(item for items in category_evidence.values() for item in items) + tuple(
            visual_evidence
        )

    return DrawingPageClassification(
        drawing_type=drawing_type,
        confidence=confidence,
        category_scores={category.value: round(score, 4) for category, score in scores.items()},
        evidence=evidence,
        features=features,
        requires_manual_review=not classified,
    )
