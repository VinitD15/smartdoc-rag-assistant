import json
import re
from collections import Counter
from typing import Dict, List, Optional, Union

from core.config import Config

_EMPTY_SET = frozenset({
    "not specified", "not mentioned", "n/a", "na", "none", "unknown",
    "not available", "not stated", "unspecified", "no data", "–", "—", "-",
    "not applicable", "not provided", "not given", "not found",
    "not mentioned in the text", "not discussed in the text",
    "not present in the text", "not described in the text",
    "not covered in the text", "no information available",
    "no information provided", "information not available",
    "not covered", "not included", "not present", "not discussed",
    "no data available", "not explicitly mentioned", "not explicitly stated",
    "not explicitly provided", "not explicitly discussed",
})

_EMPTY_RE = re.compile(
    r"\b(not|no|cannot|can't|couldn't|does not|doesn't|did not|didn't)\b.{0,30}"
    r"\b(found|specified|mentioned|provided|available|discussed|covered|stated|"
    r"included|described|indicated|given|present|shown|noted|referenced)\b"
    r"(.{0,30}\b(text|document|passage|provided|source|content|excerpt)\b)?",
    re.IGNORECASE,
)

# Section-header words that should never be treated as comparison entities
_HEADER_BLACKLIST = frozenset({
    "introduction", "overview", "background", "summary", "conclusion",
    "abstract", "preface", "foreword", "appendix", "references", "bibliography",
    "contents", "index", "glossary", "acknowledgements", "acknowledgments",
    "table", "figure", "section", "chapter", "part", "note", "notes",
    "example", "examples", "details", "description", "analysis", "discussion",
    "comparison", "result", "results", "finding", "findings", "method",
    "methods", "approach", "approaches", "feature", "features",
})


def _is_empty(value) -> bool:
    """Return True if value is absent, a placeholder, or a long-form refusal."""
    if value is None:
        return True
    s = str(value).strip()
    if not s or s == "—":
        return True
    low = s.lower().rstrip(".")
    if low in _EMPTY_SET:
        return True
    # BUG-7 FIX: catch multi-word refusals
    if _EMPTY_RE.search(s):
        return True
    return False


