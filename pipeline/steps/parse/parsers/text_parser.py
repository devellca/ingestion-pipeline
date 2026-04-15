"""
Raw text → Markdown parser.

For "text" source types the raw content is already supplied in the
`source` field of the IngestionSource.  This parser simply validates
and normalises it (collapses excessive blank lines, ensures UTF-8
safety) before returning it as-is for chunking.

No external dependencies required.
"""

from __future__ import annotations

import re

from utils.logger import logger
from models.source import IngestionSource
from .base_parser import BaseParser


class TextParser(BaseParser):
    """
    Pass-through parser for raw text / Markdown sources.

    The `source` field is treated as the document body.  If it
    contains a path to a plain-text file (i.e., the value ends with
    .txt or .md AND the file exists), the file is read; otherwise
    the string itself is used directly.
    """

    def parse(self, source: IngestionSource) -> str:
        import os

        raw = source.source

        # Treat as a file path if it looks like one and the file exists
        if raw.endswith((".txt", ".md")) and os.path.isfile(raw):
            logger.debug(f"[TextParser] Reading text file {raw!r}")
            with open(raw, encoding="utf-8", errors="replace") as fh:
                raw = fh.read()
        else:
            logger.debug(
                f"[TextParser] Using inline text ({len(raw)} chars) "
                f"for source_id={source.source_id!r}"
            )

        if not raw.strip():
            raise ValueError(
                f"Empty text content for source_id={source.source_id!r}"
            )

        # Normalise: collapse 3+ blank lines → 2 blank lines
        normalised = re.sub(r"\n{3,}", "\n\n", raw).strip()

        logger.debug(
            f"[TextParser] Text ready: {len(normalised):,} chars for "
            f"source_id={source.source_id!r}"
        )
        return normalised
