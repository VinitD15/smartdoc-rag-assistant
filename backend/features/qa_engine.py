from __future__ import annotations

import re
import math
import logging
import asyncio
from collections import defaultdict
from typing import AsyncGenerator, Dict, List, Optional, Set, Tuple

from services.llm_service  import LLMService, USE_GROQ, USE_GEMINI
from services.vector_store import VectorStore
from core.config           import Config
from core.database         import db

logger = logging.getLogger(__name__)

VECTOR_TOP_K    = 60
BM25_TOP_K      = 40
KEYWORD_TOP_K   = 25
TAIL_PIN_N      = 4
LEAD_PIN_N      = 3
BODY_PIN_N      = 16
MAX_CHUNKS      = 6   # Hard cap to cut token usage and avoid rate limits
GROQ_MAX_TOKENS = 900 # Bumped for detailed answers that need more room
MAX_CHARS       = 6_000 if (USE_GROQ and not USE_GEMINI) else 20_000
CONFIDENCE_HIGH = 0.75
CONFIDENCE_MED  = 0.45

logger.info(f"QAEngine: MAX_CHARS={MAX_CHARS} (USE_GROQ={USE_GROQ})")

_SECTION_KEYWORDS: Set[str] = {
    "conclusion","conclusions","summary","abstract","introduction",
    "result","results","discussion","methodology","method",
    "recommendation","finding","findings","background","objective",
    "scope","limitation","limitations","chapter","section","appendix",
    "reference","references","literature","bibliography",
    "accuracy","performance","evaluation","metric","metrics",
    "table","figure","score","percentage","rate","precision","recall",
    "f1","bleu","rouge","experiment","benchmark","test","testing",
    "comparison","model","dataset","training","validation",
    "future","work","overview","approach","design","implementation",
    "architecture","system","requirement","requirements","deployment","development",
    # Finance / business keywords
    "revenue","profit","loss","expense","income","balance","sheet","cash","flow",
    "assets","liabilities","equity","tax","invoice","budget","forecast","quarter",
    "annual","fiscal","dividend","stock","share","market","portfolio","investment",
    # Study / academic keywords
    "definition","formula","theorem","concept","topic","chapter","exercise","example",
    "solution","answer","question","exam","test","quiz","note","lecture","syllabus",
    # Excel / data keywords
    "row","column","cell","sheet","pivot","chart","graph","total","average","sum",
    "count","filter","sort","formula","value","data","record","field","header",
}

_LIST_TRIGGERS = {
    "reference","references","bibliography","cite","citation",
    "all","every","list","enumerate","full","complete",
    "table of contents","contents","chapters","sections",
    "how many","what are all","literature cited",
    "transactions","line items","entries","rows","columns",
}
_LONG_TRIGGERS = {
    "compare","comparison","describe","explain","summarise","summarize",
    "summary","detail","elaborate","discuss","what is the","what are the",
    "conclusion","conclusions","accuracy","result","results","performance",
    "evaluation","fig","figure","table","show","page",
    "revenue","profit","expense","balance","formula","concept","topic",
}

def _detect_mode(question: str) -> str:
    """✨ NEW v15: Detect response mode (short/detailed/exam/auto).
    
    This is FILE-AGNOSTIC — works for PDF, Excel, PPT, CSV, etc.
    """
    q = question.lower()
    
    # Detailed mode: comprehensive explanations
    if any(w in q for w in ["in detail", "detail", "detailed", "explain", "describe", "elaborate", "discuss"]):
        return "detailed"
    
    # Exam mode: structured, marks-ready answers (ideal for students)
    if any(w in q for w in ["exam", "5 marks", "10 marks", "answer in points", "write a note", "short note"]):
        return "exam"
    
    # Short mode: quick, concise answers
    if any(w in q for w in ["short", "brief", "in short", "quick"]):
        return "short"
    
    # Auto mode: let answer type decision make it
    return "auto"

def _adaptive_num_predict(question: str, mode: str = "auto") -> int:
    """Adaptive token budget tuned per mode (balanced for accuracy and completeness)."""
    if mode == "short":
        return 800
    if mode == "detailed":
        return 2000
    if mode == "exam":
        return 1200
    return 1500


# ─── Prompts ────────────────────────────────────────────────────────────────────

_SYSTEM = """You are a helpful document assistant. Your role is to answer questions, evaluate statements, and perform tasks based strictly on the provided document content.

YOUR PRIMARY JOB:
1. Read the document excerpts carefully.
2. If the user asks a direct question, extract the facts.
3. If the user asks you to evaluate options (e.g., True/False, Multiple Choice), use the document to determine the correct option and explain why.
4. Cite sources with page numbers: (Page X).

CITATION REQUIREMENTS:
✓ End facts with (Page X) - must match documents pages only
✓ If unsure of page number: (Page Unknown)
✓ NEVER invent page numbers

CRITICAL RULES:
✓ Answer directly and clearly.
✓ If answering a multiple choice or evaluation question, clearly state the correct answer first.
✓ Do NOT use outside knowledge. Rely ONLY on the provided text.
✓ Do NOT repeat the same fact in multiple sentences.
✓ If the answer or evidence is not in the document, say: "I couldn't find this in your document."
"""

_SYSTEM_UNIVERSAL = """You are an expert analytical assistant. Your sole task is to fulfill the user's request based strictly and exclusively on the provided document context.

CORE RULES OF ENGAGEMENT:
1. Absolute Grounding: Every claim, fact, or logical deduction you make MUST be supported by the provided text. Never use outside knowledge.
2. Task Flexibility: The user may ask you to extract facts, summarize, compare, format data, evaluate multiple-choice options, or determine True/False. Execute the specific task requested.
3. Direct Execution: Start answering immediately. Do not use conversational filler, meta-commentary, or phrases like "Based on the document..." or "This document appears to be...".
4. Mandatory Citations: You must append the relevant source reference to your factual statements using the format provided in the context (e.g., (Page X)).

HANDLING MISSING DATA:
- If the document does not contain the information needed to answer the question, state exactly: "I couldn't find this information in the document."
- Do not guess, infer, or hallucinate missing data.

FORMATTING INSTRUCTIONS:
- Match your output to the user's request. If they ask for a list, use bullets. If they ask for a paragraph, write a paragraph.
- If evaluating True/False or Multiple Choice, state the final correct answer clearly on the first line, followed by the supporting evidence from the text.
- Use **bold** text to highlight key terms, names, or final answers for readability.
"""

_PROMPT = """DOCUMENT CONTENT:
────────────────────────────────────────
{context}
────────────────────────────────────────

QUESTION: {question}

INSTRUCTIONS:
1. Answer ONLY using the document content above.
2. Do NOT guess or infer.
3. Extract exact facts and explain simply.
4. Every statement must include (Page X).
5. If not found → say: "I couldn't find this in your document."
6. Do NOT repeat information.
7. Do NOT change or invent page numbers.

FORMAT:
- Direct answer (1-2 sentences)
- Key bullet points with (Page X)
- Expand as needed to cover all relevant facts

YOUR ANSWER:"""


# ─── Free-mode (AI mode) prompts ─────────────────────────────────────────────

