"""
URL → Markdown parser.

Workflow
--------
1. Fetch the page HTML via requests (with retry + User-Agent header).
2. Pre-process HTML with BeautifulSoup:
   - Remove <script>, <style>, <nav>, <footer>, <header>, <aside> noise.
   - Keep the <main> element when present; otherwise the <body>.
3. Convert the cleaned HTML to Markdown via markdownify.

Open-source dependencies
------------------------
* requests      – https://github.com/psf/requests
* beautifulsoup4 – https://www.crummy.com/software/BeautifulSoup/
* markdownify   – https://github.com/matthewwithanm/python-markdownify
"""

from __future__ import annotations

import time
from urllib.parse import urlparse

from utils.logger import logger
from config.settings import settings
from models.source import IngestionSource
from .base_parser import BaseParser

# HTML tags that are safe to strip entirely before markdown conversion
_NOISE_TAGS = [
    "script", "style", "noscript",
    "nav", "header", "footer", "aside",
    "form", "button", "input", "select", "textarea",
    "iframe", "figure",          # often captions / ads
]


class UrlParser(BaseParser):
    """
    Fetch a public URL and convert its main content to Markdown.
    """

    def __init__(self) -> None:
        self._cfg = settings.url

    def parse(self, source: IngestionSource) -> str:
        try:
            import requests
            from bs4 import BeautifulSoup
            import markdownify
        except ImportError as exc:
            raise ImportError(
                "requests, beautifulsoup4, and markdownify are required for URL parsing.  "
                "Install with: pip install requests beautifulsoup4 markdownify"
            ) from exc

        url = source.source
        self._validate_url(url)

        html = self._fetch(url, requests)
        soup = BeautifulSoup(html, "html.parser")

        # Remove noise elements in-place
        for tag in _NOISE_TAGS:
            for el in soup.find_all(tag):
                el.decompose()

        # Prefer <main> content; fall back to <article>, then <body>
        content_el = (
            soup.find("main")
            or soup.find("article")
            or soup.find("body")
            or soup
        )

        # Convert to Markdown
        md = markdownify.markdownify(
            str(content_el),
            heading_style="ATX",        # # H1 ## H2 …
            bullets="-",
            strip=["a"],                 # keep link text but drop href clutter
            convert=["p", "h1", "h2", "h3", "h4", "h5", "h6",
                     "ul", "ol", "li", "table", "tr", "th", "td",
                     "strong", "em", "code", "pre", "blockquote"],
        )

        # Collapse excessive blank lines (more than 2 consecutive)
        import re
        md = re.sub(r"\n{3,}", "\n\n", md).strip()

        if not md:
            raise ValueError(f"No usable content extracted from URL: {url!r}")

        logger.debug(f"[UrlParser] Extracted {len(md):,} chars from {url!r}")
        return md

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(
                f"Only http/https URLs are supported. Got scheme: {parsed.scheme!r}"
            )

    def _fetch(self, url: str, requests_lib) -> str:
        headers = {"User-Agent": self._cfg.user_agent}
        last_exc: Exception | None = None

        for attempt in range(1, self._cfg.max_retries + 1):
            try:
                logger.debug(f"[UrlParser] Fetching {url!r} (attempt {attempt})")
                response = requests_lib.get(
                    url,
                    headers=headers,
                    timeout=self._cfg.request_timeout,
                    allow_redirects=True,
                )
                response.raise_for_status()
                return response.text

            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                wait = 2 ** (attempt - 1)  # 1s, 2s, 4s …
                logger.warning(
                    f"[UrlParser] Attempt {attempt} failed for {url!r}: {exc}. "
                    f"Retrying in {wait}s…"
                )
                time.sleep(wait)

        raise ValueError(
            f"Failed to fetch URL after {self._cfg.max_retries} attempts: {url!r}"
        ) from last_exc
