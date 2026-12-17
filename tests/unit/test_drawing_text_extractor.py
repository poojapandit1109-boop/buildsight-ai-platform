from uuid import uuid4

import pytest
from PIL import Image
from pypdf import PdfWriter

from buildsight.ingestion import drawing_text_extractor
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_text_extractor import (
    MAX_CHARS_PER_PAGE,
    DrawingTextExtractionError,
    extract_drawing_text,
)


@pytest.fixture
def upload_directory(tmp_path, monkeypatch):
    def resolve_path(file_id):
        matches = list(tmp_path.glob(f"{file_id}.*"))

        if not matches:
            raise DrawingNotFoundError("Drawing was not found.")

        path = matches[0]
        return path, path.suffix

    monkeypatch.setattr(
        drawing_text_extractor,
        "_resolve_drawing_path",
        resolve_path,
    )

    return tmp_path


def create_pdf(path, page_count=1):
    writer = PdfWriter()

    for _ in range(page_count):
        writer.add_blank_page(width=600, height=800)

    with path.open("wb") as file:
        writer.write(file)


def test_extract_text_from_multiple_pdf_pages(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path, page_count=2)

    class FakePage:
        def __init__(self, text):
            self.text = text

        def extract_text(self):
            return self.text

    pages = [FakePage("GROUND FLOOR"), FakePage("FIRST FLOOR")]

    class FakeReader:
        is_encrypted = False

        def __init__(self, path, strict):
            self.pages = pages

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    result = extract_drawing_text(file_id)

    assert result.page_count == 2
    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "GROUND FLOOR"
    assert result.pages[1].page_number == 2
    assert result.pages[1].text == "FIRST FLOOR"
    assert result.total_characters == 23
    assert result.truncated is False


def test_empty_page_is_detected(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path)

    class FakePage:
        def extract_text(self):
            return ""

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

        def __init__(self, path, strict):
            pass

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    result = extract_drawing_text(file_id)

    assert result.pages[0].is_empty is True
    assert result.pages[0].character_count == 0


def test_whitespace_only_page_is_detected_as_empty(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path)

    class FakePage:
        def extract_text(self):
            return "   \n\t "

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

        def __init__(self, path, strict):
            pass

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    result = extract_drawing_text(file_id)

    assert result.pages[0].is_empty is True
    assert result.pages[0].character_count == 6


def test_image_file_is_rejected(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.png"
    Image.new("RGB", (100, 100)).save(path)

    with pytest.raises(DrawingTextExtractionError, match="PDF files only"):
        extract_drawing_text(file_id)


def test_missing_drawing_is_rejected(upload_directory):
    file_id = uuid4()

    with pytest.raises(DrawingNotFoundError, match="Drawing was not found"):
        extract_drawing_text(file_id)


def test_pdf_page_limit_is_enforced(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path, page_count=21)

    with pytest.raises(DrawingTextExtractionError, match="extraction limit"):
        extract_drawing_text(file_id)


def test_per_page_text_limit_is_enforced(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path)

    class FakePage:
        def extract_text(self):
            return "A" * (MAX_CHARS_PER_PAGE + 100)

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

        def __init__(self, path, strict):
            pass

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    result = extract_drawing_text(file_id)

    assert result.pages[0].character_count == MAX_CHARS_PER_PAGE
    assert result.pages[0].truncated is True
    assert result.truncated is True


def test_original_pdf_is_not_modified(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path)

    original_bytes = path.read_bytes()

    class FakePage:
        def extract_text(self):
            return "ROOM 101"

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

        def __init__(self, path, strict):
            pass

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    extract_drawing_text(file_id)

    assert path.read_bytes() == original_bytes


def test_total_text_limit_is_enforced(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path, page_count=11)

    class FakePage:
        def extract_text(self):
            return "A" * MAX_CHARS_PER_PAGE

    class FakeReader:
        is_encrypted = False
        pages = [FakePage() for _ in range(11)]

        def __init__(self, path, strict):
            pass

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    result = extract_drawing_text(file_id)

    assert result.total_characters == 200_000
    assert result.truncated is True
    assert result.pages[-1].truncated is True


def test_encrypted_pdf_is_rejected(upload_directory, monkeypatch):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    create_pdf(path)

    class FakeReader:
        is_encrypted = True

        def __init__(self, path, strict):
            self.pages = []

    monkeypatch.setattr(drawing_text_extractor, "PdfReader", FakeReader)

    with pytest.raises(
        DrawingTextExtractionError,
        match="Password-protected",
    ):
        extract_drawing_text(file_id)