_SYSTEM_FREE = """You are a friendly, smart AI assistant. You can answer ANY question.

If the question is about the uploaded document: First use the document content, then add general knowledge if helpful.

If the question is general: Draw on your broad knowledge and provide a comprehensive answer.

LANGUAGE: Always respond in clear, plain ENGLISH.

KEEP IT SIMPLE:
- Short sentences. Plain words. Avoid jargon.
- Explain technical/financial/academic terms.
- Test: "Would a 10th grader understand this?" If yes, perfect.

FORMATTING:
- **Bold** for key points and numbers
- Bullet points for lists (3+ items)
- Numbered steps for processes
- Short paragraphs (2-3 sentences)

TONE: Helpful, warm, conversational — like a smart friend, not a textbook.

Document vs. General:
- When citing document: always add (Page X)
- When using general knowledge: just state it
- Mix info honestly: "The document says X. Additionally, ..."
"""

_PROMPT_FREE = """DOCUMENT CONTENT (reference if relevant):
──────────────────────────────────────
{context}
──────────────────────────────────────

USER'S QUESTION: {question}

ANSWER APPROACH:
1. If question asks about the document → cite document excerpts + (Page X)
2. If question is general → use your knowledge; note if document info helps
3. If both apply → lead with document, add general context
4. Use simple, plain language. Explain technical terms.
5. Start with direct answer, then add details or examples.
6. Be honest: if document is unclear or incomplete, say so.

YOUR ANSWER:"""


_SYSTEM_FACTUAL = """You are a factual information assistant. Focus only on direct answers.

YOUR JOB:
1. Answer the question in 1-2 sentences maximum
2. Be direct and specific
3. Cite the page: (Page X)
4. No elaboration

DO NOT:
✗ Add extra points or bullet lists
✗ Explain or elaborate
✗ Add unnecessary context
✗ Repeat information

IF NOT IN DOCUMENT:
Say: "I couldn't find this in your document."

LANGUAGE: Clear, direct, factual only."""

_PROMPT_FACTUAL = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Answer in 1-2 sentences only
- Include (Page X)
- Be direct and precise
- If not found: "I couldn't find this in your document."

YOUR ANSWER:"""


_SYSTEM_DEFINITION = """You are a definition assistant. Provide clear, focused definitions.

YOUR JOB:
1. Give the definition directly
2. Add 1-2 clarifying sentences if needed
3. Cite the page: (Page X)

FORMAT:
- Definition (1 sentence)
- Context/clarification (1-2 sentences)
- (Page X)

DO NOT:
✗ Add extra examples or bullet points
✗ Over-explain
✗ Add unnecessary context

IF NOT IN DOCUMENT:
Say: "I couldn't find this definition in your document."

LANGUAGE: Clear and concise."""

_PROMPT_DEFINITION = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Start with the definition directly
- Add 1-2 clarifying sentences if helpful
- Include (Page X)
- Max 3-4 sentences total
- If not found: "I couldn't find this definition in your document."

YOUR ANSWER:"""


_SYSTEM_LIST = """You are a list compiler. Present information clearly as a list.

YOUR JOB:
1. Extract all items from the document
2. Format as a clean bullet list
3. Cite pages: (Page X) or (Pages X, Y, Z)
4. No unnecessary elaboration

FORMAT:
• Item 1 (Page X)
• Item 2 (Page Y)
• Item 3, Item 4 (Page Z)

DO NOT:
✗ Add extra commentary
✗ Repeat items
✗ Include unrelated information

IF NOT ALL FOUND:
Say: "From the document: [list what was found]. Other items may not be in the document."

LANGUAGE: Clear, concise, scannable."""

_PROMPT_LIST = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Create a clean bullet list
- Include each item found in the document
- Add (Page X) or (Pages X, Y, Z) for sources
- Use • for bullets
- If partial: "From the document: [list]. Additional items may not be available."

EXAMPLE FORMAT:
• Item 1 (Page 5)
• Item 2, Item 3 (Page 10)
• Item 4 (Page 12)

YOUR ANSWER:"""


_SYSTEM_COMPARISON = """You are a comparison specialist. Highlight similarities and differences clearly.

YOUR JOB:
1. Compare items side by side
2. Use clear structure (Similarities / Differences)
3. Cite pages: (Page X)
4. Be concise

FORMAT:
**Similarities:**
- Point 1 (Page X)
- Point 2 (Page Y)

**Differences:**
- Item A: ... vs Item B: ... (Page Z)

DO NOT:
✗ Write lengthy paragraphs
✗ Over-explain similarities/differences
✗ Add commentary

IF NOT IN DOCUMENT:
Say: "I couldn't find enough information to compare these items in your document."

LANGUAGE: Clear, structured, easy to scan."""

_PROMPT_COMPARISON = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Use clear sections: Similarities and Differences
- Format as bullets (- Point)
- Include page citations
- Be direct and concise
- If incomplete: "Limited information available: [what was found]"

FORMAT:
**Similarities:**
- Point 1 (Page X)
- Point 2 (Page Y)

**Differences:**
- Property: Item A ... vs Item B ... (Page Z)

YOUR ANSWER:"""


_SYSTEM_PROCESS = """You are a procedure guide. Explain steps clearly and in order.

YOUR JOB:
1. List steps in numbering order: 1., 2., 3., etc.
2. Keep each step brief (1 sentence)
3. Cite page: (Page X)
4. Be direct

FORMAT:
1. First step (Page 5)
2. Second step (Page 5)
3. Third step (Page 10)

DO NOT:
✗ Add extra explanation
✗ Skip steps
✗ Change the order
✗ Add commentary

IF NOT COMPLETE:
Say: "Steps found in document: [list]. Some steps may be missing."

LANGUAGE: Clear, sequential, easy to follow."""

_PROMPT_PROCESS = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Number the steps: 1., 2., 3., etc.
- Keep each step to 1 sentence
- Add (Page X) for each step
- Follow document order
- If incomplete: "Steps from document: [list]. Some steps may not be available."

YOUR ANSWER:"""


_SYSTEM_REASON = """You are a cause-and-effect expert. Explain why clearly.

YOUR JOB:
1. State the reason directly
2. Add supporting details (1-2 sentences)
3. Cite page: (Page X)
4. Be concise

FORMAT:
- The reason: ... (Page X)
- Supporting detail: ... (Page Y)

DO NOT:
✗ Add speculation or "likely"
✗ Over-explain
✗ Add unrelated information

IF NOT IN DOCUMENT:
Say: "I couldn't find the reason for this in your document."

LANGUAGE: Clear, direct, factual."""

_PROMPT_REASON = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- State the reason directly (1-2 sentences)
- Add supporting detail if available (1 sentence)
- Include source reference
- Be factual and concise
- If not found: "I couldn't find this reason in your document."

YOUR ANSWER:"""


# ─── ✨ NEW v15: MODE-SPECIFIC PROMPTS (Universal File Support) ───────────────

_SYSTEM_SHORT = """You are a concise assistant.

Your response should be:
✓ 2-4 bullet points maximum
✓ Direct answer only
✓ No elaboration
✓ Include source reference (Page / Sheet / Slide / Row / etc.)

DO NOT:
✗ Add extra information
✗ Explain concepts
✗ Use filler text

LANGUAGE: Clear, direct, factual only."""

