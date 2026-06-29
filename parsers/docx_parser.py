"""DOCX parser — full format preservation including images, tables, and styles.

Strategy:
- Use python-docx native API (doc.paragraphs, doc.tables, headers, footers)
  for all text translation — this is the most reliable way to preserve formatting.
- For runs containing images/drawings, use careful XML manipulation to
  replace only <w:t> text without removing <w:drawing> or <w:pict> elements.
- After translation, ensure runs have CJK-compatible font settings so
  Chinese characters render correctly in Word/WPS.
"""

from docx import Document
from docx.oxml.ns import qn
from docx.oxml import parse_xml
from translators.base import BaseTranslator

# East-Asian fonts known to work well for Chinese rendering
CJK_FONT = "Microsoft YaHei"
CJK_FONT_FALLBACK = "SimSun"


class DocxParser:
    """Parse and translate DOCX files preserving formatting and images."""

    @staticmethod
    def translate_file(input_path: str, output_path: str,
                       translator: BaseTranslator,
                       progress_callback=None) -> str:
        """
        Translate a .docx file preserving all formatting and images.
        Returns the output path.
        """
        doc = Document(input_path)

        # Collect all runs
        all_runs = DocxParser._collect_native_runs(doc)
        total = len(all_runs)

        if total == 0:
            doc.save(output_path)
            return output_path

        # Extract original texts
        original_texts = []
        for run, _ in all_runs:
            t = run.text
            original_texts.append(t)

        # Batch translate all at once
        if progress_callback:
            progress_callback(0, total)
        translated_texts = translator.translate_batch(original_texts)

        # Apply translations
        for i, (run, _) in enumerate(all_runs):
            if i < len(translated_texts):
                DocxParser._apply_translation(
                    run, original_texts[i], translated_texts[i]
                )

            if progress_callback:
                progress_callback(i + 1, total)

        doc.save(output_path)
        return output_path

    # ------------------------------------------------------------------
    # Safe run translation
    # ------------------------------------------------------------------

    @staticmethod
    def _apply_translation(run, original_text: str,
                           translated_text: str) -> None:
        """Apply translation to a run, preserving images and formatting.

        For runs WITHOUT drawings: use native run.text = translated.
        For runs WITH drawings: modify only <w:t> XML elements.
        """
        if (not translated_text or
            translated_text == original_text or
            not original_text.strip()):
            return

        translated = translated_text

        # Preserve leading/trailing whitespace
        if original_text.startswith(" ") and not translated.startswith(" "):
            translated = " " + translated
        if original_text.endswith(" ") and not translated.endswith(" "):
            translated = translated + " "

        has_drawing = DocxParser._run_has_drawings(run)

        if has_drawing:
            # Careful: only modify <w:t> elements, keep drawings intact
            DocxParser._replace_text_only(run._r, translated)
        else:
            # Safe: no drawings, use native API
            run.text = translated

        # Ensure the run has a CJK-compatible font for Chinese rendering
        DocxParser._ensure_cjk_font(run)

    @staticmethod
    def _run_has_drawings(run) -> bool:
        """Check if a run contains drawings, images, or embedded objects."""
        r_elem = run._r
        if r_elem.findall('.//' + qn('w:drawing')):
            return True
        if r_elem.findall('.//' + qn('w:pict')):
            return True
        if r_elem.findall('.//' + qn('w:object')):
            return True
        # AlternateContent (often wraps drawings for compatibility)
        mc_ns = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
        if r_elem.findall('.//{%s}AlternateContent' % mc_ns):
            return True
        return False

    @staticmethod
    def _replace_text_only(r_elem, new_text: str) -> None:
        """Replace text in <w:t> elements only, preserving all other children.

        Used when the run has drawings/images alongside text.
        """
        t_elements = r_elem.findall(qn('w:t'))
        if not t_elements:
            return

        xml_space = '{http://www.w3.org/XML/1998/namespace}space'

        # Replace text in the first <w:t> element, clear others
        first = True
        for t_elem in t_elements:
            if first:
                t_elem.text = new_text
                if new_text.startswith(" ") or new_text.endswith(" "):
                    t_elem.set(xml_space, 'preserve')
                first = False
            else:
                t_elem.text = ""

    @staticmethod
    def _ensure_cjk_font(run) -> None:
        """Set an East-Asian font so Chinese characters render in Word/WPS.

        Uses lxml SubElement (NOT parse_xml) to create elements safely
        within the existing document element tree context.
        """
        from lxml import etree as _etree

        run_elem = run._r
        w_ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

        # Get or create <w:rPr>
        rpr = run_elem.find(qn('w:rPr'))
        if rpr is None:
            rpr = _etree.SubElement(run_elem, f'{{{w_ns}}}rPr')

        # Get or create <w:rFonts>
        rFonts = rpr.find(qn('w:rFonts'))
        if rFonts is None:
            rFonts = _etree.SubElement(rpr, f'{{{w_ns}}}rFonts')

        # Set East-Asian font (only if not already a CJK font)
        east_asia_attr = f'{{{w_ns}}}eastAsia'
        existing_ea = rFonts.get(east_asia_attr)
        non_cjk_fonts = {'calibri', 'arial', 'times new roman', 'times',
                         'helvetica', 'cambria', 'tahoma', 'verdana',
                         'georgia', 'courier', 'courier new', 'impact'}

        if not existing_ea or existing_ea.lower() in non_cjk_fonts:
            rFonts.set(east_asia_attr, CJK_FONT)

    # ------------------------------------------------------------------
    # Collecting runs from all document parts
    # ------------------------------------------------------------------

    @staticmethod
    def _collect_native_runs(doc: Document) -> list:
        """Collect all (run, parent_info) pairs using native python-docx API.

        Covers: body paragraphs, tables, headers, footers, text boxes,
        footnotes, and endnotes.
        """
        runs = []

        # 1. Body paragraphs (excludes tables, those are in doc.tables)
        for para in doc.paragraphs:
            for run in para.runs:
                if run.text and run.text.strip():
                    runs.append((run, None))

        # 2. Tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        for run in para.runs:
                            if run.text and run.text.strip():
                                runs.append((run, None))

        # 3. Headers and footers
        for section in doc.sections:
            for hf in [
                section.header,
                section.footer,
                section.first_page_header,
                section.first_page_footer,
                section.even_page_header,
                section.even_page_footer,
            ]:
                if hf is not None:
                    runs.extend(
                        DocxParser._runs_from_block(hf)
                    )

        # 4. Footnotes & Endnotes via relationships
        FOOTNOTES_TYPE = (
            'http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/footnotes'
        )
        ENDNOTES_TYPE = (
            'http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/endnotes'
        )
        for rel in doc.part.rels.values():
            if rel.reltype in (FOOTNOTES_TYPE, ENDNOTES_TYPE):
                try:
                    part = rel.target_part
                    # Find all <w:r> elements in footnotes/endnotes part
                    for r_elem in part.element.iter(qn('w:r')):
                        # Get text from <w:t> children
                        t_texts = [
                            (t.text or "") for t in r_elem.findall(qn('w:t'))
                        ]
                        text = "".join(t_texts).strip()
                        if text:
                            # Build a minimal Run-like wrapper for the XML element
                            proxy = _MinimalRun(r_elem)
                            runs.append((proxy, None))
                except Exception:
                    pass

        # 5. Text boxes — find <w:txbxContent> elements anywhere in the document
        for txbx in doc.element.body.iter(
            '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent'
        ):
            for r_elem in txbx.iter(qn('w:r')):
                t_texts = [
                    (t.text or "") for t in r_elem.findall(qn('w:t'))
                ]
                text = "".join(t_texts).strip()
                if text:
                    proxy = _MinimalRun(r_elem)
                    runs.append((proxy, None))

        return runs

    @staticmethod
    def _runs_from_block(block) -> list:
        """Extract translatable runs from a header/footer block."""
        runs = []
        for para in block.paragraphs:
            for run in para.runs:
                if run.text and run.text.strip():
                    runs.append((run, None))
        for table in block.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        for run in para.runs:
                            if run.text and run.text.strip():
                                runs.append((run, None))
        return runs


