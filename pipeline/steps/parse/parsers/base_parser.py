"""
Abstract base class for all document parsers.

Each parser converts a specific input format into clean Markdown text.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from models.source import IngestionSource


class BaseParser(ABC):
    """
    Interface every parser must implement.

    Usage
    -----
    parser = PdfParser()
    markdown_text = parser.parse(source)
    """

    @abstractmethod
    def parse(self, source: IngestionSource) -> str:
        """
        Convert the source into a Markdown string.

        Parameters
        ----------
        source : IngestionSource
            The source record from the Excel file.

        Returns
        -------
        str
            Clean Markdown text ready for chunking.

        Raises
        ------
        ValueError
            If the source cannot be parsed (missing file, inaccessible URL, …).
        """