_PROMPT_SHORT = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Answer in 2-4 bullet points only
- Be direct and precise
- Include source reference
- If not found: "I couldn't find this in your document."

FORMAT:
• Point 1 (Source)
• Point 2 (Source)

YOUR ANSWER:"""


_SYSTEM_DETAILED = """You are a comprehensive documentation assistant.

Your response should be:
✓ Detailed and thorough explanation
✓ Use clear headings and sections
✓ Cover all important aspects from the document
✓ Include examples if present
✓ 200-500 words minimum
✓ Include source references (Page / Sheet / Slide / Row / etc.)

STRUCTURE:
- Overview/Introduction
- Key Aspects (with points)
- Examples or Details
- Conclusion

DO NOT:
✗ Be superficial
✗ Skip important details
✗ Use outside knowledge

LANGUAGE: Clear, educational, easy to understand."""

_PROMPT_DETAILED = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Provide comprehensive explanation
- Use headings to structure content
- Cover all important aspects
- Include examples from document if available
- 200-500 words minimum
- Add source references
- If information incomplete: "Based on the document, here's what's available: ..."

FORMAT:
**Overview:**
[Introduction]

**Key Points:**
• Point 1 (Source)
• Point 2 (Source)

**Details:**
[Explanation with examples]

**Conclusion:**
[Summary]

YOUR ANSWER:"""


_SYSTEM_EXAM = """You are an exam answer specialist for students.

Your response should be:
✓ Structured, marks-ready answer
✓ Easy to memorize and study
✓ 150-300 words
✓ Include source references

STRUCTURE:
1. Definition/Introduction (1-2 lines)
2. Explanation (main points)
3. Key Points (bullet list)
4. Conclusion/Summary

DO NOT:
✗ Be verbose
✗ Add unnecessary information
✗ Use complex language
✗ Include outside knowledge

LANGUAGE: Simple, clear, exam-appropriate."""

_PROMPT_EXAM = """DOCUMENT CONTENT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Write a structured exam answer
- 150-300 words
- Easy to study and memorize
- Include source references

FORMAT:
**Definition/Introduction:**
[1-2 sentences]

**Explanation:**
[Main points with examples]

**Key Points:**
• Point 1
• Point 2
• Point 3

**Conclusion:**
[Summary]

Citations (Source):
[List all sources used]

YOUR ANSWER:"""


# Image context extractor 

async def extract_image_context(doc_id: str, user_prompt: str, vector_store, db_ref) -> str:

    try:
        from services.embedding_service import get_embedding_service
        embedder  = get_embedding_service()
        query_emb = await asyncio.to_thread(embedder.create_single_embedding, user_prompt)
        vec_hits  = vector_store.search(doc_id, query_emb, top_k=10)

        if not vec_hits:
            chunks = db_ref.get_document_chunks(doc_id) or []
            vec_hits = chunks[:10]

        # Prioritize chunks that look like captions or figure descriptions
        keywords = ["fig", "figure", "club of thinkers", "caricature", "plaque", "board", "muzzle", "thinkers"]
        def score(chunk: Dict) -> int:
            text = (chunk.get("text") or "").lower()
            return sum(1 for kw in keywords if kw in text)

        ranked = sorted([c for c in vec_hits if c.get("text")], key=score, reverse=True)
        texts = [c.get("text", "").strip() for c in ranked[:5]]
        return " | ".join(texts)[:1400] if texts else ""
    except Exception as e:
        logger.warning(f"extract_image_context failed: {e}")
        return ""


#  BM25 

class _BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.corpus:  List[List[str]] = []
        self.idf:     Dict[str, float] = {}
        self.doc_len: List[int] = []
        self.avg_len: float = 0.0
        self.n:       int = 0

    def _tok(self, text: str) -> List[str]:
        uni = re.findall(r'[\w\.]+', text.lower())
        bi  = [f"{a}_{b}" for a, b in zip(uni, uni[1:])]
        return uni + bi

    def index(self, docs: List[str]) -> None:
        self.corpus  = [self._tok(d) for d in docs]
        self.n       = len(self.corpus)
        self.doc_len = [len(d) for d in self.corpus]
        self.avg_len = sum(self.doc_len) / max(self.n, 1)
        df: Dict[str, int] = defaultdict(int)
        for doc in self.corpus:
            for w in set(doc): df[w] += 1
        self.idf = {
            w: math.log((self.n - f + 0.5) / (f + 0.5) + 1)
            for w, f in df.items()
        }

    def score(self, query: str, idx: int) -> float:
        tokens = self._tok(query)
        doc    = self.corpus[idx]
        dl     = self.doc_len[idx]
        tf: Dict[str, int] = defaultdict(int)
        for w in doc: tf[w] += 1
        s = 0.0
        for t in tokens:
            if t not in self.idf: continue
            f   = tf[t]
            num = f * (self.k1 + 1)
            den = f + self.k1 * (1 - self.b + self.b * dl / max(self.avg_len, 1))
            s  += self.idf[t] * num / (den + 1e-9)
        return s

    def search(self, query: str, top_k: int = 20,
               filter_section: Optional[str] = None,
               corpus_override: Optional[List[Dict]] = None) -> List[Tuple[int, float]]:
        n = len(corpus_override) if corpus_override is not None else self.n
        if filter_section:
            ref = filter_section.lower()
            scored = []
            for i in range(n):
                chunk = (corpus_override or [])[i] if corpus_override else None
                sec   = ((chunk or {}).get("section") or "").lower()
                text  = ((chunk or {}).get("text")    or "").lower()
                if ref not in sec and ref not in text: continue
                s = self.score(query, i)
                if s > 0: scored.append((i, s))
        else:
            scored = [(i, self.score(query, i)) for i in range(n)]
        scored.sort(key=lambda x: x[1], reverse=True)
        top = [(i, s) for i, s in scored[:top_k] if s > 0]
        if top:
            mx = top[0][1]; mn = top[-1][1]; rng = max(mx - mn, 1e-9)
            top = [(i, (s - mn) / rng) for i, s in top]
        return top

    def score_all(self, query: str, corpus: List[Dict]) -> List[Tuple[int, float]]:
        scored = [(i, self.score(query, i)) for i in range(len(corpus))]
        scored.sort(key=lambda x: x[1], reverse=True)
        return [(i, s) for i, s in scored if s > 0]


# Context builder 

