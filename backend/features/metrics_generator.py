import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from core.config import Config

logger = logging.getLogger(__name__)


_ALLOWED_AI_METRICS = {
    "accuracy",
    "response relevance",
    "precision",
    "recall",
    "f1 score",
    "response latency",
    "latency",
    "user engagement",
    "engagement",
    "model confidence",
    "hallucination rate",
    "grammar correction accuracy",
    "translation accuracy",
    "correctness",
    "relevance",
}

_ALLOWED_STATISTICAL_METRICS = {
    "mean",
    "median",
    "min",
    "max",
    "standard deviation",
    "std dev",
    "variance",
    "count",
    "total",
    "sum",
    "range",
    "q1",
    "q3",
    "iqr",
}

# Blacklist: metrics that MUST NOT appear
_FORBIDDEN_METRICS = {
    "agile velocity",
    "sprint",
    "velocity",
    "feature completion",
    "story points",
    "burndown",
    "velocity points",
    "total number of sprints",
    "features completed in sprint",
    "developer productivity",
}


class MetricsGenerator:


    _MODEL_KEY = "analysis"

    # LLM options for Pass-1]

    _OPTIONS_PASS1 = {
        "temperature":    0.1,
        "top_p":          0.85,
        "top_k":          30,
        "num_ctx":        6144,
        "num_predict":    1200,
        "repeat_penalty": 1.1,
    }

    # LLM options for Pass-2 (smaller, faster) 
    _OPTIONS_PASS2 = {
        "temperature":    0.1,
        "top_p":          0.85,
        "top_k":          20,
        "num_ctx":        3072,
        "num_predict":    600,
        "repeat_penalty": 1.1,
    }

    #  Pass-1 prompt 
    _PROMPT_FULL = """Extract metrics from the document below.
Query: "{query}"

CRITICAL RULES (MUST FOLLOW):
- ONLY generate metrics that describe ACTUAL DATA in the document.
- ALLOWED metric types: accuracy, precision, recall, relevance, latency, engagement, confidence, mean, median, min, max, standard_deviation, count, sum, range.
- FORBIDDEN (never create these): agile velocity, sprint metrics, feature completion, story points, burndown, project management metrics.
- If the document is about AI/ML, use AI evaluation metrics (accuracy, precision, recall, relevance, latency).
- If the document contains numbers/statistics, use statistical metrics (mean, max, count, sum).
- NEVER invent metrics that don't exist in the text.

Return ONLY this JSON (no markdown, no extra text):
{{
  "visualization_type": "metrics",
  "title": "<3-6 word chart title>",
  "metrics": [
    {{ "label": "<3-5 word label>", "value": <plain number> }},
    {{ "label": "<3-5 word label>", "value": <plain number> }}
  ],
  "insights": "<1-2 sentences about the numbers>"
}}

Rules:
- Find 6-12 data points from the document (percentages, counts, scores, rates, totals).
- value = plain number only. "90.9%" → 90.9, "$1,200" → 1200, "3K" → 3000.
- If fewer than 6 real numbers exist, extract what's there and use fewer metrics (minimum 3).
- Extract table rows as individual metrics.

Document:
{context}"""

    # Pass-2 prompt (shorter, simpler)
    _PROMPT_SIMPLE = """Extract metrics from the text below.

RULES:
- ONLY use metrics that describe data actually in the text.
- ALLOWED: accuracy, precision, recall, relevance, latency, mean, max, count, sum, standard_deviation.
- FORBIDDEN: agile velocity, sprint, feature completion, story points, burndown.
- NO invented metrics.

Return ONLY JSON:
{{"visualization_type":"metrics","title":"Key Metrics","metrics":[{{"label":"item","value":0}}],"insights":"summary"}}

Minimum 2 metrics. Use plain numbers only.
Text: {context}"""

    def __init__(self, llm_service):
        self.llm   = llm_service
        self._model = Config.get_model_for_task(self._MODEL_KEY)
        logger.info("MetricsGenerator v4 ready (model=%s, with data-type detection)", self._model)

    #  DATA TYPE DETECTION
    @staticmethod
    def _detect_data_type(text_context: str) -> str:
        """
        Analyze input to determine what type of metrics to generate.
        
        Returns:
          'numerical' - CSV/Excel-like data with numbers (mean, median, std, etc)
          'ai_evaluation' - Text about AI system performance (accuracy, relevance, latency, etc)
          'mixed' - Both numerical and text
          'text' - Pure text, no numbers
        """
        lines = text_context.split('\n')
        
        # Count various patterns
        numeric_lines = 0
        csv_patterns = 0
        ai_eval_keywords = 0
        total_lines = len([l for l in lines if l.strip()])
        
        ai_keywords = [
            'accuracy', 'precision', 'recall', 'f1', 'relevance', 'latency',
            'engagement', 'performance', 'hallucination', 'correctness',
            'response time', 'model', 'ai', 'llm', 'neural', 'training',
            'confidence', 'score', 'rating', 'benchmark', 'evaluation'
        ]
        
        for line in lines:
            s = line.strip()
            if not s:
                continue
            
            # Check for numeric patterns
            if re.search(r'\d+\.?\d*', s):
                numeric_lines += 1
                # CSV pattern: comma-separated values or pipe-separated
                if ',' in s or '|' in s:
                    csv_patterns += 1
            
            # Check for AI evaluation keywords
            if any(kw in s.lower() for kw in ai_keywords):
                ai_eval_keywords += 1
        
        numeric_ratio = numeric_lines / max(total_lines, 1)
        
        # Decision logic: prioritize AI evaluation detection
        # If we have strong AI keywords, classify as AI evaluation
        if ai_eval_keywords >= 2 and csv_patterns <= 1:
            return 'ai_evaluation'  # AI system evaluation (with some numbers)
        elif numeric_ratio > 0.6 and csv_patterns > 2:
            return 'numerical'  # CSV/Excel-like dataset
        elif numeric_ratio > 0.3 and ai_eval_keywords >= 1:
            return 'mixed'  # Mixed: both AI keywords and significant numbers
        elif numeric_ratio > 0.3:
            return 'mixed'  # Mixed content
        else:
            return 'text'  # Pure text

    def _try_csv_metrics(self, text_context: str, user_query: str) -> Optional[Dict]:
        """
        Try to parse input as CSV data and compute statistical metrics.
        Handles simple CSV format: lines with comma or tab-separated values.
        """
        try:
            import pandas as pd
            from io import StringIO
            
            # Try to parse as CSV
            try:
                df = pd.read_csv(StringIO(text_context[:3000]), on_bad_lines='skip')
            except Exception:
                # Fallback to tab-separated
                try:
                    df = pd.read_csv(StringIO(text_context[:3000]), sep='\t', on_bad_lines='skip')
                except Exception:
                    return None
            
            if df.empty or len(df) == 0:
                return None
            
            # Extract numeric columns
            numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
            if not numeric_cols:
                return None
            
            # Compute metrics for each numeric column
            metrics = []
            for col in numeric_cols[:6]:  # Limit to 6 columns
                col_data = df[col].dropna()
                if len(col_data) == 0:
                    continue
                
                metrics.append({"label": f"{col} (Mean)", "value": round(col_data.mean(), 2)})
                metrics.append({"label": f"{col} (Max)", "value": round(col_data.max(), 2)})
            
            if not metrics:
                return None
            
            return {
                "visualization_type": "metrics",
                "title": f"Dataset Analysis — {user_query[:30]}",
                "metrics": metrics[:10],
                "insights": f"Analyzed {len(df)} rows across {len(numeric_cols)} numeric columns.",
                "data_type": "numerical",
            }
        except ImportError:
            logger.warning("pandas not available, skipping CSV parsing")
            return None
        except Exception as e:
            logger.debug("CSV parsing failed: %s", e)
            return None

    @staticmethod
    def _validate_metrics(metrics: List[Dict]) -> List[Dict]:
        """
        Filter metrics to remove forbidden ones and validate against whitelist.
        """
        validated = []
        
        for metric in metrics:
            label = str(metric.get("label", "")).lower().strip()
            value = metric.get("value")
            
            # Skip if label is empty
            if not label:
                continue
            
            # HARD BLOCK: forbidden metrics (Agile, Sprint, etc)
            if any(forbidden in label for forbidden in _FORBIDDEN_METRICS):
                logger.warning("Blocked forbidden metric: %s", label)
                continue
            
            # Validate: must match allowed list OR contain numeric data
            is_allowed_ai = any(allowed in label for allowed in _ALLOWED_AI_METRICS)
            is_allowed_stat = any(allowed in label for allowed in _ALLOWED_STATISTICAL_METRICS)
            
            if is_allowed_ai or is_allowed_stat or isinstance(value, (int, float)):
                validated.append(metric)
        
        return validated

    # ── PUBLIC ENTRY POINT ────────────────────────────────────────────────────
    async def generate(self, text_context: str, user_query: str) -> Dict[str, Any]:
        logger.info(" MetricsGenerator.generate() — context=%d chars", len(text_context))

        # Keep context to 5000 chars so it always fits inside num_ctx=6144
        context = text_context[:5000].strip()
        if not context:
            logger.warning("MetricsGenerator received empty context")
            return self._empty_payload(user_query)

        # ── V4: Detect data type early ─────────────────────────────────────────
        data_type = self._detect_data_type(context)
        logger.info(f" Data type detected: {data_type}")

        # ── V4: Try CSV metrics if numerical ───────────────────────────────────
        if data_type in ('numerical', 'mixed'):
            try:
                csv_result = self._try_csv_metrics(context, user_query)
                if csv_result and len(csv_result.get("metrics", [])) >= 2:
                    logger.info(f"✓ CSV metrics success: {len(csv_result['metrics'])} metrics")
                    # Validate and finalize
                    csv_result["metrics"] = self._validate_metrics(csv_result["metrics"])
                    return self._finalise(csv_result, user_query)
            except Exception as e:
                logger.warning(f"CSV metrics attempt failed: {e} — falling back to LLM")

        # ── Pass 1 ───────────────────────────────────────────────────────────
        prompt1 = self._PROMPT_FULL.format(query=user_query, context=context)
        result  = await self._try_extract(prompt1, self._OPTIONS_PASS1)
        if result and len(result.get("metrics", [])) >= 3:
            # V4: Validate metrics against whitelist
            result["metrics"] = self._validate_metrics(result["metrics"])
            logger.info("✓ Pass-1 success: %d metrics (after validation)", len(result["metrics"]))
            return self._finalise(result, user_query)

        logger.warning(" Pass-1 failed or < 3 metrics — trying Pass-2")

        # ── Pass 2 ───────────────────────────────────────────────────────────
        # Use a much shorter context slice so the simpler model fits
        prompt2 = self._PROMPT_SIMPLE.format(context=context[:2500])
        result  = await self._try_extract(prompt2, self._OPTIONS_PASS2)
        if result and len(result.get("metrics", [])) >= 2:
            # V4: Validate metrics against whitelist
            result["metrics"] = self._validate_metrics(result["metrics"])
            logger.info("✓ Pass-2 success: %d metrics (after validation)", len(result["metrics"]))
            return self._finalise(result, user_query)

        logger.warning(" Pass-2 failed — using regex fallback")

        # ── Pass 3: regex ────────────────────────────────────────────────────
        regex_result = self._regex_extract(text_context, user_query)
        # V4: Validate regex fallback results too
        regex_result["metrics"] = self._validate_metrics(regex_result.get("metrics", []))
        return self._finalise(regex_result, user_query)

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _try_extract(self, prompt: str, options: dict) -> Optional[Dict]:
        """Call LLM with explicit model + options, log raw output on failure."""
        try:
            raw = await self.llm.generate(
                prompt,
                model=self._model,
                options=options,
            )
            logger.debug("Raw LLM output (%d chars): %s", len(raw or ""), (raw or "")[:300])
            parsed = self._parse_json(raw)
            if not parsed:
                logger.warning("JSON parse failed. Raw preview: %s", (raw or "")[:200])
            return parsed
        except Exception as exc:
            logger.error("LLM call raised: %s", exc)
            return None

    def _parse_json(self, raw: str) -> Optional[Dict]:
        if not raw:
            return None
        # Strip markdown fences
        cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
        # Direct parse
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
        # Find embedded JSON object
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        # Attempt structural repair
        try:
            return json.loads(self._repair_json(cleaned))
        except Exception:
            pass
        return None

    @staticmethod
    def _repair_json(s: str) -> str:
        """Close unclosed brackets/braces and remove trailing commas."""
        s = re.sub(r",\s*([\]}])", r"\1", s)
        stack = []
        for ch in s:
            if ch in "{[":
                stack.append("}" if ch == "{" else "]")
            elif ch in "}]" and stack and stack[-1] == ch:
                stack.pop()
        return s + "".join(reversed(stack))

    def _finalise(self, data: Dict, query: str) -> Dict:
        """Sanitise metric values, deduplicate, sort."""
        raw_metrics: List[Dict] = data.get("metrics", [])
        clean: List[Dict] = []
        seen: set = set()

        for item in raw_metrics:
            label = str(item.get("label") or "Unknown").strip()
            if not label or label.lower() in seen:
                continue

            raw_val = item.get("value")
            if raw_val is None:
                continue
            try:
                value = float(
                    str(raw_val)
                    .replace(",", "").replace("%", "")
                    .replace("$", "").replace("£", "")
                    .strip()
                )
            except (ValueError, TypeError):
                logger.debug("Skipping non-numeric value for '%s': %r", label, raw_val)
                continue

            seen.add(label.lower())
            # Round to int if effectively whole
            value = int(value) if value == int(value) else round(value, 2)
            clean.append({"label": label, "value": value})

        # Sort descending so biggest bar is on the left
        clean.sort(key=lambda x: x["value"], reverse=True)

        analytics = self._compute_analytics(clean)
        insight_text = data.get("insights") or self._build_insights(clean, analytics)

        return {
            "visualization_type": "metrics",
            "title":   data.get("title") or f"Metrics — {query[:40]}",
            "metrics": clean,
            "insights": insight_text,
            "analytics": analytics,
            "query":   query,
        }

    @staticmethod
    def _compute_analytics(metrics: List[Dict]) -> Dict[str, float]:
        values = [m["value"] for m in metrics if isinstance(m.get("value"), (int, float))]
        if not values:
            return {"count": 0, "sum": 0, "mean": 0, "median": 0, "min": 0, "max": 0, "stdev": 0}
        values_sorted = sorted(values)
        n = len(values)
        total = sum(values)
        mean = total / n
        mid = n // 2
        median = values_sorted[mid] if n % 2 else (values_sorted[mid - 1] + values_sorted[mid]) / 2
        _min, _max = values_sorted[0], values_sorted[-1]
        stdev = 0 if n < 2 else (sum((v - mean) ** 2 for v in values) / (n - 1)) ** 0.5
        return {
            "count": n,
            "sum": round(total, 2),
            "mean": round(mean, 2),
            "median": round(median, 2),
            "min": _min,
            "max": _max,
            "stdev": round(stdev, 2),
        }

    @staticmethod
    def _build_insights(metrics: List[Dict], stats: Dict[str, float]) -> str:
        if not metrics:
            return "No numeric data detected in the document."
        top = metrics[0]
        parts = [
            f"Top metric: {top['label']} ({top['value']}).",
            f"Mean {stats.get('mean', 0)} across {stats.get('count', 0)} values.",
        ]
        if stats.get("stdev", 0) > 0:
            parts.append(f"Spread (stdev): {stats['stdev']}")
        return " ".join(parts)

    def _regex_extract(self, text: str, query: str) -> Dict:

        logger.warning("MetricsGenerator: using regex fallback")
        found: List[Dict] = []
        seen:  set = set()

        def _add(label: str, value: float) -> None:
            # Filter obvious noise: skip zero/one values on generic labels
            if value <= 1 and label.lower() in {
                "error", "status", "flag", "count", "id", "index", "page"
            }:
                return
            key = label.lower()[:30]
            if key not in seen:
                seen.add(key)
                v = int(value) if value == int(value) else round(value, 2)
                found.append({"label": label.strip(), "value": v})

        # Pattern A: "Label: 42" / "Label – 42"
        for m in re.finditer(
            r"([A-Za-z][A-Za-z\s\-/]{2,35}?)\s*[:\-–]\s*([\d,]+(?:\.\d+)?)\s*(%|K|M|B)?",
            text,
        ):
            mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(m.group(3) or "", 1)
            try:
                _add(m.group(1).strip(), float(m.group(2).replace(",", "")) * mult)
            except ValueError:
                pass

        # Pattern B: "42% of something"
        for m in re.finditer(
            r"([\d,]+(?:\.\d+)?)\s*%\s+(?:of\s+)?([A-Za-z][A-Za-z\s]{2,25})",
            text,
        ):
            try:
                _add(m.group(2).strip(), float(m.group(1).replace(",", "")))
            except ValueError:
                pass

        # Pattern C: table-style "Label    42"
        for m in re.finditer(
            r"^([A-Za-z][A-Za-z\s\-]{2,30}?)\s{2,}([\d,]+(?:\.\d+)?)\s*$",
            text, re.MULTILINE,
        ):
            try:
                _add(m.group(1).strip(), float(m.group(2).replace(",", "")))
            except ValueError:
                pass

        found.sort(key=lambda x: x["value"], reverse=True)
        found = found[:12]

        if not found:
            return self._empty_payload(query)

        return {
            "visualization_type": "metrics",
            "title":    f"Extracted Metrics — {query[:40]}",
            "metrics":  found,
            "insights": (
                "Metrics were extracted using pattern matching because the LLM "
                "did not return structured data. For better results, try a larger model."
            ),
            "query": query,
        }

    @staticmethod
    def _empty_payload(query: str) -> Dict:
        """Returned only when absolutely no numbers can be found anywhere."""
        return {
            "visualization_type": "metrics",
            "title":    "No Numeric Data Found",
            "metrics":  [],
            "insights": (
                "No numeric data could be extracted from this document. "
                "Try uploading a document that contains statistics, tables, or measurements."
            ),
            "query": query,
        }