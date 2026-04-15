"""
EmbedStep – Step 3 (final step) of the ingestion pipeline.

Responsibilities
----------------
* Generate dense vector embeddings for every DocumentChunk in
  ``context.chunks`` using a local sentence-transformers model.
* Batch-encode for efficiency.
* Insert embedded chunks into the Milvus vector database.
* Set ``context.embeddings_done = True`` on success.

Why sentence-transformers?
--------------------------
sentence-transformers (https://www.sbert.net/) is fully open-source
(Apache 2.0) and runs locally with no external API calls.  The default
model ``all-MiniLM-L6-v2`` produces 384-dim vectors that strike a good
balance between quality and speed.

To use a different model set the ``EMBEDDING_MODEL`` env variable, e.g.:
    EMBEDDING_MODEL=sentence-transformers/all-mpnet-base-v2   (768-dim)
    EMBEDDING_MODEL=BAAI/bge-small-en-v1.5                    (384-dim, MTEB leader)
    EMBEDDING_MODEL=thenlper/gte-base                         (768-dim, multilingual)

Remember to update ``MILVUS_VECTOR_DIM`` to match the chosen model.

Open-source dependencies
------------------------
* sentence-transformers – https://github.com/UKPLab/sentence-transformers
* pymilvus             – https://github.com/milvus-io/pymilvus
"""

from __future__ import annotations

from models.chunk import PipelineContext
from utils.logger import logger
from config.settings import settings
from storage.milvus_client import MilvusClient

from ..base_step import BaseStep


class EmbedStep(BaseStep):
    """
    Generate embeddings and persist chunks to Milvus.

    Parameters
    ----------
    model_name  : HuggingFace model id / local path (default from settings).
    batch_size  : Number of texts to encode per forward pass.
    device      : "cpu" or "cuda" (default from settings).
    """

    step_name = "EmbedStep"

    def __init__(
        self,
        model_name: str | None = None,
        batch_size: int | None = None,
        device: str | None = None,
    ) -> None:
        cfg = settings.embedding
        self.model_name = model_name or cfg.model_name
        self.batch_size = batch_size or cfg.batch_size
        self.device = device or cfg.device
        self._model = None  # Lazy-loaded on first call

    def _run(self, context: PipelineContext) -> None:
        if not context.chunks:
            raise ValueError(
                f"No chunks to embed for source_id={context.source.source_id!r}.  "
                "Ensure ChunkStep runs before EmbedStep."
            )

        model = self._get_model()
        texts = [chunk.text for chunk in context.chunks]

        logger.debug(
            f"[EmbedStep] Encoding {len(texts)} chunk(s) using '{self.model_name}' "
            f"(batch_size={self.batch_size}, device={self.device})"
        )

        # sentence-transformers encode() returns a numpy array (n, dim)
        embeddings = model.encode(
            texts,
            batch_size=self.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,  # unit-normalise for COSINE similarity
        )

        # Attach embeddings to chunks
        for chunk, vector in zip(context.chunks, embeddings):
            chunk.embedding = vector.tolist()

        logger.debug(
            f"[EmbedStep] Embeddings generated (dim={len(context.chunks[0].embedding)}) "
            f"for source_id={context.source.source_id!r}"
        )

        # Persist to Milvus
        client = MilvusClient.get_instance()
        inserted = client.insert_chunks(context.chunks)

        context.embeddings_done = True
        logger.info(
            f"[EmbedStep] Inserted {inserted} chunk(s) into Milvus "
            f"for source_id={context.source.source_id!r}"
        )

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    def _get_model(self):
        """Lazy-load and cache the sentence-transformers model."""
        if self._model is not None:
            return self._model

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ImportError(
                "sentence-transformers is required for embedding.  "
                "Install with: pip install sentence-transformers"
            ) from exc

        logger.info(
            f"[EmbedStep] Loading embedding model '{self.model_name}' "
            f"on device='{self.device}' …"
        )
        self._model = SentenceTransformer(self.model_name, device=self.device)
        dim = self._model.get_sentence_embedding_dimension()
        logger.info(f"[EmbedStep] Model loaded. Embedding dim={dim}.")

        # Warn if dimension differs from Milvus collection config
        configured_dim = settings.milvus.vector_dim
        if dim != configured_dim:
            logger.warning(
                f"[EmbedStep] Model dim ({dim}) ≠ MILVUS_VECTOR_DIM ({configured_dim}).  "
                f"Update MILVUS_VECTOR_DIM in .env or the collection will reject inserts."
            )

        return self._model
