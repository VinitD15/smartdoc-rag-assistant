from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.config import Config
from utils.topic_extraction import extract_topic

# ── Model & layout constants ──────────────────────────────────────────────────
ANALYSIS_MODEL = Config.MODELS.get("analysis", "qwen2.5:3b")

CX, CY = 700, 420          # canvas centre for radial layout

COLOURS = [
    "#2563eb", "#7c3aed", "#059669", "#d97706",
    "#e11d48", "#0891b2", "#65a30d", "#c2410c",
    "#9333ea", "#0f766e",
]

# Token / context budgets 
_TOKENS_MAIN     = 4096    
_TOKENS_RETRY    = 3000    
_NUM_CTX         = 8192    


_MAX_CONTEXT_CHARS  = 25_000 
_CONTEXT_BUILD_MAX  = 6_000    
_CONTEXT_FOR_PROMPT = 5_000  

MIN_BRANCHES = 4
MAX_BRANCHES = 12

# Stop words
_STOP = frozenset({
    "a","about","above","after","again","all","also","an","and","any","are","as","at",
    "be","been","before","being","between","both","but","by","can","did","do","does",
    "doing","down","during","each","few","for","from","get","got","had","has","have",
    "having","he","her","here","him","his","how","i","if","in","into","is","it","its",
    "itself","just","me","more","most","my","no","not","now","of","on","once","only",
    "or","other","our","out","over","own","same","she","should","so","some","such",
    "than","that","the","their","them","then","there","these","they","this","those",
    "through","to","too","under","until","up","us","very","was","we","were","what",
    "when","where","which","while","who","will","with","would","you","your","however",
    "therefore","moreover","furthermore","thus","hence","although","though","whereas",
    "since","because","without","within","whether","could","also","may","might","shall",
    "among","another","certain","even","every","first","last","many","much","new","old",
    "one","other","same","several","still","such","used","using","via","per","see","note",
    "et","al","fig","table","figure","section","chapter","page","document","text","content",
    "please","provide","passage","containing","minimum","characters","criteria",
    "extracting","matches","focuses","specific","particular","request","cannot",
    "concepts","categories","topics","subcategories","subtopics","provided",
    "information","given","based","type","different","meet","requirement",
    "assistant","sorry","unfortunately","apologies",
})

# Refusal patterns 
_REFUSAL_PATTERNS = [
    r"there is no text passage",   r"i cannot find",       r"i'm unable to",
    r"i am unable to",             r"no (main )?topics? (were |are )?found",
    r"does not contain",           r"the (provided |given )?document (does not|doesn't)",
    r"no (?:relevant|sufficient|clear) (content|information|text|data)",
    r"not enough (content|text|information)",
    r"cannot (extract|generate|create|find|identify)",
    r"please provide (a |more |different )",
    r"(minimum|at least) \d+ characters",
    r"no text (was |is )?provided",   r"i don't (see|find|have)",
    r"unfortunately.{0,40}(cannot|unable|no)",
    r"sorry.{0,40}(cannot|unable|don't)",
]

_TITLE_BLACKLIST = frozenset({
    'references','bibliography','index','appendix','glossary',
    'acknowledgements','acknowledgments','preface','foreword',
    'table of contents','contents','abstract','keywords','notes',
    'endnotes','footnotes','further reading','see also','sources',
    'works cited','citations','permissions','copyright','disclaimer',
    'about the author','about the authors','contact',
    'overview','summary','introduction','conclusion',
    'login','sign in','sign up','settings','preferences','dashboard',
})

_EXERCISE_PREFIXES = re.compile(
    r'^(Write a note|Write notes|Make notes|Write about|Describe the|'
    r'Explain (how|why|what|the)|What (steps|factors|role|was|were|is|are)|'
    r'How (did|do|does|was|were)|Why (did|do|does|was|were)|'
    r'Who (was|were|is|are)|When (did|was|were)|Where (did|was|were)|'
    r'List (the|all|some)|Name (the|all|some)|State (the|all|some)|'
    r'Compare (the|and)|Discuss (the|how|why)|Fill in|Match the|'
    r'Choose (the|from)|Answer the|Identify (the|all)|Define the)',
    re.IGNORECASE,
)

_BAD_LABEL_PATTERNS = [
    r"^topic\s*\d+$",       r"^branch\s*[a-z\d]*$",  r"^node\s*\d+$",
    r"^item\s*\d+$",        r"^sub[-\s]?point",       r"^see document",
    r"^refer to",           r"^n/?a$",                r"^example\s*\d*$",
    r"^placeholder",        r"^tbd$",                 r"^todo$",
    r"^please\b",           r"^provide\b",            r"^containing\b",
    r"^passage\b",          r"^minimum\b",            r"^characters\b",
    r"^categories\b",       r"^topics\b",             r"^concepts\b",
    r"^specific\b",         r"^particular\b",         r"^different\b",
    r"^request\b",          r"^cannot\b",             r"^meets?\b",
    r"^requirement\b",      r"^criteria\b",           r"^assistance\b",
    r"^provided\b",         r"^sorry\b",              r"^unfortunately\b",
    r"^apolog",             r"there is no",           r"i cannot",
    r"i'm unable",          r"no text passage",       r"does not contain",
    r"cannot find",         r"not enough",
    r"^write a note",       r"^write notes",          r"^make notes",
    r"^write about",        r"^describe the",
    r"^overview$",          r"^summary$",             r"^introduction$",
    r"^conclusion$",        r"^document overview$",
]

_THEME_CLUSTERS = [
    ("Definition & Overview",
     ["defined","definition","refers to","means","is a","is an","known as","called",
      "describes","concept of"]),
    ("History & Background",
     ["century","ancient","historical","founded","established","origin","began",
      "development","evolved","period","era","years ago","b.c","a.d","timeline"]),
    ("Key Features & Characteristics",
     ["characterized by","features","properties","attributes","consists of","comprises",
      "includes","notable for","known for","distinctive"]),
    ("Causes & Reasons",
     ["because","due to","caused by","reason","factor","led to","triggered","drove",
      "motivated","influenced by"]),
    ("Effects & Impact",
     ["impact","effect","result","consequence","outcome","changed","transformed",
      "affected","influenced","led to","produced"]),
    ("Process & Steps",
     ["step","stage","phase","process","method","procedure","first","then","next",
      "finally","followed by","sequence"]),
    ("Examples & Cases",
     ["for example","such as","instance","including","like","specifically","notably",
      "among them","e.g."]),
    ("Challenges & Problems",
     ["challenge","problem","issue","difficulty","obstacle","limitation","however",
      "but","despite","failed","struggle","conflict","tension"]),
    ("Types & Categories",
     ["type","kind","category","class","form","variety","classification",
      "divided into","classified"]),
    ("People & Organizations",
     ["founded by","created by","led by","developed by","author","scientist","leader",
      "government","organization","institution"]),
    ("Data & Statistics",
     ["%","per cent","million","billion","thousand","crore","lakh","km","acres",
      "metres","feet","kg","ton","year","century"]),
    ("Solutions & Benefits",
     ["solution","benefit","advantage","improve","enhance","support","help",
      "enable","allow","facilitate"]),
]