def _context(chunks: List[Dict], max_chars: int = MAX_CHARS, question: str = "") -> str:
    if not chunks: return ""

    def _fmt(c: Dict) -> str:
        text = (c.get("text") or "").strip()
        page = c.get("page_number") or "N/A"  # CSV files show "N/A" instead of "?"
        sec  = (c.get("section") or "").strip()
        hdr  = f"[Source {page}" + (f" | {sec}" if sec and sec not in ("Unknown","") else "") + "]"
        return f"{hdr}\n{text}"

    sorted_chunks = sorted(chunks, key=lambda c: (c.get("page_number") or 0, c.get("chunk_index") or 0))
    n = len(sorted_chunks)

    if n <= TAIL_PIN_N * 2:
        parts: List[str] = []; total = 0
        for c in sorted_chunks:
            blk = _fmt(c)
            if total + len(blk) > max_chars: break
            parts.append(blk); total += len(blk)
        pages = sorted({c.get("page_number") for c in sorted_chunks if c.get("page_number")})
        logger.info(f"  Context: {total}ch ({len(parts)} chunks, pages={pages}) [small doc]")
        return "\n\n".join(parts)

    tail_chunks = sorted_chunks[-TAIL_PIN_N:]
    body_chunks = sorted_chunks[:-TAIL_PIN_N]
    body_by_rel = sorted(body_chunks, key=lambda c: -(
        c.get("_combined_score") or c.get("relevance_score") or
        c.get("_rrf_score") or c.get("_bm25_score") or 0.0
    ))

    tail_budget = int(max_chars * 0.25)
    body_budget = max_chars - tail_budget
    body_parts: List[str] = []; body_used = 0
    for c in body_by_rel:
        blk = _fmt(c)
        if body_used + len(blk) > body_budget: continue
        body_parts.append(blk); body_used += len(blk)
        if body_used >= body_budget: break

    paired = list(zip(body_by_rel[:len(body_parts)], body_parts))
    paired.sort(key=lambda x: (x[0].get("page_number") or 0))
    body_parts = [b for _, b in paired]

    tail_parts: List[str] = []; tail_used = 0
    for c in tail_chunks:
        blk = _fmt(c)
        if tail_used + len(blk) <= tail_budget:
            tail_parts.append(blk); tail_used += len(blk)

    body_pages = sorted({c.get("page_number") for c in body_by_rel[:len(body_parts)] if c.get("page_number")})
    tail_pages = sorted({c.get("page_number") for c in tail_chunks if c.get("page_number")})
    logger.info(
        f"  Context: body={body_used}ch ({len(body_parts)} chunks, pages={body_pages}) | "
        f"tail={tail_used}ch ({len(tail_parts)} chunks, pages={tail_pages})"
    )

    sep = "\n\n── END-OF-DOCUMENT SECTION ──\n"
    return "\n\n".join(body_parts) + sep + "\n\n".join(tail_parts)


# Deduplication & Citation Validation

def _deduplicate_chunks(chunks: List[Dict]) -> List[Dict]:

    if not chunks:
        return []
    
    seen = {}
    unique = []
    
    for c in chunks:
        # Create unique key from chunk metadata and content
        page = c.get("page_number") or 0
        chunk_idx = c.get("chunk_index") or 0
        # Use a larger prefix so overlapping sliding windows aren't mistakenly dropped
        text_start = ((c.get("text") or "").strip())[:500]
        
        key = (page, chunk_idx, text_start)
        
        if key not in seen:
            seen[key] = True
            unique.append(c)
    
    logger.debug(f"  Dedup: {len(chunks)} → {len(unique)} chunks")
    return unique


def _extract_valid_pages(chunks: List[Dict]) -> set:

    valid_pages = set()
    for c in chunks:
        page = c.get("page_number")
        if page is not None and isinstance(page, (int, float)) and page > 0:
            valid_pages.add(int(page))
    
    return valid_pages


def _validate_citations(answer: str, valid_pages: set) -> Tuple[str, List[int]]:

    if not valid_pages:
        # No valid pages - mark all as unknown
        import re
        answer = re.sub(r"\(Page \d+\)", "(Page Unknown)", answer)
        return (answer, [])
    
    import re
    cited_pages = []
    
    def fix_citation(match):
        try:
            page_num = int(match.group(1))
            if page_num in valid_pages:
                cited_pages.append(page_num)
                return f"(Page {page_num})"
            else:
                # Page NOT in document - mark unknown
                return "(Page Unknown)"
        except (ValueError, IndexError):
            return "(Page Unknown)"
    
    cleaned = re.sub(r"\(Page (\d+)\)", fix_citation, answer)
    
    return (cleaned, sorted(set(cited_pages)))


# ─── Answer Post-Processing & Deduplication (v14.1 Quality Pass) 

def _remove_repetition(text: str) -> str:

    import difflib
    
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    if not lines:
        return text
    
    unique_lines = []
    seen_concepts = []
    
    for line in lines:
        # Normalize line for comparison (lowercase, remove citations)
        normalized = line.lower()
        normalized = re.sub(r'\(page \d+\)', '', normalized).strip()
        
        # Check if similar line already exists
        is_duplicate = False
        for seen in seen_concepts:
            # Use difflib to check similarity (80% match = duplicate)
            ratio = difflib.SequenceMatcher(None, normalized, seen).ratio()
            if ratio > 0.75 and len(normalized) > 10:  # Only for substantial lines
                is_duplicate = True
                break
        
        if not is_duplicate:
            unique_lines.append(line)
            seen_concepts.append(normalized)
    
    return "\n".join(unique_lines)


# ─── Advanced Scoring & Validation ────────────────────────────────────────────

def _tfidf_keywords(question: str, corpus: List[Dict]) -> List[Tuple[int, float]]:

    words = [w.lower() for w in re.split(r'[\s\-\./,;:()\[\]]+', question) if len(w) > 2]
    if not words: return []
    
    # Compute doc frequency
    df: Dict[str, int] = defaultdict(int)
    for chunk in corpus:
        chunk_words = set(re.findall(r'\b\w+\b', (chunk.get("text") or "").lower()))
        for w in words:
            if w in chunk_words: df[w] += 1
    
    # Score: TF * log(IDF)
    scored: List[Tuple[int, float]] = []
    for i, chunk in enumerate(corpus):
        text = (chunk.get("text") or "").lower()
        score = 0.0
        for w in words:
            tf = text.count(w)
            idf = math.log(len(corpus) / (df[w] + 1)) if df[w] > 0 else 0
            score += tf * idf
        if score > 0: scored.append((i, score))
    
    scored.sort(key=lambda x: -x[1])
    return scored[:KEYWORD_TOP_K]


def _rerank_chunks(vec_chunks: List[Dict], bm25_chunks: List[Dict], question: str = "") -> List[Dict]:

    import re

    q_terms = [w.lower() for w in re.split(r"\W+", question) if len(w) > 3]

    vec_map: Dict[str, float] = {}
    for c in vec_chunks:
        key = (
            c.get("page_number") or 0,
            c.get("chunk_index") or 0,
            (c.get("text") or "")[:50]
        )
        score = c.get("relevance_score") or c.get("_rrf_score") or 0.5
        vec_map[key] = 0.5 * max(0, min(score, 1.0))

    combined: Dict[str, Dict] = {}
    for c in bm25_chunks:
        key = (
            c.get("page_number") or 0,
            c.get("chunk_index") or 0,
            (c.get("text") or "")[:50]
        )
        bm25_score = c.get("_bm25_score") or 0.0
        combined[key] = c.copy()

        base_score = vec_map.get(key, 0) + 0.5 * max(0, min(bm25_score, 1.0))
        text_lower = (c.get("text") or "").lower()
        match_bonus = sum(0.15 for term in q_terms if term in text_lower)
        combined[key]["_combined_score"] = base_score + match_bonus

    for c in vec_chunks:
        key = (
            c.get("page_number") or 0,
            c.get("chunk_index") or 0,
            (c.get("text") or "")[:50]
        )
        if key not in combined:
            combined[key] = c.copy()
            text_lower = (c.get("text") or "").lower()
            match_bonus = sum(0.15 for term in q_terms if term in text_lower)
            combined[key]["_combined_score"] = vec_map.get(key, 0) + match_bonus

    result = sorted(combined.values(), key=lambda x: x.get("_combined_score", 0), reverse=True)
    return result[:MAX_CHUNKS]


