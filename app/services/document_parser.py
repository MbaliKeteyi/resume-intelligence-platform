"""
Document parsing service.
Handles PDF (native text + image-based via OCR), DOCX, and plain text.
Returns normalised raw text for downstream NLP processing.
"""
import io
import os
import re
import tempfile
from pathlib import Path
from typing import Optional, Tuple

import pytesseract
import pdfplumber
from pdf2image import convert_from_bytes
from PIL import Image
from docx import Document as DocxDocument

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Configure tesseract path
pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD


class DocumentParser:
    """
    Unified parser for resume documents.
    Auto-detects when OCR is needed (image-based PDFs).
    """

    MIN_TEXT_THRESHOLD = 50  # chars; below this → treat as image PDF

    async def parse(self, file_bytes: bytes, filename: str) -> Tuple[str, bool]:
        """
        Parse a document and return (raw_text, ocr_used).
        Dispatches to the appropriate parser based on file extension.
        """
        ext = Path(filename).suffix.lower().lstrip(".")

        if ext == "pdf":
            return await self._parse_pdf(file_bytes)
        elif ext in ("docx", "doc"):
            # Call synchronous method from async context
            return self._parse_docx(file_bytes), False
        elif ext == "txt":
            return file_bytes.decode("utf-8", errors="replace"), False
        else:
            raise ValueError(f"Unsupported file type: {ext}")

    # ── PDF ──────────────────────────────────────────────────────────────────

    async def _parse_pdf(self, file_bytes: bytes) -> Tuple[str, bool]:
        """
        First attempt native text extraction via pdfplumber.
        Falls back to Tesseract OCR if text content is insufficient.
        """
        try:
            native_text = self._extract_pdf_text_native(file_bytes)
        except Exception as e:
            logger.warning("Native PDF extraction failed, falling back to OCR", error=str(e))
            native_text = ""

        if len(native_text.strip()) >= self.MIN_TEXT_THRESHOLD:
            return self._clean_text(native_text), False

        # Image-based PDF → OCR
        logger.info("Insufficient native text, attempting OCR")
        ocr_text = self._extract_pdf_text_ocr(file_bytes)
        return self._clean_text(ocr_text), True

    def _extract_pdf_text_native(self, file_bytes: bytes) -> str:
        texts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text(x_tolerance=3, y_tolerance=3)
                if page_text:
                    texts.append(page_text)
                # Also extract tables
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if row:
                            texts.append(" | ".join(str(cell) for cell in row if cell))
        return "\n".join(texts)

    def _extract_pdf_text_ocr(self, file_bytes: bytes) -> str:
        """Rasterise each PDF page and run Tesseract."""
        try:
            images = convert_from_bytes(
                file_bytes,
                dpi=300,
                fmt="PNG",
                thread_count=2,
            )
        except Exception as e:
            logger.error("PDF→image conversion failed", error=str(e))
            return ""

        texts = []
        for i, image in enumerate(images):
            try:
                config = f"--oem 3 --psm 6 -l {settings.OCR_LANGUAGES}"
                text = pytesseract.image_to_string(image, config=config)
                texts.append(text)
            except Exception as e:
                logger.warning(f"OCR failed on page {i}", error=str(e))
        return "\n".join(texts)

    # ── DOCX ─────────────────────────────────────────────────────────────────

    def _parse_docx(self, file_bytes: bytes) -> str:
        doc = DocxDocument(io.BytesIO(file_bytes))
        parts = []

        # Regular paragraphs
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)

        # Tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)

        return "\n".join(parts)

    # ── Text Cleaning ─────────────────────────────────────────────────────────

    def _clean_text(self, text: str) -> str:
        """Normalise whitespace, remove control chars, standardise line breaks."""
        # Remove null bytes and control characters
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
        # Normalise line endings
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Collapse excessive blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Normalise spaces
        text = re.sub(r"[ \t]+", " ", text)
        # Strip leading/trailing whitespace per line
        lines = [line.strip() for line in text.split("\n")]
        return "\n".join(lines).strip()

    # ── File Validation ───────────────────────────────────────────────────────

    @staticmethod
    def validate_file(filename: str, file_size: int) -> None:
        """Raise ValueError for invalid files before parsing."""
        ext = Path(filename).suffix.lower().lstrip(".")
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise ValueError(
                f"File type '.{ext}' is not allowed. "
                f"Allowed: {', '.join(settings.ALLOWED_EXTENSIONS)}"
            )
        if file_size > settings.max_file_size_bytes:
            raise ValueError(
                f"File size {file_size / 1024 / 1024:.1f}MB exceeds "
                f"limit of {settings.MAX_FILE_SIZE_MB}MB"
            )
