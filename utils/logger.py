"""
Centralised logging configuration using loguru.
Import `logger` everywhere instead of using the stdlib logging module.
"""

import sys
from loguru import logger


def configure_logger(level: str = "INFO") -> None:
    """
    Configure loguru with a structured, human-friendly format.
    Call once at application start-up (main.py).
    """
    logger.remove()  # Remove default handler
    logger.add(
        sys.stdout,
        level=level.upper(),
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        colorize=True,
    )
    logger.add(
        "logs/ingestion.log",
        level="DEBUG",
        rotation="10 MB",
        retention="14 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        enqueue=True,  # Thread-safe
    )


__all__ = ["logger", "configure_logger"]
