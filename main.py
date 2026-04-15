"""
RAG Ingestion Pipeline – Entry Point
=====================================

Usage
-----
    # Run with default settings (reads sources.xlsx from the current directory)
    python main.py

    # Specify a custom sources file and sheet
    python main.py --sources my_sources.xlsx --sheet "Q4 Data"

    # Override chunking parameters at runtime
    python main.py --chunk-size 800 --chunk-overlap 150

    # Use a GPU for faster embedding
    python main.py --device cuda

    # Dry-run: parse + chunk only, skip embedding / Milvus insert
    python main.py --dry-run

    # Stop after the first failed source (default: continue all sources)
    python main.py --fail-fast

Environment variables (can also be set in .env)
------------------------------------------------
    SOURCES_FILE          Path to sources Excel file   (default: sources.xlsx)
    SOURCES_SHEET         Sheet name                   (default: Sources)
    MILVUS_HOST           Milvus hostname              (default: localhost)
    MILVUS_PORT           Milvus port                  (default: 19530)
    MILVUS_COLLECTION     Milvus collection name       (default: rag_documents)
    MILVUS_VECTOR_DIM     Embedding dimension          (default: 384)
    EMBEDDING_MODEL       sentence-transformers model  (default: all-MiniLM-L6-v2)
    EMBEDDING_BATCH_SIZE  Encode batch size            (default: 32)
    EMBEDDING_DEVICE      cpu | cuda                   (default: cpu)
    CHUNK_SIZE            Characters per chunk         (default: 1000)
    CHUNK_OVERLAP         Overlap characters           (default: 200)
    LOG_LEVEL             DEBUG | INFO | WARNING       (default: INFO)
"""

from __future__ import annotations

import argparse
import json
import os
import sys


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="RAG Ingestion Pipeline: Excel → Parse → Chunk → Embed → Milvus",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--sources",
        default=os.getenv("SOURCES_FILE", "sources.xlsx"),
        help="Path to the sources Excel file (default: sources.xlsx)",
    )
    parser.add_argument(
        "--sheet",
        default=os.getenv("SOURCES_SHEET", "Sources"),
        help="Sheet name within the Excel file (default: Sources)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=None,
        help="Override chunk_size (chars).  Defaults to CHUNK_SIZE env var.",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=None,
        help="Override chunk_overlap (chars).  Defaults to CHUNK_OVERLAP env var.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="sentence-transformers model name/path.  Defaults to EMBEDDING_MODEL env var.",
    )
    parser.add_argument(
        "--device",
        default=None,
        choices=["cpu", "cuda", "mps"],
        help="Compute device for embeddings.  Defaults to EMBEDDING_DEVICE env var.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and chunk only – skip embedding and Milvus insertion.",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop after the first source that fails.",
    )
    parser.add_argument(
        "--log-level",
        default=os.getenv("LOG_LEVEL", "INFO"),
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO).",
    )
    parser.add_argument(
        "--output-json",
        default=None,
        metavar="FILE",
        help="Write full PipelineResult as JSON to this file.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    # ── 1. Logging ─────────────────────────────────────────────────────
    os.makedirs("logs", exist_ok=True)
    from utils.logger import configure_logger, logger
    configure_logger(args.log_level)

    logger.info("=" * 60)
    logger.info("  RAG Ingestion Pipeline starting")
    logger.info("=" * 60)

    # ── 2. Read sources from Excel ──────────────────────────────────────
    from storage.excel_reader import ExcelSourceReader

    try:
        reader = ExcelSourceReader(file_path=args.sources, sheet_name=args.sheet)
        sources = reader.read()
    except (FileNotFoundError, ValueError) as exc:
        logger.error(f"Failed to read sources file: {exc}")
        return 1

    if not sources:
        logger.warning("No sources found.  Nothing to ingest.")
        return 0

    # ── 3. Build pipeline ───────────────────────────────────────────────
    from pipeline.orchestrator import PipelineBuilder

    builder = (
        PipelineBuilder()
        .with_parse_step()
        .with_chunk_step(
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )
    )

    if not args.dry_run:
        builder = builder.with_embed_step(
            model_name=args.model,
            device=args.device,
        )
    else:
        logger.info("[main] --dry-run enabled: skipping EmbedStep and Milvus insert.")

    pipeline = builder.build()

    # ── 4. Run ──────────────────────────────────────────────────────────
    result = pipeline.run_all(sources, stop_on_first_error=args.fail_fast)

    # ── 5. Report ───────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info(f"  PIPELINE SUMMARY")
    logger.info(f"  Total sources   : {result.total}")
    logger.info(f"  Succeeded       : {result.succeeded}")
    logger.info(f"  Partial (no embed): {result.partial}")
    logger.info(f"  Failed          : {result.failed}")
    logger.info(f"  Elapsed         : {result.elapsed_s:.2f}s")
    logger.info("=" * 60)

    if result.failed:
        for sr in result.source_results:
            if sr.errors:
                logger.error(
                    f"  ✗ {sr.source_id}: {'; '.join(sr.errors)}"
                )

    # ── 6. Optional JSON dump ───────────────────────────────────────────
    if args.output_json:
        import dataclasses

        def _serialise(obj):
            if dataclasses.is_dataclass(obj):
                return dataclasses.asdict(obj)
            return str(obj)

        with open(args.output_json, "w", encoding="utf-8") as fh:
            json.dump(dataclasses.asdict(result), fh, indent=2, default=str)
        logger.info(f"[main] Full result written to '{args.output_json}'.")

    return 0 if result.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
