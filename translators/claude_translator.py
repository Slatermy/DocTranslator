"""Translation backend using the Claude API.

Works reliably from China — api.anthropic.com is accessible.
Supports batch translation for efficiency with large documents.
"""

import os
import re
from anthropic import Anthropic
from .base import BaseTranslator


class ClaudeTranslator(BaseTranslator):
    """Translation backend using Claude API.

    Config keys:
        api_key: Anthropic API key (also reads ANTHROPIC_API_KEY env var)
        model: Claude model to use (default: claude-sonnet-4-6)
        source_lang: source language name (default: English)
        target_lang: target language name (default: Chinese)
        batch_size: max texts per API call (default: 20)
    """

    def __init__(self, config: dict):
        api_key = config.get("api_key", "") or os.environ.get(
            "ANTHROPIC_API_KEY", ""
        )
        if not api_key:
            raise ValueError(
                "Claude API key is required.\n"
                "  Option 1: Set 'api_key' in config.json → claude_translator\n"
                "  Option 2: Set ANTHROPIC_API_KEY environment variable\n"
                "  Get a key at: https://console.anthropic.com/"
            )

        self.client = Anthropic(
            api_key=api_key,
            base_url=config.get("base_url") or os.environ.get(
                "ANTHROPIC_BASE_URL", None
            ),
        )
        self.model = config.get("model", "claude-sonnet-4-6")
        self.source_lang = config.get("source_lang", "English")
        self.target_lang = config.get("target_lang", "Chinese")
        self._batch_size = config.get("batch_size", 20)

    @property
    def name(self) -> str:
        return f"Claude ({self.model})"

    def translate(self, text: str) -> str:
        """Translate a single text string."""
        if not text or not text.strip():
            return text

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=(
                    f"You are a professional translator. Translate "
                    f"the following text from {self.source_lang} to "
                    f"{self.target_lang}. Return ONLY the translation, "
                    f"no explanations, no notes, no quotation marks. "
                    f"Preserve all formatting markers and special "
                    f"characters exactly as they are."
                ),
                messages=[{"role": "user", "content": text}],
            )
            translated = response.content[0].text.strip()
            return translated
        except Exception as e:
            print(f"[ClaudeTranslator] Error: {e}")
            return text

    def translate_batch(self, texts: list[str]) -> list[str]:
        """Translate multiple texts efficiently using a single batch API call.

        Texts are numbered and sent together. The response is parsed back
        into individual translations.
        """
        if not texts:
            return []

        # Filter and deduplicate
        non_empty = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
        if not non_empty:
            return texts

        # Split into batches
        results = list(texts)  # Preserve original order and empties
        batch_size = self._batch_size

        for batch_start in range(0, len(non_empty), batch_size):
            batch = non_empty[batch_start:batch_start + batch_size]

            # Build numbered input
            lines = []
            for idx, (orig_i, text) in enumerate(batch):
                lines.append(f"[{idx + 1}] {text}")
            prompt = "\n".join(lines)

            try:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=4096,
                    system=(
                        f"You are a professional translator. Translate each "
                        f"numbered item below from {self.source_lang} to "
                        f"{self.target_lang}.\n"
                        f"Return each translation preceded by its number in "
                        f"brackets, like: [1] translated text\n"
                        f"Output ONLY the numbered translations. No other text."
                    ),
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = response.content[0].text

                # Parse response: [1] text1\n[2] text2\n...
                pattern = re.compile(r'\[(\d+)\]\s*(.+?)(?=\[\d+\]|\Z)', re.DOTALL)
                matches = pattern.findall(raw)

                for num_str, translated in matches:
                    num = int(num_str) - 1  # Convert to 0-based
                    if 0 <= num < len(batch):
                        orig_i = batch[num][0]
                        results[orig_i] = translated.strip()

                # Handle any unmatched items (fallback: translate individually)
                matched_nums = {int(n) - 1 for n, _ in matches}
                for idx, (orig_i, text) in enumerate(batch):
                    if idx not in matched_nums:
                        try:
                            results[orig_i] = self.translate(text)
                        except Exception:
                            pass

            except Exception as e:
                print(f"[ClaudeTranslator] Batch error: {e}")
                # Fallback: translate one by one
                for orig_i, text in batch:
                    try:
                        results[orig_i] = self.translate(text)
                    except Exception:
                        pass

        return results
