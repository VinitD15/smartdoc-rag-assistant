import json
import re
import asyncio
from typing import Dict, List, Optional, Tuple


# Dependency guard — support both full-stack and standalone/test usage
try:
    from services.llm_service import LLMService, USE_GROQ
    from core.config import Config
    _STANDALONE = False
except ImportError:
    _STANDALONE = True
    USE_GROQ = False

    class LLMService:                       # noqa: stub
        async def generate(self, prompt: str, options: dict) -> str:
            raise NotImplementedError("LLMService not available in standalone mode")

    class Config:                           # noqa: stub
        @staticmethod
        def get_params_for_task(_):
            return {"temperature": 0.3, "max_tokens": 4096}



# Token / character budgets

_GROQ_CONTENT_CHARS   = 5_500   # conservative: leaves room for metadata prefix
_OLLAMA_CONTENT_CHARS = 13_000
_META_BUDGET_CHARS    = 600     # max chars for metadata prefix (title, sections, data)

PPT_CONTENT_CHARS = _GROQ_CONTENT_CHARS if USE_GROQ else _OLLAMA_CONTENT_CHARS


# LLM retry config

_LLM_MAX_RETRIES = 2
_LLM_RETRY_DELAY = 1.5          # seconds




UNIVERSAL_PPT_PROMPT = """\
You are a world-class presentation designer. Create a PowerPoint slide deck.

{metadata_block}
DOCUMENT CONTENT:
{content}

---
TASK: Create exactly {num_slides} slides covering the most important parts of the document.

CONTENT GUIDE (what each slide should COVER — do NOT copy these labels as slide titles):
{slide_plan}

CRITICAL RULES:
1. SLIDE TITLES must be drawn from the document — use real names, places, concepts,
   people, events, or topics found in the text.
   NEVER use generic labels like "Key Concepts", "Core Facts & Data",
   "Methods & Approach", "Results & Evidence", or "Introduction".
   BAD:  "Key Concepts"          GOOD: "The Coorgi People & Their Origins"
   BAD:  "Results & Evidence"    GOOD: "Military Honours & Notable Figures"
   BAD:  "Methods & Approach"    GOOD: "How Goan Bread-Making Works"
   BAD:  "Introduction"          GOOD: "Coorg — Karnataka's Coffee Country"

2. Every bullet must be a SPECIFIC FACT from the document:
   GOOD: "General Cariappa was the first Chief of the Indian Army"
   BAD:  "There are notable military figures"

3. Adapt to the document type — do NOT impose research-paper structure on a
   travel article, story, or biography:
   - Travel/place article → geography, culture, attractions, people, tips
   - Story / narrative    → characters, setting, plot, themes, key moments
   - Research paper       → background, method, results, analysis, conclusions
   - Textbook chapter     → definitions, concepts, examples, exercises
   - Business report      → objectives, data, findings, recommendations

4. Each slide: 4–5 bullet points, each under 20 words
5. NO repeated content across slides
6. Speaker notes: 1–2 natural sentences per slide

OUTPUT: Return ONLY valid JSON — no markdown fences, no explanation:
{{
  "title": "Exact document title or best descriptive title",
  "subtitle": "One sentence describing the document",
  "slides": [
    {{
      "slide_number": 1,
      "title": "Descriptive title drawn from the document — NOT a template label",
      "content": [
        "Specific fact from the document",
        "Another specific point",
        "Third concrete point",
        "Fourth point"
      ],
      "notes": "What to say when presenting this slide"
    }}
  ]
}}"""


