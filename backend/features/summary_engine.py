import asyncio
import logging
import re
import time
from typing import AsyncGenerator, Dict, List, Optional

from services.llm_service import LLMService, USE_GROQ
from core.config import Config
from utils.topic_extraction import extract_topic, filter_text_for_topic 

logger = logging.getLogger(__name__)


# Text pre-processor

def _clean_pdf_text(text: str) -> str:
    lines   = text.split('\n')
    cleaned = []
    for line in lines:
        stripped = line.strip()
        if re.match(r'^\d{1,3}$', stripped):
            continue
        if re.match(r'^Reprint\s+\d{4}[-–]\d{2,4}', stripped, re.I):
            continue
        if stripped in ('First Flight', 'Glimpses of India', 'First Fl ight'):
            continue
        cleaned.append(line)
    return '\n'.join(cleaned)


def _smart_sample(text: str, target_chars: int) -> str:

    total = len(text)
    if total <= target_chars:
        return text

    head_size = target_chars // 4
    tail_size = target_chars // 4
    mid_size  = target_chars - head_size - tail_size

    head = text[:head_size]
    tail = text[-tail_size:]

    mid_start = int(total * 0.15)
    mid_end   = int(total * 0.85)
    mid_text  = text[mid_start:mid_end]

    mid_step     = max(1, len(mid_text) // 3)
    mid_chunk_sz = mid_size // 3

    middle = (
        mid_text[:mid_chunk_sz]
        + "\n…\n"
        + mid_text[mid_step: mid_step + mid_chunk_sz]
        + "\n…\n"
        + mid_text[2 * mid_step: 2 * mid_step + mid_chunk_sz]
    )

    sampled = (
        head
        + "\n\n[— MIDDLE SECTIONS —]\n\n"
        + middle
        + "\n\n[— CONCLUSION SECTION —]\n\n"
        + tail
    )
    logger.info(
        f"  Smart sample: {len(sampled):,} chars from {total:,} "
        f"(head={head_size}, mid={mid_size}, tail={tail_size})"
    )
    return sampled


def _extract_topic_chunks(text: str, topic: str, target_chars: int) -> str:

    if not topic or topic.lower() == "summary":
        return _smart_sample(text, target_chars)
    
    # Use universal filtering with weighted phrase matching
    filtered = filter_text_for_topic(text, topic, min_filtered=100, max_context=target_chars)
    return filtered if len(filtered.strip()) > 100 else _smart_sample(text, target_chars)

    if not selected:
        return _smart_sample(text, target_chars)

    selected.sort(key=lambda x: x[0])   # Restore reading order
    result = "\n\n".join(p for _, p in selected)

    logger.info(
        f"  Topic extract '{topic}': {len(selected)} paragraphs, "
        f"{len(result):,} chars from {len(text):,}"
    )
    return result


# Token budget 
_GROQ_TARGET_CHARS   = 12_000
_OLLAMA_TARGET_CHARS = 18_000
SUMMARY_TARGET_CHARS = _GROQ_TARGET_CHARS if USE_GROQ else _OLLAMA_TARGET_CHARS


#  Prompts 

# Full document summary — ChatGPT/Gemini style
FULL_SUMMARY_PROMPT = """\
You are a brilliant analyst. Read the document excerpts below and write a \
clear, insightful summary — the kind you'd get from ChatGPT or Gemini.

DOCUMENT EXCERPTS (sampled from beginning, middle, and end):
{content}

---
Write a summary following this structure. Use natural, readable prose. \
Be specific — include names, numbers, dates, and facts exactly as they appear.

## Overview
Write 3–5 sentences explaining what this document is about, who it's for, \
and what it covers. Be direct and informative.

## Key Points
List the most important ideas, findings, or arguments. Each point should be \
a complete, informative sentence — not a vague label. Aim for 5–8 points.

## Details & Evidence
Highlight the most interesting specific details: statistics, examples, \
case studies, data, quotes, or technical specifics. This is where you show \
depth — don't skip numbers or concrete facts.

## Takeaways
2–4 sentences on the most important conclusions or implications. \
What should the reader remember or do after reading this?

RULES:
- Write in your own words — explain and synthesise, don't copy-paste
- Include ALL real numbers, percentages, dates, and names exactly
- Skip sections that have no relevant data (don't write "N/A" or "not mentioned")
- Page numbers (1, 2, 3…) are NOT findings
- If this is a presentation, textbook, report, spreadsheet, or image — \
  adapt your language accordingly
- Be concise but complete. Aim for quality over length.

SUMMARY:"""


# Topic-specific summary — focused and deep
TOPIC_SUMMARY_PROMPT = """\
You are a brilliant analyst. A user wants a focused summary of one specific topic \
from a document. Read the relevant excerpts and write a clear, thorough summary \
of that topic — like ChatGPT would.

TOPIC REQUESTED: {topic}

RELEVANT DOCUMENT EXCERPTS:
{content}

---
Write a focused summary of "{topic}" from this document.

## What the Document Says About {topic}
Write 3–5 sentences giving a clear, direct overview of what the document \
covers about this topic.

## Key Information
List all important facts, findings, arguments, or data about "{topic}" \
found in the document. Each bullet should be a complete, specific sentence.

## Supporting Details
Include specific examples, numbers, case studies, methods, or evidence \
related to "{topic}". Be precise — include exact figures and names.

## Summary
2–3 sentences synthesising the document's overall position or coverage \
of "{topic}".

RULES:
- Only use information from the provided excerpts
- Include ALL specific numbers, dates, names, and facts exactly
- If the topic is barely mentioned, say so honestly and summarise what IS there
- Write naturally, like a knowledgeable assistant explaining to a curious person
- Do NOT invent facts or speculate beyond what the document says

SUMMARY:"""


# Map-reduce prompts (Ollama only)
EXTRACT_PROMPT = """\
Extract ALL important information from this document section as clear bullet points.

RULES:
- Include every fact, finding, statistic, name, date, and conclusion
- Each bullet = one clear, specific fact (under 30 words)
- Write facts directly — no "the document says" framing
- Include exact numbers, percentages, and measurements
- IGNORE page numbers, exercise questions, running headers/footers

SECTION:
{content}

EXTRACTED FACTS:"""


SYNTHESIS_PROMPT = """\
You are a brilliant analyst. Using the extracted facts below, write a \
clear, complete summary — the kind ChatGPT or Gemini would produce.

EXTRACTED FACTS:
{facts}

---
Write a summary following this structure:

## Overview
3–5 sentences: what is this document, what does it cover, who is it for?

## Key Points
The 5–8 most important ideas or findings — each as a full, informative sentence.

## Details & Evidence
Specific data, statistics, examples, and notable facts. Include all real numbers \
and names exactly as they appear.

## Takeaways
2–3 sentences on the most important conclusions or implications.

RULES:
- Write in your own words — synthesise and explain clearly
- Include ALL real numbers and facts exactly
- Be specific and direct, not vague
- Skip empty sections

SUMMARY:"""


# Topic map-reduce synthesis
TOPIC_SYNTHESIS_PROMPT = """\
You are a brilliant analyst. Write a focused summary about "{topic}" \
using the extracted facts below.

EXTRACTED FACTS:
{facts}

---
Write a focused summary of "{topic}" as it appears in the document:

## What the Document Says About {topic}
3–5 sentence overview.

## Key Information
All important facts about "{topic}" — each as a complete, specific sentence.

## Supporting Details
Specific examples, numbers, evidence, and context related to "{topic}".

## Summary
2–3 sentences synthesising the coverage of "{topic}".

RULES:
- Only use the provided facts
- Include all specific numbers, names, and dates exactly
- Write naturally and clearly

SUMMARY:"""


# Engine 

class SummaryEngine:

    def __init__(self, llm_service: LLMService, image_generator=None):
        self.llm       = llm_service
        self.image_gen = image_generator
        self.params    = Config.get_params_for_task('summary')
        self.params['num_predict'] = self.params.get('num_predict', 900)
        logger.info(
            f"✓ Summary Engine ready — "
            f"num_ctx={self.params.get('num_ctx')} | "
            f"num_predict={self.params.get('num_predict')} | "
            f"target_chars={SUMMARY_TARGET_CHARS} | "
            f"USE_GROQ={USE_GROQ}"
        )

    async def generate(
        self,
        text: str,
        summary_type: str = "full",
        length_pages: int = 3,
        document_id: Optional[str] = None,
        include_images: bool = True,
        topic: Optional[str] = None,        
    ) -> Dict:
        t0 = time.time()
        try:
            doc_figures = []
            if document_id and self.image_gen and include_images:
                try:
                    doc_figures = await self.image_gen.get_document_figures(document_id)
                except Exception:
                    pass

            clean_text = _clean_pdf_text(text)
            topic_str  = topic.strip() if topic and topic.strip() else None

            logger.info(
                f"Summarising {len(text):,} chars → {len(clean_text):,} cleaned | "
                f"topic='{topic_str}' | USE_GROQ={USE_GROQ}"
            )

            if USE_GROQ:
                logger.info("→ Single-pass [Groq]")
                final_summary = await self._single_pass(clean_text, topic=topic_str)
            elif len(clean_text) <= 50_000:
                logger.info("→ Single-pass [Ollama]")
                final_summary = await self._single_pass(clean_text, topic=topic_str)
            else:
                logger.info("→ Map-reduce [Ollama]")
                final_summary = await self._map_reduce(clean_text, topic=topic_str)

            if not final_summary or not final_summary.strip():
                final_summary = self._fallback_summary(clean_text)

            elapsed = time.time() - t0
            words   = len(final_summary.split())
            logger.info(f" Summary done in {elapsed:.1f}s — {words} words")

            return {
                "success":          True,
                "final_summary":    final_summary.strip(),
                "summary_type":     summary_type,
                "word_count":       words,
                "char_count":       len(final_summary),
                "topic":            topic_str,
                "images":           [],
                "document_figures": doc_figures,
            }

        except Exception as e:
            logger.error(f"Summary failed: {e}", exc_info=True)
            fallback = self._fallback_summary(text)
            return {
                "success":          False,
                "final_summary":    fallback,
                "summary_type":     summary_type,
                "word_count":       len(fallback.split()),
                "images":           [],
                "document_figures": [],
                "error":            str(e),
            }

    async def generate_stream(
        self,
        text: str,
        summary_type: str = "full",
        length_pages: int = 3,
        topic: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        try:
            clean_text = _clean_pdf_text(text)
            topic_str  = topic.strip() if topic and topic.strip() else None

            if topic_str:
                content = _extract_topic_chunks(clean_text, topic_str, SUMMARY_TARGET_CHARS)
                prompt  = TOPIC_SUMMARY_PROMPT.format(topic=topic_str, content=content)
            else:
                sampled = _smart_sample(clean_text, SUMMARY_TARGET_CHARS)
                prompt  = FULL_SUMMARY_PROMPT.format(content=sampled)

            async for token in self.llm.generate_stream(prompt, options=self.params):
                if token:
                    yield token
        except Exception as e:
            logger.error(f"Stream failed: {e}")
            yield f"\n Error: {str(e)}"

    async def _single_pass(self, text: str, topic: Optional[str] = None) -> str:
        if topic:
            content = _extract_topic_chunks(text, topic, SUMMARY_TARGET_CHARS)
            prompt  = TOPIC_SUMMARY_PROMPT.format(topic=topic, content=content)
        else:
            content = _smart_sample(text, SUMMARY_TARGET_CHARS)
            prompt  = FULL_SUMMARY_PROMPT.format(content=content)

        result = await self.llm.generate(prompt, options=self.params)
        return result or ""

    #  Map-reduce (Ollama only) 

    async def _map_reduce(self, text: str, topic: Optional[str] = None) -> str:
        SEGMENT_SIZE = 10_000
        total        = len(text)

        if total <= 30_000:
            MAX_SEGMENTS = 2
        elif total <= 60_000:
            MAX_SEGMENTS = 3
        else:
            MAX_SEGMENTS = 4

        # If topic-specific, extract relevant content first then chunk it
        if topic:
            relevant = _extract_topic_chunks(text, topic, SEGMENT_SIZE * MAX_SEGMENTS)
            body_text = relevant
        else:
            body_end  = int(total * 0.85)
            body_text = text[:body_end]

        step      = max(SEGMENT_SIZE, len(body_text) // MAX_SEGMENTS)
        segments  = [
            body_text[i: i + SEGMENT_SIZE]
            for i in range(0, len(body_text), step)
        ][:MAX_SEGMENTS]

        if not topic:
            tail_text = text[-SEGMENT_SIZE:]
            if not segments or text[-5_000:] not in segments[-1]:
                segments.append(tail_text)

        covered_pct = int(min(total, SEGMENT_SIZE * len(segments)) / total * 100)
        logger.info(f"Map-reduce: {len(segments)} segments (~{covered_pct}% coverage) topic='{topic}'")

        extracted      = []
        extract_params = {**self.params, "num_predict": 600}

        for i, segment in enumerate(segments):
            label = "tail/conclusion" if (not topic and i == len(segments) - 1) else f"section {i + 1}"
            if i > 0:
                await asyncio.sleep(1)
            try:
                facts = await self.llm.generate(
                    EXTRACT_PROMPT.format(content=segment),
                    options=extract_params,
                )
                if facts and facts.strip():
                    extracted.append(f"[Section {i + 1} — {label}]\n{facts.strip()}")
                    logger.info(f"  Segment {i + 1}/{len(segments)} ({label}) ✓")
                else:
                    logger.warning(f"  Segment {i + 1} returned empty")
            except Exception as e:
                logger.warning(f"  Segment {i + 1} failed: {e}")

        if not extracted:
            raise ValueError("All segments failed in Phase 1")

        all_facts    = "\n\n".join(extracted)
        synth_params = {**self.params, "num_predict": 1000}
        logger.info(f"Phase 2: synthesising {len(all_facts):,} chars…")

        if topic:
            prompt = TOPIC_SYNTHESIS_PROMPT.format(topic=topic, facts=all_facts)
        else:
            prompt = SYNTHESIS_PROMPT.format(facts=all_facts)

        summary = await self.llm.generate(prompt, options=synth_params)

        if not summary or not summary.strip():
            logger.warning("Phase 2 empty — returning extracted facts")
            header = f"## Summary on '{topic}'" if topic else "##  Summary (Extracted Facts)"
            return f"{header}\n\n" + all_facts

        return summary.strip()

    def _fallback_summary(self, text: str) -> str:
        sentences = re.split(r'(?<=[.!?])\s+', text.strip())
        valid     = [s.strip() for s in sentences if len(s.strip()) > 40]
        n         = len(valid)
        selected  = []
        if n > 0:
            for p in [0, n // 5, n // 3, n // 2, 2 * n // 3, 4 * n // 5, n - 1]:
                if 0 <= p < n and valid[p] not in selected:
                    selected.append(valid[p])
        return (
            "## Summary\n*(AI unavailable — key excerpts from document)*\n\n"
            + "\n\n".join(f"- {s}" for s in selected[:10])
        )