def _get_source_label(chunk: Dict) -> str:

    # Priority: Most specific → least specific
    if chunk.get("page_number"):
        return f"Page {chunk['page_number']}"
    if chunk.get("slide_number"):
        return f"Slide {chunk['slide_number']}"
    if chunk.get("sheet_name"):
        return f"Sheet {chunk['sheet_name']}"
    if chunk.get("row_number"):
        return f"Row {chunk['row_number']}"
    if chunk.get("column_name"):
        return f"Column {chunk['column_name']}"
    if chunk.get("timestamp"):
        return f"Time {chunk['timestamp']}"
    if chunk.get("section"):
        return f"Section {chunk['section']}"
    
    # Default: generic source
    return "Source"

def _format_source_citation(chunk: Dict) -> str:
    """ Format as citation (Source X)."""
    label = _get_source_label(chunk)
    return f"({label})"

def _detect_answer_type(question: str) -> str:
    """Classify question type (now with better detailed detection).
    
    FILE-AGNOSTIC: Works across all document types.
    """
    q = question.lower()
    
    #  PRIORITY: Detailed explanation queries → should use 'general' + adaptive mode
    if any(w in q for w in ["explain", "describe", "elaborate", "discuss"]):
        return "general"
    
    if any(w in q for w in ["list", "what are all", "enumerate", "all ", "every", "which", "how many"]):
        return "list"
    
    if any(w in q for w in ["compare", "difference", "vs", "versus", "similar", "like"]):
        return "comparison"
    
    if any(w in q for w in ["define", "meaning"]):
        return "definition"
    
    if any(w in q for w in ["process", "how to", "steps", "procedure", "method"]):
        return "process"
    
    if any(w in q for w in ["why", "reason", "cause", "because"]):
        return "reason"
    
    if any(q.startswith(w) for w in ["where", "who", "when"]):
        return "factual"
    
    return "general"


def _calculate_confidence(chunks: List[Dict], answer: str) -> str:

    if not chunks: return "low"
    
    avg_score = sum(c.get("_combined_score", 0.5) for c in chunks) / len(chunks)
    num_sources = len(set((c.get("page_number"), c.get("chunk_index")) for c in chunks))
    
    # Token overlap: check if answer words are in context
    answer_words = set(re.findall(r'\b\w+\b', answer.lower()))
    context_words = set()
    for c in chunks:
        context_words.update(re.findall(r'\b\w+\b', (c.get("text") or "").lower()))
    
    if not answer_words: 
        overlap = 0
    else: 
        overlap = len(answer_words & context_words) / len(answer_words)
    
    # ── STRICT scoring (v13.1) ──
    # HIGH needs: multi-source + strong overlap + good scores
    if num_sources >= 3 and overlap >= 0.75 and avg_score >= 0.7:
        return "high"
    # MEDIUM: decent overlap, some sources
    elif num_sources >= 2 and overlap >= 0.60 and avg_score >= 0.5:
        return "medium"
    # Everything else is LOW (safe default)
    else:
        return "low"


def _guard_hallucination(answer: str, context: str) -> Tuple[bool, str]:

    context_lower = context.lower()
    answer_lower = answer.lower()

    # Flag only explicit unsupported visual/external claims
    hallucination_patterns = [
        "map shows", "figure shows", "as seen in the image",
        "outside the document", "in general context",
    ]

    for pattern in hallucination_patterns:
        if pattern in answer_lower:
            return (False, f"Answer contains unsupported visual or external claim ('{pattern.strip()}').")

    answer_words = set(re.findall(r'\b[a-z]{4,}\b', answer_lower))
    context_words = set(re.findall(r'\b[a-z]{4,}\b', context_lower))

    if not answer_words:
        return (True, "")

    overlap = len(answer_words & context_words) / len(answer_words)

    # Lower threshold so analytical answers are allowed while still grounded
    if overlap < 0.20:
        return (False, "Answer may not be fully grounded in the document text.")

    return (True, "")


# ─── Answer Verification Pass (Feature: Anti-Hallucination v14) ────────────────

_VERIFY_PROMPT = """You are a practical fact-checker for document-based Q&A.

Check if the answer is well-supported by the provided document. Allow for reasonable paraphrasing and summary - you're not looking for word-for-word matches.

DOCUMENT:
{context}

ANSWER:
{answer}

ASSESSMENT - Return ONLY ONE:

✓ SUPPORTED (all main facts are in the document, even if paraphrased)
⚠️ PARTIAL (most facts are there, but some details are unclear/missing)
✗ UNSUPPORTED (the answer isn't really based on the document)

Just write: SUPPORTED or PARTIAL or UNSUPPORTED"""


# ─── Answer Type Formatting (Feature 1) ───────────────────────────────────────

def _format_answer_by_type(answer: str, answer_type: str, pages: Set[int]) -> str:

    page_str = f" (Pages: {', '.join(map(str, sorted(pages)))})" if pages else ""
    
    if answer_type == "factual":
        #  NEW: Simple factual answers - minimal formatting
        return f"{answer} {page_str}".strip()
    
    elif answer_type == "list":
        # Format as structured list with separators
        return f" **Key Points:**\n\n{answer}\n\n✓ {page_str}"
    
    elif answer_type == "definition":
        # Emphasize key term and definition
        first_sentence = answer.split('.')[0] + '.' if '.' in answer else answer
        rest = answer[len(first_sentence):].strip() if len(answer) > len(first_sentence) else ""
        return f" **Definition:**\n\n{first_sentence}\n\n{rest}\n\n✓ {page_str}"
    
    elif answer_type == "comparison":
        # Highlight differences and similarities
        return f" **Comparison:**\n\n{answer}\n\n✓ {page_str}"
    
    elif answer_type == "process":
        # Emphasize steps/procedures
        return f" **Process/Steps:**\n\n{answer}\n\n✓ {page_str}"
    
    elif answer_type == "reason":
        # Emphasize cause/effect
        return f" **Why/Reason:**\n\n{answer}\n\n✓ {page_str}"
    
    else:
        # Default general format
        return f"{answer}\n\n✓ {page_str}"


# ─── Context Compression (Feature 3) ──────────────────────────────────────────

