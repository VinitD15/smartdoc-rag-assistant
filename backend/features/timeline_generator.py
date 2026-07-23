from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Set, Tuple

from core.config import Config
from features.deduplication_utils import SemanticDeduplicator 
from utils.topic_extraction import extract_topic, filter_text_for_topic 


class TimelineGenerator:

    def __init__(self, llm_service):
        self.llm    = llm_service
        self.model  = Config.get_model_for_task("analysis")
        self.params = Config.get_params_for_task("analytics")
        self.params.update({
            "temperature": 0.2,
            "num_ctx":     16384,  
            "num_predict": 1800,
        })
        print("✓ Timeline Generator v2 initialized (topic-enforced)")

    # VALIDATION — check for date signals before generation

    def _validate_timeline_content(self, text: str) -> Optional[Dict]:

        # Sample head/mid/tail during validation to catch dates anywhere in the document
        sampled_text = self._sample_text_sections(text)
        date_re = re.compile(
            r"\b(\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
            r"january|february|march|april|may|june|july|august|"
            r"september|october|november|december|q[1-4]\s*\d{4}|"
            r"phase\s+\d+|step\s+\d+|stage\s+\d+|milestone)\b",
            re.IGNORECASE,
        )
        
        # Count date signals in sampled text to catch late-document dates
        date_signals = len(date_re.findall(sampled_text))
        
        if date_signals < 2:
            print(f"  Timeline validation: FAILED (found {date_signals} date signals, need ≥2)")
            return {
                "visualization_type": "timeline",
                "error": f"Timeline generation requires at least 2 dates or timeline markers. Found only {date_signals}. Please provide a document with dates, time periods, milestones, or phases.",
                "success": False,
            }
        
        print(f"  Timeline validation: PASSED ({date_signals} date signals found)")
        return None

    # PUBLIC API

    async def generate(self, text: str, query: str = "", full_text: Optional[str] = None) -> Dict:
        source_text = full_text or text
        # Step 0: extract topic and validate that text has timeline content
        topic = extract_topic(query)
        validation_error = self._validate_timeline_content(source_text)
        if validation_error:
            # Attempt regex fallback even when validation fails to salvage events
            fallback = self._fallback_from_text(source_text, topic, query)
            fallback.setdefault("validation_error", validation_error.get("error"))
            return fallback

        # Step 1: extract specific topic from query
        print(f"  Timeline topic: '{topic}'  (from query: '{query[:60]}')")

        # Step 2: prepare context (date-dense lines, topic-filtered)
        context = self._prepare_context(text or source_text, topic, query)

        if len(context.strip()) < 60:
            return self._fallback_from_text(source_text, topic, query)

        # Step 3: build LLM prompt with topic lock
        prompt = self._build_prompt(context, topic, query)

        max_attempts = 2
        for attempt in range(1, max_attempts + 1):
            print(f"  Timeline generation attempt {attempt}/{max_attempts}")
            try:
                response_text = await self.llm.generate(
                    prompt,
                    model   = self.model,
                    options = {**self.params, "num_predict": 1800},
                )
                response_text = str(response_text or "")

                if self._looks_truncated(response_text):
                    print("  Retry due to incomplete output")
                    if attempt < max_attempts:
                        continue

                data = self._clean_json(response_text)
                if not self._validate_llm_output(data):
                    print("  Timeline LLM: invalid structure")
                    if attempt < max_attempts:
                        print("  Retry due to incomplete output")
                        continue
                    break

                normalized = self._normalize(data, topic, query)
                if normalized:
                    print(f"  Timeline LLM: {len(normalized.get('events', []))} events")
                    return normalized
                print("  Timeline LLM: normalization failed")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
            except Exception as e:
                print(f"  Timeline error: {e}")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
                break

        return self._fallback_from_text(text, topic, query)


    @staticmethod
    def _prepare_context(text: str, topic: str, query: str,
                          max_chars: int = 12000) -> str:  # ✨ Increased from 6000
        """
        Two-pass context building:
        Pass 1: lines with dates/years AND topic keywords
        Pass 2: if not enough, lines with just dates/years
        """
        raw = (text or "").strip()
        if not raw:
            return ""

        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]

        # Build keyword set from topic + query
        _STOP = {"the","a","an","and","or","of","in","on","at","to","for","with",
                 "by","is","are","was","were","be","been","this","that"}
        q_words = set()
        for w in re.findall(r"[a-zA-Z]{3,}", (topic + " " + query).lower()):
            if w not in _STOP:
                q_words.add(w)

        date_re = re.compile(
            r"\b(\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
            r"january|february|march|april|may|june|july|august|"
            r"september|october|november|december|q[1-4]\s*\d{4}|"
            r"phase\s+\d+|step\s+\d+|milestone|stage\s+\d+)\b",
            re.IGNORECASE,
        )

        # Score each line
        scored: List[Tuple[int, int, str]] = []
        for i, ln in enumerate(lines):
            low = ln.lower()
            has_date   = bool(date_re.search(ln))
            topic_hits = sum(1 for w in q_words if w in low)
            score      = (has_date * 5) + (topic_hits * 3)
            if score > 0:
                # Include surrounding lines for context
                for j in range(max(0, i-1), min(len(lines), i+2)):
                    scored.append((score, j, lines[j]))

        # De-duplicate by line index, keep highest score per index
        best: Dict[int, Tuple[int, str]] = {}
        for sc, idx, line in scored:
            if idx not in best or sc > best[idx][0]:
                best[idx] = (sc, line)

        chosen = [line for _, (_, line) in sorted(best.items())]

        # If still not enough, include document head + tail
        joined = "\n".join(chosen)
        if len(joined) < 500:
            head = "\n".join(lines[:40])
            tail = "\n".join(lines[-20:])
            joined = head + "\n...\n" + tail

        return joined[:max_chars]


    # LLM PROMPT — TOPIC LOCKED
 

    @staticmethod
    def _build_prompt(context: str, topic: str, query: str) -> str:
        if topic and len(topic) >= 2:
            topic_instruction = (
                f"CRITICAL: Create a timeline about ONLY '{topic}'.\n"
                f"Only include events/dates that are DIRECTLY about '{topic}'.\n"
                f"If an event is not about '{topic}', SKIP IT completely.\n"
            )
            title_hint = f"Timeline of {topic.title()}"
        else:
            topic_instruction = (
                "Create a complete chronological timeline from the document.\n"
            )
            title_hint = f"Document Timeline"

        return f"""Analyze the document content and build a chronological timeline.
Return ONLY valid JSON.

{topic_instruction}
User query: {query or 'create a timeline'}

JSON schema:
{{
  "title": "3-8 word timeline title",
  "events": [
    {{
      "date": "year or date or phase label",
      "label": "short event name (max 8 words)",
      "description": "factual detail from document (15-25 words)"
    }}
  ],
  "insights": "one sentence describing the progression"
}}

Rules:
1. Use ONLY events explicitly present in the document content below.
2. Extract 5-15 events when available.
3. Keep strict chronological order.
4. label: max 8 words. description: 15-25 words, real facts only.
5. Do not invent dates or events.
6. title suggestion: "{title_hint}"

Document excerpt:
{context}"""

 
    # JSON PARSING


    @staticmethod
    def _clean_json(response: str) -> Optional[Dict]:
        if not response:
            return None
        clean = re.sub(r"```(?:json)?|```", "", response).strip()
        s = clean.find("{")
        e = clean.rfind("}")
        if s != -1 and e != -1 and e > s:
            clean = clean[s:e + 1]
        clean = re.sub(r",\s*([}\]])", r"\1", clean)
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _looks_truncated(text: str) -> bool:
        if not text:
            return True
        clean = re.sub(r"```(?:json)?|```", "", text).strip()
        if "{" not in clean:
            return True
        if "}" not in clean:
            return True
        if clean.count("{") != clean.count("}"):
            return True
        if clean.count("[") != clean.count("]"):
            return True
        tail = re.sub(r"\s+$", "", clean)
        if not tail:
            return True
        return tail[-1] not in ("}", "]")

    @staticmethod
    def _validate_llm_output(data: Optional[Dict]) -> bool:
        if not isinstance(data, dict):
            return False
        events = data.get("events", [])
        if not isinstance(events, list) or len(events) == 0:
            return False
        valid_events = [
            e for e in events
            if isinstance(e, dict) and str(e.get("date", "")).strip() and str(e.get("label", "")).strip()
        ]
        return len(valid_events) >= 2

    # NORMALIZATION
  
    def _deduplicate_events(self, events: List[Dict]) -> List[Dict]:

        if len(events) <= 1:
            return events
        
        deduplicated = []
        for event in events:
            is_duplicate = False
            current_label = event.get("label", "").lower().strip()
            
            for existing in deduplicated:
                existing_label = existing.get("label", "").lower().strip()
                
                # Skip if labels are too similar (indicates duplicate event)
                similarity = SemanticDeduplicator.semantic_similarity(
                    current_label, existing_label
                )
                
                if similarity >= 0.70:  # High threshold for events
                    is_duplicate = True
                    break
            
            if not is_duplicate and current_label:
                deduplicated.append(event)
        
        return deduplicated

    def _calculate_confidence(self, events: List[Dict]) -> float:

        score = 0.5  # Base confidence
        
        # Boost for event count
        if len(events) >= 8:
            score += 0.25
        elif len(events) >= 5:
            score += 0.15
        elif len(events) >= 3:
            score += 0.1
        
        # Boost for descriptions
        avg_desc_len = sum(len(ev.get("description", "")) for ev in events) / max(len(events), 1)
        if avg_desc_len > 150:
            score += 0.2
        elif avg_desc_len > 80:
            score += 0.1
        
        # Boost for date clarity (check if dates look parseable)
        clear_dates = 0
        for ev in events:
            date_str = str(ev.get("date", ""))
            if any(char.isdigit() for char in date_str):
                clear_dates += 1
        
        date_clarity = clear_dates / max(len(events), 1)
        if date_clarity > 0.8:
            score += 0.15
        
        return min(1.0, score)

    def _normalize(self, data: Optional[Dict], topic: str,
                    query: str) -> Optional[Dict]:
        if not data or not isinstance(data, dict):
            return None

        events_raw = data.get("events", [])
        if not isinstance(events_raw, list):
            return None

        events: List[Dict] = []
        seen: Set[str] = set()

        for idx, ev in enumerate(events_raw):
            if not isinstance(ev, dict):
                continue
            date  = str(ev.get("date",  "")).strip()
            label = str(ev.get("label", "")).strip()
            desc  = str(ev.get("description", "")).strip()

            if not date or not label:
                continue

            key = (date.lower(), label.lower()[:30])
            if key in seen:
                continue
            seen.add(key)

            events.append({
                "date":        self._clean_text(date,  max_chars=36,  sentence=False),
                "label":       self._clean_text(label, max_chars=90,  sentence=False),
                "description": self._clean_text(desc,  max_chars=260, sentence=True),
                "_sort":       self._sort_key(date, idx),
            })

        if len(events) < 3:
            return None

        events.sort(key=lambda x: x["_sort"])
        for ev in events:
            ev.pop("_sort", None)

        title = str(data.get("title") or
                    (f"Timeline of {topic.title()}" if topic else f"Timeline — {query[:40] or 'Document'}"))

        #  PHASE 3: Deduplicate events with semantic filtering
        events = self._deduplicate_events(events)

        return {
            "visualization_type": "timeline",
            "title":    self._clean_text(title, max_chars=90, sentence=False),
            "events":   events[:18],
            "insights": self._clean_text(
                str(data.get("insights") or
                    "Chronological progression extracted from the document."),
                max_chars=320, sentence=True,
            ),
            "success": True,
            "confidence": round(self._calculate_confidence(events), 2),  # ✨ NEW: Confidence score
        }

    # SORT KEY


    @staticmethod
    def _sort_key(date_text: str, fallback_idx: int) -> Tuple[int, int]:
        low = date_text.lower()

        # Four-digit year
        year_m = re.search(r"\b(1[0-9]\d{2}|20\d{2}|21\d{2})\b", low)
        if year_m:
            return (int(year_m.group(1)), fallback_idx)

        # Phase / step / milestone / stage
        phase_m = re.search(r"\b(?:phase|step|stage|milestone)\s+(\d+)\b", low)
        if phase_m:
            return (10_000 + int(phase_m.group(1)), fallback_idx)

        # Quarter
        q_m = re.search(r"\bq([1-4])\b", low)
        if q_m:
            return (9_800 + int(q_m.group(1)), fallback_idx)

        # Month name
        _MONTHS = {
            "january":1,"february":2,"march":3,"april":4,"may":5,"june":6,
            "july":7,"august":8,"september":9,"october":10,"november":11,"december":12,
        }
        for name, num in _MONTHS.items():
            if name in low:
                return (9_500 + num, fallback_idx)

        # Early / middle / late
        if "early" in low:
            return (9_400, fallback_idx)
        if "mid" in low or "middle" in low:
            return (9_450, fallback_idx)
        if "late" in low or "end" in low:
            return (9_480, fallback_idx)

        return (20_000, fallback_idx)


    # REGEX FALLBACK — pure Python, topic-filtered

    def _calculate_relevance(self, text: str, topic_keywords: List[str]) -> float:

        if not topic_keywords or not text:
            return 1.0  # Neutral score
        
        text_lower = text.lower()
        scores = []
        
        for keyword in topic_keywords:
            kw = keyword.lower()
            
            # Exact match = full score
            if kw in text_lower:
                scores.append(1.0)
            else:
                # Fuzzy match: check for partial overlaps (3+ char substrings)
                best_match = 0.0
                for i in range(len(kw) - 2):
                    substr = kw[i:i+3]
                    if substr in text_lower:
                        best_match = max(best_match, 0.6)  # Partial match
                        break
                
                # Check for synonyms/related words (simple heuristics)
                if kw in ("war", "conflict", "fight"):
                    if any(w in text_lower for w in ["attack", "battle", "defeat", "victory", "enemy"]):
                        best_match = max(best_match, 0.5)
                elif kw in ("develop", "develop", "evolve", "change"):
                    if any(w in text_lower for w in ["progress", "improve", "transform", "increase", "shift"]):
                        best_match = max(best_match, 0.5)
                elif kw in ("event", "happen", "occur"):
                    if any(w in text_lower for w in ["date", "year", "period", "phase", "stage"]):
                        best_match = max(best_match, 0.4)
                
                scores.append(best_match)
        
        # Return average relevance across keywords
        return sum(scores) / len(scores) if scores else 0.0

    def _fallback_from_text(self, text: str, topic: str, query: str) -> Dict:
        raw    = self._sample_text_sections(text)
        topic_kws = [w.lower() for w in topic.split()
                     if len(w) > 2] if topic else []

        # Split to sentences
        sentence_split = re.split(r"(?<=[.!?])\s+", raw)

        date_re = re.compile(
            r"\b(\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
            r"january|february|march|april|may|june|july|august|"
            r"september|october|november|december|q[1-4]\s*\d{4}|"
            r"phase\s+\d+|step\s+\d+|stage\s+\d+|milestone)\b",
            re.IGNORECASE,
        )

        events: List[Dict] = []
        seen: Set[str] = set()

        for idx, sent in enumerate(sentence_split):
            s = sent.strip()
            if len(s) < 20:
                continue
            m = date_re.search(s)
            if not m:
                continue

            # NEW: Use semantic relevance instead of strict keyword matching
            if topic_kws:
                relevance = self._calculate_relevance(s, topic_kws)
                if relevance < 0.3:  # Skip if very low relevance
                    continue

            date  = m.group(1)
            label = self._clean_text(" ".join(s.split()[:8]),  max_chars=80, sentence=False)
            desc  = self._clean_text(" ".join(s.split()[8:30]) or s, max_chars=260, sentence=True)

            key = (date.lower(), label.lower()[:30])
            if key in seen:
                continue
            seen.add(key)

            events.append({
                "date":        date,
                "label":       label,
                "description": desc,
                "_sort":       self._sort_key(date, idx),
            })

            if len(events) >= 18:  #  Increased from 14 to 18
                break

        # If topic filter left too few events, retry without topic filter
        if len(events) < 2 and topic_kws:
            print(f"  Timeline fallback: topic '{topic}' found {len(events)} events — retrying without filter")
            for idx, sent in enumerate(sentence_split):
                s = sent.strip()
                if len(s) < 20:
                    continue
                m = date_re.search(s)
                if not m:
                    continue
                date  = m.group(1)
                label = self._clean_text(" ".join(s.split()[:8]),  max_chars=80, sentence=False)
                desc  = self._clean_text(" ".join(s.split()[8:30]) or s, max_chars=260, sentence=True)
                key = (date.lower(), label.lower()[:30])
                if key in seen:
                    continue
                seen.add(key)
                events.append({
                    "date":  date,
                    "label": label,
                    "description": desc,
                    "_sort": self._sort_key(date, idx),
                })
                if len(events) >= 15:  #  Increased from 12 to 15
                    break

        if len(events) < 2:
            return {
                "visualization_type": "timeline",
                "title":    f"Timeline — {topic or 'Document'}",
                "events":   [],
                "insights": "No chronological signals were found in this document section.",
                "success":  False,
            }

        events.sort(key=lambda x: x["_sort"])
        for ev in events:
            ev.pop("_sort", None)

        title = (f"Timeline of {topic.title()}" if topic
                 else f"Timeline — {query[:40] or 'Document'}")

        return {
            "visualization_type": "timeline",
            "title":    self._clean_text(title, max_chars=90, sentence=False),
            "events":   events,
            "insights": f"Timeline extracted from document using date and phase markers{' for ' + topic if topic else ''}.",
            "success":  False,
        }

    @staticmethod
    def _sample_text_sections(text: str, max_total: int = 24000) -> str:
        """Capture head/middle/tail slices so late document timelines are not missed."""
        raw = (text or "").strip()
        if len(raw) <= max_total:
            return raw

        slice_len = max_total // 3
        head      = raw[:slice_len]
        mid_start = max(len(raw) // 2 - slice_len // 2, 0)
        mid       = raw[mid_start:mid_start + slice_len]
        tail      = raw[-slice_len:]

        return "\n\n".join([head, mid, tail])

  
    # TEXT CLEANER


    @staticmethod
    def _clean_text(value: str, max_chars: int = 260, sentence: bool = True) -> str:
        text = " ".join(str(value or "").split()).strip()
        if not text:
            return ""
        if len(text) <= max_chars:
            return text

        cut = text[:max_chars].rstrip()

        if sentence:
            punct_idx = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"), cut.rfind(";"))
            if punct_idx >= int(max_chars * 0.55):
                return cut[:punct_idx + 1].strip()

        space_idx = cut.rfind(" ")
        if space_idx >= int(max_chars * 0.6):
            cut = cut[:space_idx]

        return cut.strip() + "..."