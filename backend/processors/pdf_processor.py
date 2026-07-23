import re
import io
import os
import sys
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any

from PIL import Image, ImageFile

logger = logging.getLogger(__name__)

# Allow Pillow to load truncated or odd PDF images without crashing
ImageFile.LOAD_TRUNCATED_IMAGES = True

# ── Try importing the best available PDF/OCR libraries
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
    logger.info("✓ pdfplumber available — tables will be extracted")
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.warning(" pdfplumber not installed — install with: pip install pdfplumber")

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
    logger.info("✓ PyMuPDF available — text/images will be extracted")
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("  PyMuPDF not installed — install with: pip install pymupdf")

try:
    import pytesseract
    PYTESSERACT_AVAILABLE = True
    if sys.platform == "win32":
        tesseract_path = r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe"
        if os.path.exists(tesseract_path):
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
    logger.info("✓ pytesseract available — OCR for PDF images enabled")
except ImportError:
    PYTESSERACT_AVAILABLE = False
    logger.warning("  pytesseract not installed — images will be skipped. pip install pytesseract")

try:
    from pypdf import PdfReader as PyPDFReader
    PYPDF_AVAILABLE = True
except ImportError:
    try:
        from PyPDF2 import PdfReader as PyPDFReader
        PYPDF_AVAILABLE = True
    except ImportError:
        PYPDF_AVAILABLE = False



# CONFIGURATION


CHUNK_SIZE    = 800    # characters per chunk
CHUNK_OVERLAP = 200    # overlap between consecutive chunks


# HELPERS


def _table_to_text(table: List[List[Optional[str]]], caption: str = "") -> str:
    if not table:
        return ""
    lines = []
    if caption:
        lines.append(f"Table: {caption}")
    for row in table:
        cells = [str(cell).strip() if cell is not None else "" for cell in row]
        if all(c == "" for c in cells):
            continue
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def _find_table_caption(page_text: str, table_bbox=None) -> str:
    patterns = [
        r'Table\s+[\d\.]+[^\n]*', r'TABLE\s+[\d\.]+[^\n]*',
        r'Fig(?:ure)?\s+[\d\.]+[^\n]*', r'FIGURE\s+[\d\.]+[^\n]*',
    ]
    for pattern in patterns:
        match = re.search(pattern, page_text, re.IGNORECASE)
        if match:
            return match.group(0).strip()[:100]
    return ""


def _detect_section(text_before: str) -> str:
    patterns = [
        r'^#{1,4}\s+(.+)$',
        r'^(\d+\.)+\s+[A-Z].{3,60}$',
        r'^(Chapter|Section|Part)\s+\w+.*$',
        r'^[A-Z][A-Z\s]{4,50}$',
        r'^\d+\.\s+[A-Z][a-z].{3,60}$',
    ]
    lines = text_before.split('\n')
    for line in reversed(lines):
        line = line.strip()
        for pattern in patterns:
            if re.match(pattern, line, re.MULTILINE):
                return re.sub(r'^#+\s*', '', line)[:80]
    return "Unknown"


def _process_image_bytes(image_bytes: bytes) -> str:
    """Run OCR on image bytes, skipping broken images quietly."""
    if not PYTESSERACT_AVAILABLE:
        return ""
    try:
        image = Image.open(io.BytesIO(image_bytes))
        if image.mode not in ("L", "RGB"):
            image = image.convert("RGB")
        text = pytesseract.image_to_string(image).strip()
        if text and len(text) > 15:
            return re.sub(r'\n{2,}', '\n', text)
    except Exception as e:
        msg = str(e).lower()
        if "tesseract is not installed" in msg:
            return ""
        if "broken data stream" in msg or "cannot identify image" in msg:
            return ""
        logger.debug(f"  OCR gracefully skipped an image: {e}")
    return ""


# CHUNK BUILDER


def _build_chunks(pages: List[Dict]) -> List[Dict]:
    chunks      = []
    chunk_idx   = 0
    accumulated = ""
    current_page = 1
    current_section = "Unknown"

    def flush_chunk(text: str, page: int, section: str, chunk_type: str = "text") -> Dict:
        nonlocal chunk_idx
        c = {
            "text":        text.strip(),
            "chunk_index": chunk_idx,
            "page_number": page,
            "section":     section,
            "chunk_type":  chunk_type,
            "char_count":  len(text),
        }
        chunk_idx += 1
        return c

    for page_data in pages:
        page_num = page_data["page_number"]
        text     = page_data.get("text", "").strip()
        tables   = page_data.get("tables", [])
        images   = page_data.get("images", [])

        # Tables first
        for table_text in tables:
            if table_text and len(table_text.strip()) > 20:
                chunks.append(flush_chunk(
                    text       = table_text,
                    page       = page_num,
                    section    = _detect_section(text),
                    chunk_type = "table",
                ))

        # Image OCR chunks
        for img_text in images:
            if img_text and len(img_text.strip()) > 15:
                chunks.append(flush_chunk(
                    text       = f"[Content from Image]: {img_text}",
                    page       = page_num,
                    section    = _detect_section(text),
                    chunk_type = "image",
                ))

        # Body text sliding window
        if text:
            current_section = _detect_section(text)
            sentences = re.split(r'(?<=[.!?])\s+', text)

            for sentence in sentences:
                accumulated += " " + sentence
                if len(accumulated) >= CHUNK_SIZE:
                    chunks.append(flush_chunk(
                        text    = accumulated.strip(),
                        page    = page_num,
                        section = current_section,
                    ))
                    accumulated = accumulated[-CHUNK_OVERLAP:]

            current_page = page_num

    if accumulated.strip() and len(accumulated.strip()) > 50:
        chunks.append(flush_chunk(
            text    = accumulated.strip(),
            page    = current_page,
            section = current_section,
        ))

    return chunks