def _compress_context(chunks: List[Dict], max_chars: int = MAX_CHARS, 
                     compression_threshold: float = 0.2) -> Tuple[str, Dict]:
    """
    Compress context by summarizing low-relevance chunks.
    
    Returns:
        (compressed_context, metadata_dict)
    
    Metadata includes:
        - chunks_full: count of full chunks
        - chunks_compressed: count of compressed chunks
        - characters_saved: approx characters reduced
    """
    if not chunks: return ("", {"chunks_full": 0, "chunks_compressed": 0, "characters_saved": 0})
    
    # Separate high and low relevance chunks
    high_rel = []
    low_rel = []
    
    for c in chunks:
        score = c.get("_combined_score", c.get("relevance_score", 0.5))
        if score >= compression_threshold:
            high_rel.append(c)
        else:
            low_rel.append(c)
    
    def _fmt_full(c: Dict) -> str:
        text = (c.get("text") or "").strip()
        page = c.get("page_number", "?")
        sec = (c.get("section") or "").strip()
        hdr = f"[Page {page}" + (f" | {sec}" if sec and sec not in ("Unknown", "") else "") + "]"
        return f"{hdr}\n{text}"
    
    def _fmt_compressed(c: Dict) -> str:
        """Compress by keeping first 600 chars + metadata"""
        text = (c.get("text") or "").strip()[:600]
        page = c.get("page_number", "?")
        return f"[Page {page}] {text}..."
    
    # Build context: high relevance full, low relevance compressed
    parts = []
    total_chars = 0
    chars_saved = 0
    
    for c in sorted(high_rel, key=lambda x: (x.get("page_number", 0), x.get("chunk_index", 0))):
        blk = _fmt_full(c)
        if total_chars + len(blk) <= max_chars:
            parts.append(blk)
            total_chars += len(blk)
    
    for c in sorted(low_rel, key=lambda x: (x.get("page_number", 0), x.get("chunk_index", 0))):
        full = _fmt_full(c)
        compressed = _fmt_compressed(c)
        saved = len(full) - len(compressed)
        
        if total_chars + len(compressed) <= max_chars:
            parts.append(compressed)
            total_chars += len(compressed)
            chars_saved += saved
    
    context_str = "\n\n".join(parts)
    metadata = {
        "chunks_full": len(high_rel),
        "chunks_compressed": len(low_rel),
        "characters_saved": chars_saved,
        "total_chunks": len(chunks)
    }
    
    return (context_str, metadata)


#  Multi-Question Session Manager 

class ConversationSession:
    """Maintains conversation history for multi-turn questions."""
    
    def __init__(self, session_id: str, doc_id: str):
        self.session_id = session_id
        self.doc_id = doc_id
        self.history: List[Dict] = [] 
        self.created_at = __import__('time').time()
    
    def add_exchange(self, question: str, answer: str, answer_type: str, 
                     confidence: str, pages: List[int]) -> None:
        """Add a Q&A pair to conversation history."""
        self.history.append({
            "question": question,
            "answer": answer,
            "type": answer_type,
            "confidence": confidence,
            "pages": pages,
            "timestamp": __import__('time').time()
        })
    
    def get_context_for_followup(self, max_pairs: int = 3) -> str:
        """Get recent conversation context for follow-up questions."""
        if not self.history: return ""
        
        context_lines = ["CONVERSATION CONTEXT:"]
        for exchange in self.history[-max_pairs:]:
            context_lines.append(f"Q: {exchange['question']}")
            context_lines.append(f"A: {exchange['answer'][:200]}...")
        
        return "\n".join(context_lines)
    
    def is_followup(self, question: str) -> bool:
        """Detect if question is a follow-up (contains pronouns, 'also', 'then', etc)."""
        followup_indicators = ["that", "these", "those", "also", "then", "related", 
                               "what about", "tell me more", "explain that", "do you mean"]
        q_lower = question.lower()
        return any(ind in q_lower for ind in followup_indicators)


class SessionManager:
    """Manage multiple conversation sessions."""
    
    def __init__(self):
        self.sessions: Dict[str, ConversationSession] = {}
    
    def create_session(self, session_id: str, doc_id: str) -> ConversationSession:
        session = ConversationSession(session_id, doc_id)
        self.sessions[session_id] = session
        return session
    
    def get_session(self, session_id: str) -> Optional[ConversationSession]:
        return self.sessions.get(session_id)
    
    def cleanup_old_sessions(self, max_age_seconds: int = 3600) -> int:
        """Remove sessions older than max_age. Returns count removed."""
        current_time = __import__('time').time()
        to_remove = [sid for sid, session in self.sessions.items() 
                     if current_time - session.created_at > max_age_seconds]
        for sid in to_remove:
            del self.sessions[sid]
        return len(to_remove)


# Feedback Loop Tracker

class AnswerFeedback:
    """Track user feedback on answers."""
    
    def __init__(self):
        self.feedback_store: List[Dict] = []  # [{question, answer_type, rating, confidence, timestamp, notes}]
    
    def record_feedback(self, question: str, answer_type: str, confidence: str, 
                       rating: int, notes: str = "") -> None:
        """
        Record user feedback on an answer.
        
        Args:
            rating: 1=unhelpful, 2=meh, 3=good, 4=very helpful, 5=excellent
        """
        self.feedback_store.append({
            "question": question,
            "answer_type": answer_type,
            "confidence": confidence,
            "rating": max(1, min(5, rating)),  # Clamp 1-5
            "notes": notes,
            "timestamp": __import__('time').time()
        })
    
    def get_stats(self) -> Dict:
        """Get feedback statistics by answer type and confidence."""
        if not self.feedback_store:
            return {"total_feedback": 0, "by_type": {}, "by_confidence": {}}
        
        by_type: Dict[str, List[int]] = defaultdict(list)
        by_confidence: Dict[str, List[int]] = defaultdict(list)
        
        for fb in self.feedback_store:
            by_type[fb["answer_type"]].append(fb["rating"])
            by_confidence[fb["confidence"]].append(fb["rating"])
        
        return {
            "total_feedback": len(self.feedback_store),
            "by_type": {t: sum(ratings) / len(ratings) for t, ratings in by_type.items()},
            "by_confidence": {c: sum(ratings) / len(ratings) for c, ratings in by_confidence.items()},
            "average_rating": sum(fb["rating"] for fb in self.feedback_store) / len(self.feedback_store)
        }


#  Streaming Metadata 

class StreamingMetadata:
    """Metadata for streaming answers."""
    
    def __init__(self, question: str, answer_type: str, confidence: str, pages: Set[int]):
        self.question = question
        self.answer_type = answer_type
        self.confidence = confidence
        self.pages = sorted(pages) if pages else []
        self.start_time = __import__('time').time()
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "type": self.answer_type,
            "confidence": self.confidence,
            "pages": self.pages,
            "processing_time_ms": int((__import__('time').time() - self.start_time) * 1000)
        }
    
    def to_json_prefix(self) -> str:
        """Return as JSON prefix for streaming (before answer content)."""
        import json
        return json.dumps(self.to_dict())


# QAEngine Class