TOPIC_PPT_PROMPT = """\
You are a world-class presentation designer. Create a focused slide deck
about one specific topic extracted from a document.

TOPIC: "{topic}"

{metadata_block}
RELEVANT DOCUMENT CONTENT (sections most related to "{topic}"):
{content}

---
TASK: Create exactly {num_slides} slides, each covering a different ASPECT of
"{topic}" as described in the document.

CONTENT GUIDE (what each slide should COVER — do NOT copy these labels as titles):
{slide_plan}

CRITICAL RULES:
1. SLIDE TITLES must be specific and descriptive — drawn from actual document content.
   NEVER use the guide labels, and NEVER produce titles like
   "Introduction to Introduction" or "Key Concepts of {topic}".
   BAD:  "Introduction to {topic}"     GOOD: "Coorg — Karnataka's Coffee Country"
   BAD:  "Key Concepts of {topic}"     GOOD: "The Nostalgic World of the Goan Baker"
   BAD:  "Core Facts & Data"           GOOD: "Bread-Making Traditions in Goa"

2. Every bullet must be a SPECIFIC FACT about "{topic}" from the document.
   GOOD: "The baker visits twice daily — once in the morning and once after siesta"
   BAD:  "The baker has a daily routine"

3. Adapt to document type — do NOT impose research-paper structure on a story or
   travel article.

4. Each slide: 4–5 bullet points, each under 20 words
5. NO repeated content across slides
6. Speaker notes: 1–2 natural sentences per slide

OUTPUT: Return ONLY valid JSON — no markdown fences, no explanation:
{{
  "title": "Descriptive title about {topic}",
  "subtitle": "One sentence about what the document says about {topic}",
  "slides": [
    {{
      "slide_number": 1,
      "title": "Descriptive title from document — NOT a template label",
      "content": [
        "Specific fact about {topic} from the document",
        "Another specific point",
        "Third concrete point",
        "Fourth point"
      ],
      "notes": "What to say when presenting this slide"
    }}
  ]
}}"""


# SLIDE PLAN BUILDERS


def _build_slide_plan(num_slides: int, sections: List[str], title: str = "") -> str:
    """
    FIX #3: Build content guide with correct length — always exactly num_slides items.
    Last item is appended unconditionally and slice is applied at the very end.
    """
    guide: List[str] = []

    guide.append("Slide 1 → Introduce the document: title, what it is about, key context")
    if num_slides >= 2:
        guide.append("Slide 2 → Background / overview: setting, definitions, or key context needed")

    if num_slides <= 3:
        guide.append(f"Slide {num_slides} → Key takeaways, conclusions, or memorable closing points")
        return "\n".join(guide[:num_slides])

    middle_count = num_slides - 3   # slots 3..(num_slides-1) inclusive

    if sections and len(sections) >= middle_count:
        for i, sec in enumerate(sections[:middle_count], start=3):
            guide.append(f"Slide {i} → Cover the section '{sec}' with specific facts and details")
    else:
        generic_guides = [
            "Slide {n} → Core subject matter — specific facts, names, places, data from the document",
            "Slide {n} → Key details and evidence — numbers, dates, quotes, notable specifics",
            "Slide {n} → People, characters, or entities involved — who, what role, significance",
            "Slide {n} → Processes, events, or sequences — how things happen or happened",
            "Slide {n} → Examples, case studies, or illustrations from the document",
            "Slide {n} → Challenges, limitations, conflicts, or interesting tensions",
            "Slide {n} → Comparisons, contrasts, or relationships between ideas",
            "Slide {n} → Additional important context or supporting details",
            "Slide {n} → Deeper analysis and interpretation of the main topics",
            "Slide {n} → Further details, edge cases, or nuanced points from the document",
        ]
        for i in range(middle_count):
            # Cycle through guides if num_slides is very large
            template = generic_guides[i % len(generic_guides)]
            guide.append(template.replace("{n}", str(i + 3)))

    # Always add the conclusion slide last
    guide.append(f"Slide {num_slides} → Conclusions, key lessons, recommendations, or memorable takeaways")

    return "\n".join(guide[:num_slides])


