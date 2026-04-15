"""
PDF → Markdown parser.

Uses PyMuPDF (fitz) as the primary engine for text extraction.
Falls back gracefully if the page contains no extractable text
(e.g. scanned PDFs) by returning an empty string for that page with
a warning.

Open-source dependency: pymupdf (https://github.com/pymupdf/PyMuPDF)
"""

from __future__ import annotations

import os

from utils.logger import logger
from models.source import IngestionSource
from .base_parser import BaseParser


class PdfParser(BaseParser):
    """
    Parse a PDF file into Markdown-formatted text.

    Each page is extracted as plain text and separated by a level-2
    Markdown heading indicating the page number.  This gives the
    chunker a useful natural boundary.
    """

    def parse(self, source: IngestionSource) -> str:
        try:
            import fitz  # PyMuPDF
        except ImportError as exc:
            raise ImportError(
                "PyMuPDF is required for PDF parsing.  "
                "Install it with: pip install pymupdf"
            ) from exc

        file_path = source.source
        if not os.path.isfile(file_path):
            raise ValueError(f"PDF file not found: {file_path!r}")

        logger.debug(f"[PdfParser] Opening {file_path!r}")

        pages: list[str] = []
        with fitz.open(file_path) as doc:
            total_pages = len(doc)
            logger.debug(f"[PdfParser] {total_pages} page(s) in {file_path!r}")

            for page_num, page in enumerate(doc, start=1):
                text = page.get_text("text")  # plain text extraction
                if not text.strip():
                    logger.warning(
                        f"[PdfParser] Page {page_num}/{total_pages} has no "
                        f"extractable text (possibly scanned) – skipping."
                    )
                    continue

                # Convert to lightweight Markdown: page heading + content
                page_md = f"## Page {page_num}\n\n{text.strip()}"
                pages.append(page_md)

        if not pages:
            raise ValueError(
                f"No extractable text found in PDF: {file_path!r}. "
                "The file may be a scanned image PDF."
            )

        markdown = "\n\n---\n\n".join(pages)
        logger.debug(
            f"[PdfParser] Extracted {len(markdown):,} chars from {total_pages} pages."
        )
        return markdown
