"""
Excel source file reader.

Reads a structured Excel workbook that describes all ingestion sources
and maps each row to an IngestionSource dataclass.

Expected columns (case-insensitive, order does not matter)
----------------------------------------------------------
Required
    source_id   – Unique identifier (str, no spaces/special chars recommended)
    source_type – "file" | "url" | "text"
    source      – File path / URL / raw text

Optional metadata
    title | description | category | tags | language |
    author | version | last_updated

Any column not in the above list is placed into custom_metadata.

Open-source dependency: openpyxl – https://openpyxl.readthedocs.io/
(Used via pandas engine="openpyxl" for easy DataFrame manipulation.)
"""

from __future__ import annotations

import os
from typing import Any

from utils.logger import logger
from models.source import IngestionSource, SourceType


# Columns that map directly to IngestionSource fields
_KNOWN_OPTIONAL_FIELDS = {
    "title", "description", "category", "tags",
    "language", "author", "version", "last_updated",
}

_REQUIRED_COLUMNS = {"source_id", "source_type", "source"}


class ExcelSourceReader:
    """
    Read ingestion sources from an Excel workbook.

    Parameters
    ----------
    file_path  : Path to the .xlsx file.
    sheet_name : Name of the sheet to read (default "Sources").
    """

    def __init__(self, file_path: str, sheet_name: str = "Sources") -> None:
        self.file_path = file_path
        self.sheet_name = sheet_name

    def read(self) -> list[IngestionSource]:
        """
        Parse the Excel file and return a list of IngestionSource objects.

        Raises
        ------
        FileNotFoundError  : If the Excel file does not exist.
        ValueError         : If required columns are missing or data is invalid.
        """
        try:
            import pandas as pd
        except ImportError as exc:
            raise ImportError(
                "pandas and openpyxl are required for Excel reading.  "
                "Install with: pip install pandas openpyxl"
            ) from exc

        if not os.path.isfile(self.file_path):
            raise FileNotFoundError(
                f"Sources Excel file not found: {self.file_path!r}"
            )

        logger.info(
            f"[ExcelSourceReader] Reading '{self.file_path}' "
            f"(sheet='{self.sheet_name}')"
        )

        df = pd.read_excel(
            self.file_path,
            sheet_name=self.sheet_name,
            engine="openpyxl",
            dtype=str,          # Read everything as string; we coerce manually
        )

        # Normalise column names to lower-case, strip whitespace
        df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
        df = df.dropna(how="all")   # Drop completely empty rows

        # Validate required columns
        missing = _REQUIRED_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(
                f"Missing required column(s) in Excel sheet '{self.sheet_name}': "
                f"{sorted(missing)}.  "
                f"Found columns: {list(df.columns)}"
            )

        sources: list[IngestionSource] = []
        skipped = 0

        for row_idx, row in df.iterrows():
            try:
                src = self._row_to_source(row, row_idx)
                if src is not None:
                    sources.append(src)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    f"[ExcelSourceReader] Skipping row {row_idx}: {exc}"
                )
                skipped += 1

        logger.info(
            f"[ExcelSourceReader] Loaded {len(sources)} source(s) "
            f"({skipped} skipped) from '{self.file_path}'."
        )
        return sources

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    def _row_to_source(self, row, row_idx: int) -> IngestionSource | None:
        """Convert a single DataFrame row to an IngestionSource."""
        import pandas as pd

        def cell(col: str) -> str:
            val = row.get(col, "")
            if pd.isna(val):
                return ""
            return str(val).strip()

        source_id = cell("source_id")
        source_type_raw = cell("source_type").lower()
        source = cell("source")

        # Skip blank rows
        if not source_id and not source:
            return None

        if not source_id:
            raise ValueError(f"'source_id' is required (row {row_idx})")
        if not source:
            raise ValueError(
                f"'source' is required for source_id={source_id!r} (row {row_idx})"
            )

        # Parse source_type
        try:
            source_type = SourceType(source_type_raw)
        except ValueError:
            valid = [e.value for e in SourceType]
            raise ValueError(
                f"Invalid source_type={source_type_raw!r} for "
                f"source_id={source_id!r}.  Must be one of: {valid}"
            )

        # Known optional fields
        kwargs: dict[str, Any] = {}
        for field_name in _KNOWN_OPTIONAL_FIELDS:
            value = cell(field_name)
            if value:
                kwargs[field_name] = value

        # Extra columns → custom_metadata
        known_cols = _REQUIRED_COLUMNS | _KNOWN_OPTIONAL_FIELDS
        custom: dict[str, str] = {
            col: cell(col)
            for col in row.index
            if col not in known_cols and cell(col)
        }

        return IngestionSource(
            source_id=source_id,
            source_type=source_type,
            source=source,
            custom_metadata=custom,
            **kwargs,
        )
