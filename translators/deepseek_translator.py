"""Translation backend using DeepSeek API.

DeepSeek is ideal for users in China:
- API endpoint accessible without proxy
- Excellent Chinese-English translation quality
- Affordable pricing
- Compatible with OpenAI SDK

Get an API key at: https://platform.deepseek.com/
"""

import os
import re
from openai import OpenAI
from .base import BaseTranslator


class DeepSeekTranslator(BaseTranslator):
    """Translation backend using DeepSeek API.

    Config keys:
        api_key: DeepSeek API key (also reads DEEPSEEK_API_KEY env var)
        model: model name (default: deepseek-chat)
        source_lang: source language (default: English)
        target_lang: target language (default: Chinese)
        batch_size: max texts per API call (default: 20)
        base_url: API base URL (default: https://api.deepseek.com)
    """

    def __init__(self, config: dict):
        api_key = config.get("api_key", "") or os.environ.get(
            "DEEPSEEK_API_KEY", ""
        )
        if not api_key:
            raise ValueError(
                "DeepSeek API key is required.\n"
                "  Option 1: Set 'api_key' in config.json → deepseek_translator\n"
                "  Option 2: Set DEEPSEEK_API_KEY environment variable\n"
                "  Get a free key at: https://platform.deepseek.com/\n"
                "  (New users get free credits!)"
            )

        base_url = config.get("base_url", "https://api.deepseek.com")
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = config.get("model", "deepseek-chat")
        self.source_lang = config.get("source_lang", "English")
        self.target_lang = config.get("target_lang", "Chinese")
        self._batch_size = config.get("batch_size", 20)

    @property
    def name(self) -> str:
        return f"DeepSeek ({self.model})"

    def translate(self, text: str) -> str:
        """Translate a single text string."""
        if not text or not text.strip():
            return text

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                max_tokens=2048,
                temperature=0.1,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            f"You are a professional translator. "
                            f"Translate from {self.source_lang} to "
                            f"{self.target_lang}. Return ONLY the translation, "
                            f"no explanations, no quotation marks."
                        ),
                    },
                    {"role": "user", "content": text},
                ],
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[DeepSeekTranslator] Error: {e}")
            return text

    def translate_batch(self, texts: list[str]) -> list[str]:
        """Batch translate multiple texts efficiently.

        Sends all texts numbered in one API call, parses the response.
        """
        if not texts:
            return []

        non_empty = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
        if not non_empty:
            return texts

        results = list(texts)

        for batch_start in range(0, len(non_empty), self._batch_size):
            batch = non_empty[batch_start:batch_start + self._batch_size]

            # Build numbered prompt
            lines = [f"[{j+1}] {text}" for j, (_, text) in enumerate(batch)]
            prompt = "\n".join(lines)

            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    max_tokens=4096,
                    temperature=0.1,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                f"Translate each numbered item from "
                                f"{self.source_lang} to {self.target_lang}.\n"
                                f"Return each with its number: [1] translation\n"
                                f"Output ONLY numbered translations. No other text."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                )
                raw = response.choices[0].message.content.strip()

                # Parse: [1] text\n[2] text\n...
                pattern = re.compile(
                    r'\[(\d+)\]\s*(.+?)(?=\[\d+\]|\Z)', re.DOTALL
                )
                matches = pattern.findall(raw)

                for num_str, translated in matches:
                    idx = int(num_str) - 1
                    if 0 <= idx < len(batch):
                        orig_i = batch[idx][0]
                        results[orig_i] = translated.strip()

                # Fallback for unmatched items
                matched = {int(n) - 1 for n, _ in matches}
                for idx, (orig_i, text) in enumerate(batch):
                    if idx not in matched:
                        try:
                            results[orig_i] = self.translate(text)
                        except Exception:
                            pass

            except Exception as e:
                print(f"[DeepSeekTranslator] Batch error: {e}")
                for orig_i, text in batch:
                    try:
                        results[orig_i] = self.translate(text)
                    except Exception:
                        pass

        return results
