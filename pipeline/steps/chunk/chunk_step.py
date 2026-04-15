"""
ChunkStep – Step 2 of the ingestion pipeline.

Responsibilities
----------------
* Split ``context.raw_text`` into overlapping text chunks.
* Attach source metadata to every chunk for downstream embedding.
* Deduplicate exact-duplicate chunks before storing.
* Populate ``context.chunks`` with a list of DocumentChunk objects.

Strategy
--------
Uses LangChain's ``RecursiveCharacterTextSplitter``, which tries each
separator in order and recurses until chunks are below the target size.
Default separators: ["\\n\\n", "\\n", ". ", " ", ""]

Open-source dependency: langchain-text-splitters
  https://github.com/langchain-ai/langchain/tree/master/libs/text-splitters
"""

from __future__ import annotations

from models.chunk import DocumentChunk, PipelineContext
from utils.logger import logger
from config.settings import settings

from ..base_step import BaseStep


class ChunkStep(BaseStep):
    """
    Split raw Markdown text into overlapping DocumentChunks.

    Parameters
    ----------
    chunk_size    : Maximum characters per chunk (default from settings).
    chunk_overlap : Character overlap between consecutive chunks (default from settings).
    separators    : Ordered list of separator strings.
    """

    step_name = "ChunkStep"

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        separators: list[str] | None = None,
    ) -> None:
        cfg = settings.chunk
        self.chunk_size = chunk_size if chunk_size is not None else cfg.chunk_size
        self.chunk_overlap = chunk_overlap if chunk_overlap is not None else cfg.chunk_overlap
        self.separators = separators if separators is not None else cfg.separators

    def _run(self, context: PipelineContext) -> None:
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
        except ImportError as exc:
            raise ImportError(
                "langchain-text-splitters is required for chunking.  "
                "Install with: pip install langchain-text-splitters"
            ) from exc

        if not context.raw_text:
            raise ValueError(
                f"raw_text is empty for source_id={context.source.source_id!r}.  "
                "Ensure ParseStep runs before ChunkStep."
            )

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=self.separators,
            length_function=len,
            is_separator_regex=False,
        )

        raw_chunks: list[str] = splitter.split_text(context.raw_text)

        # Build base metadata from the source, shared across all chunks
        base_metadata = context.source.to_metadata_dict()

        # De-duplicate (preserve order via dict-key trick)
        seen: dict[str, None] = {}
        unique_chunks: list[str] = []
        for c in raw_chunks:
            stripped = c.strip()
            if stripped and stripped not in seen:
                seen[stripped] = None
                unique_chunks.append(stripped)

        duplicates_removed = len(raw_chunks) - len(unique_chunks)
        if duplicates_removed:
            logger.debug(
                f"[ChunkStep] Removed {duplicates_removed} duplicate chunk(s) "
                f"for source_id={context.source.source_id!r}"
            )

        # Build DocumentChunk objects
        doc_chunks: list[DocumentChunk] = []
        for idx, text in enumerate(unique_chunks):
            chunk_metadata = {
                **base_metadata,
                "chunk_index": idx,
                "total_chunks": len(unique_chunks),
                "chunk_size_config": self.chunk_size,
                "chunk_overlap_config": self.chunk_overlap,
            }
            doc_chunks.append(
                DocumentChunk(
                    text=text,
                    source_id=context.source.source_id,
                    chunk_index=idx,
                    metadata=chunk_metadata,
                )
            )

        context.chunks = doc_chunks
        logger.debug(
            f"[ChunkStep] Produced {len(doc_chunks)} chunk(s) "
            f"(size={self.chunk_size}, overlap={self.chunk_overlap}) "
            f"for source_id={context.source.source_id!r}"
        )
