"""
Pipeline configuration using Pydantic Settings.
All values can be overridden via environment variables or a .env file.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class MilvusSettings(BaseSettings):
    host: str = Field(default="localhost", alias="MILVUS_HOST")
    port: int = Field(default=19530, alias="MILVUS_PORT")
    user: str = Field(default="", alias="MILVUS_USER")
    password: str = Field(default="", alias="MILVUS_PASSWORD")
    collection_name: str = Field(default="rag_documents", alias="MILVUS_COLLECTION")
    vector_dim: int = Field(default=384, alias="MILVUS_VECTOR_DIM")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class ChunkSettings(BaseSettings):
    chunk_size: int = Field(default=1000, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=200, alias="CHUNK_OVERLAP")
    separators: list[str] = Field(
        default=["\n\n", "\n", ". ", " ", ""], alias="CHUNK_SEPARATORS"
    )

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class EmbeddingSettings(BaseSettings):
    model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        alias="EMBEDDING_MODEL",
    )
    batch_size: int = Field(default=32, alias="EMBEDDING_BATCH_SIZE")
    device: str = Field(default="cpu", alias="EMBEDDING_DEVICE")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class UrlSettings(BaseSettings):
    request_timeout: int = Field(default=30, alias="URL_REQUEST_TIMEOUT")
    max_retries: int = Field(default=3, alias="URL_MAX_RETRIES")
    user_agent: str = Field(
        default=(
            "Mozilla/5.0 (compatible; RAGIngestionBot/1.0; "
            "+https://github.com/your-org/ingestion-pipeline)"
        ),
        alias="URL_USER_AGENT",
    )

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class PipelineSettings(BaseSettings):
    sources_file: str = Field(default="sources.xlsx", alias="SOURCES_FILE")
    sources_sheet: str = Field(default="Sources", alias="SOURCES_SHEET")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    milvus: MilvusSettings = Field(default_factory=MilvusSettings)
    chunk: ChunkSettings = Field(default_factory=ChunkSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    url: UrlSettings = Field(default_factory=UrlSettings)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# Singleton instance – import this throughout the codebase
settings = PipelineSettings()