def _build_topic_slide_plan(num_slides: int, topic: str) -> str:
    """
    FIX #3: Same correctness guarantee — exactly num_slides items.
    """
    guide: List[str] = []

    guide.append(f"Slide 1 → What the document says about '{topic}': context, setting, significance")
    if num_slides >= 2:
        guide.append(f"Slide 2 → Background and key terms related to '{topic}' in the document")

    if num_slides <= 3:
        guide.append(f"Slide {num_slides} → Summary and key takeaways about '{topic}'")
        return "\n".join(guide[:num_slides])

    middle_count = num_slides - 3
    middle_guides = [
        f"Slide {{n}} → Specific facts and data about '{topic}' — include all numbers and details",
        f"Slide {{n}} → How '{topic}' works, is done, or unfolds — processes and methods",
        f"Slide {{n}} → Real examples, events, or cases related to '{topic}' in the document",
        f"Slide {{n}} → Notable people, places, or things connected to '{topic}'",
        f"Slide {{n}} → Challenges, limitations, or tensions around '{topic}'",
        f"Slide {{n}} → How '{topic}' relates to broader themes or ideas in the document",
        f"Slide {{n}} → Further analysis and detail about '{topic}'",
        f"Slide {{n}} → Additional context and nuance around '{topic}'",
    ]
    for i in range(middle_count):
        template = middle_guides[i % len(middle_guides)]
        guide.append(template.replace("{n}", str(i + 3)))

    guide.append(f"Slide {num_slides} → Summary and key takeaways about '{topic}' — what to remember")

    return "\n".join(guide[:num_slides])


# CONTENT EXTRACTION HELPERS


def _smart_sample(text: str, target_chars: int) -> str:

    total = len(text)
    if total <= target_chars:
        return text

    head_size = target_chars // 4
    tail_size = target_chars // 4
    mid_budget = target_chars - head_size - tail_size

    head = text[:head_size]
    tail = text[total - tail_size:]

    # Mid window: 20%-80% of document
    mid_start = int(total * 0.20)
    mid_end   = int(total * 0.80)
    mid_text  = text[mid_start:mid_end]
    mid_len   = len(mid_text)

    # Three equal chunks from start / middle / end of the mid window
    chunk_sz  = mid_budget // 3
    third     = mid_len // 3

    chunk_a = mid_text[:chunk_sz]
    chunk_b = mid_text[third: third + chunk_sz]
    chunk_c = mid_text[2 * third: 2 * third + chunk_sz]

    middle = chunk_a + "\n...\n" + chunk_b + "\n...\n" + chunk_c

    return (
        head
        + "\n\n[...MIDDLE SECTIONS...]\n\n"
        + middle
        + "\n\n[...CONCLUSION SECTION...]\n\n"
        + tail
    )


def _extract_topic_content(text: str, topic: str, target_chars: int) -> str:

    topic_words = set(re.findall(r'\b\w{3,}\b', topic.lower()))
    if not topic_words:
        return _smart_sample(text, target_chars)

    paragraphs = [p.strip() for p in re.split(r'\n{2,}', text) if len(p.strip()) > 40]
    if not paragraphs:
        return _smart_sample(text, target_chars)

    def score(para: str) -> float:
        lower = para.lower()
        hits = sum(1 for w in topic_words if w in lower)
        if topic.lower() in lower:
            hits += len(topic_words) * 2
        return hits / max(len(topic_words), 1)

    scored = [(score(p), i, p) for i, p in enumerate(paragraphs)]
    scored.sort(key=lambda x: (-x[0], x[1]))

    selected: List[Tuple[int, str]] = []
    total = 0

    # Always include the first paragraph (document intro) for context
    first_para = paragraphs[0]
    selected.append((0, first_para))
    total += len(first_para)

    for sc, idx, para in scored:
        if idx == 0:
            continue                        # already added
        if total + len(para) > target_chars:
            break
        selected.append((idx, para))
        total += len(para)

    # If we only got the intro and nothing scored, fall back to smart sample
    if len(selected) <= 1:
        return _smart_sample(text, target_chars)

    selected.sort(key=lambda x: x[0])
    return "\n\n".join(p for _, p in selected)


