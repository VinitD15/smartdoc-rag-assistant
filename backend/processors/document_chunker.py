import re
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# CONFIGURATION

CHILD_CHUNK_SIZE   = 400    
CHILD_CHUNK_OVERLAP = 120   
PARENT_CHUNK_SIZE  = 1200   
MIN_CHUNK_LENGTH   = 50     
MAX_CHUNK_LENGTH   = 2000   


# DATA CLASSES


@dataclass
class Chunk:
    """A single retrievable text unit with full provenance."""
    text:         str
    chunk_index:  int
    page_number:  int         = 0
    section:      str         = "Unknown"
    char_start:   int         = 0
    char_end:     int         = 0
    char_count:   int         = 0
    chunk_type:   str         = "child"    # "child" | "parent"
    parent_index: Optional[int] = None     # child chunks link to parent
    metadata:     Dict        = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "text":         self.text,
            "chunk_index":  self.chunk_index,
            "page_number":  self.page_number,
            "section":      self.section,
            "char_start":   self.char_start,
            "char_end":     self.char_end,
            "char_count":   self.char_count,
            "chunk_type":   self.chunk_type,
            "parent_index": self.parent_index,
            **self.metadata,
        }


# SECTION DETECTOR


class SectionDetector:


    HEADING_PATTERNS = [
        re.compile(r'^#{1,6}\s+(.+)$', re.MULTILINE),           # Markdown
        re.compile(r'^(\d+\.)+\s+[A-Z].{3,}$', re.MULTILINE),   # 1.2.3 Numbered
        re.compile(r'^(Chapter|Section|Part)\s+\w+', re.MULTILINE | re.IGNORECASE),
        re.compile(r'^[A-Z][A-Z\s]{5,50}$', re.MULTILINE),       # ALL CAPS short line
    ]

    def detect_sections(self, text: str) -> List[Tuple[int, str]]:
  
        sections = [(0, "Introduction")]

        for pattern in self.HEADING_PATTERNS:
            for match in pattern.finditer(text):
                title = match.group(0).strip()[:80]
                title = re.sub(r'^#+\s*', '', title)   # strip markdown #
                sections.append((match.start(), title))

        # Deduplicate and sort
        seen = set()
        unique = []
        for offset, title in sorted(sections):
            key = (offset // 100, title[:20])   # cluster near-duplicates
            if key not in seen:
                seen.add(key)
                unique.append((offset, title))

        return unique

    def section_at(self, char_offset: int, sections: List[Tuple[int, str]]) -> str:
        """Which section does this character offset belong to?"""
        current = "Introduction"
        for offset, title in sections:
            if offset <= char_offset:
                current = title
            else:
                break
        return current


# SENTENCE SPLITTER  (no heavy NLP dependency)


class SentenceSplitter:


    ABBREV = re.compile(
        r'\b(Dr|Mr|Mrs|Ms|Prof|Sr|Jr|vs|etc|e\.g|i\.e|Fig|Eq|Ref|'
        r'Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec|'
        r'U\.S|U\.K|approx|approx|dept|vol|no|pp)\.',
        re.IGNORECASE
    )

    BOUNDARY = re.compile(r'(?<=[.!?])\s+(?=[A-Z"\'])')

    def split(self, text: str) -> List[str]:
        """Split text into sentences, preserving abbreviations."""
        # Protect abbreviations by replacing their dots temporarily
        protected = self.ABBREV.sub(lambda m: m.group(0).replace('.', '§'), text)
        # Split on boundaries
        raw = self.BOUNDARY.split(protected)
        # Restore dots
        return [s.replace('§', '.').strip() for s in raw if s.strip()]


# PAGE MAP BUILDER


class PageMapper:

    PAGE_MARKERS = [
        re.compile(r'\[PAGE[_\s]?(\d+)\]', re.IGNORECASE),
        re.compile(r'---\s*Page\s+(\d+)\s*---', re.IGNORECASE),
        re.compile(r'\f'),   # form-feed is page break in many PDF extractions
    ]

    ESTIMATED_CHARS_PER_PAGE = 2500

    def build_map(self, text: str) -> List[Tuple[int, int]]:

        page_map = [(0, 1)]
        found_markers = False

        for pattern in self.PAGE_MARKERS[:2]:
            for match in pattern.finditer(text):
                try:
                    page_num = int(match.group(1))
                    page_map.append((match.start(), page_num))
                    found_markers = True
                except (IndexError, ValueError):
                    pass

        # Handle form-feed as page break
        if not found_markers:
            page_num = 1
            for match in self.PAGE_MARKERS[2].finditer(text):
                page_num += 1
                page_map.append((match.start(), page_num))
                found_markers = True

        # Fallback: estimate pages by character count
        if not found_markers:
            logger.info("   No page markers found — estimating pages by char count")
            total_pages = max(1, len(text) // self.ESTIMATED_CHARS_PER_PAGE)
            for i in range(1, total_pages):
                page_map.append((i * self.ESTIMATED_CHARS_PER_PAGE, i + 1))

        return sorted(page_map)

    def page_at(self, char_offset: int, page_map: List[Tuple[int, int]]) -> int:
        """Which page does this character offset belong to?"""
        current = 1
        for offset, page in page_map:
            if offset <= char_offset:
                current = page
            else:
                break
        return current



# MAIN CHUNKER


class DocumentChunker:

    def __init__(
        self,
        child_size:    int = CHILD_CHUNK_SIZE,
        child_overlap: int = CHILD_CHUNK_OVERLAP,
        parent_size:   int = PARENT_CHUNK_SIZE,
    ):
        self.child_size    = child_size
        self.child_overlap = child_overlap
        self.parent_size   = parent_size

        self.section_detector = SectionDetector()
        self.sentence_splitter = SentenceSplitter()
        self.page_mapper       = PageMapper()

        logger.info(f"✓ DocumentChunker ready  child={child_size}c  overlap={child_overlap}c  parent={parent_size}c")

    # Public 

    def chunk(self, text: str) -> Tuple[List[Dict], List[Dict]]:
        """
        Main entry point.
        Returns (child_chunks, parent_chunks) as lists of dicts
        (compatible with your existing VectorStore.add_document signature).
        """
        if not text or not text.strip():
            logger.warning("  Empty text — nothing to chunk")
            return [], []

        logger.info(f" Chunking document: {len(text):,} characters")

        # Build structural maps
        page_map  = self.page_mapper.build_map(text)
        sections  = self.section_detector.detect_sections(text)
        sentences = self.sentence_splitter.split(text)

        logger.info(f"  Pages detected : {max(p for _, p in page_map)}")
        logger.info(f"  Sections found : {len(sections)}")
        logger.info(f"  Sentences split: {len(sentences)}")

        # Build sentence objects with position data
        sentence_objects = self._attach_positions(text, sentences)

        # Create sliding-window child chunks
        child_chunks = self._sliding_window_chunks(
            sentence_objects, page_map, sections
        )

        # Create larger parent chunks
        parent_chunks = self._parent_chunks(
            sentence_objects, page_map, sections, child_chunks
        )

        # Coverage guard — warn if any page is missing
        self._check_page_coverage(child_chunks, page_map)

        logger.info(f" Chunking complete: {len(child_chunks)} child  {len(parent_chunks)} parent")

        return (
            [c.to_dict() for c in child_chunks],
            [p.to_dict() for p in parent_chunks],
        )

    # ── Private helpers ───────────────────────────────────────────────────────

    def _attach_positions(self, text: str, sentences: List[str]) -> List[Dict]:
    
        objects = []
        cursor = 0
        for sent in sentences:
            idx = text.find(sent, cursor)
            if idx == -1:
                # Fuzzy fallback — search with first 30 chars
                short = sent[:30].strip()
                idx = text.find(short, cursor)
            if idx == -1:
                idx = cursor    # worst-case: use cursor position

            end = idx + len(sent)
            objects.append({
                "text":   sent,
                "start":  idx,
                "end":    end,
            })
            cursor = max(cursor, end)

        return objects

    def _sliding_window_chunks(
        self,
        sentences: List[Dict],
        page_map:  List[Tuple[int, int]],
        sections:  List[Tuple[int, str]],
    ) -> List[Chunk]:

        chunks   = []
        i        = 0
        idx      = 0

        while i < len(sentences):
            chunk_sents = []
            char_total  = 0
            j           = i

            # Accumulate sentences until we hit child_size
            while j < len(sentences) and char_total < self.child_size:
                chunk_sents.append(sentences[j])
                char_total += len(sentences[j]["text"])
                j += 1

            if not chunk_sents:
                break

            chunk_text  = " ".join(s["text"] for s in chunk_sents).strip()
            char_start  = chunk_sents[0]["start"]
            char_end    = chunk_sents[-1]["end"]

            if len(chunk_text) >= MIN_CHUNK_LENGTH:
                chunks.append(Chunk(
                    text        = chunk_text[:MAX_CHUNK_LENGTH],
                    chunk_index = idx,
                    page_number = self.page_mapper.page_at(char_start, page_map),
                    section     = self.section_detector.section_at(char_start, sections),
                    char_start  = char_start,
                    char_end    = char_end,
                    char_count  = len(chunk_text),
                    chunk_type  = "child",
                ))
                idx += 1

            # Slide window backward by overlap amount
            overlap_chars = 0
            back = j - 1
            while back > i and overlap_chars < self.child_overlap:
                overlap_chars += len(sentences[back]["text"])
                back -= 1
            i = max(i + 1, back + 1)   # always advance at least 1

        return chunks

    def _parent_chunks(
        self,
        sentences:    List[Dict],
        page_map:     List[Tuple[int, int]],
        sections:     List[Tuple[int, str]],
        child_chunks: List[Chunk],
    ) -> List[Chunk]:
 
        parents = []
        i       = 0
        idx     = 0

        while i < len(sentences):
            chunk_sents = []
            char_total  = 0
            j           = i

            while j < len(sentences) and char_total < self.parent_size:
                chunk_sents.append(sentences[j])
                char_total += len(sentences[j]["text"])
                j += 1

            if not chunk_sents:
                break

            chunk_text = " ".join(s["text"] for s in chunk_sents).strip()
            char_start = chunk_sents[0]["start"]
            char_end   = chunk_sents[-1]["end"]

            if len(chunk_text) >= MIN_CHUNK_LENGTH:
                parent = Chunk(
                    text        = chunk_text[:MAX_CHUNK_LENGTH * 3],
                    chunk_index = idx,
                    page_number = self.page_mapper.page_at(char_start, page_map),
                    section     = self.section_detector.section_at(char_start, sections),
                    char_start  = char_start,
                    char_end    = char_end,
                    char_count  = len(chunk_text),
                    chunk_type  = "parent",
                )
                parents.append(parent)

                # Link child chunks that fall within this parent's range
                for child in child_chunks:
                    if char_start <= child.char_start < char_end:
                        child.parent_index = idx

                idx += 1

            i = j   # no overlap for parents

        return parents

    def _check_page_coverage(
        self,
        chunks:   List[Chunk],
        page_map: List[Tuple[int, int]],
    ) -> None:
        """Warn if any detected page has zero chunks."""
        if not page_map:
            return

        max_page    = max(p for _, p in page_map)
        pages_found = {c.page_number for c in chunks}
        missing     = [p for p in range(1, max_page + 1) if p not in pages_found]

        if missing:
            logger.warning(f" Page coverage gap! Missing pages: {missing}")
            logger.warning("    Check your PDF/Word processor — some pages may be image-only.")
        else:
            logger.info(f" All {max_page} pages covered in chunks")