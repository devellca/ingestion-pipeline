"""
ParseStep – Step 1 of the ingestion pipeline.

Responsibilities
----------------
* Detect the source type (file extension for files, explicit type otherwise).
* Route to the appropriate parser implementation.
* Store the resulting Markdown text in ``context.raw_text``.

Supported source types and their parsers
-----------------------------------------
| SourceType | Extension | Parser     |
|------------|-----------|------------|
| file       | .pdf      | PdfParser  |
| file       | .docx     | DocxParser |
| url        | –         | UrlParser  |
| text       | –         | TextParser |
"""

from __future__ import annotations

import os

from models.chunk import PipelineContext
from models.source import SourceType
from utils.logger import logger

from ..base_step import BaseStep
from .parsers import BaseParser, DocxParser, PdfParser, TextParser, UrlParser


class ParseStep(BaseStep):
    """
    Route a source to the correct parser and populate ``context.raw_text``.
    """

    step_name = "ParseStep"

    # Map (source_type, file_extension) → parser class
    # Extension key is lower-case; use "" as catch-all for non-file types.
    _PARSER_REGISTRY: dict[tuple[SourceType, str], type[BaseParser]] = {
        (SourceType.FILE, ".pdf"): PdfParser,
        (SourceType.FILE, ".docx"): DocxParser,
        (SourceType.FILE, ".doc"): DocxParser,
        (SourceType.FILE, ".txt"): TextParser,
        (SourceType.FILE, ".md"): TextParser,
        (SourceType.URL, ""): UrlParser,
        (SourceType.TEXT, ""): TextParser,
    }

    def _run(self, context: PipelineContext) -> None:
        source = context.source
        parser = self._resolve_parser(source)

        logger.debug(
            f"[ParseStep] Using {type(parser).__name__} for "
            f"source_id={source.source_id!r}, type={source.source_type.value!r}"
        )

        raw_text = parser.parse(source)

        if not raw_text or not raw_text.strip():
            raise ValueError(
                f"Parser returned empty content for source_id={source.source_id!r}"
            )

        context.raw_text = raw_text
        logger.debug(
            f"[ParseStep] raw_text length={len(raw_text):,} chars "
            f"for source_id={source.source_id!r}"
        )

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    def _resolve_parser(self, source) -> BaseParser:
        """
        Look up the correct parser class from the registry and instantiate it.
        """
        src_type = source.source_type

        if src_type == SourceType.FILE:
            _, ext = os.path.splitext(source.source)
            ext = ext.lower()
            key = (SourceType.FILE, ext)
        else:
            key = (src_type, "")

        parser_cls = self._PARSER_REGISTRY.get(key)
        if parser_cls is None:
            supported = [
                f"{t.value}/{e or 'any'}" for t, e in self._PARSER_REGISTRY
            ]
            raise ValueError(
                f"No parser registered for source_type={src_type.value!r}, "
                f"extension={ext if src_type == SourceType.FILE else 'N/A'!r}.  "
                f"Supported: {supported}"
            )

        return parser_cls()
