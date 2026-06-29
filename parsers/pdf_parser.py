"""PDF parser — translates text while preserving images, layout, and graphics.

Strategy:
1. For each page, copy the original page to a new PDF page (via show_pdf_page)
2. Redact original English text areas
3. Insert translated Chinese text using insert_textbox
4. All images, graphics, and non-text elements are preserved
"""

import os
import re
from translators.base import BaseTranslator

_fitz = None


def _get_fitz():
    global _fitz
    if _fitz is None:
        import fitz
        _fitz = fitz
    return _fitz


class PdfParser:
    """Parse and translate PDF files preserving images and layout."""

    @staticmethod
    def translate_file(input_path: str, output_path: str,
                       translator: BaseTranslator,
                       progress_callback=None) -> str:
        fitz = _get_fitz()
        src_doc = fitz.open(input_path)
        total_pages = len(src_doc)
        cjk_font_path = PdfParser._find_cjk_font()

        # Create output document
        out_doc = fitz.open()

        for page_idx in range(total_pages):
            src_page = src_doc[page_idx]
            page_rect = src_page.rect

            # Create new page with same dimensions
            out_page = out_doc.new_page(
                width=page_rect.width, height=page_rect.height
            )

            # Copy original page content as background
            out_page.show_pdf_page(page_rect, src_doc, page_idx)

            # ----- Collect rows from original page -----
            rows_data = []
            blocks = src_page.get_text("dict")["blocks"]

            for block in blocks:
                if block["type"] != 0:
                    continue
                block_lines = block.get("lines", [])
                if not block_lines:
                    continue
                PdfParser._group_rows(block_lines, rows_data)

            if not rows_data:
                if progress_callback:
                    progress_callback(page_idx + 1, total_pages)
                continue

            # ----- Batch translate -----
            original_texts = [text for _, text, _ in rows_data]
            translated_texts = translator.translate_batch(original_texts)

            # ----- Redact and insert on the OUTPUT page -----
            redactions = []
            for (bbox, orig_text, font_size), translated in zip(
                rows_data, translated_texts
            ):
                if not translated or translated.strip() == orig_text.strip():
                    continue
                x0, y0, x1, y1 = bbox
                aw = x1 - x0
                fs = PdfParser._fit_font_size(
                    translated, aw, y1 - y0, font_size
                )
                tw = PdfParser._estimate_text_width(translated, fs)
                ex1 = max(x1, x0 + tw + 10)
                margin = 2
                redactions.append(
                    (fitz.Rect(x0 - margin, y0 - margin,
                               ex1 + margin, y1 + margin),
                     translated, fs, x0, y0, ex1, y1)
                )

            # Apply all redactions at once
            for rect, _, _, _, _, _, _ in redactions:
                out_page.add_redact_annot(rect, fill=(1, 1, 1))
            if redactions:
                out_page.apply_redactions()

            # Insert all translated textboxes using HTML (proper CJK support)
            for _, translated, fs, x0, y0, ex1, y1 in redactions:
                text_rect = fitz.Rect(
                    x0, y0 - 2,
                    ex1 + 50, y1 + (y1 - y0) * 0.8
                )
                # Escape HTML special chars in translated text
                safe_text = (translated
                    .replace('&', '&amp;')
                    .replace('<', '&lt;')
                    .replace('>', '&gt;')
                    .replace('"', '&quot;'))
                html = (
                    f'<p style="font-size:{fs}pt;color:#000;margin:0;'
                    f'line-height:1.2;">{safe_text}</p>'
                )
                try:
                    out_page.insert_htmlbox(text_rect, html)
                except Exception:
                    pass

            if progress_callback:
                progress_callback(page_idx + 1, total_pages)

        out_doc.save(output_path, garbage=4, deflate=True)
        src_doc.close()
        out_doc.close()
        return output_path

    @staticmethod
    def _group_rows(block_lines: list, rows_data: list) -> None:
        """Group lines within a block by visual row (y-position)."""
        rp, ry0, ry1, rx0, rx1, rfs = [], None, None, float('inf'), 0, 11

        for line in block_lines:
            spans = line.get("spans", [])
            if not spans:
                continue
            ly0 = min(s["bbox"][1] for s in spans)
            ly1 = max(s["bbox"][3] for s in spans)
            lx0 = min(s["bbox"][0] for s in spans)
            lx1 = max(s["bbox"][2] for s in spans)
            lt = "".join(s.get("text", "") for s in spans)
            if not lt.strip():
                continue

            if ry0 is not None and abs(ly0 - ry0) < 5.0:
                rx0, rx1 = min(rx0, lx0), max(rx1, lx1)
                ry0, ry1 = min(ry0, ly0), max(ry1, ly1)
                rp.append(lt)
                rfs = max(rfs, spans[0].get("size", 11))
                continue

            if rp:
                ft = " ".join(rp)
                if not PdfParser._is_non_translatable(ft):
                    rows_data.append(([rx0, ry0, rx1, ry1], ft, rfs))

            rx0, rx1, ry0, ry1 = lx0, lx1, ly0, ly1
            rp = [lt]
            rfs = spans[0].get("size", 11)

        if rp:
            ft = " ".join(rp)
            if not PdfParser._is_non_translatable(ft):
                rows_data.append(([rx0, ry0, rx1, ry1], ft, rfs))

    @staticmethod
    def _fit_font_size(text: str, bbox_width: float, bbox_height: float,
                       original_size: float) -> float:
        fs = min(original_size, bbox_height * 0.9)
        for _ in range(6):
            est = PdfParser._estimate_text_width(text, fs)
            if est <= bbox_width * 1.05:
                break
            fs *= 0.85
        return max(fs, 4.0)

    @staticmethod
    def _estimate_text_width(text: str, font_size: float) -> float:
        w = 0.0
        for ch in text:
            code = ord(ch)
            if (0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or
                0xF900 <= code <= 0xFAFF or 0xFF00 <= code <= 0xFFEF or
                0x3000 <= code <= 0x303F):
                w += font_size
            elif code <= 0x7F:
                w += font_size * 0.55
            else:
                w += font_size * 0.6
        return w

    @staticmethod
    def _is_non_translatable(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return True
        if re.match(r'^[\d.,+\-*/%=()\[\]{}<>@#$^&*|\\/:;~`\s]+$', stripped):
            return True
        if re.match(r'^https?://', stripped):
            return True
        return False

    @staticmethod
    def _find_cjk_font() -> str:
        cjk_fonts = [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simsun.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
        for fp in cjk_fonts:
            if os.path.exists(fp):
                return fp
        raise FileNotFoundError(
            "No CJK font found. Install a Chinese font (e.g., Microsoft YaHei)."
        )
