from abc import ABC, abstractmethod


class BaseTranslator(ABC):
    """Abstract base class for translation backends."""

    @abstractmethod
    def translate(self, text: str) -> str:
        """Translate a single text string from source language to target language."""
        pass

    def translate_batch(self, texts: list[str]) -> list[str]:
        """Translate a batch of text strings. Override for batch-optimized backends."""
        return [self.translate(t) for t in texts]

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of this translator."""
        pass
