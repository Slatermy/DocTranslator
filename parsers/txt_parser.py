"""Plain text parser — simplest format, line-by-line translation."""

import os
from translators.base import BaseTranslator


class TxtParser:
    """Parse and translate plain text files."""

    @staticmethod
    def translate_file(input_path: str, output_path: str,
                       translator: BaseTranslator,
                       progress_callback=None) -> str:
        """
        Translate a .txt file line by line.
        Returns the output path.
        """
        with open(input_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        total = len(lines)
        translated_lines = []

        for i, line in enumerate(lines):
            stripped = line.rstrip("\n\r")
            if stripped.strip():
                # Only translate non-empty lines
                translated = translator.translate(stripped)
                translated_lines.append(translated + "\n")
            else:
                translated_lines.append(line)

            if progress_callback:
                progress_callback(i + 1, total)

        with open(output_path, "w", encoding="utf-8") as f:
            f.writelines(translated_lines)

        return output_path
