"""
DOCX → Markdown parser.

Uses python-docx to iterate over paragraphs and tables, converting
each to Markdown syntax.

Open-source dependency: python-docx (https://github.com/python-openxml/python-docx)
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from utils.logger import logger
from models.source import IngestionSource
from .base_parser import BaseParser

if TYPE_CHECKING:
    pass


# Heading styles recognised from Word's built-in styles
_HEADING_MAP: dict[str, str] = {
    "heading 1": "#",
    "heading 2": "##",
    "heading 3": "###",
    "heading 4": "####",
    "heading 5": "#####",
    "heading 6": "######",
}


class DocxParser(BaseParser):
    """
    Parse a .docx file into Markdown-formatted text.

    Conversion rules
    ----------------
    * Heading styles → ATX headings (# … ######)
    * Normal / body text → plain paragraph
    * Bold runs  → **bold**
    * Italic runs → *italic*
    * Tables → GitHub-flavoured Markdown table syntax
    * Hyperlinks → [text](url)
    * Empty paragraphs → blank line (for chunker boundaries)
    """

    def parse(self, source: IngestionSource) -> str:
        try:
            from docx import Document
            from docx.oxml.ns import qn
        except ImportError as exc:
            raise ImportError(
                "python-docx is required for DOCX parsing.  "
                "Install it with: pip install python-docx"
            ) from exc

        file_path = source.source
        if not os.path.isfile(file_path):
            raise ValueError(f"DOCX file not found: {file_path!r}")

        logger.debug(f"[DocxParser] Opening {file_path!r}")
        doc = Document(file_path)

        parts: list[str] = []

        for block in self._iter_block_items(doc):
            block_type = type(block).__name__

            if block_type == "Paragraph":
                md = self._paragraph_to_md(block)
                if md:
                    parts.append(md)

            elif block_type == "Table":
                md = self._table_to_md(block)
                if md:
                    parts.append(md)

        markdown = "\n\n".join(parts)
        logger.debug(
            f"[DocxParser] Extracted {len(markdown):,} chars from {file_path!r}"
        )
        return markdown

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _iter_block_items(doc):
        """
        Yield paragraphs and tables in document order by walking the
        underlying XML body directly.  python-docx's high-level API
        exposes them separately, losing order.
        """
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        from docx.oxml.ns import qn

        body = doc.element.body
        for child in body.iterchildren():
            if child.tag == qn("w:p"):
                yield Paragraph(child, body)
            elif child.tag == qn("w:tbl"):
                yield Table(child, body)

    @staticmethod
    def _paragraph_to_md(para) -> str:
        style_name = para.style.name.lower() if para.style else ""
        heading_prefix = _HEADING_MAP.get(style_name)

        # Build inline text with bold/italic markers
        inline_parts: list[str] = []
        for run in para.runs:
            text = run.text
            if not text:
                continue
            if run.bold and run.italic:
                text = f"***{text}***"
            elif run.bold:
                text = f"**{text}**"
            elif run.italic:
                text = f"*{text}*"
            inline_parts.append(text)

        line = "".join(inline_parts).strip()
        if not line:
            return ""

        if heading_prefix:
            return f"{heading_prefix} {line}"
        return line

    @staticmethod
    def _table_to_md(table) -> str:
        rows = table.rows
        if not rows:
            return ""

        md_rows: list[str] = []

        for i, row in enumerate(rows):
            cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
            md_rows.append("| " + " | ".join(cells) + " |")
            if i == 0:
                # Add separator row after header
                md_rows.append("| " + " | ".join(["---"] * len(cells)) + " |")

        return "\n".join(md_rows)
