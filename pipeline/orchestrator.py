"""
Ingestion Pipeline Orchestrator – Builder Pattern Implementation.

Design
------
The pipeline is assembled using a fluent ``PipelineBuilder`` that lets
callers declaratively specify which steps to run and with what config:

    pipeline = (
        PipelineBuilder()
        .with_parse_step()
        .with_chunk_step(chunk_size=800, chunk_overlap=150)
        .with_embed_step(model_name="BAAI/bge-small-en-v1.5")
        .build()
    )

    results = pipeline.run_all(sources)

The resulting ``IngestionPipeline`` accepts a list of ``IngestionSource``
objects and processes each one sequentially, collecting per-source
``PipelineContext`` results.

Error isolation
---------------
A failure in one source does not abort the pipeline.  Errors are
captured inside each ``PipelineContext.errors`` list and logged.

Observability
-------------
A ``PipelineResult`` summary is returned containing:
  - Total sources processed
  - Success / failure / partial counts
  - Per-source step logs
  - Overall elapsed time
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from models.chunk import PipelineContext
from models.source import IngestionSource
from utils.logger import logger
from pipeline.steps.base_step import BaseStep
from pipeline.steps.parse.parse_step import ParseStep
from pipeline.steps.chunk.chunk_step import ChunkStep
from pipeline.steps.embed.embed_step import EmbedStep


# ──────────────────────────────────────────────────────────────────────────────
# Result containers
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class SourceResult:
    """Outcome for a single ingested source."""
    source_id: str
    success: bool
    chunks_count: int = 0
    embeddings_done: bool = False
    errors: list[str] = field(default_factory=list)
    step_log: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class PipelineResult:
    """Aggregated result of a full pipeline run."""
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    partial: int = 0          # parsed/chunked but embedding failed
    elapsed_s: float = 0.0
    source_results: list[SourceResult] = field(default_factory=list)

    def __str__(self) -> str:
        return (
            f"PipelineResult("
            f"total={self.total}, "
            f"succeeded={self.succeeded}, "
            f"failed={self.failed}, "
            f"partial={self.partial}, "
            f"elapsed={self.elapsed_s:.2f}s)"
        )


# ──────────────────────────────────────────────────────────────────────────────
# Pipeline core
# ──────────────────────────────────────────────────────────────────────────────

class IngestionPipeline:
    """
    Executes a fixed, ordered list of steps against each IngestionSource.

    Do not instantiate directly – use ``PipelineBuilder.build()``.
    """

    def __init__(self, steps: list[BaseStep]) -> None:
        if not steps:
            raise ValueError("Pipeline must contain at least one step.")
        self._steps = steps
        logger.debug(
            f"[IngestionPipeline] Created with steps: "
            f"{[s.step_name for s in steps]}"
        )

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def run(self, source: IngestionSource) -> PipelineContext:
        """
        Process a single source through all configured steps.

        Returns the final ``PipelineContext`` regardless of whether
        steps succeeded or failed.
        """
        context = PipelineContext(source=source)
        for step in self._steps:
            step.execute(context)
            # If a critical step left no usable output, abort early
            if self._should_abort(step, context):
                logger.warning(
                    f"[IngestionPipeline] Aborting pipeline for "
                    f"source_id={source.source_id!r} after {step.step_name} "
                    f"– no usable output."
                )
                break
        return context

    def run_all(
        self,
        sources: list[IngestionSource],
        *,
        stop_on_first_error: bool = False,
    ) -> PipelineResult:
        """
        Process every source and return an aggregated ``PipelineResult``.

        Parameters
        ----------
        sources            : List of sources to ingest.
        stop_on_first_error: If True, halt after the first source-level failure.
        """
        result = PipelineResult(total=len(sources))
        overall_start = time.perf_counter()

        logger.info(
            f"[IngestionPipeline] Starting run for {len(sources)} source(s)."
        )

        for idx, source in enumerate(sources, start=1):
            logger.info(
                f"[IngestionPipeline] Processing [{idx}/{len(sources)}] "
                f"source_id={source.source_id!r}"
            )
            context = self.run(source)
            src_result = self._summarise(context)
            result.source_results.append(src_result)

            if src_result.success:
                result.succeeded += 1
            elif src_result.errors and not src_result.embeddings_done and src_result.chunks_count > 0:
                result.partial += 1
            else:
                result.failed += 1

            if stop_on_first_error and not src_result.success:
                logger.error(
                    "[IngestionPipeline] Stopping run due to first error "
                    f"(source_id={source.source_id!r})."
                )
                break

        result.elapsed_s = round(time.perf_counter() - overall_start, 3)
        logger.info(f"[IngestionPipeline] Run complete. {result}")
        return result

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _should_abort(step: BaseStep, context: PipelineContext) -> bool:
        """
        Return True if the pipeline should stop after this step.
        Currently: abort if ParseStep produced no text (parse failure).
        """
        if step.step_name == "ParseStep" and not context.raw_text:
            return True
        if step.step_name == "ChunkStep" and not context.chunks:
            return True
        return False

    @staticmethod
    def _summarise(context: PipelineContext) -> SourceResult:
        return SourceResult(
            source_id=context.source.source_id,
            success=not context.errors and context.embeddings_done,
            chunks_count=len(context.chunks),
            embeddings_done=context.embeddings_done,
            errors=context.errors,
            step_log=context.step_log,
        )


# ──────────────────────────────────────────────────────────────────────────────
# Builder
# ──────────────────────────────────────────────────────────────────────────────

class PipelineBuilder:
    """
    Fluent builder for assembling an ``IngestionPipeline``.

    Example
    -------
    .. code-block:: python

        pipeline = (
            PipelineBuilder()
            .with_parse_step()
            .with_chunk_step(chunk_size=1000, chunk_overlap=200)
            .with_embed_step()
            .build()
        )

    Steps are executed in the order they are added.
    Calling the same ``with_*`` method twice adds the step twice
    (useful for advanced multi-pass pipelines, but not typical).
    """

    def __init__(self) -> None:
        self._steps: list[BaseStep] = []

    # ------------------------------------------------------------------ #
    # Step registration                                                    #
    # ------------------------------------------------------------------ #

    def with_parse_step(self) -> "PipelineBuilder":
        """
        Add Step 1: Parse any source format to Markdown text.

        Automatically routes to the correct parser based on source_type
        and file extension.
        """
        self._steps.append(ParseStep())
        logger.debug("[PipelineBuilder] Added ParseStep.")
        return self

    def with_chunk_step(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        separators: list[str] | None = None,
    ) -> "PipelineBuilder":
        """
        Add Step 2: Split Markdown text into overlapping chunks.

        Parameters
        ----------
        chunk_size    : Max chars per chunk.  Defaults to ``CHUNK_SIZE`` env var.
        chunk_overlap : Overlap chars.  Defaults to ``CHUNK_OVERLAP`` env var.
        separators    : Custom separator list.
        """
        self._steps.append(
            ChunkStep(
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                separators=separators,
            )
        )
        logger.debug(
            f"[PipelineBuilder] Added ChunkStep "
            f"(size={chunk_size}, overlap={chunk_overlap})."
        )
        return self

    def with_embed_step(
        self,
        model_name: str | None = None,
        batch_size: int | None = None,
        device: str | None = None,
    ) -> "PipelineBuilder":
        """
        Add Step 3: Generate embeddings and insert into Milvus.

        Parameters
        ----------
        model_name : HuggingFace sentence-transformers model id.
                     Defaults to ``EMBEDDING_MODEL`` env var.
        batch_size : Encode batch size.
        device     : ``"cpu"`` or ``"cuda"``.
        """
        self._steps.append(
            EmbedStep(
                model_name=model_name,
                batch_size=batch_size,
                device=device,
            )
        )
        logger.debug(
            f"[PipelineBuilder] Added EmbedStep (model={model_name!r})."
        )
        return self

    def with_custom_step(self, step: BaseStep) -> "PipelineBuilder":
        """
        Inject any custom ``BaseStep`` implementation into the pipeline.

        This is the extension point for adding QA generation, metadata
        enrichment, or any other custom processing without modifying
        core pipeline code.
        """
        if not isinstance(step, BaseStep):
            raise TypeError(f"Expected a BaseStep instance, got {type(step)!r}")
        self._steps.append(step)
        logger.debug(f"[PipelineBuilder] Added custom step: {step.step_name}.")
        return self

    # ------------------------------------------------------------------ #
    # Build                                                                #
    # ------------------------------------------------------------------ #

    def build(self) -> IngestionPipeline:
        """
        Validate the step configuration and return an ``IngestionPipeline``.

        Raises
        ------
        ValueError : If no steps were added, or required steps are missing.
        """
        if not self._steps:
            raise ValueError(
                "No steps added to the pipeline.  "
                "Call .with_parse_step(), .with_chunk_step(), "
                ".with_embed_step() before .build()."
            )
        step_names = [s.step_name for s in self._steps]
        logger.info(
            f"[PipelineBuilder] Building pipeline with steps: {step_names}"
        )
        return IngestionPipeline(steps=list(self._steps))