def _build_metadata_block(structure: Dict) -> Tuple[str, int]:

    parts: List[str] = []

    if structure.get('title'):
        parts.append(f"DOCUMENT TITLE: {structure['title']}")

    if structure.get('sections'):
        parts.append(
            "DOCUMENT SECTIONS:\n" +
            "\n".join(f"  - {s}" for s in structure['sections'][:6])
        )

    if structure.get('data_points'):
        parts.append(
            "KEY DATA & NUMBERS (use these EXACTLY in bullets):\n" +
            "\n".join(f"  - {d}" for d in structure['data_points'][:8])
        )

    if structure.get('tables'):
        parts.append(
            "TABLE DATA:\n" +
            "\n".join(f"  {t}" for t in structure['tables'][:3])
        )

    block = "\n\n".join(parts)
    # Enforce meta budget to prevent token overrun
    if len(block) > _META_BUDGET_CHARS:
        block = block[:_META_BUDGET_CHARS] + "\n...[metadata truncated]"

    return block, len(block)


# DOCUMENT ANALYSER


def _analyze(text: str) -> Dict:

    structure: Dict = {
        'title':       None,
        'sections':    [],
        'data_points': [],
        'key_points':  [],
        'tables':      [],
    }

    lines = text.split('\n')

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line or len(line) < 3:
            continue

        # Title: first substantive non-numeric line in first 20 lines
        if not structure['title'] and i < 20 and len(line) > 8:
            if not re.match(r'^[\d\W]+$', line):
                # strip Markdown heading prefix
                clean = re.sub(r'^#+\s*', '', line)
                structure['title'] = clean[:120]

        # --- Section heading detection ---

        # Markdown headings: # Heading, ## Sub, ### Sub-sub
        if re.match(r'^#{1,3}\s+\S', raw_line):
            heading = re.sub(r'^#+\s*', '', line).strip()
            if 3 < len(heading) < 120:
                structure['sections'].append(heading[:100])
            continue

        # Numbered / known-keyword headings (original logic, expanded)
        if re.match(
            r'^(\d+[\.\)]\s+[A-Za-z]'
            r'|CHAPTER|Chapter|SECTION|Section|Part'
            r'|INTRODUCTION|Introduction|CONCLUSION|Conclusion'
            r'|ABSTRACT|Abstract|METHODOLOGY|Methodology'
            r'|RESULTS|Results|DISCUSSION|Discussion'
            r'|LIMITATIONS|Limitations|RECOMMENDATIONS|Recommendations'
            r'|BACKGROUND|Background|OVERVIEW|Overview|SUMMARY|Summary'
            r'|ANALYSIS|Analysis|FINDINGS|Findings|OBJECTIVES|Objectives'
            r'|HISTORY|History|CULTURE|Culture|GEOGRAPHY|Geography'
            r'|ECONOMY|Economy|TOURISM|Tourism|PEOPLE|People'
            r'|DESCRIPTION|Description|CHARACTERISTICS|Characteristics)',
            line
        ):
            if 3 < len(line) < 120:
                structure['sections'].append(line[:100])
            continue

        # ALL-CAPS short standalone lines (e.g. "COORG", "GOA AND ITS COAST", "KERALA — THE SPICE COAST")
        if re.match(r'^[A-Z][A-Z\s\-\—\–&,\.\']{2,79}$', line) and 3 < len(line) < 80:
            structure['sections'].append(line[:100])
            continue

        # Data / statistics lines
        if re.search(r'\d+\.?\d*\s*%', line) or re.search(r'\b\d{2,}\b', line):
            if 15 < len(line) < 250:
                structure['data_points'].append(line[:200])

        # Table rows
        if '|' in line and len(line) > 10:
            structure['tables'].append(line[:200])

        # Key-point sentences
        if re.search(
            r'\b(achiev|result|found|show|demonstrat|conclud|recommend'
            r'|accuracy|performance|significant|important|limitation'
            r'|challeng|implement|deploy|system|model|define|concept'
            r'|example|illustrat|explain|describe|analyz|evaluat'
            r'|tradition|festival|cultur|histor|famous|known|located|border'
            r'|population|language|religion|food|cuisine|sport|militari)\b',
            line, re.IGNORECASE
        ) and len(line) > 30:
            structure['key_points'].append(line[:200])

    # Deduplicate and cap
    structure['sections']    = list(dict.fromkeys(structure['sections']))[:15]
    structure['data_points'] = list(dict.fromkeys(structure['data_points']))[:25]
    structure['key_points']  = list(dict.fromkeys(structure['key_points']))[:25]
    structure['tables']      = structure['tables'][:15]

    return structure

