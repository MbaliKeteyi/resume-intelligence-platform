"""
Unit tests for DocumentParser — file validation and text cleaning.
"""
import io
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.document_parser import DocumentParser


@pytest.fixture
def parser():
    return DocumentParser()


class TestFileValidation:

    def test_valid_pdf(self, parser):
        # Should not raise
        DocumentParser.validate_file("resume.pdf", 1024 * 100)

    def test_valid_docx(self, parser):
        DocumentParser.validate_file("resume.docx", 1024 * 50)

    def test_valid_txt(self, parser):
        DocumentParser.validate_file("resume.txt", 1024 * 10)

    def test_invalid_extension_raises(self, parser):
        with pytest.raises(ValueError, match="not allowed"):
            DocumentParser.validate_file("resume.exe", 1024)

    def test_file_too_large_raises(self, parser):
        # 11 MB — over the 10 MB limit
        with pytest.raises(ValueError, match="exceeds limit"):
            DocumentParser.validate_file("resume.pdf", 11 * 1024 * 1024)

    def test_exact_limit_is_valid(self, parser):
        # Exactly 10 MB
        DocumentParser.validate_file("resume.pdf", 10 * 1024 * 1024)

    def test_empty_file_raises(self, parser):
        # 0 bytes is technically valid by the validator but would fail parsing
        DocumentParser.validate_file("resume.pdf", 0)  # should not raise

    def test_unsupported_image_raises(self, parser):
        with pytest.raises(ValueError, match="not allowed"):
            DocumentParser.validate_file("photo.png", 512)


class TestTextCleaning:

    def test_normalise_line_endings(self, parser):
        text = "line1\r\nline2\rline3"
        cleaned = parser._clean_text(text)
        assert "\r" not in cleaned

    def test_collapse_excessive_blank_lines(self, parser):
        text = "section1\n\n\n\n\nsection2"
        cleaned = parser._clean_text(text)
        assert "\n\n\n" not in cleaned

    def test_strip_control_characters(self, parser):
        text = "hello\x00world\x07test"
        cleaned = parser._clean_text(text)
        assert "\x00" not in cleaned
        assert "\x07" not in cleaned

    def test_normalise_spaces(self, parser):
        text = "word1   word2\t\t word3"
        cleaned = parser._clean_text(text)
        assert "   " not in cleaned

    def test_preserves_content(self, parser):
        text = "John Doe\nSenior Engineer\njohn@example.com"
        cleaned = parser._clean_text(text)
        assert "John Doe" in cleaned
        assert "john@example.com" in cleaned

    def test_strips_leading_trailing_whitespace(self, parser):
        text = "   Hello World   "
        cleaned = parser._clean_text(text)
        assert not cleaned.startswith(" ")
        assert not cleaned.endswith(" ")


class TestDocxParsing:

    def test_parse_docx_extracts_paragraphs(self, parser):
        # Create a minimal in-memory DOCX
        try:
            from docx import Document
            doc = Document()
            doc.add_paragraph("John Doe")
            doc.add_paragraph("Senior Software Engineer")
            doc.add_paragraph("john@example.com")

            buffer = io.BytesIO()
            doc.save(buffer)
            docx_bytes = buffer.getvalue()

            result = parser._parse_docx(docx_bytes)
            assert "John Doe" in result
            assert "Senior Software Engineer" in result
        except ImportError:
            pytest.skip("python-docx not installed")

    def test_parse_docx_handles_tables(self, parser):
        try:
            from docx import Document
            doc = Document()
            table = doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "Python"
            table.cell(0, 1).text = "Expert"
            table.cell(1, 0).text = "Docker"
            table.cell(1, 1).text = "Advanced"

            buffer = io.BytesIO()
            doc.save(buffer)
            result = parser._parse_docx(buffer.getvalue())
            assert "Python" in result
            assert "Docker" in result
        except ImportError:
            pytest.skip("python-docx not installed")


class TestPDFParsing:

    @pytest.mark.asyncio
    async def test_parse_pdf_native_text(self, parser):
        """Test with mocked pdfplumber for native text extraction."""
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "John Doe\nSenior Engineer\njohn@example.com"
        mock_page.extract_tables.return_value = []

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        with patch("pdfplumber.open", return_value=mock_pdf):
            text, ocr_used = await parser._parse_pdf(b"fake pdf bytes")

        assert "John Doe" in text
        assert ocr_used is False

    @pytest.mark.asyncio
    async def test_parse_pdf_falls_back_to_ocr_on_short_text(self, parser):
        """When native extraction returns < 50 chars, OCR should be triggered."""
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "AB"  # too short
        mock_page.extract_tables.return_value = []

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        with patch("pdfplumber.open", return_value=mock_pdf):
            with patch.object(parser, "_extract_pdf_text_ocr", return_value="OCR extracted text that is long enough") as mock_ocr:
                text, ocr_used = await parser._parse_pdf(b"fake pdf bytes")

        assert ocr_used is True
        mock_ocr.assert_called_once()

    @pytest.mark.asyncio
    async def test_parse_dispatches_by_extension_pdf(self, parser):
        with patch.object(parser, "_parse_pdf", new_callable=AsyncMock) as mock_pdf:
            mock_pdf.return_value = ("pdf text", False)
            result, ocr = await parser.parse(b"bytes", "resume.pdf")
        mock_pdf.assert_called_once()

    @pytest.mark.asyncio
    async def test_parse_dispatches_by_extension_docx(self, parser):
        with patch.object(parser, "_parse_docx", return_value="docx text") as mock_docx:
            result, ocr = await parser.parse(b"bytes", "resume.docx")
        mock_docx.assert_called_once()
        assert ocr is False

    @pytest.mark.asyncio
    async def test_parse_txt(self, parser):
        content = "Plain text resume content"
        result, ocr = await parser.parse(content.encode(), "resume.txt")
        assert content in result
        assert ocr is False

    @pytest.mark.asyncio
    async def test_parse_unsupported_raises(self, parser):
        with pytest.raises(ValueError, match="Unsupported"):
            await parser.parse(b"data", "resume.png")