# ------------------------------------------------------------------
# Minimal Run wrapper for runs found via XML traversal
# (footnotes, endnotes, text boxes — where we have lxml elements
#  but not native python-docx Run objects)
# ------------------------------------------------------------------

class _MinimalRun:
    """Thin wrapper providing .text and ._r like a native python-docx Run.

    Used for runs discovered via XML traversal (footnotes, text boxes)
    where native Run objects aren't available.
    """

    def __init__(self, r_element):
        self._r = r_element

    @property
    def text(self) -> str:
        parts = []
        for t in self._r.findall(qn('w:t')):
            if t.text:
                parts.append(t.text)
        return ''.join(parts)

    @text.setter
    def text(self, value: str):
        from lxml import etree as _etree
        w_ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
        xml_space = '{http://www.w3.org/XML/1998/namespace}space'

        # Remove all existing <w:t> elements
        for t in self._r.findall(qn('w:t')):
            self._r.remove(t)

        # Create new <w:t> element using SubElement (safer than parse_xml)
        rpr = self._r.find(qn('w:rPr'))
        t_elem = _etree.SubElement(self._r, f'{{{w_ns}}}t')
        t_elem.text = value
        if value.startswith(" ") or value.endswith(" "):
            t_elem.set(xml_space, 'preserve')

        # Move <w:t> after <w:rPr> if rPr exists
        if rpr is not None:
            self._r.remove(t_elem)
            rpr.addnext(t_elem)