# JSON PARSER


def _parse_json(response: str) -> Optional[Dict]:

    if not response:
        return None

    try:
        clean = response.strip()

        # Strip markdown code fences
        if "```json" in clean:
            clean = clean.split("```json")[1].split("```")[0].strip()
        elif "```" in clean:
            clean = clean.split("```")[1].split("```")[0].strip()

        # Find outermost JSON object
        s = clean.find('{')
        e = clean.rfind('}') + 1
        if s == -1 or e <= s:
            return None
        clean = clean[s:e]

        # First try: direct parse
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            pass

        # Second try: fix trailing commas before ] or }
        repair = re.sub(r',\s*([}\]])', r'\1', clean)
        try:
            return json.loads(repair)
        except json.JSONDecodeError:
            pass

        # Third try: count unmatched brackets OUTSIDE strings only
        def _count_unmatched(text: str):
            in_str = False
            escape = False
            opens_brace = opens_bracket = 0
            for ch in text:
                if escape:
                    escape = False
                    continue
                if ch == '\\' and in_str:
                    escape = True
                    continue
                if ch == '"':
                    in_str = not in_str
                    continue
                if in_str:
                    continue
                if ch == '{':
                    opens_brace += 1
                elif ch == '}':
                    opens_brace -= 1
                elif ch == '[':
                    opens_bracket += 1
                elif ch == ']':
                    opens_bracket -= 1
            return opens_brace, opens_bracket

        ob, oa = _count_unmatched(repair)
        repair = repair.rstrip(',\n ')
        if oa > 0:
            repair += ']' * oa
        if ob > 0:
            repair += '}' * ob
        return json.loads(repair)

    except Exception as ex:
        print(f"  ⚠️ JSON parse failed: {ex}")
        return None


# DEDUPLICATION


def _deduplicate_slides(slides_data: Dict) -> Dict:
    """
    FIX #6: Use full normalised bullet as key (not just first 60 chars).
    """
    seen: set = set()
    for slide in slides_data.get('slides', []):
        unique: List[str] = []
        for bullet in slide.get('content', []):
            key = re.sub(r'\W+', '', bullet.lower())  # full key — no truncation
            if key not in seen:
                seen.add(key)
                unique.append(bullet)
        slide['content'] = unique if unique else slide.get('content', ['See document for details'])[:1]
    return slides_data


# FIELD NORMALISATION


def _ensure_fields(data: Dict) -> Dict:

    for i, slide in enumerate(data.get('slides', []), start=1):
        slide['slide_number'] = i          # always override
        slide.setdefault('images', [])
        slide.setdefault('notes', '')
        if isinstance(slide.get('content'), str):
            slide['content'] = [slide['content']]
        if not slide.get('content'):
            slide['content'] = ["Content from document"]
        # Truncate over-long bullets that LLM occasionally produces
        slide['content'] = [b[:180] for b in slide['content']]
    return data


# SMART FALLBACK


def _bullet_from_text(raw: str, max_len: int = 120) -> str:

    # Remove leading stopwords / filler
    text = re.sub(r'^\s*(the|a|an|and|but|or|so|yet|for|nor|this|that|these|those)\s+',
                  '', raw, flags=re.IGNORECASE)
    text = text.strip().rstrip('.,;:')
    # Capitalise first letter
    if text:
        text = text[0].upper() + text[1:]
    return text[:max_len]