# PDF PROCESSOR


class PDFProcessor:
    """Extract text, tables, and OCR from images to build searchable chunks."""

    def __init__(self):
        if PDFPLUMBER_AVAILABLE:
            logger.info("✓ PDFProcessor using pdfplumber + PyMuPDF")
        elif PYMUPDF_AVAILABLE:
            logger.info("✓ PDFProcessor using PyMuPDF only")
        else:
            logger.warning("  PDFProcessor using pypdf fallback (limited quality)")

    def process(self, filepath: str) -> Dict:
        path = Path(filepath)
        if not path.exists():
            return {"error": f"File not found: {filepath}"}

        logger.info(f"\n{'─'*60}")
        logger.info(f" Processing PDF: {path.name}")

        try:
            if PDFPLUMBER_AVAILABLE:
                pages = self._extract_with_pdfplumber(filepath)
            elif PYMUPDF_AVAILABLE:
                pages = self._extract_with_pymupdf(filepath)
            else:
                pages = self._extract_with_pypdf(filepath)

            if not pages:
                return {"error": "Could not extract any content from PDF"}

            total_text_chars  = sum(len(p.get("text", "")) for p in pages)
            total_table_count = sum(len(p.get("tables", [])) for p in pages)
            total_image_count = sum(len(p.get("images", [])) for p in pages)

            logger.info(f"  Pages extracted  : {len(pages)}")
            logger.info(f"  Body text chars  : {total_text_chars:,}")
            logger.info(f"  Tables found     : {total_table_count}")
            logger.info(f"  Images processed : {total_image_count}")

            chunks = _build_chunks(pages)
            logger.info(f"  Chunks created   : {len(chunks)}")

            full_text = "\n\n".join(
                p.get("text", "") + "\n" +
                "\n".join(p.get("tables", [])) + "\n" +
                "\n".join(p.get("images", []))
                for p in pages
            )

            return {
                "text":     full_text,
                "chunks":   chunks,
                "pages":    len(pages),
                "metadata": {
                    "filename":     path.name,
                    "total_chars":  len(full_text),
                    "table_count":  total_table_count,
                    "image_count":  total_image_count,
                    "chunk_count":  len(chunks),
                },
            }

        except Exception as e:
            logger.error(f" PDF processing failed: {e}", exc_info=True)
            return {"error": str(e)}


    # EXTRACTION BACKENDS


    def _extract_with_pdfplumber(self, filepath: str) -> List[Dict]:
        pages = []
        doc_fitz = fitz.open(filepath) if PYMUPDF_AVAILABLE else None

        with pdfplumber.open(filepath) as pdf:
            for i, page in enumerate(pdf.pages):
                page_num = i + 1

                text = page.extract_text(x_tolerance=2, y_tolerance=2) or ""
                text = re.sub(r'\n{3,}', '\n\n', text)
                text = re.sub(r'[ \t]{2,}', ' ', text)

                table_texts = []
                try:
                    tables = page.extract_tables()
                    for table in tables:
                        if table:
                            caption = _find_table_caption(text, table_bbox=None)
                            table_text = _table_to_text(table, caption)
                            if table_text:
                                table_texts.append(f"[Page {page_num}]\n{table_text}")
                                logger.info(f"  Page {page_num}: extracted table ({len(table)} rows)")
                except Exception as e:
                    logger.warning(f"  Table extraction failed on page {page_num}: {e}")

                image_texts = []
                if doc_fitz and PYTESSERACT_AVAILABLE:
                    fitz_page = doc_fitz[i]
                    for img_info in fitz_page.get_images(full=True):
                        xref = img_info[0]
                        try:
                            base_image = doc_fitz.extract_image(xref)
                            img_text = _process_image_bytes(base_image["image"])
                            if img_text:
                                image_texts.append(f"[Page {page_num}]\n{img_text}")
                                logger.info(f"  Page {page_num}: OCR extracted {len(img_text)} chars from image")
                        except Exception:
                            pass

                pages.append({
                    "page_number": page_num,
                    "text":        text,
                    "tables":      table_texts,
                    "images":      image_texts,
                })

        if doc_fitz:
            doc_fitz.close()
        return pages

    def _extract_with_pymupdf(self, filepath: str) -> List[Dict]:
        pages = []
        doc   = fitz.open(filepath)

        for page_num in range(len(doc)):
            page = doc[page_num]

            blocks = page.get_text("blocks")
            text_parts = [b[4].strip() for b in blocks if b[6] == 0]
            text = re.sub(r'\n{3,}', '\n\n', "\n".join(text_parts))

            image_texts = []
            if PYTESSERACT_AVAILABLE:
                for img_info in page.get_images(full=True):
                    xref = img_info[0]
                    try:
                        base_image = doc.extract_image(xref)
                        img_text = _process_image_bytes(base_image["image"])
                        if img_text:
                            image_texts.append(f"[Page {page_num + 1}]\n{img_text}")
                    except Exception:
                        pass

            pages.append({
                "page_number": page_num + 1,
                "text":        text,
                "tables":      [],
                "images":      image_texts,
            })

        doc.close()
        return pages

    def _extract_with_pypdf(self, filepath: str) -> List[Dict]:
        pages  = []
        reader = PyPDFReader(filepath)

        for i, page in enumerate(reader.pages):
            pages.append({
                "page_number": i + 1,
                "text":        page.extract_text() or "",
                "tables":      [],
                "images":      [],
            })

        return pages