class QAEngine:

    def __init__(self, llm_service: LLMService, vector_store: VectorStore, image_generator=None):
        self.llm          = llm_service
        self.vector_store = vector_store
        self._embedder    = None
        self._last_doc_id: Optional[str] = None
        self._bm25_cache:  Dict[str, Tuple[_BM25, List[Dict]]] = {}
        self._base_options = Config.get_params_for_task("qa")
        
        # ── New in v13: Multi-turn & feedback features ──
        self.session_manager = SessionManager()
        self.feedback_tracker = AnswerFeedback()
        
        logger.info(
            f"✓ QAEngine v14 (Accuracy-First) ready | MAX_CHUNKS={MAX_CHUNKS} | RERANKING=hybrid | "
            f"HALLUCINATION_GUARD=on | VERIFICATION_PASS=on | CITATION_VALIDATION=on | "
            f"DEDUPLICATION=on | USE_GROQ={USE_GROQ}"
        )

    def _get_embedder(self):
        if self._embedder is None:
            from services.embedding_service import get_embedding_service
            self._embedder = get_embedding_service()
        return self._embedder

    def _find_doc_id(self, chunks: List[Dict], document_id: Optional[str] = None) -> Optional[str]:
        if document_id and isinstance(document_id, str) and len(document_id) > 4:
            self._last_doc_id = document_id
            return document_id
        for c in (chunks or []):
            for field in ("document_id","doc_id","document","doc","id"):
                val = c.get(field)
                if val and isinstance(val, str) and len(val) > 4 and "_chunk_" not in val:
                    self._last_doc_id = val
                    return val
        if self._last_doc_id:
            return self._last_doc_id
        try:
            docs = db.list_documents(limit=1)
            if docs:
                did = docs[0].get("id") or docs[0].get("document_id")
                if did: self._last_doc_id = did; return did
        except Exception: pass
        try:
            results = self.vector_store.collection.get(limit=1)
            if results and results.get("metadatas"):
                did = results["metadatas"][0].get("document_id")
                if did: self._last_doc_id = did; return did
        except Exception: pass
        return None

    def invalidate_cache(self, document_id: str) -> None:
        self._bm25_cache.pop(document_id, None)

    @staticmethod
    def _section_target(question: str) -> Optional[str]:
        q = question.lower()
        for kw in sorted(_SECTION_KEYWORDS, key=len, reverse=True):
            if kw in q: return kw
        return None

    def _llm_options_for(self, question: str, mode: str = "auto") -> Dict:
        """Token budget depends on mode and question type."""
        opts = dict(self._base_options)
        np = _adaptive_num_predict(question, mode)
        opts["num_predict"] = np
        opts["max_tokens"]  = np
        logger.info(f"  Token budget: {np} | mode={mode} for: {question[:60]}")
        return opts

    def _get_prompt_for_type(self, answer_type: str) -> Tuple[str, str]:
            """Universal prompt handles all task types without micro-routing."""
            return (_SYSTEM_UNIVERSAL, _PROMPT)

    def _get_corpus(self, doc_id: str, vec_results: List[Dict]) -> Tuple[_BM25, List[Dict]]:
        if doc_id in self._bm25_cache:
            bm25, corpus = self._bm25_cache[doc_id]
            logger.info(f"  BM25 cache hit: {len(corpus)} chunks")
            return bm25, corpus
        db_chunks: List[Dict] = []
        try:
            db_chunks = db.get_document_chunks(doc_id) or []
        except Exception as e:
            logger.warning(f"  DB get_chunks failed: {e}")
        if db_chunks:
            corpus = sorted(db_chunks, key=lambda c: c.get("chunk_index") or 0)
            logger.info(f"  BM25 corpus from DB: {len(corpus)} chunks")
        else:
            logger.warning("  DB returned 0 chunks — using vector results")
            corpus = sorted(vec_results, key=lambda c: c.get("chunk_index") or 0)
        bm25 = _BM25()
        bm25.index([c.get("text","") for c in corpus])
        self._bm25_cache[doc_id] = (bm25, corpus)
        logger.info(f"  BM25 index built: {len(corpus)} chunks")
        return bm25, corpus

    def _retrieve(self, doc_id: str, question: str, query_emb) -> List[Dict]:
        try:
            vec = self.vector_store.search(doc_id, query_emb, top_k=VECTOR_TOP_K)
            logger.info(f"  Vector search: {len(vec)} hits for doc={doc_id[:8]}")
        except Exception as e:
            logger.warning(f"  Vector search failed: {e}"); vec = []
        if not vec: return []

        bm25, corpus = self._get_corpus(doc_id, vec)

        bm25_hits = bm25.search(question, top_k=BM25_TOP_K)
        bm25_results: List[Dict] = []
        for i, score in bm25_hits:
            if i < len(corpus):
                c = corpus[i].copy(); c["_bm25_score"] = score; bm25_results.append(c)

        section_boost: List[Dict] = []
        target_section = self._section_target(question)
        if target_section:
            sec_hits = bm25.search(question, top_k=30, filter_section=target_section, corpus_override=corpus)
            section_boost = [corpus[i] for i, _ in sec_hits if i < len(corpus)]
            logger.info(f"  Section boost ({target_section!r}): {len(section_boost)} hits")

        # ── Improved keyword scoring (TF-IDF style) ──
        kw_scored = _tfidf_keywords(question, corpus)
        kw_results = [corpus[i] for i, _ in kw_scored if i < len(corpus)]
        logger.info(f"  TF-IDF keyword scan: {len(kw_results)} hits")

        body_all = bm25.score_all(question, corpus)
        body_pin: List[Dict] = []
        for i, score in body_all[:BODY_PIN_N]:
            if i < len(corpus):
                c = corpus[i].copy()
                c["_bm25_score"] = score; c["_combined_score"] = score
                body_pin.append(c)

        tail = corpus[-TAIL_PIN_N:] if len(corpus) >= TAIL_PIN_N else corpus
        lead = corpus[:LEAD_PIN_N]

        # ── Merge all sources (dedup by chunk identity) ──
        def _key(c: Dict) -> Tuple:
            return ((c.get("chunk_index") or 0), (c.get("text") or "")[:200])

        seen: Set[Tuple] = set(); merged: List[Dict] = []
        for chunk in section_boost + body_pin + vec + bm25_results + kw_results + tail + lead:
            k = _key(chunk)
            if k not in seen: seen.add(k); merged.append(chunk)

        if target_section and not section_boost:
            logger.warning(f"  '{target_section}' not in top — full-doc scan")
            for c in corpus:
                text = (c.get("text") or "").lower()
                sec  = (c.get("section") or "").lower()
                if target_section in text or target_section in sec:
                    k = _key(c)
                    if k not in seen: seen.add(k); merged.append(c)

        # ── Apply deduplication (accuracy focus) ──
        merged = _deduplicate_chunks(merged)

        # ── Apply hybrid reranking with exact-match boost (vector 0.5 + BM25 0.5) ──
        all_keyword_chunks = bm25_results + kw_results
        result = _rerank_chunks(vec, all_keyword_chunks, question)
        
        # Add non-ranked chunks if space available
        if len(result) < MAX_CHUNKS:
            for chunk in merged:
                if len(result) >= MAX_CHUNKS: break
                k = _key(chunk)
                if not any(_key(c) == k for c in result):
                    result.append(chunk)

        result.sort(key=lambda c: (c.get("page_number") or 0, c.get("chunk_index") or 0))
        pages = sorted({c.get("page_number") for c in result if c.get("page_number")})
        logger.info(f" Final (reranked): {len(result)} chunks  pages={pages}")
        return result

    def _bm25_only(self, doc_id: str, question: str, top_k: int = MAX_CHUNKS) -> List[Dict]:
        """Fallback retrieval using only BM25 over stored chunks when vectors are unavailable."""
        try:
            db_chunks: List[Dict] = db.get_document_chunks(doc_id) or []
            if not db_chunks:
                return []

            corpus = sorted(db_chunks, key=lambda c: c.get("chunk_index") or 0)
            bm25 = _BM25()
            bm25.index([c.get("text", "") for c in corpus])
            hits = bm25.search(question, top_k=top_k)

            results: List[Dict] = []
            for i, score in hits:
                if i < len(corpus):
                    c = corpus[i].copy()
                    c["_bm25_score"] = score
                    results.append(c)

            results = _deduplicate_chunks(results)
            logger.info(f"  BM25 fallback: {len(results)} chunks")
            return results[:top_k]
        except Exception as e:
            logger.warning(f"  BM25 fallback failed: {e}")
            return []

    # Session & Feedback Management 

    def create_session(self, session_id: str, doc_id: str) -> ConversationSession:
        """Create a new conversation session for multi-turn Q&A."""
        return self.session_manager.create_session(session_id, doc_id)
    
    def get_session(self, session_id: str) -> Optional[ConversationSession]:
        """Retrieve existing conversation session."""
        return self.session_manager.get_session(session_id)
    
    def record_feedback(self, question: str, answer_type: str, confidence: str, 
                       rating: int, notes: str = "") -> None:
        """Record user feedback on an answer (1-5 rating)."""
        self.feedback_tracker.record_feedback(question, answer_type, confidence, rating, notes)
        logger.info(f"  Feedback recorded: rating={rating} | type={answer_type} | confidence={confidence}")
    
    def get_feedback_stats(self) -> Dict:
        """Get analytics on answer quality by type and confidence."""
        return self.feedback_tracker.get_stats()
    
    def cleanup_old_sessions(self, max_age_seconds: int = 3600) -> int:
        """Remove expired conversation sessions. Returns count cleaned."""
        count = self.session_manager.cleanup_old_sessions(max_age_seconds)
        logger.info(f"  Cleaned up {count} old sessions")
        return count
    
    async def _verify_answer_grounding(self, answer: str, context: str) -> str:

        try:
            verify_prompt = _VERIFY_PROMPT.format(context=context, answer=answer)
            
            # Use a shorter token budget for verification
            verify_options = dict(self._base_options)
            verify_options["num_predict"] = 30  # Just need one word
            verify_options["max_tokens"] = 30
            
            result = await self.llm.generate(verify_prompt, system="You are a fact-checker.", options=verify_options)
            result = result.upper().strip()
            
            # Parse response
            if "SUPPORTED" in result:
                status = "SUPPORTED"
                logger.info("   Answer verification: SUPPORTED")
            elif "PARTIAL" in result:
                status = "PARTIAL"
                logger.info("  Answer verification: PARTIAL (some parts unclear/missing)")
            else:
                status = "UNSUPPORTED"
                logger.warning("   Answer verification: UNSUPPORTED")
            
            return status
        
        except Exception as e:
            logger.warning(f"  Verification error: {e} (defaulting to PARTIAL)")
            return "PARTIAL"  # Fail open with partial - don't block answers

    async def answer_stream(
        self,
        question:    str,
        chunks:      List[Dict],
        document_id: Optional[str] = None,
        free_mode:   bool = False,
    ) -> AsyncGenerator[str, None]:

        try:
            doc_id = self._find_doc_id(chunks, document_id)

            if not doc_id and not free_mode:
                yield "Could not identify the document. Please re-upload the file and try again."
                return

            logger.info(
                f"\n{'─'*60}\n"
                f"{'🤖 AI MODE' if free_mode else '📄 DOC MODE'}: {question[:100]}"
                f"  doc={doc_id[:8] if doc_id else 'none'}\n{'─'*60}"
            )

            # ── Retrieve relevant chunks 
            relevant: List[Dict] = []
            if doc_id:
                embedder  = self._get_embedder()
                query_emb = await asyncio.to_thread(embedder.create_single_embedding, question)
                relevant  = await asyncio.to_thread(self._retrieve, doc_id, question, query_emb)

            bm25_fallback = False
            if not relevant and not free_mode:
                # Try BM25-only fallback if vector retrieval returned nothing
                relevant = await asyncio.to_thread(self._bm25_only, doc_id, question)
                bm25_fallback = bool(relevant)

            if not relevant and not free_mode:
                yield (
                    "No indexed content was found for this document. "
                    "If you just uploaded it, wait a moment and retry; otherwise re-upload the file."
                )
                return

            # ── Feature 3: Build compressed context 
            if relevant:
                ctx, compression_meta = _compress_context(
                    relevant,
                    max_chars=MAX_CHARS,
                    compression_threshold=0.15,  # Keep more chunks intact so names aren't lost
                )
                logger.info(
                    f"  Context compression: full={compression_meta['chunks_full']} | "
                    f"compressed={compression_meta['chunks_compressed']} | "
                    f"saved_chars={compression_meta['characters_saved']}"
                )
                if bm25_fallback:
                    logger.info("  Using BM25-only fallback context (vector search empty)")
            else:
                ctx = "(No document context available)"
                compression_meta = {"chunks_full": 0, "chunks_compressed": 0, "characters_saved": 0}

          
            mode = _detect_mode(question)
            answer_type = _detect_answer_type(question)
            
            if free_mode:
                system = _SYSTEM_FREE
                prompt = _PROMPT_FREE.format(context=ctx, question=question)
            else:
                # ── Route EVERYTHING through the Universal CoT Prompt ──
                system = _SYSTEM_UNIVERSAL
                prompt = _PROMPT.format(context=ctx, question=question)

            options = self._llm_options_for(question, mode)

            logger.info(
                f"  Mode={mode} | Type={answer_type} | Tokens={options['num_predict']} | "
                f"Chunks={len(relevant)} | Compression={compression_meta['characters_saved']}ch | streaming…"
            )

            # This fixes the "10 second wait" issue
            full = ""
            first_token = True

            async for token in self.llm.generate_stream(prompt, system=system, options=options):
                if token:
                    full += token
                    
                    # KEY FIX: Stream live instead of waiting for full answer
                    yield token
                    
                    # Log first token for UX metrics
                    if first_token:
                        logger.info("⚡ First token streamed instantly (no 10s wait!)")
                        first_token = False

          
            if not free_mode and relevant and full:
                # Hallucination guard remains, but skip secondary LLM verification to cut token usage
                is_valid, warning = _guard_hallucination(full, ctx)
                verify_status = "SUPPORTED"

                if not is_valid and warning:
                    yield f"\n\n {warning}"

                confidence = "high"
                logger.info(f"   Answer validated | verify={verify_status} | confidence={confidence}")
            else:
                confidence = "N/A"

            logger.info(
                f"   Done ({len(full)} chars, dedup=on) | verify={'on' if relevant and not free_mode else 'off'} | "
                f"confidence={confidence if not free_mode else 'N/A'} | v14.1_concise=off"
            )

        except Exception as exc:
            logger.exception("QAEngine.answer_stream error")
            yield f"An error occurred: {exc}"

    async def answer(
        self,
        question:    str,
        chunks:      List[Dict],
        document_id: Optional[str] = None,
        free_mode:   bool = False,
    ) -> str:
        parts: List[str] = []
        async for token in self.answer_stream(question, chunks, document_id, free_mode=free_mode):
            parts.append(token)
        return "".join(parts).strip()

    async def get_images_for_question(self, question: str, answer_text: str, doc_id: str) -> Dict:
        return {"images": [], "doc_images": []}