def _smart_fallback(
    structure: Dict, num_slides: int, topic: Optional[str] = None
) -> Dict:
    slides: List[Dict] = []
    used: set = set()

    doc_title  = structure['title'] or "Document Overview"
    pres_title = (
        f"{doc_title} — {topic}"
        if topic and topic.lower() not in doc_title.lower()
        else doc_title
    )

    def _take(pool: List[str], n: int, filter_words: Optional[set] = None) -> List[str]:
        result: List[str] = []
        for item in pool:
            key = re.sub(r'\W+', '', item.lower())
            if key in used:
                continue
            if filter_words and not any(
                w in item.lower() for w in filter_words if len(w) > 3
            ):
                continue
            result.append(_bullet_from_text(item))
            used.add(key)
            if len(result) >= n:
                break
        return result

    all_pool = structure['key_points'] + structure['data_points']

    # Slide 1: intro
    intro_bullets = _take(all_pool, 4)
    slides.append({
        "slide_number": 1,
        "title":        pres_title[:80],
        "content":      intro_bullets or ["See document for full details"],
        "notes":        "Introduce the document and its main purpose.",
        "images":       [],
    })

    # Build a padded sections list so we always have num_slides - 2 middle slides
    raw_sections = structure['sections'] or []
    needed_middle = num_slides - 2   # slides 2..(num_slides-1)
    generic_labels = [
        "Core Details", "Key Facts", "People & Events", "Processes & Methods",
        "Examples & Cases", "Challenges & Tensions", "Data & Evidence",
        "Context & Background", "Comparisons & Contrasts", "Deeper Analysis",
        "Supporting Evidence", "Historical Context", "Impact & Significance",
    ]
    padded_sections: List[str] = list(raw_sections)
    for label in generic_labels:
        if len(padded_sections) >= needed_middle:
            break
        padded_sections.append(label)
    sections = padded_sections[:needed_middle]

    for i, section in enumerate(sections, start=2):
        if i >= num_slides:   # stop before conclusion slot
            break
        filter_words = set(section.lower().split())
        if topic:
            filter_words.update(topic.lower().split())

        bullets = _take(all_pool, 5, filter_words)
        if len(bullets) < 3:
            bullets += _take(all_pool, 4 - len(bullets))   # fill from pool

        slides.append({
            "slide_number": i,
            "title":        section[:80],
            "content":      bullets[:5] or [f"Key details from: {section}"],
            "notes":        f"Discuss key aspects of {section}.",
            "images":       [],
        })

    # Conclusion slide
    conc_words = {'conclud', 'recommend', 'future', 'improve', 'achiev', 'summary', 'takeaway', 'lesson'}
    conclusion = [
        _bullet_from_text(k)
        for k in structure['key_points']
        if any(w in k.lower() for w in conc_words)
        and re.sub(r'\W+', '', k.lower()) not in used
    ][:5]

    if not conclusion:
        conclusion = _take(structure['data_points'], 4)
    if not conclusion:
        conclusion = ["See document for full conclusions"]

    slides.append({
        "slide_number": num_slides,
        "title":        "Key Takeaways",
        "content":      conclusion,
        "notes":        "Summarise the key points and wrap up.",
        "images":       [],
    })

    return {
        "title":    pres_title,
        "subtitle": "A focused overview from the document",
        "slides":   slides[:num_slides],
        "topic":    topic,
    }


# PPTGenerator — main engine


