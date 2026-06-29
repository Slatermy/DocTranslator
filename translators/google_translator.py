"""Translation backend using deep-translator (Google Translate, free).

Supports proxy configuration for use in regions where Google is blocked.
"""

import time
import os
from deep_translator import GoogleTranslator as DeepGoogleTranslator
from .base import BaseTranslator


class GoogleTranslator(BaseTranslator):
    """Translation backend using Google Translate via deep-translator.

    Config keys:
        source: source language code (default: 'en')
        target: target language code (default: 'zh-CN')
        proxy: HTTP/HTTPS proxy URL (e.g., 'http://127.0.0.1:7890')
        delay_between_chunks: seconds between API calls (default: 1.5)
        max_retries: max retry attempts per text (default: 3)
        timeout: request timeout in seconds (default: 15)
    """

    def __init__(self, config: dict):
        self.source = config.get("source", "en")
        self.target = config.get("target", "zh-CN")
        self._delay = config.get("delay_between_chunks", 1.5)
        self._max_retries = config.get("max_retries", 3)
        self._timeout = config.get("timeout", 15)

        # Proxy support — essential for users in China
        proxy = config.get("proxy", "")
        if proxy:
            os.environ["HTTP_PROXY"] = proxy
            os.environ["HTTPS_PROXY"] = proxy
            os.environ["NO_PROXY"] = "localhost,127.0.0.1"
            print(f"[GoogleTranslator] Using proxy: {proxy}")

        self._translator = DeepGoogleTranslator(
            source=self.source,
            target=self.target,
        )

    @property
    def name(self) -> str:
        return "Google Translate"

    def translate(self, text: str) -> str:
        """Translate text with retry logic."""
        if not text or not text.strip():
            return text

        last_error = None
        for attempt in range(self._max_retries):
            try:
                result = self._translator.translate(text)
                if result:
                    return result
            except Exception as e:
                last_error = e
                if attempt < self._max_retries - 1:
                    wait = (attempt + 1) * 2  # 2s, 4s, 6s backoff
                    time.sleep(wait)
                continue

        # All retries exhausted — log and return original
        print(f"[GoogleTranslator] FAILED after {self._max_retries} retries: "
              f"\"{text[:60]}...\" → {last_error}")
        return text

    def translate_batch(self, texts: list[str]) -> list[str]:
        """Translate a batch of texts with delay between each."""
        results = []
        for i, text in enumerate(texts):
            result = self.translate(text)
            results.append(result)
            if i < len(texts) - 1 and self._delay > 0:
                time.sleep(self._delay)
        return results
