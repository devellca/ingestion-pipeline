# RAG Ingestion Pipeline

An open-source, extensible ingestion pipeline that loads documents into a
[Milvus](https://milvus.io/) vector database for downstream RAG (Retrieval
Augmented Generation) retrieval.

---

## Features

| Capability | Details |
|---|---|
| **Source types** | Files (PDF, DOCX), public URLs, raw text / Markdown |
| **Source management** | Excel spreadsheet with rich metadata per source |
| **Step 1 – Parse** | Converts any input format to clean Markdown text |
| **Step 2 – Chunk** | Splits text into overlapping chunks (configurable size + overlap) |
| **Step 3 – Embed** | Generates dense vectors locally via `sentence-transformers` |
| **Vector store** | Inserts chunks + metadata into [Milvus](https://milvus.io/) (HNSW index, COSINE similarity) |
| **Design pattern** | Fluent **Builder pattern** for assembling pipelines |
| **Extensibility** | Add custom steps (metadata enrichment, QA generation, …) via `with_custom_step()` |
| **100% open-source** | No proprietary APIs required |

---

## Architecture

```
sources.xlsx
     │
     ▼
ExcelSourceReader          # Reads & validates all sources
     │
     ▼
PipelineBuilder            # Fluent builder assembles the pipeline
     │
     ├─ ParseStep           # Step 1: any format → Markdown
     │    ├─ PdfParser      #   .pdf  → fitz (PyMuPDF)
     │    ├─ DocxParser     #   .docx → python-docx
     │    ├─ UrlParser      #   URL   → requests + BS4 + markdownify
     │    └─ TextParser     #   text  → pass-through / .txt / .md
     │
     ├─ ChunkStep           # Step 2: Markdown → overlapping DocumentChunks
     │    └─ RecursiveCharacterTextSplitter (LangChain)
     │
     └─ EmbedStep           # Step 3: chunks → vectors → Milvus
          ├─ SentenceTransformer (all-MiniLM-L6-v2 by default)
          └─ MilvusClient (singleton, HNSW index)
```

---

## Quick Start

### 1. Prerequisites

- Python 3.10+
- A running [Milvus](https://milvus.io/docs/install_standalone-docker.md) instance

```bash
# Start Milvus Standalone with Docker (one-time setup)
docker run -d --name milvus-standalone \
  -p 19530:19530 -p 9091:9091 \
  milvusdb/milvus:latest standalone
```

### 2. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# CPU-only PyTorch (smaller download)
pip install torch --index-url https://download.pytorch.org/whl/cpu

pip install -r requirements.txt
```

### 3. Configure

```bash
cp .env.example .env
# Edit .env if your Milvus host/port differ from defaults
```

### 4. Create your sources file

```bash
# Generates a pre-formatted sources.xlsx with example rows
python scripts/create_sources_template.py
```

Edit `sources.xlsx` → **Sources** sheet and fill in your documents.

### 5. Run the pipeline

```bash
python main.py
```

---

## Sources Excel Format

The pipeline reads from an Excel file (`sources.xlsx` by default, `Sources` sheet).

### Required columns

| Column | Description |
|---|---|
| `source_id` | Unique identifier (no spaces recommended) |
| `source_type` | `file` \| `url` \| `text` |
| `source` | File path, public URL, or raw text/Markdown |

### Optional metadata columns

| Column | Description |
|---|---|
| `title` | Human-readable document title |
| `description` | Short content summary |
| `category` | Logical grouping (HR Policy, Product FAQ, …) |
| `tags` | Comma-separated tags |
| `language` | ISO-639-1 code (default: `en`) |
| `author` | Author or owning team |
| `version` | Version string |
| `last_updated` | Date (YYYY-MM-DD) |

Any additional columns are stored as `custom_metadata` in the vector record.

### Example rows

| source_id | source_type | source | title | category |
|---|---|---|---|---|
| hr-policy-2024 | file | data/hr_policy.pdf | HR Policy 2024 | HR |
| help-returns | url | https://help.example.com/returns | Returns FAQ | Support |
| custom-greeting | text | Hello! I can help you with… | Greeting | Custom |

---

## CLI Reference

```
python main.py [OPTIONS]

Options:
  --sources FILE          Sources Excel file (default: sources.xlsx)
  --sheet NAME            Sheet name (default: Sources)
  --chunk-size INT        Characters per chunk (overrides CHUNK_SIZE env)
  --chunk-overlap INT     Overlap chars (overrides CHUNK_OVERLAP env)
  --model NAME            sentence-transformers model name
  --device cpu|cuda|mps   Compute device for embeddings
  --dry-run               Parse + chunk only, skip Milvus insert
  --fail-fast             Stop after first source failure
  --log-level LEVEL       DEBUG | INFO | WARNING | ERROR
  --output-json FILE      Write full result JSON to file
```

---

## Configuration

All settings can be set via environment variables or a `.env` file.

| Variable | Default | Description |
|---|---|---|
| `SOURCES_FILE` | `sources.xlsx` | Path to sources Excel file |
| `SOURCES_SHEET` | `Sources` | Sheet name |
| `MILVUS_HOST` | `localhost` | Milvus hostname |
| `MILVUS_PORT` | `19530` | Milvus port |
| `MILVUS_COLLECTION` | `rag_documents` | Milvus collection name |
| `MILVUS_VECTOR_DIM` | `384` | Must match embedding model output dim |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | HuggingFace model |
| `EMBEDDING_BATCH_SIZE` | `32` | Encode batch size |
| `EMBEDDING_DEVICE` | `cpu` | `cpu` \| `cuda` \| `mps` |
| `CHUNK_SIZE` | `1000` | Characters per chunk |
| `CHUNK_OVERLAP` | `200` | Overlap characters |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

---

## Extending the Pipeline

### Add a custom step

```python
from pipeline.steps.base_step import BaseStep
from models.chunk import PipelineContext

class MyMetadataStep(BaseStep):
    step_name = "MyMetadataStep"

    def _run(self, context: PipelineContext) -> None:
        for chunk in context.chunks:
            chunk.metadata["custom_field"] = "my_value"

# Plug it in between chunk and embed:
pipeline = (
    PipelineBuilder()
    .with_parse_step()
    .with_chunk_step()
    .with_custom_step(MyMetadataStep())
    .with_embed_step()
    .build()
)
```

### Use a different embedding model

```bash
# .env
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
MILVUS_VECTOR_DIM=384

# or for 768-dim models:
EMBEDDING_MODEL=sentence-transformers/all-mpnet-base-v2
MILVUS_VECTOR_DIM=768
```

> ⚠️ If you change the model after data has been inserted, recreate the Milvus
> collection (the vector dimension must match).

---

## Project Structure

```
ingestion-pipeline/
├── main.py                         # CLI entry point
├── requirements.txt
├── .env.example
├── sources.xlsx                    # Your sources file (generated by script)
│
├── config/
│   └── settings.py                 # Pydantic settings (env-driven)
│
├── models/
│   ├── source.py                   # IngestionSource, SourceType
│   └── chunk.py                    # DocumentChunk, PipelineContext
│
├── pipeline/
│   ├── orchestrator.py             # PipelineBuilder + IngestionPipeline
│   └── steps/
│       ├── base_step.py            # Abstract BaseStep
│       ├── parse/
│       │   ├── parse_step.py       # ParseStep (router)
│       │   └── parsers/
│       │       ├── base_parser.py
│       │       ├── pdf_parser.py   # PyMuPDF
│       │       ├── docx_parser.py  # python-docx
│       │       ├── url_parser.py   # requests + BS4 + markdownify
│       │       └── text_parser.py  # pass-through
│       ├── chunk/
│       │   └── chunk_step.py       # RecursiveCharacterTextSplitter
│       └── embed/
│           └── embed_step.py       # sentence-transformers + Milvus
│
├── storage/
│   ├── milvus_client.py            # Singleton Milvus client
│   └── excel_reader.py             # openpyxl / pandas Excel reader
│
├── utils/
│   └── logger.py                   # loguru configuration
│
└── scripts/
    └── create_sources_template.py  # Generates sources.xlsx template
```

---

## License

MIT License – see [LICENSE](LICENSE) for details.

---

## Contributing

Pull requests are welcome!  Please open an issue first to discuss major changes.
