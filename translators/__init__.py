from .base import BaseTranslator
from .google_translator import GoogleTranslator
from .claude_translator import ClaudeTranslator
from .deepseek_translator import DeepSeekTranslator


def get_translator(config: dict) -> BaseTranslator:
    """Factory function to get the configured translator."""
    translator_type = config.get("translator", "deepseek")
    if translator_type == "claude":
        return ClaudeTranslator(config.get("claude_translator", {}))
    elif translator_type == "deepseek":
        return DeepSeekTranslator(config.get("deepseek_translator", {}))
    else:
        return GoogleTranslator(config.get("google_translator", {}))