class ComparisonGenerator:

    # Header words that disqualify a line from being used as entity source
    _ENTITY_BLACKLIST = _HEADER_BLACKLIST | {
        "the", "a", "an", "this", "these", "those", "such", "some",
        "key", "main", "major", "primary", "secondary", "general", "specific",
        "first", "second", "third", "finally", "additionally", "furthermore",
    }

    def __init__(self, llm_service):
        self.llm    = llm_service
        self.model  = Config.get_model_for_task("analysis")
        self.params = Config.get_params_for_task("analytics")
        self.params.update({
            "temperature": 0.3,
            "num_ctx":     16384,
            "num_predict": 4096,   # BUG-3 FIX: was 2500 — not enough for real comparisons
        })
        print("✓ ComparisonGenerator v6 initialized")

    # PUBLIC API

    async def generate(
        self,
        text: str,
        query: str = "",
        full_text: Optional[str] = None,
    ) -> Dict:
        source = (full_text or text or "").strip()
        if not source:
            return self._fail("No content provided.")

        entities = self._extract_entities(source)
        has_cues  = self._has_comparison_cues(source)

        if len(entities) < 2 and not has_cues:
            print("  [v6] Comparison validation: FAILED")
            return {
                "visualization_type": "comparison",
                "error": (
                    "Could not detect two or more comparable entities or "
                    "comparison language in the document."
                ),
                "success": False,
            }
        print(f"  [v6] Validation PASSED — {len(entities)} entities, cues={has_cues}")

        context = self._prepare_context(source, query)
        if len(context.strip()) < 120:
            return self._fallback_from_text(source, query, entities)

  
        for attempt in range(1, 3):
            prompt = (
                self._build_prompt(context, query)
                if attempt == 1
                else self._build_retry_prompt(context, query)
            )
            shorter_budget = attempt == 2
            options = {
                **self.params,
                "num_predict": 2500 if shorter_budget else 4096,
            }
            try:
                raw = await self.llm.generate(prompt, model=self.model, options=options)
                data = self._parse_json(raw)

                if data is None:
                    print(f"  [v6] attempt {attempt}: JSON parse failed (truncated?)")
                    continue

                normalized = self._normalize(data, query)
                if normalized:
                    print(f"  [v6] attempt {attempt}: success")
                    return normalized

                print(f"  [v6] attempt {attempt}: invalid structure after normalise")

            except Exception as exc:
                print(f"  [v6] attempt {attempt} error: {exc}")

        print("  [v6] both attempts failed — using Python fallback")
        return self._fallback_from_text(source, query, entities)

    # VALIDATION HELPERS  
   

    def _extract_entities(self, text: str) -> List[str]:

        # Find all capitalised runs (1–4 words, each capitalised)
        pattern = re.compile(
            r"\b([A-Z][A-Za-z0-9\+#\.]{1,30}"
            r"(?:\s+[A-Z][A-Za-z0-9\+#\.]{1,30}){0,3})\b"
        )
        counts: Counter = Counter()
        for m in pattern.finditer(text):
            phrase = m.group(1).strip()
            # Filter: must not be a blacklisted header word, must be >2 chars
            words  = phrase.split()
            first  = words[0].lower()
            if first in self._ENTITY_BLACKLIST:
                continue
            if len(phrase) < 2:
                continue
            # Must contain at least one alphabetic char beyond just an initial
            if not re.search(r"[A-Za-z]{2}", phrase):
                continue
            counts[phrase] += 1

        # Return entities that appear at least once, ranked by frequency
        return [e for e, _ in counts.most_common(20) if counts[e] >= 1]

    @staticmethod
    def _has_comparison_cues(text: str) -> bool:
        cmp_re = re.compile(
            r"\b(vs\.?|versus|compared|compare|whereas|while|better|worse|"
            r"advantage|disadvantage|pros|cons|difference|differs?\s+from|"
            r"contrast|unlike|distinct|similarity|on\s+the\s+other\s+hand|"
            r"in\s+contrast|by\s+comparison)\b",
            re.IGNORECASE,
        )
        return len(cmp_re.findall(text)) >= 2


    # PROMPTS  

    def _build_prompt(self, context: str, query: str) -> str:
        """
        BUG-5 FIX: Unified strategy — LLM writes "—" for missing values instead of
        omitting keys (the old instruction contradicted the normaliser which always
        filled missing keys with None anyway). Now both sides agree: "—" means absent.
        """
        query_hint = f'\nFocus on: "{query}"' if query else ""
        return f"""Extract a structured comparison from the text below.{query_hint}

Return ONLY valid JSON. No markdown, no explanation, no trailing text.

{{
  "title": "Short descriptive comparison title (max 10 words)",
  "dimensions": ["Aspect1", "Aspect2", "Aspect3", "Aspect4", "Aspect5"],
  "items": [
    {{
      "name": "Entity name exactly as it appears in the text",
      "description": "One sentence capturing this entity's role or purpose.",
      "values": {{
        "Aspect1": "Concrete value from the text — a phrase or full sentence",
        "Aspect2": "—",
        "Aspect3": "Another concrete value"
      }}
    }}
  ],
  "insights": "One sentence naming the most meaningful difference between the entities."
}}

STRICT RULES:
1. Identify 2–5 real named entities from the text (products, technologies, people, concepts, etc.)
2. Choose 4–6 dimensions that MEANINGFULLY differentiate the entities.
   Use SPECIFIC labels from the text (e.g. "Training data size", "Release year", "Licensing model").
   NEVER use generic labels: "Overview", "Feature", "Aspect", "Detail", "Information".
3. Values come from the text. Write a phrase or full sentence if needed.
   If the text has no value for a dimension+entity pair, write exactly: "—"
   Do NOT write "Not mentioned", "N/A", "Unknown", "Not specified" or any variation.
   The ONLY valid placeholder is the single character: —
4. All items must use the EXACT same dimension keys listed in "dimensions".
5. Do not invent facts not in the text.
6. "insights" must reference real values, not "—" placeholders.
7. Close all JSON brackets. Do not truncate.

TEXT:
{context}
"""

    def _build_retry_prompt(self, context: str, query: str) -> str:
        """
        BUG-9 FIX: Shorter retry prompt — fewer dimensions, simpler structure.
        Used when attempt 1 truncates or fails JSON validation.
        """
        query_hint = f'\nFocus on: "{query}"' if query else ""
        return f"""Extract a simple comparison from this text.{query_hint}

Return ONLY valid JSON, no markdown.

{{
  "title": "Comparison title",
  "dimensions": ["Dim1", "Dim2", "Dim3"],
  "items": [
    {{"name": "Entity A", "description": "What it is.", "values": {{"Dim1": "value or —", "Dim2": "value or —", "Dim3": "value or —"}}}},
    {{"name": "Entity B", "description": "What it is.", "values": {{"Dim1": "value or —", "Dim2": "value or —", "Dim3": "value or —"}}}}
  ],
  "insights": "Key difference between the entities."
}}

Rules: real named entities only, specific dimension labels, "—" for missing values, close all brackets.

TEXT:
{context[:5000]}
"""

    # CONTEXT PREPARATION  

    def _prepare_context(self, text: str, query: str) -> str:
        """
        BUG-4 FIX: Old code moved comparison-cue lines to the top and appended
        the rest — this destroyed table and list structure (headers separated from
        their data rows). Now paragraphs are scored and sorted at the PARAGRAPH
        level, preserving all line order within each paragraph.
        """
        raw = (text or "").strip()
        if not raw:
            return ""

        cmp_re = re.compile(
            r"\b(vs\.?|versus|compare|difference|whereas|while|better|worse|"
            r"advantage|disadvantage|pros|cons|unlike|contrast|similar)\b",
            re.IGNORECASE,
        )

        # Split into paragraphs (preserve internal line order)
        paragraphs = re.split(r"\n\s*\n|\n{2,}", raw)

        def score_para(p: str) -> int:
            s = 0
            s += len(cmp_re.findall(p)) * 3     # comparison cues
            s += len(re.findall(r"\|", p))       # table-like structure
            s += 1 if re.search(r"\b(vs\.?|versus)\b", p, re.I) else 0
            return s

        # Sort paragraphs by relevance score (stable sort = preserves order for equal scores)
        scored = sorted(
            [(score_para(p), p) for p in paragraphs if p.strip()],
            key=lambda x: x[0],
            reverse=True,
        )

        combined = "\n\n".join(p for _, p in scored)
        return combined[:12000]

    # JSON PARSING 

    @staticmethod
    def _parse_json(response: str) -> Optional[Dict]:

        if not response:
            return None
        try:
            clean = re.sub(r"```(?:json)?|```", "", response).strip()
            start, end = clean.find("{"), clean.rfind("}")
            if start == -1 or end <= start:
                return None
            js = clean[start : end + 1]

            # Attempt 1: direct parse
            try:
                return json.loads(js)
            except json.JSONDecodeError:
                pass

            # Attempt 2: light repair
            fixed = re.sub(r",\s*([\]}])", r"\1", js)   # trailing commas
            fixed = re.sub(r"'([^']*)'", r'"\1"', fixed) # single → double quotes
            try:
                return json.loads(fixed)
            except json.JSONDecodeError:
                return None  # treat as truncated
        except Exception:
            return None

    # NORMALISE 

    def _normalize(self, data: Optional[Dict], query: str) -> Optional[Dict]:
        if not data or not isinstance(data, dict):
            return None

        raw_items = data.get("items", [])
        if not isinstance(raw_items, list) or len(raw_items) < 2:
            return None

        items: List[Dict] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            if not name or name.lower() in self._ENTITY_BLACKLIST:
                continue

            values_raw = item.get("values", {})
            if not isinstance(values_raw, dict):
                continue

            clean_values: Dict[str, Union[str, float, None]] = {}
            for k, v in values_raw.items():
                key = str(k).strip()[:60]
                if not key:
                    continue
                # BUG-2 + BUG-7 FIX: aggressive empty detection
                if _is_empty(v):
                    clean_values[key] = None   # preserve key, mark as absent
                    continue
                if isinstance(v, (int, float)):
                    clean_values[key] = float(v)
                else:
                    sv = str(v).strip()
                    clean_values[key] = sv[:400] if sv else None


            real_count = sum(1 for v in clean_values.values() if v is not None)
            if real_count == 0:
                print(f"  [v6] dropping item '{name}' — zero real values")
                continue

            raw_desc  = str(item.get("description", "")).strip()
            description = "" if _is_empty(raw_desc) else raw_desc[:300]

            items.append({
                "name":        name[:64],
                "description": description,
                "type":        self._detect_entity_type(name, description),
                "values":      clean_values,
            })

        if len(items) < 2:
            print(f"  [v6] normalise: only {len(items)} valid items — need ≥2")
            return None

        items = self._deduplicate_items(items)

        # Resolve dimension order — prefer LLM's declared order
        llm_dims: List[str] = [
            d for d in (data.get("dimensions") or [])
            if isinstance(d, str) and d.strip()
        ]
        if llm_dims:
            # Keep dims that appear in at least one item's values
            dimensions = [d for d in llm_dims if any(d in it["values"] for it in items)][:7]
        else:
            key_counts: Counter = Counter()
            for it in items:
                key_counts.update(it["values"].keys())
            dimensions = [k for k, _ in key_counts.most_common(7)]

        if not dimensions:
            return None


        for item in items:
            item["values"] = {dim: item["values"].get(dim) for dim in dimensions}

        numeric_layer = self._build_numeric_layer(items, dimensions)
        has_numeric   = bool(numeric_layer)
        llm_insight   = str(data.get("insights") or "").strip()
        insight       = self._generate_insight(items, dimensions, llm_insight)

        title_raw = str(data.get("title") or "").strip()
        title = (
            title_raw[:90]
            if title_raw and not _is_empty(title_raw)
            else f"Comparison — {query[:40] or 'Document'}"
        )

        return {
            "visualization_type": "comparison",
            "title":           title,
            "items":           items[:6],
            "dimensions":      dimensions,
            "numeric_metrics": numeric_layer,
            "insights":        insight[:300],
            "success":         True,
            "confidence":      round(self._calculate_confidence(items, has_numeric), 2),
        }

  
    # NUMERIC LAYER  
  

    def _build_numeric_layer(
        self, items: List[Dict], dimensions: List[str]
    ) -> Optional[List[Dict]]:

        scored_items: List[Dict] = []
        for item in items:
            metrics: Dict[str, Dict] = {}
            for dim in dimensions:
                raw   = item.get("values", {}).get(dim)
                score = self._value_to_score(raw)
                if score is not None:
                    metrics[dim] = {"value": round(score, 3), "partial": False}
            if metrics:
                scored_items.append({
                    "name":    item.get("name", "")[:64],
                    "metrics": metrics,
                })

        if not scored_items:
            return None

        # Count how many items scored each dimension
        dim_counts: Counter = Counter()
        for si in scored_items:
            dim_counts.update(si["metrics"].keys())

        # BUG-8 FIX: include ALL scored dimensions, mark single-item ones as partial
        all_scored_dims = set(dim_counts.keys())
        if not all_scored_dims:
            return None

        cleaned: List[Dict] = []
        for si in scored_items:
            m = {}
            for dim in all_scored_dims:
                if dim in si["metrics"]:
                    entry          = si["metrics"][dim].copy()
                    entry["partial"] = dim_counts[dim] < 2   # BUG-8 FIX
                    m[dim]         = entry
            if m:
                cleaned.append({"name": si["name"], "metrics": m})

        total = sum(len(si["metrics"]) for si in cleaned)
        return cleaned if total >= 1 else None

    # FALLBACK 

    def _fallback_from_text(
        self, text: str, query: str, precomputed_entities: Optional[List[str]] = None
    ) -> Dict:

        # Use pre-computed entities if available (already filtered and ranked)
        if precomputed_entities and len(precomputed_entities) >= 2:
            entities = precomputed_entities[:4]
        else:
            entities = self._extract_entities((text or "")[:14000])[:4]

        if len(entities) < 2:
            return self._fail("Not enough named entities detected for a comparison.")

        # Dimension labels: common meaningful words from text, not section headers
        raw_words = re.findall(r"\b([A-Za-z]{4,})\b", text or "")
        stop = {
            "the", "and", "with", "this", "that", "from", "into", "over",
            "for", "are", "was", "were", "been", "have", "has", "had",
            "not", "but", "can", "may", "will", "more", "also", "when",
            "than", "their", "they", "what", "which", "there", "would",
        } | _HEADER_BLACKLIST
        dims = list(dict.fromkeys(
            w.capitalize() for w in raw_words if w.lower() not in stop
        ))[:4] or ["Purpose", "Approach", "Impact"]

        items = [
            {
                "name":        e,
                "description": "",
                "type":        "General",
                "values":      {d: None for d in dims},
            }
            for e in entities
        ]
        items = self._deduplicate_items(items)

        return {
            "visualization_type": "comparison",
            "title":           f"Comparison — {query[:40] or 'Document'}",
            "dimensions":      dims,
            "items":           items[:6],
            "numeric_metrics": None,
            "insights":        (
                "Comparison derived from detected entities — "
                "provide richer source text for better results."
            ),
            "success":    True,
            "confidence": 0.3,
        }

    # INSIGHT


    def _generate_insight(
        self, items: List[Dict], dimensions: List[str], llm_insight: str
    ) -> str:
        # Use LLM insight if it's meaningful and doesn't contain placeholders
        if (
            llm_insight
            and not _is_empty(llm_insight)
            and len(llm_insight) > 20
            and "—" not in llm_insight
        ):
            return llm_insight

        # Generate from first dimension where both items have real values
        if len(items) >= 2 and dimensions:
            for dim in dimensions:
                v1 = items[0]["values"].get(dim)
                v2 = items[1]["values"].get(dim)
                if v1 and v2 and not _is_empty(v1) and not _is_empty(v2):
                    n1, n2 = items[0]["name"], items[1]["name"]
                    return (
                        f"{n1} and {n2} differ in {dim}: "
                        f"{str(v1)[:80]} vs {str(v2)[:80]}."
                    )

        names = [it["name"] for it in items[:2]]
        return f"Comparing {' and '.join(names)} across {len(dimensions)} dimensions."


    # CONFIDENCE

    def _calculate_confidence(self, items: List[Dict], has_numeric: bool) -> float:
        score = 0.2
        n     = len(items)
        score += 0.2 if n >= 4 else 0.15 if n >= 3 else 0.1

        total_slots = n * max(len(items[0]["values"]), 1)
        filled = sum(
            1 for it in items
            for v in it["values"].values()
            if v is not None and not _is_empty(str(v))
        )
        score += 0.25 * (filled / max(total_slots, 1))

        if has_numeric:
            score += 0.15

        desc_avg = sum(len(it.get("description", "")) for it in items) / max(n, 1)
        score += 0.1 if desc_avg > 80 else 0.05 if desc_avg > 30 else 0

        return min(1.0, score)


    # HELPERS


    @staticmethod
    def _fail(message: str) -> Dict:
        return {"visualization_type": "comparison", "error": message, "success": False}

    @staticmethod
    def _detect_entity_type(name: str, description: str) -> str:
        combined = (name + " " + description).lower()
        for word, label in [
            ("framework", "Framework"), ("library", "Library"),
            ("platform", "Platform"),  ("tool", "Tool"),
            ("model", "Model"),        ("language", "Language"),
            ("database", "Database"),  ("algorithm", "Algorithm"),
            ("protocol", "Protocol"),  ("system", "System"),
        ]:
            if word in combined:
                return label
        return "General"

    @staticmethod
    def _value_to_score(value) -> Optional[float]:
        if value is None or _is_empty(value):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip()
        if not text:
            return None

        # Direct numeric extraction
        m = re.search(r"(-?\d+(?:\.\d+)?)\s*(%|percent|points?)?", text)
        if m:
            try:
                v = float(m.group(1))
                if m.group(2) and "%" in m.group(2):
                    return min(v / 100.0, 1.0)
                return v
            except ValueError:
                pass

        # Qualitative buckets
        lower = text.lower()
        buckets = [
            (r"\b(excellent|very high|outstanding|superior|best|fastest)\b",    1.0),
            (r"\b(high|strong|advanced|robust|good|fast|efficient)\b",          0.78),
            (r"\b(medium|moderate|average|fair|balanced|mixed)\b",              0.5),
            (r"\b(low|weak|poor|limited|minimal|slow|basic)\b",                 0.25),
            (r"\b(very low|negligible|minimal|none|absent)\b",                  0.08),
            (r"\b(increasing|growing|rising|improving|expanding)\b",            0.65),
            (r"\b(decreasing|declining|falling|deteriorating|shrinking)\b",     0.35),
            (r"\b(yes|present|available|included|supported|enabled)\b",         0.7),
            (r"\b(no|absent|unavailable|excluded|not supported|disabled)\b",    0.1),
        ]
        for pattern, s in buckets:
            if re.search(pattern, lower):
                return s
        return None

    def _deduplicate_items(self, items: List[Dict]) -> List[Dict]:
        if len(items) <= 1:
            return items
        deduped: List[Dict] = []
        seen: set            = set()
        for item in items:
            name = item.get("name", "").lower().strip()
            is_dup = False
            for s in seen:
                if name == s:
                    is_dup = True
                    break
                nw, sw = set(name.split()), set(s.split())
                if nw and sw and len(nw & sw) / max(len(nw), len(sw)) > 0.8:
                    is_dup = True
                    break
            if not is_dup:
                deduped.append(item)
                seen.add(name)
        return deduped