class PPTGenerator:

    def __init__(self, llm_service: LLMService, image_generator=None):
        self.llm       = llm_service
        self.image_gen = image_generator
        self.params    = Config.get_params_for_task('ppt')
        print(
            f"✓ PPT Generator v5.0 — "
            f"content_cap={PPT_CONTENT_CHARS:,} chars | groq={USE_GROQ}"
        )


    # Public API


    async def generate(
        self,
        text:           str,
        num_slides:     int = 8,
        document_id:    Optional[str] = None,
        include_images: bool = True,
        image_mode:     str  = "web",
        topic:          Optional[str] = None,
    ) -> Dict:

        topic_str = (topic or "").strip() or None

        print(f"\n{'='*60}")
        print(f"📊 PPT v5.0 — {num_slides} slides | topic='{topic_str}' | {len(text):,} chars")
        print(f"{'='*60}")

        structure   = _analyze(text)
        slides_data = None

        try:
            slides_data = await self._generate_with_llm(text, structure, num_slides, topic=topic_str)
            if slides_data and self._is_valid(slides_data):
                slides_data = _ensure_fields(slides_data)
                slides_data = _deduplicate_slides(slides_data)
                print(f"  ✅ LLM generated {len(slides_data['slides'])} slides")
            else:
                raise ValueError("LLM output invalid or empty")
        except Exception as e:
            print(f"  ⚠️ LLM failed ({e}) — using smart fallback")
            slides_data = _smart_fallback(structure, num_slides, topic=topic_str)

        if include_images and image_mode != "none" and self.image_gen and document_id:
            slides_data = await self._attach_images(slides_data, document_id, image_mode)

        if topic_str:
            slides_data["topic"] = topic_str

        return slides_data


    # LLM generation with retry


    async def _generate_with_llm(
        self,
        text:      str,
        structure: Dict,
        num_slides: int,
        topic:     Optional[str] = None,
    ) -> Optional[Dict]:

        metadata_block, meta_len = _build_metadata_block(structure)

        # Reduce content budget by how much metadata consumed
        content_budget = max(1_000, PPT_CONTENT_CHARS - meta_len)

        if topic:
            content    = _extract_topic_content(text, topic, content_budget)
            slide_plan = _build_topic_slide_plan(num_slides, topic)
            prompt     = TOPIC_PPT_PROMPT.format(
                topic          = topic,
                metadata_block = metadata_block,
                content        = content,
                num_slides     = num_slides,
                slide_plan     = slide_plan,
            )
        else:
            content    = _smart_sample(text, content_budget)
            slide_plan = _build_slide_plan(num_slides, structure['sections'], structure.get('title', ''))
            prompt     = UNIVERSAL_PPT_PROMPT.format(
                metadata_block = metadata_block,
                content        = content,
                num_slides     = num_slides,
                slide_plan     = slide_plan,
            )

        print(f"  Prompt size: {len(prompt):,} chars | topic='{topic}'")

        # FIX #10: retry with backoff before falling to fallback
        last_exc: Exception = Exception("Unknown error")
        for attempt in range(1, _LLM_MAX_RETRIES + 1):
            try:
                response = await self.llm.generate(prompt, options=self.params)
                result   = _parse_json(response)
                if result:
                    return result
                raise ValueError(f"Empty/unparseable JSON on attempt {attempt}")
            except Exception as exc:
                last_exc = exc
                if attempt < _LLM_MAX_RETRIES:
                    print(f"  Attempt {attempt} failed ({exc}), retrying in {_LLM_RETRY_DELAY}s…")
                    await asyncio.sleep(_LLM_RETRY_DELAY)

        raise last_exc


    # Image attachment (FIX #13)


    async def _attach_images(
        self, slides_data: Dict, document_id: str, mode: str
    ) -> Dict:

        slides_list = slides_data.get("slides", [])
        doc_figures: List = []
        ai_images:   List = []

        if self.image_gen:
            try:
                doc_figures = await self.image_gen.get_document_figures(document_id)
            except Exception:
                pass

        if mode == "ai" and self.image_gen:
            try:
                ai_images = await self.image_gen.generate_slide_images(
                    document_id=document_id, num_images=len(slides_list)
                )
            except Exception as e:
                print(f"  ⚠️ AI image generation failed: {e}")

        for i in range(len(slides_list)):              # index access — FIX #13
            if mode == "ai" and i < len(ai_images):
                slides_data["slides"][i]["images"] = [ai_images[i]]
            elif doc_figures:
                slides_data["slides"][i]["images"] = [doc_figures[i % len(doc_figures)]]
            else:
                slides_data["slides"][i]["images"] = []

        return slides_data


    # Validation


    @staticmethod
    def _is_valid(data: Dict) -> bool:
        return (
            isinstance(data, dict)
            and 'slides' in data
            and isinstance(data['slides'], list)
            and len(data['slides']) > 0
            and all('title' in s and 'content' in s for s in data['slides'])
        )