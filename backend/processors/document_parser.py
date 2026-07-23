
import logging
import re
from pathlib import Path
from typing  import Dict, Optional, Tuple

logger = logging.getLogger(__name__)


def _clean_text(text: str) -> str:
    text = re.sub(r'[^\S\n\t ]+', ' ', text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _page_marker(n: int) -> str:
    return f"\n\n[PAGE_{n}]\n\n"


# PDF


class PDFParser:
    def parse(self, file_path: str) -> Tuple[str, Dict]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF not found: {file_path}")
        try:
            import pdfplumber
            return self._pdfplumber(path)
        except ImportError:
            logger.warning("pdfplumber not installed — trying PyMuPDF")
        except Exception as e:
            logger.warning(f"pdfplumber failed: {e} — trying PyMuPDF")
        try:
            import fitz
            return self._pymupdf(path)
        except ImportError:
            raise RuntimeError("No PDF parser. Run: pip install pdfplumber")
        except Exception as e:
            raise RuntimeError(f"PDF parse failed: {e}")

    def _pdfplumber(self, path: Path) -> Tuple[str, Dict]:
        import pdfplumber
        parts, total_chars, failed = [], 0, []
        with pdfplumber.open(str(path)) as pdf:
            total_pages = len(pdf.pages)
            for i, page in enumerate(pdf.pages, 1):
                try:
                    text = page.extract_text() or ""
                    for table in (page.extract_tables() or []):
                        rows = ["  |  ".join(str(c).strip() if c else "" for c in row)
                                for row in table]
                        text += "\n" + "\n".join(rows)
                    parts.append(_page_marker(i) + text)
                    total_chars += len(text)
                    if not text.strip():
                        failed.append(i)
                except Exception as e:
                    logger.warning(f"Page {i} error: {e}")
                    failed.append(i)
                    parts.append(_page_marker(i))
        full = _clean_text("\n".join(parts))
        return full, {"total_pages": total_pages, "total_chars": total_chars,
                      "failed_pages": failed, "parser": "pdfplumber"}

    def _pymupdf(self, path: Path) -> Tuple[str, Dict]:
        import fitz
        doc   = fitz.open(str(path))
        parts, total_chars, failed = [], 0, []
        for i in range(doc.page_count):
            pn = i + 1
            try:
                text = doc.load_page(i).get_text("text") or ""
                parts.append(_page_marker(pn) + text)
                total_chars += len(text)
                if not text.strip():
                    failed.append(pn)
            except Exception as e:
                logger.warning(f"Page {pn} error: {e}")
                failed.append(pn)
                parts.append(_page_marker(pn))
        doc.close()
        full = _clean_text("\n".join(parts))
        return full, {"total_pages": doc.page_count, "total_chars": total_chars,
                      "failed_pages": failed, "parser": "pymupdf"}


# DOCX

class DOCXParser:
    CHARS_PER_PAGE = 2500

    def parse(self, file_path: str) -> Tuple[str, Dict]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"DOCX not found: {file_path}")
        try:
            from docx import Document
        except ImportError:
            raise RuntimeError("Run: pip install python-docx")

        doc    = Document(str(path))
        blocks = []
        for para in doc.paragraphs:
            t = para.text.strip()
            if not t:
                continue
            if para.style and "Heading" in para.style.name:
                blocks.append(f"\n\n## {t}\n")
            else:
                blocks.append(t)

        for table in doc.tables:
            rows = ["  |  ".join(c.text.strip() for c in row.cells)
                    for row in table.rows]
            blocks.append("\n".join(rows))

        raw  = "\n\n".join(blocks)
        full = _clean_text(self._insert_markers(raw))
        pages = max(1, len(raw) // self.CHARS_PER_PAGE)
        return full, {"total_pages": pages, "total_chars": len(raw), "parser": "python-docx"}

    def _insert_markers(self, text: str) -> str:
        if len(text) <= self.CHARS_PER_PAGE:
            return _page_marker(1) + text
        parts, page, cursor = [], 1, 0
        parts.append(_page_marker(page))
        while cursor < len(text):
            end = cursor + self.CHARS_PER_PAGE
            if end >= len(text):
                parts.append(text[cursor:])
                break
            snap = text.find("\n\n", end)
            if snap == -1 or snap > end + 300:
                snap = end
            parts.append(text[cursor:snap])
            page += 1
            parts.append(_page_marker(page))
            cursor = snap
        return "".join(parts)


# TXT / MD


class TXTParser:
    CHARS_PER_PAGE = 2500
    ENCODINGS      = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]

    def parse(self, file_path: str) -> Tuple[str, Dict]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        raw  = self._read(path)
        full = _clean_text(self._insert_markers(raw))
        pages = max(1, len(raw) // self.CHARS_PER_PAGE)
        return full, {"total_pages": pages, "total_chars": len(raw), "parser": "txt"}

    def _read(self, path: Path) -> str:
        try:
            import chardet
            raw_bytes = path.read_bytes()
            enc = chardet.detect(raw_bytes).get("encoding") or "utf-8" 
            return raw_bytes.decode(enc, errors="replace")
        except ImportError:
            pass
        for enc in self.ENCODINGS:
            try:
                return path.read_text(encoding=enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return path.read_bytes().decode("utf-8", errors="replace")

    def _insert_markers(self, text: str) -> str:
        if len(text) <= self.CHARS_PER_PAGE:
            return _page_marker(1) + text
        parts, page, cursor = [], 1, 0
        parts.append(_page_marker(page))
        while cursor < len(text):
            end = cursor + self.CHARS_PER_PAGE
            if end >= len(text):
                parts.append(text[cursor:])
                break
            snap = text.rfind("\n", cursor, end + 200)
            if snap <= cursor:
                snap = end
            parts.append(text[cursor:snap])
            page += 1
            parts.append(_page_marker(page))
            cursor = snap
        return "".join(parts)

# UNIFIED ENTRY POINT

class DocumentParser:
    def __init__(self):
        self._parsers = {
            ".pdf":  PDFParser(),
            ".docx": DOCXParser(),
            ".doc":  DOCXParser(),
            ".txt":  TXTParser(),
            ".md":   TXTParser(),
            ".log":  TXTParser(),
        }
        logger.info(f"✓ DocumentParser ready — {', '.join(self._parsers)}")

    def parse(self, file_path: str) -> Tuple[str, Dict]:
        path = Path(file_path)
        ext  = path.suffix.lower()
        parser = self._parsers.get(ext)
        if not parser:
            raise ValueError(f"Unsupported type '{ext}'. Supported: {', '.join(self._parsers)}")
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        logger.info(f" Parsing: {path.name}")
        text, meta = parser.parse(file_path)
        meta["filename"]  = path.name
        meta["extension"] = ext

        if not text or len(text.strip()) < 20:
            raise RuntimeError(
                f"Empty text from '{path.name}'. "
                "File may be image-only, password-protected, or corrupt."
            )
        logger.info(f" Parsed '{path.name}': "
                    f"{meta.get('total_pages','?')} pages, "
                    f"{meta.get('total_chars', len(text)):,} chars")
        return text, meta

    def is_supported(self, filename: str) -> bool:
        return Path(filename).suffix.lower() in self._parsers


# Singleton
_instance: Optional[DocumentParser] = None
_lock = __import__("threading").Lock()

def get_document_parser() -> DocumentParser:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = DocumentParser()
    return _instance