"""Markdown parser — translates text while preserving structure.

Parses markdown into tokens, translates only text/paragraph tokens,
and re-renders the document preserving code blocks, links, images, etc.
"""

import re
from translators.base import BaseTranslator


class MarkdownParser:
    """Parse and translate Markdown files preserving structure.

    Uses regex-based parsing to identify translatable text while
    preserving code blocks, links, images, frontmatter, and other
    markdown structural elements.
    """

    def translate_file(self, input_path: str, output_path: str,
                       translator: BaseTranslator,
                       progress_callback=None) -> str:
        """
        Translate a .md file preserving markdown structure.
        Returns the output path.
        """
        with open(input_path, "r", encoding="utf-8") as f:
            content = f.read()

        translated_content = self._translate_markdown_text(
            content, translator, progress_callback
        )

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(translated_content)

        return output_path

    def _translate_markdown_text(self, content: str,
                                 translator: BaseTranslator,
                                 progress_callback=None) -> str:
        """Translate markdown content by identifying and translating
        only the natural-language text portions."""
        lines = content.split("\n")
        total = len(lines)
        result_lines = []

        # Patterns that should NOT be translated
        code_block_pattern = re.compile(r"^(\s*```|~~~)")
        html_comment_pattern = re.compile(r"^\s*<!--")
        empty_pattern = re.compile(r"^\s*$")
        hr_pattern = re.compile(r"^(\s*[-*_]\s*){3,}$")
        frontmatter_pattern = re.compile(r"^---\s*$")
        link_ref_pattern = re.compile(r"^\s*\[[^\]]+\]:\s*\S")
        image_only_pattern = re.compile(r"^!\s*\[.*\]\(.*\)\s*$")

        in_code_block = False
        in_frontmatter = False
        frontmatter_count = 0

        for i, line in enumerate(lines):
            # Track frontmatter (--- at start of file)
            if i == 0 and frontmatter_pattern.match(line):
                in_frontmatter = True
                frontmatter_count = 1
                result_lines.append(line)
                continue
            if in_frontmatter and frontmatter_pattern.match(line):
                frontmatter_count += 1
                result_lines.append(line)
                if frontmatter_count >= 2:
                    in_frontmatter = False
                continue
            if in_frontmatter:
                result_lines.append(line)
                continue

            # Track code blocks
            if code_block_pattern.match(line):
                in_code_block = not in_code_block
                result_lines.append(line)
                continue
            if in_code_block:
                result_lines.append(line)
                continue

            # Skip non-translatable lines
            if (empty_pattern.match(line) or
                hr_pattern.match(line) or
                html_comment_pattern.match(line) or
                link_ref_pattern.match(line) or
                image_only_pattern.match(line)):
                result_lines.append(line)
                continue

            # Translate the line — extract markdown syntax, translate text, re-wrap
            translated_line = self._translate_line(line, translator)
            result_lines.append(translated_line)

            if progress_callback:
                progress_callback(i + 1, total)

        return "\n".join(result_lines)

    def _translate_line(self, line: str, translator: BaseTranslator) -> str:
        """Translate a single line, preserving inline markdown formatting."""
        if not line.strip():
            return line

        # Pattern to match inline markdown markers
        # Handles: **bold**, *italic*, `code`, [links](url), ![images](url), # headings
        inline_code_pattern = re.compile(r'(`[^`]+`)')
        link_pattern = re.compile(r'(\[([^\]]*)\]\([^\)]+\))')
        image_pattern = re.compile(r'(!\[([^\]]*)\]\([^\)]+\))')

        # Split line by inline code spans (don't translate code)
        parts = inline_code_pattern.split(line)

        translated_parts = []
        for j, part in enumerate(parts):
            if j % 2 == 1:
                # Inline code — keep as-is
                translated_parts.append(part)
                continue

            # Split by links, translate only the link text
            sub_parts = link_pattern.split(part)
            sub_result = []
            for k, sub in enumerate(sub_parts):
                if k % 3 == 1:
                    # Full link match — translate the link text inside
                    link_text = sub_parts[k + 1] if k + 1 < len(sub_parts) else ""
                    url_match = re.search(r'\]\(([^\)]+)\)', sub)
                    url = url_match.group(1) if url_match else ""
                    if link_text.strip():
                        translated_text = translator.translate(link_text.strip())
                        sub_result.append(f"[{translated_text}]({url})")
                        # Skip the next two split parts (text + rest)
                        continue
                    else:
                        sub_result.append(sub)
                elif k % 3 == 0:
                    # Before link text or after full link
                    if k > 0 and k % 3 == 2:
                        continue  # This is rest of match, skip
                    sub_result.append(sub)
            translated_parts.append("".join(sub_result) if sub_result else part)

        return "".join(translated_parts)