# MAIN CLASS


class MindMapGenerator:

    def __init__(self, llm_service):
        self.llm    = llm_service
        self.params = Config.get_params_for_task("analytics")
        self.params.update({
            "num_ctx":     _NUM_CTX,
            "temperature": 0.2,
            "num_predict": _TOKENS_MAIN,
        })
        print("✓ MindMapGenerator v7 ready")


    # PUBLIC API


    async def generate(self, text: str, query: str = "") -> Dict:

        if self._is_refusal(text):
            return self._err("The document could not be read. Please re-upload.")

        clean = text.strip()
        if len(clean) < 50:
            return self._err("Document too short to visualize.")

        debug_meta: Dict[str, Any] = {}

        # Stage 1: Extract topic from user query
        topic = extract_topic(query)
        print(f"  [v7] topic='{topic}'  query='{query[:60]}'")
        debug_meta["topic"] = topic

        # Stage 2: Clean + cap 
        cleaned = self._clean_text(clean)
        cleaned = cleaned[:_MAX_CONTEXT_CHARS]   # hard cap — no wasted RAM
        debug_meta["cleaned_chars"] = len(cleaned)

        # Stage 3: Topic-filtered context selection 
        context_text = self._select_context(cleaned, topic)
        debug_meta["context_chars"] = len(context_text)
        print(f"  [v7] context: {len(context_text)} chars")

        # Stage 4: Structured extraction 
        extracted = self._extract(context_text)
        debug_meta["sentences"] = len(extracted.get("sentences", []))

        # Stage 5: Build prompt inputs 
        title               = self._build_title(topic, extracted, context_text)
        topic_type, hints   = self._analyze_topic_type(topic, query, context_text)
        plan                = self._plan_branches(extracted, topic, context_text, hints)

    
        context_for_prompt = self._build_context(
            extracted, context_text, max_chars=_CONTEXT_FOR_PROMPT
        )
        debug_meta["prompt_context_chars"] = len(context_for_prompt)

        #  Stage 6: Single-pass LLM generation with one retry 
        result = await self._single_pass_generate(
            title, context_for_prompt, topic, topic_type, hints, plan, debug_meta
        )

        if result:
            result["theme"]             = self._detect_theme(topic or title, topic_type)
            result["flashcard_enabled"] = True
            result.setdefault("debug", {}).update(debug_meta)
            return result

        # Stage 7: Pure-Python semantic fallback 
        print("  [v7] both LLM attempts failed — using Python fallback")
        result = self._semantic_fallback(extracted, title, context_text, topic)
        if not isinstance(result, dict):
            return self._err("Mind map generation failed after fallback.")

        # _semantic_fallback returns a ready-to-render payload. Keep compatibility
        # with older tree-style fallback outputs in case this behavior changes.
        if "branches" not in result:
            result = self._post_process(result)
            root = (result or {}).get("root", {}) if isinstance(result, dict) else {}
            if root.get("children"):
                kids = self._prune_semantic(root["children"], similarity=0.78, min_words=2)
                root["children"] = kids[:MAX_BRANCHES]
                result = self._build_payload(root, title)

        result["theme"]             = self._detect_theme(topic or title, topic_type)
        result["flashcard_enabled"] = True
        result.setdefault("debug", {}).update(debug_meta)
        return result

  
    # STAGE 3: CONTEXT SELECTION


    def _select_context(self, cleaned_text: str, topic: str) -> str:

        if not topic or len(topic) < 2:
            return cleaned_text

        topic_kws = [
            w.lower() for w in topic.split()
            if len(w) > 2 and w.lower() not in _STOP
        ]
        if not topic_kws:
            return cleaned_text

        paragraphs = re.split(r'\n\s*\n|\n{2,}', cleaned_text)
        relevant   = [
            p.strip() for p in paragraphs
            if any(kw in p.lower() for kw in topic_kws)
        ]
        filtered = '\n\n'.join(relevant)

        if len(filtered) >= 800:
            print(f"  [v7] context: topic-filtered "
                  f"({len(filtered)} / {len(cleaned_text)} chars)")
            return filtered


        # Log clearly and return original text so branches still have context.
        print(f"  [v7] context: topic filter sparse ({len(filtered)} chars) "
              f"— using full text, topic filter retained for sentence-level ops")
        return cleaned_text

    # STAGE 6: SINGLE-PASS LLM GENERATION


    async def _single_pass_generate(
        self,
        title: str,
        context: str,
        topic: str,
        topic_type: str,
        hints: Dict,
        plan: Dict,
        debug_meta: Dict,
    ) -> Optional[Dict]:

        for attempt in range(1, 3):
            budget = _TOKENS_MAIN if attempt == 1 else _TOKENS_RETRY
            prompt = (
                self._build_main_prompt(title, context, topic, topic_type, hints, plan)
                if attempt == 1
                else self._build_retry_prompt(title, context, topic, plan)
            )
            print(f"  [v7] LLM attempt {attempt} (budget={budget})")

            try:
                resp = await self.llm.generate(
                    prompt,
                    model   = ANALYSIS_MODEL,
                    options = {**self.params, "num_predict": budget},
                )
                raw = str(resp or "")
                debug_meta[f"raw_attempt{attempt}"] = raw[:400]

                if self._is_refusal(raw):
                    print(f"  [v7] attempt {attempt}: refusal detected")
                    continue

                # BUG-C FIX: use real json.loads() — bracket counting was unreliable
                data = self._parse_json(raw)
                if data is None:
                    print(f"  [v7] attempt {attempt}: JSON parse failed (truncated?)")
                    continue

                if not self._validate_deep(data):
                    print(f"  [v7] attempt {attempt}: failed deep validation")
                    continue

                root = data.get("root") or (data if "children" in data else None)
                if not root:
                    print(f"  [v7] attempt {attempt}: no root node")
                    continue

                kids = self._clean_children(root.get("children", []), topic)
                kids = self._prune_semantic(kids, similarity=0.78, min_words=2)

                if len(kids) < MIN_BRANCHES:
                    print(f"  [v7] attempt {attempt}: only {len(kids)} branches after prune")
                    continue

                root["children"] = kids[:MAX_BRANCHES]
                root["label"]    = title
                data             = self._post_process({"root": root})
                root             = data.get("root", root)

                result = self._build_payload(root, title)
                print(f"  [v7] ✓ {len(root.get('children', []))} branches")
                return result

            except Exception as exc:
                debug_meta.setdefault("errors", []).append(f"attempt{attempt}: {exc}")
                print(f"  [v7] attempt {attempt} error: {exc}")

        return None

    # PROMPT BUILDERS


    @staticmethod
    def _build_main_prompt(
        title: str,
        context: str,
        topic: str,
        topic_type: str,
        hints: Dict,
        plan: Dict,
    ) -> str:
 
        topic_lock     = f'ONLY about "{topic}". ' if topic and len(topic) >= 2 else ""
        org            = hints.get("organization_approach", "thematic")
        suggested      = plan.get("suggested_branches", [])
        dominant       = plan.get("dominant_themes", [])

        # Build inline branch hints from planner output
        if suggested:
            branch_hint = (
                "Suggested branch names (expand each with 3–5 real subtopics):\n"
                + "\n".join(f"  • {b}" for b in suggested[:8])
                + "\n"
            )
        elif dominant:
            branch_hint = (
                "Dominant themes found in document:\n"
                + "\n".join(f"  • {t}" for t in dominant[:6])
                + "\n"
            )
        else:
            branch_hint = ""

        return f"""Output ONLY valid JSON. No explanation. No markdown fences.

Create a COMPLETE mind map for: {title}
{topic_lock}Organization style: {org}

DOCUMENT CONTEXT — use this to fill real content:
{context}

{branch_hint}
Return 6–10 branches. Each branch needs 3–5 children. Children may have 2–3 grandchildren.

{{
  "root": {{
    "label": "{title}",
    "children": [
      {{
        "label": "Specific branch (4–10 words, real terminology from document)",
        "description": "One sentence explaining this branch",
        "children": [
          {{
            "label": "Concrete subtopic (5–15 words, real content)",
            "description": "Evidence or detail from document",
            "children": [
              {{"label": "Specific fact or example", "description": ""}},
              {{"label": "Another detail", "description": ""}}
            ]
          }},
          {{"label": "Another subtopic", "description": "", "children": []}}
        ]
      }}
    ]
  }}
}}

RULES — these are strict:
1. 6–10 branches minimum, each covering a DIFFERENT aspect
2. Every branch must have 3–5 children (NEVER 0 or 1)
3. Labels use REAL terminology from the document — no invented terms
4. NO generic labels: "Overview" "Introduction" "Topic 1" "Details" "Step 1"
5. NO question labels (no "?")
6. All content must be grounded in the document context above
7. Close ALL JSON brackets properly

{{"""

    @staticmethod
    def _build_retry_prompt(
        title: str,
        context: str,
        topic: str,
        plan: Dict,
    ) -> str:
        """
        Shorter retry prompt — fewer branches, shallower depth, more reliable
        completion within _TOKENS_RETRY budget.
        Uses same context as main prompt (BUG-D FIX).
        """
        topic_lock = f'ONLY about "{topic}". ' if topic and len(topic) >= 2 else ""
        suggested  = plan.get("suggested_branches", [])

        branch_guidance = (
            "Use exactly these 5 branches:\n"
            + "\n".join(f"  {i+1}. {b}" for i, b in enumerate(suggested[:5]))
            if suggested
            else "Create 5 focused branches about the main topics in the document."
        )

        return f"""Output ONLY valid JSON. No markdown. No explanation.

Mind map for: {title}
{topic_lock}

{branch_guidance}

Document context:
{context[:3500]}

{{
  "root": {{
    "label": "{title}",
    "children": [
      {{
        "label": "Branch name (real term from document)",
        "children": [
          {{"label": "Specific subtopic from document", "children": []}},
          {{"label": "Another real subtopic", "children": []}},
          {{"label": "Third subtopic", "children": []}}
        ]
      }}
    ]
  }}
}}

5 branches exactly. 3 children each. Real content only. Close all brackets.

{{"""

   
    # VALIDATION
 

    @staticmethod
    def _validate_deep(data: Optional[Dict]) -> bool:
        """
        Requires:
          • ≥ 4 valid branches
          • ≥ 60% of branches have ≥ 2 children
          • total child nodes ≥ 8
        """
        if not isinstance(data, dict):
            return False
        root = data.get("root") if "root" in data else data
        if not isinstance(root, dict):
            return False
        children = root.get("children", [])
        if not isinstance(children, list):
            return False

        valid = [
            c for c in children
            if isinstance(c, dict) and str(c.get("label", "")).strip()
        ]
        if len(valid) < MIN_BRANCHES:
            print(f"  [validate] only {len(valid)} branches — need {MIN_BRANCHES}")
            return False

        with_kids = sum(
            1 for b in valid
            if isinstance(b.get("children"), list) and len(b["children"]) >= 2
        )
        ratio = with_kids / len(valid)
        if ratio < 0.60:
            print(f"  [validate] depth ratio {ratio:.0%} < 60%")
            return False

        total_kids = sum(len(b.get("children", [])) for b in valid)
        if total_kids < 8:
            print(f"  [validate] only {total_kids} total children — need 8")
            return False

        return True


    # STAGE 4: CONTENT EXTRACTION


    @staticmethod
    def _extract(text: str) -> Dict:

        result: Dict[str, Any] = {
            "title": None,
            "sections": [], "sentences": [], "facts": [],
            "stats": [], "defs": [], "examples": [], "causes": [],
            "effects": [], "processes": [], "challenges": [], "people": [],
            "key_phrases": [],
        }
        lines = text.split("\n")

        # Title: first short, non-punctuated, uppercase-starting line
        for i, line in enumerate(lines[:25]):
            ls = line.strip()
            if not ls or len(ls) < 6 or _is_attribution_line(ls):
                continue
            low = ls.lower().rstrip('.,;:')
            if low in _TITLE_BLACKLIST:
                continue
            if (ls.isupper() and 4 < len(ls) < 150) or (
                i < 15
                and 10 < len(ls) < 150
                and not re.search(r"[.!?]$", ls)
                and ls[0] not in "•-*0123456789([{"
                and ls[0].isupper()
            ):
                result["title"] = ls
                break

        # Section headers
        for line in lines:
            ls = line.strip()
            if not ls or _is_attribution_line(ls) or _EXERCISE_PREFIXES.match(ls):
                continue
            is_header = (
                re.match(r"^(CHAPTER|Chapter|Section|Part|MODULE|UNIT|TOPIC)\s+[\dIVX]", ls)
                or re.match(r"^\d+[\.\d]*\s+[A-Z]", ls)
                or (re.match(r"^[A-Z][A-Z\s\-]{3,60}$", ls) and len(ls) < 80)
                or re.match(r"^#{1,3}\s+\S", ls)
                or (ls.endswith(":") and 5 < len(ls) < 80 and ls[0].isupper())
            )
            if is_header:
                cl  = re.sub(r"^#+\s*", "", ls).rstrip(":").strip()
                cl  = re.sub(
                    r"^[\d\.\s]*(CHAPTER|Chapter|Section|Part|MODULE|UNIT|TOPIC)?"
                    r"\s*[\d\.]*\s*", "", cl
                ).strip()
                low = cl.lower()
                if 4 < len(cl) < 80 and _is_real_label(cl) and low not in _TITLE_BLACKLIST:
                    result["sections"].append(cl)

        # Sentences
        raw_sents: List[str] = []
        for para in re.split(r"\n\s*\n|\n{2,}", text):
            para = para.strip()
            if len(para) < 20:
                continue
            for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", para):
                sent = sent.strip()
                if 25 < len(sent) < 500 and len(sent.split()) > 5:
                    sent = re.sub(r"^[\d\.\)\-\*•►▶→]+\s*", "", sent).strip()
                    if sent:
                        raw_sents.append(sent)

        seen: Set[str] = set()
        for sent in raw_sents:
            key = sent[:80].lower()
            if key in seen:
                continue
            seen.add(key)
            s, w, low = sent.strip(), len(sent.split()), sent.lower()

            if not (6 <= w <= 60):
                continue
            if s.endswith('?') or _EXERCISE_PREFIXES.match(s) or _is_attribution_line(s):
                continue

            result["sentences"].append(s)

            if re.search(
                r"\d+\.?\d*\s*(%|per\s*cent|crore|lakh|million|billion|thousand|"
                r"km|acres?|metre|meter|feet|foot|kg|ton|year|century|B\.C|A\.D)", s, re.I
            ):
                result["stats"].append(s)
            if re.search(
                r"\b(first|only|largest|smallest|oldest|newest|highest|lowest|"
                r"famous|unique|important|significant|notable|renowned|considered|"
                r"regarded|believed|achieved|demonstrated)\b", s, re.I
            ):
                result["facts"].append(s)
            if re.search(
                r"\b(is\s+a\b|is\s+an\b|refers?\s+to\b|means?\b|defined?\s+as\b|"
                r"known\s+as\b|called\b|termed\b|describes?\b)\b", s, re.I
            ):
                result["defs"].append(s)
            if re.search(
                r"\b(for\s+example|such\s+as|like\b|including\b|for\s+instance|"
                r"e\.g\.|namely|among\s+them|these\s+include|notably)\b", s, re.I
            ):
                result["examples"].append(s)
            if re.search(
                r"\b(because\b|due\s+to\b|caused?\s+by\b|reason\b|factor\b|"
                r"led\s+to\b|triggered\b|motivated\b|drove\b|stemmed\s+from)\b", s, re.I
            ):
                result["causes"].append(s)
            if re.search(
                r"\b(result(ed)?(\s+in)?\b|impact\b|effect\b|consequence\b|"
                r"outcome\b|transformed\b|changed\b|affected\b|produced\b)\b", s, re.I
            ):
                result["effects"].append(s)
            if re.search(
                r"\b(step\s*\d|stage\s*\d|phase\s*\d|first(ly)?\b|second(ly)?\b|"
                r"third(ly)?\b|then\b|next\b|finally\b|followed\s+by\b|"
                r"begin\s+by\b|start\s+with\b)\b", s, re.I
            ):
                result["processes"].append(s)
            if re.search(
                r"\b(however\b|although\b|despite\b|challenge\b|problem\b|issue\b|"
                r"difficulty\b|obstacle\b|limitation\b|failed\b|struggle\b|"
                r"conflict\b|tension\b|opposed\b|resisted\b)\b", s, re.I
            ):
                result["challenges"].append(s)
            if re.search(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b", s):
                result["people"].append(s)

   
        phrase_freq: Dict[str, int] = {}

        # Pass 1: original title-case phrases 
        for phrase in re.findall(
            r"\b([A-Z][a-z]+(?:\s+(?:of\s+)?[A-Z][a-z]+){1,3})\b", text
        ):
            if all(w.lower() not in _STOP for w in phrase.split()):
                phrase_freq[phrase] = phrase_freq.get(phrase, 0) + 1

        # Pass 2: lowercase bigrams and trigrams 
        words_lower = re.findall(r"\b[a-z]{3,}\b", text.lower())
        for n in (2, 3):
            for i in range(len(words_lower) - n + 1):
                ngram_words = words_lower[i : i + n]
                if all(w not in _STOP for w in ngram_words):
                    phrase = " ".join(ngram_words)
                    phrase_freq[phrase] = phrase_freq.get(phrase, 0) + 1

        result["key_phrases"] = [
            p for p, c in sorted(phrase_freq.items(), key=lambda x: -x[1])
            if c >= 2 and len(p) > 5
        ][:25]

        # Trim all lists
        limits = {
            "sentences": 60, "facts": 20, "stats": 15, "defs": 15,
            "examples": 15, "causes": 12, "effects": 12, "processes": 12,
            "challenges": 12, "people": 15, "sections": 15,
        }
        for key, limit in limits.items():
            result[key] = list(dict.fromkeys(result[key]))[:limit]

        return result

    # CONTEXT BUILDER 


    @staticmethod
    def _build_context(
        extracted: Dict,
        raw: str,
        max_chars: int = _CONTEXT_BUILD_MAX,
    ) -> str:

        parts: List[str] = []
        total = 0

        def _add(header: str, items: List[str], max_items: int = 8, max_each: int = 220):
            nonlocal total
            if not items:
                return
            block = f"## {header}\n" + "".join(
                f"• {item[:max_each]}\n" for item in items[:max_items]
            )
            parts.append(block)
            total += len(block)     

        if extracted["sections"]:
            _add("SECTIONS / CHAPTERS", extracted["sections"], 12, 120)

        _add("KEY FACTS",        extracted["facts"],      10, 220)
        _add("STATISTICS",       extracted["stats"],       8, 220)
        _add("DEFINITIONS",      extracted["defs"],       10, 220)
        _add("CAUSES",           extracted["causes"],      8, 220)
        _add("EFFECTS / IMPACT", extracted["effects"],     8, 220)
        _add("EXAMPLES",         extracted["examples"],    8, 220)
        _add("PROCESSES / STEPS",extracted["processes"],   6, 220)
        _add("CHALLENGES",       extracted["challenges"],  6, 220)
        _add("KEY PEOPLE / ORGS",extracted["people"],      6, 220)

        # Fill remaining budget with raw sentences
        if total < max_chars * 0.5:
            extra = "## DOCUMENT SENTENCES\n"
            for s in extracted["sentences"][:40]:
                if total + len(extra) + len(s) + 3 > max_chars:
                    break
                extra += f"• {s}\n"
            parts.append(extra)
            total += len(extra)

        return "\n".join(parts)[:max_chars]


    # TOPIC TYPE ANALYSIS & PLANNING


    def _analyze_topic_type(self, topic: str, query: str, text: str) -> Tuple[str, Dict]:
        low_t  = topic.lower()
        low_q  = query.lower()
        low_tx = text.lower()[:2000]

        kw_sets = {
            "timeline":   ["history","evolution","timeline","century","year","era",
                           "period","ancient","medieval","modern","began","started",
                           "developed","when","before","after","during","gradually",
                           "chronological"],
            "process":    ["process","procedure","method","workflow","steps","stages",
                           "phases","how to","how it works","works","flow","cycle",
                           "sequence","first","then","next","finally","perform","execute"],
            "conceptual": ["concept","theory","definition","idea","principle","framework",
                           "model","approach","philosophy","meaning","what is",
                           "understand","explain","describe","characteristics"],
            "analytical": ["vs","versus","compared to","difference","similarity","cause",
                           "effect","impact","result","consequence","problem","solution",
                           "challenge","advantage","disadvantage","strength","weakness"],
            "structural": ["system","structure","organization","hierarchy","level",
                           "component","parts","section","division","layer","composed",
                           "consists","architecture","design","framework"],
        }

        def score(kws: List[str]) -> int:
            return sum(1 for kw in kws if kw in low_t or kw in low_q)

        extra = {
            "timeline":  sum(low_tx.count(y) for y in ["18th","19th","20th","21st"]),
            "process":   sum(low_tx.count(f" {k} ") for k in ["step","stage","phase"]),
            "analytical":sum(low_tx.count(k) for k in ["because","therefore","however"]),
        }
        scores = {tt: score(kws) + extra.get(tt, 0) for tt, kws in kw_sets.items()}
        topic_type = max(scores, key=scores.get) if max(scores.values()) > 0 else "generic"
        print(f"  [v7] topic type: {topic_type}")
        return topic_type, self._structure_hints(topic_type)

    @staticmethod
    def _structure_hints(topic_type: str) -> Dict:
        table = {
            "timeline":   {"organization_approach": "chronological",       "type": "timeline"},
            "process":    {"organization_approach": "sequential",          "type": "process"},
            "conceptual": {"organization_approach": "logical_thematic",    "type": "conceptual"},
            "analytical": {"organization_approach": "causal_hierarchical", "type": "analytical"},
            "structural": {"organization_approach": "hierarchical",        "type": "structural"},
            "generic":    {"organization_approach": "thematic",            "type": "generic"},
        }
        return table.get(topic_type, table["generic"])

    def _plan_branches(
        self, extracted: Dict, topic: str, text: str, hints: Dict
    ) -> Dict:
        theme_scores: Dict[str, int] = {}
        for theme, kws in _THEME_CLUSTERS:
            count = sum(text.lower().count(kw) for kw in kws)
            if count > 0:
                theme_scores[theme] = count

        top_themes = [t for t, _ in sorted(theme_scores.items(), key=lambda x: -x[1])[:6]]

        # Preferred branches from sections > themes > key phrases
        sections    = extracted.get("sections", [])
        key_phrases = extracted.get("key_phrases", [])

        if sections:
            suggested = sections[:8]
        elif top_themes:
            suggested = top_themes[:6]
        elif key_phrases:
            suggested = key_phrases[:6]
        else:
            suggested = []

        plan = {
            "dominant_themes":    top_themes,
            "suggested_branches": suggested,
            "section_count":      len(sections),
            "structure_type":     hints.get("type", "generic"),
            "organization_approach": hints.get("organization_approach", "thematic"),
            "confidence":         0.85 if sections else (0.7 if top_themes else 0.5),
        }
        print(f"  [v7] plan: {len(suggested)} branches suggested, "
              f"confidence={plan['confidence']}")
        return plan

    # TITLE BUILDER


    def _build_title(self, topic: str, extracted: Dict, raw: str) -> str:
        if topic and len(topic) >= 2:
            return topic.title()
        return self._get_title(extracted, raw)

    @staticmethod
    def _get_title(extracted: Dict, raw: str) -> str:
        candidate = extracted.get("title")
        if candidate and 6 < len(candidate) < 150:
            low = candidate.lower().rstrip(".,;:")
            if (
                low not in _TITLE_BLACKLIST
                and not _is_attribution_line(candidate)
                and not _is_refusal_text(candidate)
            ):
                return candidate.title() if candidate.isupper() else candidate

        for line in raw.split("\n")[:60]:
            ls = line.strip()
            if not ls or len(ls) < 8 or len(ls) > 120:
                continue
            if _is_attribution_line(ls) or _is_refusal_text(ls):
                continue
            if ls.lower().rstrip(".,;:") in _TITLE_BLACKLIST:
                continue
            if ls[0] in "•-*0123456789([{":
                continue
            if re.search(r"[.!?]$", ls):
                continue
            if ls[0].isupper():
                return ls

        return "Document Mind Map"

    # SEMANTIC FALLBACK


    def _semantic_fallback(
        self, extracted: Dict, title: str, raw: str, topic: str = ""
    ) -> Dict:

        topic_kws = [
            w.lower() for w in topic.split()
            if len(w) > 2 and w.lower() not in _STOP
        ] if topic else []

        def _relevant(s: str) -> bool:
            return not topic_kws or any(kw in s.lower() for kw in topic_kws)

        all_sents = [s for s in extracted.get("sentences", []) if _relevant(s)]


        if len(all_sents) < 8 and topic_kws:
            print(
                f"  [v7] fallback: topic-filtered pool sparse ({len(all_sents)} sents) "
                f"— keeping filter, using what's available"
            )
            # Only if absolutely nothing matched, then use everything (last resort)
            if len(all_sents) == 0:
                all_sents = extracted.get("sentences", [])
                print("  [v7] fallback: zero matches — falling back to full corpus (last resort)")

        children:   List[Dict] = []
        used_keys:  Set[str]   = set()

        # 1. Sections as branch labels
        for sec in extracted.get("sections", [])[:8]:
            if len(children) >= MAX_BRANCHES:
                break
            if _is_attribution_line(sec) or _EXERCISE_PREFIXES.match(sec):
                continue
            sec_kws = [
                w.lower() for w in sec.split()
                if len(w) > 3 and w.lower() not in _STOP
            ]
            if not sec_kws:
                continue
            related = [
                s for s in all_sents
                if sum(1 for kw in sec_kws if kw in s.lower()) >= 1
            ][:5]
            kids = self._sents_to_nodes(related, 2, 4)
            if len(kids) >= 2 and _is_real_label(sec):
                children.append({
                    "label":    self._trim_label(sec, 18),
                    "children": kids,
                })
                for n in kids:
                    used_keys.add(n["label"].lower()[:40])

        # 2. Theme clusters
        for theme, _ in _THEME_CLUSTERS:
            if len(children) >= MAX_BRANCHES:
                break
            theme_sents = self._sentences_for_theme(
                extracted, theme, topic_kws, used_keys
            )
            if len(theme_sents) < 2:
                continue
            kids = self._sents_to_nodes(theme_sents, 2, 4)
            if len(kids) >= 2:
                children.append({"label": theme, "children": kids})
                for n in kids:
                    used_keys.add(n["label"].lower()[:40])

        # 3. Chunk remaining sentences
        if len(children) < MIN_BRANCHES:
            remaining = [s for s in all_sents if s[:40].lower() not in used_keys]
            chunk_sz  = max(3, len(remaining) // max(1, MIN_BRANCHES - len(children) + 1))
            for i in range(0, len(remaining), chunk_sz):
                if len(children) >= MAX_BRANCHES:
                    break
                chunk = remaining[i : i + chunk_sz]
                if len(chunk) < 2:
                    continue
                label = self._make_branch_label(chunk[0])
                kids  = self._sents_to_nodes(chunk[1:], 2, 4)
                if kids and _is_real_label(label):
                    children.append({"label": label, "children": kids})
                    for n in kids:
                        used_keys.add(n["label"].lower()[:40])

        # 4. Stats branch
        topic_stats = [s for s in extracted["stats"] if _relevant(s)]
        if topic_stats and len(children) < MAX_BRANCHES:
            kids = self._sents_to_nodes(topic_stats, 2, 5)
            if len(kids) >= 2:
                stat_label = (
                    f"{topic.title()} Data & Statistics" if topic
                    else "Key Data & Statistics"
                )
                children.append({"label": stat_label, "children": kids})

        root = {"label": title, "children": children[:MAX_BRANCHES]}
        return self._build_payload(root, title)

    # SENTENCE HELPERS


    def _sentences_for_theme(
        self,
        extracted: Dict,
        theme: str,
        topic_kws: List[str],
        exclude: Set[str],
    ) -> List[str]:
        _, keywords = next(
            ((t, kw) for t, kw in _THEME_CLUSTERS if t == theme), (theme, [])
        )
        pool_map = {
            "Definition & Overview":          ["defs", "sentences"],
            "History & Background":           ["facts", "sentences"],
            "Key Features & Characteristics": ["facts", "defs", "sentences"],
            "Causes & Reasons":               ["causes", "sentences"],
            "Effects & Impact":               ["effects", "sentences"],
            "Process & Steps":                ["processes", "sentences"],
            "Examples & Cases":               ["examples", "sentences"],
            "Challenges & Problems":          ["challenges", "sentences"],
            "Types & Categories":             ["defs", "sentences"],
            "People & Organizations":         ["people", "sentences"],
            "Data & Statistics":              ["stats", "sentences"],
            "Solutions & Benefits":           ["effects", "sentences"],
        }
        pools = pool_map.get(theme, ["sentences"])
        candidates: List[str] = []
        seen: Set[str] = set()

        for pool_name in pools:
            for sent in extracted.get(pool_name, []):
                key = sent[:40].lower()
                if key in seen or key in exclude:
                    continue
                if keywords and not any(kw in sent.lower() for kw in keywords):
                    continue
                if topic_kws and not any(kw in sent.lower() for kw in topic_kws):
                    continue
                seen.add(key)
                candidates.append(sent)

        return candidates[:8]

    @staticmethod
    def _sents_to_nodes(
        sentences: List[str], min_count: int = 2, max_count: int = 5
    ) -> List[Dict]:
        result: List[Dict] = []
        seen: Set[str] = set()
        for sent in sentences[:max_count]:
            if (
                sent.endswith("?")
                or _EXERCISE_PREFIXES.match(sent)
                or _is_attribution_line(sent)
                or len(sent.split()) < 4
                or sent.strip().endswith(",")
            ):
                continue
            label = _sanitize_text(sent, 18)
            if _is_real_label(label) and len(label.split()) >= 4:
                key = label.lower()
                if key not in seen:
                    seen.add(key)
                    result.append({
                        "label":   label,
                        "summary": _sanitize_text(sent, 32),
                        "children": [],
                    })
        return result if len(result) >= min_count else result

    @staticmethod
    def _trim_label(text: str, max_words: int = 18) -> str:
        return " ".join(text.split()[:max_words]).rstrip(".,;:")

    @staticmethod
    def _make_branch_label(sentence: str, max_words: int = 14) -> str:
        words   = sentence.split()
        fillers = {"the","a","an","in","on","at","to","of","and","or","but","it","its"}
        start   = 0
        while start < len(words) and words[start].lower() in fillers:
            start += 1
        label = " ".join(words[start : start + max_words]).rstrip(".,;:")
        return label if _is_real_label(label) else " ".join(words[:max_words]).rstrip(".,;:")

    # CHILD CLEANING & PRUNING


    def _clean_children(self, children: List[Any], topic: str = "") -> List[Dict]:
        result:      List[Dict] = []
        seen_labels: Set[str]   = set()
        for child in children:
            if isinstance(child, str):
                lbl  = child.strip()
                node = {"label": lbl, "children": []}
            elif isinstance(child, dict):
                lbl  = str(child.get("label") or child.get("name") or "").strip()
                node = {
                    "label":       lbl,
                    "description": child.get("description", ""),
                    "children":    self._clean_children(child.get("children", []), topic),
                }
            else:
                continue

            if not _is_real_label(lbl) or lbl.endswith("?"):
                continue
            if (
                self._is_refusal(lbl)
                or _is_attribution_line(lbl)
                or _EXERCISE_PREFIXES.match(lbl)
            ):
                continue
            norm = lbl.lower()
            if norm in seen_labels:
                continue
            seen_labels.add(norm)
            result.append(node)
        return result

    def _prune_semantic(
        self,
        children: List[Dict],
        similarity: float = 0.78,
        min_words: int = 3,
    ) -> List[Dict]:
        """Remove near-duplicate labels. Threshold 0.78 keeps distinct branches."""
        pruned: List[Dict] = []
        for child in children or []:
            if not isinstance(child, dict):
                continue
            lbl = str(child.get("label", "")).strip()
            if not _is_real_label(lbl) or lbl.endswith("?"):
                continue
            if len(lbl.split()) < min_words:
                continue

            gkids = child.get("children", [])
            if gkids:
                child["children"] = self._prune_semantic(gkids, similarity, min_words)

            is_dup = any(
                self._kw_overlap(lbl, k.get("label", "")) > similarity
                for k in pruned
            )
            if not is_dup:
                pruned.append(child)
        return pruned

    def _kw_overlap(self, a: str, b: str) -> float:
        w1 = {w.lower() for w in a.split() if len(w) > 2 and w.lower() not in _STOP}
        w2 = {w.lower() for w in b.split() if len(w) > 2 and w.lower() not in _STOP}
        if not w1 or not w2:
            return 0.0
        union = len(w1 | w2)
        return len(w1 & w2) / union if union else 0.0

    # POST-PROCESSING


    @staticmethod
    def _post_process(data: Dict) -> Dict:
        placeholder = re.compile(
            r"^(step\s*\d+|node\s*\d*|item\s*\d+|branch|topic|placeholder|"
            r"node|process|action|content|text|description)$",
            re.IGNORECASE,
        )

        def clean(node):
            if not isinstance(node, dict):
                return None
            label = str(node.get("label", "")).strip()
            if not label or label.lower() == "label" or placeholder.match(label):
                return None
            node["label"] = _sanitize_text(label, 18)
            for fld in ("summary", "description"):
                if fld in node:
                    node[fld] = _sanitize_text(str(node.get(fld, "")), 40)
            kids    = node.get("children", [])
            cleaned = []
            seen    = set()
            for c in kids:
                cc = clean(c)
                if cc:
                    key = cc.get("label", "").lower()
                    if key not in seen:
                        seen.add(key)
                        cleaned.append(cc)
                if len(cleaned) >= 8:
                    break
            node["children"] = cleaned[:8]
            return node

        root = data.get("root") or data
        if root:
            root = clean(root)
            if "root" in data:
                data["root"] = root
            else:
                data = root
        return data

    # TEXT CLEANING
 

    @staticmethod
    def _clean_text(text: str) -> str:
        lines   = text.split("\n")
        cleaned = []
        for line in lines:
            s = line.strip()
            if not s:
                continue
            # Strip standalone page numbers
            s = re.sub(
                r"^\s*(?:page\s*\d+|-\s*\d+\s*-|\d+)\s*$", "", s,
                flags=re.IGNORECASE,
            )
            s = re.sub(r"\s+(?:page\s*\d+|-\s*\d+\s*-)$", "", s, flags=re.IGNORECASE)
            # Short figure / table captions
            if re.match(r"^(fig|figure|table|fig\.|tbl\.|\d+\.\d+\s*)", s, re.IGNORECASE):
                if len(s.split()) < 15:
                    continue
            # Copyright / source lines
            if any(
                kw in s.lower()
                for kw in ["reprint", "copyright", "all rights", "source:", "retrieved from"]
            ):
                continue
            # Reference markers like [1] or (ref3)
            if re.match(r"^[\[\(](\d+|ref\d+)[]\)].*$", s, re.IGNORECASE):
                continue
            s = re.sub(r"\s*\[\d+\]\s*$", "", s)
            s = re.sub(r"\s*\(.*?ref.*?\)\s*$", "", s, flags=re.IGNORECASE)
            if not s or len(s) < 10:
                continue
            s = re.sub(r"\s{2,}", " ", s)
            cleaned.append(s)

        result = "\n".join(cleaned)
        result = re.sub(r"\n{3,}", "\n\n", result)
        return result.strip()

    # THEME DETECTION
 

    @staticmethod
    def _detect_theme(topic: str, topic_type: str) -> str:
        tl = (topic or "").lower()
        tt = (topic_type or "").lower()
        if tt == "timeline":
            return "timeline-flow"
        if tt == "process":
            return "flowchart"
        if any(w in tl for w in ["ai","machine","technology","system","model","cloud"]):
            return "tech-modern"
        if any(w in tl for w in ["history","revolution","war","ancient","timeline"]):
            return "classic-education"
        if any(w in tl for w in ["language","learning","coach","teacher","guide"]):
            return "friendly-illustrated"
        return "minimal"

    # LAYOUT: RADIAL PAYLOAD BUILDER


    def _build_payload(self, root: Dict, fallback_title: str) -> Dict:
        depth = self._tree_depth(root)
        if depth > 3:
            return self._flat_payload(root, fallback_title, depth)
        return self._radial_payload(root, fallback_title)

    def _radial_payload(self, root: Dict, fallback_title: str) -> Dict:
        rl = str(root.get("label") or fallback_title).strip()
        if not _is_real_label(rl):
            rl = fallback_title

        children = root.get("children", [])
        total    = max(len(children), 1)
        r_branch = max(240, min(320, 170 + total * 10))
        r_leaf   = max(130, min(190, 100 + total * 5))
        branches: List[Dict] = []

        for i, child in enumerate(children):
            col   = COLOURS[i % len(COLOURS)]
            angle = -math.pi / 2 + (i / total) * 2 * math.pi
            bx    = CX + round(r_branch * math.cos(angle))
            by    = CY + round(r_branch * math.sin(angle))
            bl    = str(child.get("label") or "").strip()
            if not _is_real_label(bl):
                continue

            subs   = child.get("children", [])
            sn     = len(subs)
            leaves: List[Dict] = []

            for j, sub in enumerate(subs):
                sl = str(
                    sub.get("label") if isinstance(sub, dict) else sub or ""
                ).strip()
                if not _is_real_label(sl):
                    continue
                fan  = min(math.pi * 0.65, math.pi * 0.18 * max(sn, 1))
                sa   = angle if sn == 1 else angle - fan / 2 + (j / (sn - 1)) * fan
                dist = r_leaf + (j % 2) * 22
                lx   = bx + round(dist * math.cos(sa))
                ly   = by + round(dist * math.sin(sa))

                gcs = sub.get("children", []) if isinstance(sub, dict) else []
                gn  = len(gcs)
                gl: List[Dict] = []

                for k, gc in enumerate(gcs[:3]):
                    gcl = str(
                        gc.get("label") if isinstance(gc, dict) else gc or ""
                    ).strip()
                    if not _is_real_label(gcl):
                        continue
                    gsp = min(math.pi * 0.38, gn * 0.28)
                    ga  = sa if gn == 1 else sa - gsp / 2 + (k / (gn - 1)) * gsp
                    gd  = 105 + (k % 2) * 14
                    gl.append({
                        "id":               f"leaf_{i}_{j}_{k}",
                        "label":            gcl,
                        "x":                lx + round(gd * math.cos(ga)),
                        "y":                ly + round(gd * math.sin(ga)),
                        "color":            col,
                        "summary":          gc.get("summary", "")     if isinstance(gc, dict) else "",
                        "description":      gc.get("description", "") if isinstance(gc, dict) else "",
                        "contentAvailable": bool(gc.get("description")) if isinstance(gc, dict) else False,
                        "children":         [],
                    })

                leaves.append({
                    "id":               f"leaf_{i}_{j}",
                    "label":            sl,
                    "x":                lx,
                    "y":                ly,
                    "color":            col,
                    "summary":          sub.get("summary", "")     if isinstance(sub, dict) else "",
                    "description":      sub.get("description", "") if isinstance(sub, dict) else "",
                    "contentAvailable": bool(sub.get("description")) if isinstance(sub, dict) else False,
                    "children":         gl,
                })

            branches.append({
                "id":               f"branch_{i}",
                "label":            bl,
                "x":                bx,
                "y":                by,
                "color":            col,
                "summary":          child.get("summary", ""),
                "description":      child.get("description", ""),
                "contentAvailable": bool(child.get("description")),
                "children":         leaves,
            })

        return self._wrap_payload(rl, branches)

    def _flat_payload(self, root: Dict, fallback_title: str, max_depth: int) -> Dict:
        rl = str(root.get("label") or fallback_title).strip()
        if not _is_real_label(rl):
            rl = fallback_title

        children = root.get("children", [])
        total    = max(len(children), 1)
        r_branch = max(200, 320 - (max_depth - 2) * 25)
        r_leaf   = max(100, 190 - (max_depth - 3) * 20)
        branches: List[Dict] = []

        for i, child in enumerate(children):
            col   = COLOURS[i % len(COLOURS)]
            angle = -math.pi / 2 + (i / total) * 2 * math.pi
            bx    = CX + round(r_branch * math.cos(angle))
            by    = CY + round(r_branch * math.sin(angle))
            bl    = str(child.get("label") or "").strip()
            if not _is_real_label(bl):
                continue

            subs   = child.get("children", [])
            sn     = len(subs)
            leaves: List[Dict] = []

            for j, sub in enumerate(subs):
                sl = str(
                    sub.get("label") if isinstance(sub, dict) else sub or ""
                ).strip()
                if not _is_real_label(sl):
                    continue
                fan  = min(math.pi * 0.65, math.pi * 0.18 * max(sn, 1))
                sa   = angle if sn == 1 else angle - fan / 2 + (j / (sn - 1)) * fan
                dist = r_leaf + (j % 2) * 22
                lx   = bx + round(dist * math.cos(sa))
                ly   = by + round(dist * math.sin(sa))

                gcs = sub.get("children", []) if isinstance(sub, dict) else []
                gn  = len(gcs)
                gl: List[Dict] = []
                for k, gc in enumerate(gcs[:3]):
                    gcl = str(
                        gc.get("label") if isinstance(gc, dict) else gc or ""
                    ).strip()
                    if not _is_real_label(gcl):
                        continue
                    gsp = min(math.pi * 0.38, gn * 0.28)
                    ga  = sa if gn == 1 else sa - gsp / 2 + (k / (gn - 1)) * gsp
                    gd  = 105 + (k % 2) * 14
                    gl.append({
                        "id":               f"leaf_{i}_{j}_{k}",
                        "label":            gcl,
                        "x":                lx + round(gd * math.cos(ga)),
                        "y":                ly + round(gd * math.sin(ga)),
                        "color":            col,
                        "summary":          "",
                        "description":      "",
                        "contentAvailable": False,
                        "children":         [],
                    })

                leaves.append({
                    "id":               f"leaf_{i}_{j}",
                    "label":            sl,
                    "x":                lx,
                    "y":                ly,
                    "color":            col,
                    "summary":          sub.get("summary", "")     if isinstance(sub, dict) else "",
                    "description":      sub.get("description", "") if isinstance(sub, dict) else "",
                    "contentAvailable": bool(sub.get("description")) if isinstance(sub, dict) else False,
                    "children":         gl,
                })

            branches.append({
                "id":               f"branch_{i}",
                "label":            bl,
                "x":                bx,
                "y":                by,
                "color":            col,
                "summary":          child.get("summary", ""),
                "description":      child.get("description", ""),
                "contentAvailable": bool(child.get("description")),
                "children":         leaves,
            })

        return self._wrap_payload(rl, branches, max_depth)

    def _wrap_payload(
        self, title: str, branches: List[Dict], max_depth: int = 3
    ) -> Dict:
        return {
            "visualization_type": "mindmap",
            "title":              title,
            "central_node": {
                "id":    "root",
                "label": title,
                "x":     CX,
                "y":     CY,
                "color": "#1E293B",
            },
            "branches":    branches,
            "success":     True,
            "max_depth":   max_depth,
            "diversity_metrics": self._diversity_metrics(branches),
        }

    def _diversity_metrics(self, branches: List[Dict]) -> Dict:
        if len(branches) < 2:
            return {"overall_score": 0.5, "concerns": ["Insufficient branches"]}
        labels   = [str(b.get("label", "")).strip() for b in branches]
        overlaps = [
            self._kw_overlap(labels[i], labels[j])
            for i in range(len(labels))
            for j in range(i + 1, len(labels))
        ]
        avg_ov  = sum(overlaps) / len(overlaps) if overlaps else 0.0
        lengths = [len(l.split()) for l in labels]
        lv      = (max(lengths) - min(lengths)) / (max(lengths) + 1) if max(lengths) > 0 else 0.0
        dups    = [
            (labels[i], labels[j], round(self._kw_overlap(labels[i], labels[j]), 2))
            for i in range(len(labels))
            for j in range(i + 1, len(labels))
            if self._kw_overlap(labels[i], labels[j]) > 0.40
        ]
        concerns = []
        if avg_ov > 0.30:
            concerns.append(f"High keyword overlap ({avg_ov:.0%})")
        if dups:
            concerns.append(f"{len(dups)} near-duplicate branch pairs")
        if len(branches) < MIN_BRANCHES:
            concerns.append(f"Only {len(branches)} branches (need ≥{MIN_BRANCHES})")
        score = (1 - min(avg_ov, 1)) * 0.5 + lv * 0.2 + min(len(branches) / 7, 1) * 0.3
        return {
            "overall_score":          round(score, 2),
            "keyword_overlap":        round(avg_ov, 2),
            "label_length_variation": round(lv, 2),
            "duplicate_pairs":        dups,
            "concerns":               concerns,
        }

    def _tree_depth(self, node: Dict) -> int:
        if not isinstance(node, dict) or not node.get("children"):
            return 1
        return 1 + max(self._tree_depth(c) for c in node["children"])

    # JSON PARSING  

    @staticmethod
    def _parse_json(response: Any) -> Optional[Dict]:

        if isinstance(response, dict):
            return response

        text  = str(response or "")
        clean = re.sub(r"```(?:json)?\s*", "", text).replace("```", "").strip()

        # Ensure it starts with {
        if not clean.startswith("{"):
            idx = clean.find("{")
            if idx == -1:
                return None
            clean = clean[idx:]

        # Find outermost JSON object
        start = clean.find("{")
        end   = clean.rfind("}")
        if start == -1 or end <= start:
            return None
        js = clean[start : end + 1]

        # Attempt 1: direct parse
        try:
            return json.loads(js)
        except json.JSONDecodeError:
            pass

        # Attempt 2: light repair (trailing commas, single quotes)
        fixed = re.sub(r",\s*([\]}])", r"\1", js)
        fixed = re.sub(r"'([^']*)'", r'"\1"', fixed)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            # BUG-C FIX: any remaining parse error = treat as truncated → return None
            return None


    # REFUSAL DETECTION


    @staticmethod
    def _is_refusal(text: str) -> bool:
        if not text:
            return False
        sample = text[:800].lower()
        return any(re.search(p, sample) for p in _REFUSAL_PATTERNS)

    # ERROR HELPER
    @staticmethod
    def _err(msg: str) -> Dict:
        return {"visualization_type": "mindmap", "error": msg, "success": False}


# MODULE-LEVEL HELPERS


def _is_real_label(lbl: str) -> bool:
    if not lbl or len(lbl.strip()) < 3:
        return False
    low   = lbl.strip().lower()
    words = low.split()
    if len(words) < 2 and len(lbl.strip()) < 8:
        return False
    if sum(1 for c in lbl if c.isalpha()) < 3:
        return False
    return not any(re.search(p, low) for p in _BAD_LABEL_PATTERNS)


def _sanitize_text(text: str, max_words: int = 18) -> str:
    if not text:
        return ""
    words   = text.split()
    trimmed = " ".join(words[:max_words]).rstrip(".,;: ")
    # Remove exact duplicated halves (e.g. "foo bar foo bar")
    parts = trimmed.split()
    if len(parts) > 4:
        half  = len(parts) // 2
        first = " ".join(parts[:half])
        second= " ".join(parts[half:])
        if first.lower() == second.lower():
            trimmed = first
    return trimmed


def _is_attribution_line(text: str) -> bool:
    if not text:
        return False
    low = text.strip().lower()
    return bool(
        re.match(
            r"^(designed|written|created|published|compiled|edited|authored|"
            r"illustrated|photographed|reprinted|adapted|translated|revised)\s+by\b",
            low,
        )
        or re.match(r"^source\s*:", low)
        or re.match(r"^\[?source\b", low)
        or re.match(r"^from\s+the\s+(book|text|document|article|paper|journal)\b", low)
        or re.match(r"^(figure|fig\.?|table|chart|graph|image|photo)\s*\d", low)
    )


def _is_refusal_text(text: str) -> bool:
    if not text:
        return False
    sample = text[:400].lower()
    return any(re.search(p, sample) for p in _REFUSAL_PATTERNS)