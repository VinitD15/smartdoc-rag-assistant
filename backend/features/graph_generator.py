import json
import re
from typing import Any, Dict, List, Optional, Tuple

from core.config import Config
from features.deduplication_utils import SemanticDeduplicator  # ✨ PHASE 3

ANALYSIS_MODEL = Config.MODELS.get("analysis", "qwen2.5:3b")

CHART_COLORS = [
    "#2563eb", "#059669", "#d97706", "#9333ea",
    "#dc2626", "#0891b2", "#65a30d", "#c2410c",
    "#7c3aed", "#0d9488",
]

_LABEL_STOP = {
    "the","a","an","and","or","of","in","on","at","to","for","with","by",
    "is","are","was","were","be","been","this","that","these","those","it","its",
    "our","their","we","they","he","she","show","shows","shown",
    "use","used","have","has","had",
}


class GraphGenerator:
    def __init__(self, llm_service):
        self.llm    = llm_service
        self.params = Config.get_params_for_task("analytics")
        self.params.update({
            "num_ctx":     16384,   # ✨ Increased from 6144 (2.7x more context)
            "temperature": 0.2,
            "num_predict": 2000,
        })
        print("✓ GraphGenerator v4 ready (analytics dashboard)")

    # PUBLIC API

    async def generate(self, text: str, query: str = "") -> Dict:
        topic   = self._topic_from_query(query)
        
        # PLANNING PHASE 
        plan = self._plan_generation(text, query)
        
        # Based on plan, route to appropriate generator
        if plan["data_type"] == "numeric":
            return await self._generate_metrics_dashboard(text, topic, query, plan)
        elif plan["data_type"] == "relationships":
            return await self._generate_relationship_graph(text, topic, query, plan)
        else:
            # Mixed or uncertain — default to metrics
            return await self._generate_metrics_dashboard(text, topic, query, plan)

   
    # PLANNING PHASE — Determine what to generate
 

    @staticmethod
    def _plan_generation(text: str, query: str) -> Dict[str, Any]:

        query_lower = query.lower()
        
        # Count numeric patterns
        numbers = re.findall(r'-?\d+\.?\d*%?', text)
        numeric_density = len(numbers) / max(len(text.split()), 1)
        
        # Entity/relationship indicators
        entity_patterns = re.findall(
            r'\b(is|related to|connected to|linked to|depends on|affects?|influences?|interacts? with)\b',
            text, re.IGNORECASE
        )
        relationship_score = len(entity_patterns)
        
        # Relationship keywords in query
        has_graph_keywords = any(
            kw in query_lower for kw in
            ["relationship", "graph", "network", "node", "connection", "entity", "link"]
        )
        
        # Metrics keywords in query
        has_metrics_keywords = any(
            kw in query_lower for kw in
            ["metric", "statistic", "number", "data", "chart", "analytics", "dashboard"]
        )
        
        # Decision logic
        if numeric_density > 0.1 or (has_metrics_keywords and not has_graph_keywords):
            data_type = "numeric"
            rationale = "High density of numbers detected"
        elif relationship_score > 5 or has_graph_keywords:
            data_type = "relationships"
            rationale = "Entity relationships detected"
        elif numeric_density > 0.05:
            data_type = "numeric"
            rationale = "Some numeric content found"
        else:
            data_type = "numeric"  # Default
            rationale = "Mixed content, defaulting to numeric"
        
        return {
            "data_type": data_type,
            "numeric_count": len(numbers),
            "numeric_density": round(numeric_density, 3),
            "relationship_count": relationship_score,
            "rationale": rationale,
            "confidence": 0.85 if relationship_score > numeric_density * 50 else 0.8,
        }

    async def _generate_metrics_dashboard(self, text: str, topic: str, query: str, plan: Dict) -> Dict:
        """Generate metrics dashboard (charts, KPIs)."""
        context = self._prepare_context(text, topic)

        if len(context.strip()) < 40:
            return self._minimal_fallback(query)

        # ── Two-stage LLM prompt: PLAN + GENERATE ────────────────────────────
        planning_prompt = f"""You are analyzing data for a metrics dashboard.

Data type: Numeric/statistical data
Topic: {topic or 'Document'}
User query: {query}
Analysis rationale: {plan.get('rationale', '')}

Review the document and plan what metrics dashboard to create:
1. What are the main KPIs or metrics?
2. What categories or segments are important?
3. What trends or comparisons should be highlighted?

Be brief (2-3 sentences). Then generate the JSON dashboard."""

        # Generation prompt (full dashboard structure)
        generation_prompt = f"""{planning_prompt}

Document excerpt:
{context}

Return ONLY valid JSON with this exact structure:
{{
  "title": "3-6 word dashboard title about the topic",
  "summary": "2-sentence key finding from the data",
  "metrics": [
    {{"label": "Metric Name", "value": "95.2%", "trend": "+2.1%", "trend_dir": "up", "description": "brief explanation"}}
  ],
  "bar_chart": {{
    "title": "Comparison chart title",
    "labels": ["Category A", "Category B", "Category C"],
    "values": [85.2, 92.1, 78.4],
    "unit": "%"
  }},
  "pie_chart": {{
    "title": "Distribution title",
    "segments": [
      {{"label": "Segment A", "value": 60}},
      {{"label": "Segment B", "value": 40}}
    ]
  }},
  "table": {{
    "title": "Detailed Data",
    "headers": ["Column 1", "Column 2", "Column 3"],
    "rows": [["row1col1", "row1col2", "row1col3"]]
  }},
  "insights": "Key insights paragraph from the data."
}}

CRITICAL: Extract ONLY real numbers from the document. Never invent data.
- metrics: 3-6 KPIs. trend_dir = "up", "down", or "neutral".
- bar_chart: 3-8 bars with real categories. null if no bar data.
- pie_chart: 2-6 real segments. null if no pie data.
- table: real rows. null if no table data.
- Return ONLY the JSON."""

        max_attempts = 2
        for attempt in range(1, max_attempts + 1):
            print(f"  Dashboard generation attempt {attempt}/{max_attempts}")
            try:
                resp = await self.llm.generate(
                    generation_prompt,
                    model   = ANALYSIS_MODEL,
                    options = {**self.params, "num_predict": 2000},
                )
                resp_text = str(resp or "")
                if self._looks_truncated(resp_text):
                    print("  Retry due to incomplete output")
                    if attempt < max_attempts:
                        continue

                data = self._parse_json(resp_text)
                if data and self._validate_llm(data):
                  
                    data = self._verify_metrics(data, text)
                    result = self._normalize(data, topic, query)
                    if result:
                        print(f"  Dashboard (metrics): {len(result.get('metrics',[]))} metrics")
                        return result

                print("  Dashboard: LLM invalid")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
            except Exception as e:
                print(f"  Dashboard LLM error: {e}")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
                break

        return self._regex_fallback(text, topic, query)

    async def _generate_relationship_graph(self, text: str, topic: str, query: str, plan: Dict) -> Dict:
        """Generate entity relationship graph (nodes + edges)."""
  
        
        prompt = f"""Extract entities and their relationships from the document.

Topic: {topic or 'Document'}
Query: {query}
Analysis: {plan.get('rationale', '')}

Return ONLY valid JSON:
{{
  "visualization_type": "graph",
  "title": "Entity Relationship Graph",
  "nodes": [
    {{"id": "node1", "label": "Entity Name", "type": "entity_type"}}
  ],
  "edges": [
    {{"from": "node1", "to": "node2", "label": "relationship_type"}}
  ],
  "insights": "Brief description of the relationship network."
}}"""

        max_attempts = 2
        for attempt in range(1, max_attempts + 1):
            print(f"  Graph generation attempt {attempt}/{max_attempts}")
            try:
                resp = await self.llm.generate(
                    prompt + f"\n\nDocument:\n{text[:3000]}",
                    model   = ANALYSIS_MODEL,
                    options = {**self.params, "num_predict": 2000},
                )
                resp_text = str(resp or "")
                if self._looks_truncated(resp_text):
                    print("  Retry due to incomplete output")
                    if attempt < max_attempts:
                        continue

                data = self._parse_json(resp_text)
                if self._validate_graph_output(data):
                    print(f"  Graph: {len(data.get('nodes', []))} nodes")
                    return data
                print("  Graph: LLM invalid")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
            except Exception as e:
                print(f"  Graph extraction error: {e}")
                if attempt < max_attempts:
                    print("  Retry due to incomplete output")
                    continue
                break

        # Fallback: extract connections from text
        return {
            "visualization_type": "graph",
            "title": "Entity Connections",
            "nodes": self._extract_nodes_regex(text),
            "edges": self._extract_edges_regex(text),
            "insights": "Entity relationship network extracted from document.",
        }

    @staticmethod
    def _extract_nodes_regex(text: str) -> List[Dict]:
        """Extract entity nodes using regex patterns."""
        # Look for capitalized phrases, technical terms
        candidates = re.findall(
            r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b',
            text
        )
        # Deduplicate and limit
        nodes = []
        seen = set()
        for c in candidates[:20]:
            if c not in seen and len(c) > 2:
                nodes.append({"id": c.replace(" ", "_"), "label": c, "type": "entity"})
                seen.add(c)
        return nodes

    @staticmethod
    def _extract_edges_regex(text: str) -> List[Dict]:
        """Extract relationships using regex patterns."""
        edges = []
        patterns = [
            (r'(\w+)\s+is\s+(\w+)', "is"),
            (r'(\w+)\s+related to\s+(\w+)', "related_to"),
            (r'(\w+)\s+affects?\s+(\w+)', "affects"),
            (r'(\w+)\s+linked to\s+(\w+)', "linked_to"),
        ]
        for pattern, label in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for from_node, to_node in matches[:10]:
                edges.append({
                    "from": from_node.replace(" ", "_"),
                    "to": to_node.replace(" ", "_"),
                    "label": label
                })
        return edges


    # LLM PROMPT


    @staticmethod
    def _build_prompt(context: str, topic: str, query: str) -> str:
        topic_line = f"The user is asking about: {topic}" if topic else ""
        return f"""Analyze the document and extract an analytics dashboard.
{topic_line}
User query: {query or "generate analytics dashboard"}

Document content:
{context}

Return ONLY valid JSON with this exact structure:
{{
  "title": "3-6 word dashboard title about the topic",
  "summary": "2-sentence key finding from the data",
  "metrics": [
    {{"label": "Metric Name", "value": "95.2%", "trend": "+2.1%", "trend_dir": "up", "description": "brief explanation"}}
  ],
  "bar_chart": {{
    "title": "Comparison chart title",
    "labels": ["Category A", "Category B", "Category C"],
    "values": [85.2, 92.1, 78.4],
    "unit": "%"
  }},
  "pie_chart": {{
    "title": "Distribution title",
    "segments": [
      {{"label": "Segment A", "value": 60}},
      {{"label": "Segment B", "value": 40}}
    ]
  }},
  "table": {{
    "title": "Detailed Data",
    "headers": ["Column 1", "Column 2", "Column 3"],
    "rows": [["row1col1", "row1col2", "row1col3"]]
  }},
  "insights": "Key insights paragraph from the data."
}}

CRITICAL RULES:
- Extract ONLY real numbers and facts from the document. NEVER invent data.
- metrics: 3-6 KPIs. trend_dir = "up", "down", or "neutral".
- bar_chart: real categories from text. 3-8 bars. null if no bar data.
- pie_chart: real proportions. 2-6 segments summing ~100. null if no pie data.
- table: real rows from document. 2-5 columns, 2-10 rows. null if no table data.
- If a section has no real data, use null for that key.
- Return ONLY the JSON.

JSON:
{{"""


    # CONTEXT PREPARATION


    @staticmethod
    def _topic_from_query(query: str) -> str:
        STOP = {"analytics","analysis","dashboard","metrics","statistics",
                "data","graph","chart","visualize","show","give","create",
                "make","generate","the","a","an","of","for","about","extract"}
        q = query.lower().strip()
        for w in STOP:
            q = re.sub(rf'\b{re.escape(w)}\b', '', q)
        return " ".join(q.split()).strip()

    @staticmethod
    def _prepare_context(text: str, topic: str, max_chars: int = 12000) -> str:  # ✨ Increased from 5000
        """Pull number-dense lines from the document."""
        NUMBER_RE = re.compile(
            r'\d+\.?\d*\s*(%|per\s*cent|score|rate|ratio|accuracy|precision|'
            r'recall|f1|auc|mse|mae|rmse|loss|epoch)', re.I
        )
        TABLE_RE = re.compile(r'[|]{1}')

        lines  = text.split('\n')
        scored: List[Tuple[int, str]] = []

        for line in lines:
            s = line.strip()
            if not s or len(s) < 8:
                continue
            score = 0
            score += len(NUMBER_RE.findall(s)) * 4
            score += len(re.findall(r'\d+\.?\d*', s))
            score += 3 if TABLE_RE.search(s) else 0
            if topic:
                score += sum(3 for kw in topic.lower().split() if kw in s.lower())
            if score > 0:
                scored.append((score, s))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = [s for _, s in scored[:60]]

        # Always include doc header for context
        head = '\n'.join(lines[:20])
        body = '\n'.join(top)
        return (head + '\n\n' + body)[:max_chars]


    # JSON PARSE + VALIDATE

    @staticmethod
    def _parse_json(text: str) -> Optional[Dict]:
        clean = re.sub(r"```(?:json)?|```", "", text).strip()
        if not clean.startswith("{"):
            s = clean.find("{")
            if s == -1:
                return None
            clean = clean[s:]
        e = clean.rfind("}")
        if e == -1:
            return None
        raw = clean[:e + 1]
        for attempt in (raw, re.sub(r",\s*([\]}])", r"\1", raw)):
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                pass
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
    def _validate_graph_output(data: Optional[Dict]) -> bool:
        if not isinstance(data, dict):
            return False
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])
        if not isinstance(nodes, list) or len(nodes) == 0:
            return False
        if not isinstance(edges, list) or len(edges) == 0:
            return False
        return True

    @staticmethod
    def _validate_llm(data: Dict) -> bool:
        if not isinstance(data, dict):
            return False
        has_content = (
            data.get("metrics") or data.get("bar_chart") or
            data.get("insights") or data.get("table")
        )
        return bool(data.get("title") and has_content)


    # NORMALIZATION

    def _verify_metrics(self, data: Dict, text: str) -> Dict:
 
        metrics = data.get("metrics") or []
        verified_metrics = []
        
        # Create searchable text (lowercase, remove special chars)
        search_text = text.lower()
        
        for metric in metrics:
            if not isinstance(metric, dict):
                continue
            
            label = str(metric.get("label", "")).lower()
            value = str(metric.get("value", "")).lower()
            
            # Check if metric appears in text (label + some value indicator)
            label_found = label in search_text if len(label) > 2 else False
            value_parts = re.findall(r'\d+\.?\d*', value)
            value_found = any(str(v) in search_text for v in value_parts) if value_parts else False
            
            # Accept if either label or value is found in original text
            if label_found or value_found or len(value_parts) == 0:
                verified_metrics.append(metric)
        
        # If we removed too many metrics, keep the LLM's top ones anyway
        if len(verified_metrics) < 2 and len(metrics) >= 2:
            verified_metrics = metrics[:3]  # Trust LLM's ranking
        
        data["metrics"] = verified_metrics
        return data

    def _calculate_confidence(self, data: Dict) -> float:

        score = 0.5  # Base confidence
        
        # Boost for metrics
        metrics_count = len(data.get("metrics") or [])
        if metrics_count >= 3:
            score += 0.25
        elif metrics_count >= 1:
            score += 0.15
        
        # Boost for charts
        if data.get("bar_chart"):
            score += 0.15
        if data.get("pie_chart"):
            score += 0.1
        if data.get("table"):
            score += 0.1
        
        # Boost for insights
        insights_len = len(str(data.get("insights") or ""))
        if insights_len > 100:
            score += 0.15
        elif insights_len > 50:
            score += 0.1
        
        # Cap at 1.0
        return min(1.0, score)

    def _normalize(self, data: Dict, topic: str, query: str) -> Optional[Dict]:
        metrics   = self._norm_metrics(data.get("metrics") or [])
        bar_chart = self._norm_bar(data.get("bar_chart"))
        pie_chart = self._norm_pie(data.get("pie_chart"))
        table     = self._norm_table(data.get("table"))

        # ✨ PHASE 3: Deduplicate metrics to avoid repetition
        if metrics:
            metrics = self._deduplicate_metrics(metrics)

        return {
            "visualization_type": "dashboard",
            "title":     str(data.get("title") or f"Analytics: {topic or 'Document'}"),
            "summary":   str(data.get("summary") or ""),
            "metrics":   metrics,
            "bar_chart": bar_chart,
            "pie_chart": pie_chart,
            "table":     table,
            "insights":  str(data.get("insights") or ""),
            "success":   True,
            "confidence": round(self._calculate_confidence(data), 2),  # ✨ NEW: Confidence score
        }

    @staticmethod
    def _norm_metrics(raw: list) -> List[Dict]:
        result = []
        for i, m in enumerate(raw):  # ✨ Removed [:6] limit - keep all valid metrics
            if not isinstance(m, dict):
                continue
            label = str(m.get("label") or f"Metric {i+1}").strip()
            value = str(m.get("value") or "—").strip()
            if not label or not value or value == "—":
                continue
            td = str(m.get("trend_dir") or "neutral").lower()
            if td not in ("up", "down", "neutral"):
                td = "neutral"
            result.append({
                "label":       label,
                "value":       value,
                "trend":       str(m.get("trend") or ""),
                "trend_dir":   td,
                "description": str(m.get("description") or ""),
                "color":       CHART_COLORS[i % len(CHART_COLORS)],
            })
            if len(result) >= 20:  # ✨ Soft limit for memory safety
                break
        return result

    @staticmethod
    def _norm_bar(raw) -> Optional[Dict]:
        if not raw or not isinstance(raw, dict):
            return None
        labels = raw.get("labels") or []
        values = raw.get("values") or []
        if not labels or not values or len(labels) != len(values):
            return None
        nums = []
        for v in values:
            try:
                nums.append(float(str(v).replace(",", "").replace("%", "")))
            except (ValueError, TypeError):
                nums.append(0.0)
        if not any(n > 0 for n in nums):
            return None
        # ✨ Removed [:10] limit - keep all bars, limit by memory safety
        return {
            "title":  str(raw.get("title") or "Data Comparison"),
            "labels": [str(l) for l in labels[:20]],  # ✨ Increased from 10 to 20
            "values": nums[:20],
            "unit":   str(raw.get("unit") or ""),
            "colors": CHART_COLORS[:len(labels[:20])],
        }

    @staticmethod
    def _norm_pie(raw) -> Optional[Dict]:
        if not raw or not isinstance(raw, dict):
            return None
        segs = raw.get("segments") or []
        normalized = []
        for i, seg in enumerate(segs):  # ✨ Removed [:8] limit
            if not isinstance(seg, dict):
                continue
            label = str(seg.get("label") or f"Segment {i+1}")
            try:
                value = float(str(seg.get("value") or 0).replace(",", "").replace("%", ""))
            except (ValueError, TypeError):
                value = 0.0
            if value > 0:
                normalized.append({
                    "label": label,
                    "value": value,
                    "color": CHART_COLORS[i % len(CHART_COLORS)],
                })
            if len(normalized) >= 12:  # ✨ Soft limit for memory
                break
        if len(normalized) < 2:
            return None
        return {
            "title":    str(raw.get("title") or "Distribution"),
            "segments": normalized,
        }

    @staticmethod
    def _norm_table(raw) -> Optional[Dict]:
        if not raw or not isinstance(raw, dict):
            return None
        headers = raw.get("headers") or []
        rows    = raw.get("rows") or []
        if not headers or not rows:
            return None
        clean_rows = []
        for row in rows:  # ✨ Removed [:15] limit
            if isinstance(row, list):
                clean_rows.append([str(c) for c in row[:len(headers)]])
            if len(clean_rows) >= 30:  # ✨ Soft limit for memory
                break
        if not clean_rows:
            return None
        return {
            "title":   str(raw.get("title") or "Data Table"),
            "headers": [str(h) for h in headers[:6]],
            "rows":    clean_rows,
        }

    def _deduplicate_metrics(self, metrics: List[Dict]) -> List[Dict]:

        if len(metrics) <= 1:
            return metrics
        
        deduplicated = []
        for metric in metrics:
            is_duplicate = False
            current_label = metric.get("label", "").lower().strip()
            
            for existing in deduplicated:
                existing_label = existing.get("label", "").lower().strip()
                similarity = SemanticDeduplicator.semantic_similarity(
                    current_label, existing_label
                )
                
                if similarity >= 0.75:  # High threshold
                    is_duplicate = True
                    break
            
            if not is_duplicate and current_label:
                deduplicated.append(metric)
        
        return deduplicated

    # REGEX FALLBACK — no LLM needed


    def _regex_fallback(self, text: str, topic: str, query: str) -> Dict:
        print("  Dashboard: regex extraction fallback")
        metrics   = self._regex_metrics(text, topic)
        bar_data  = self._regex_bar(text, topic)
        pie_data  = self._regex_pie(text, topic)  # ✨ NEW: Add pie chart fallback
        table     = self._regex_table(text)
        insights  = self._regex_insights(text, topic)

        title = f"{topic.title()} Analytics" if topic else "Document Analytics"

        return {
            "visualization_type": "dashboard",
            "title":     title,
            "summary":   insights[:220] if insights else "Data extracted from document.",
            "metrics":   metrics[:6],
            "bar_chart": bar_data,
            "pie_chart": pie_data,  # ✨ NEW: Include pie chart
            "table":     table,
            "insights":  insights,
            "success":   True,
            "confidence": 0.55,  # Lower confidence for regex fallback
        }

    def _regex_pie(self, text: str, topic: str) -> Optional[Dict]:

        patterns = [
            # "Distribution: A 30%, B 40%, C 30%"
            r'([A-Za-z][A-Za-z\s\-]{1,18}?)\s*(?::|=)\s*(\d+(?:\.\d+)?)\s*%',
            # "A represents 25%, B represents 35%"
            r'([A-Za-z][A-Za-z\s\-]{1,20}?)\s+(?:represents|is|shows|has)\s+(\d+(?:\.\d+)?)\s*%',
        ]
        
        segments = []
        seen = set()
        
        for pattern in patterns:
            for m in re.finditer(pattern, text, re.IGNORECASE):
                try:
                    label = m.group(1).strip()
                    value = float(m.group(2))
                    
                    if label.lower() in seen or value <= 0 or value > 100:
                        continue
                    seen.add(label.lower())
                    
                    segments.append({
                        "label": label[:30],
                        "value": round(value, 1),
                    })
                except (ValueError, IndexError):
                    continue
                
                if len(segments) >= 8:  # Limit to 8 segments
                    break
            
            if len(segments) >= 2:
                break
        
        if len(segments) < 2:
            return None
        
        return {
            "title": f"{topic} Distribution" if topic else "Distribution",
            "segments": segments[:6],
        }

    def _regex_metrics(self, text: str, topic: str) -> List[Dict]:
        results     = []
        seen_labels = set()

        patterns = [
            # "Accuracy: 95.2%"
            r'([A-Za-z][A-Za-z\s\-]{1,28}?)\s*(?::|=|is|was|of)\s*(\d+\.?\d*)\s*(%)',
            # "F1 score = 0.94"
            r'([A-Za-z][A-Za-z\s\-]{1,25}?)\s*(?:score|rate|ratio|index|value)?\s*(?::|=|of|is|was)?\s*(0\.\d{2,4})',
            # "Precision: 0.923"
            r'([A-Za-z][A-Za-z\s\-]{1,25}?)\s*(?::|=)\s*(0\.\d{2,4})',
            # "85.4% accuracy"
            r'(\d+\.?\d*)\s*(%)\s+([A-Za-z][A-Za-z\s\-]{2,22})',
        ]

        topic_kws = [w.lower() for w in (topic or "").split() if len(w) > 2]

        for i, pat in enumerate(patterns):
            for m in re.finditer(pat, text, re.IGNORECASE):
                groups = m.groups()
                try:
                    if i == 3:  # reversed pattern
                        val_str, pct, label = groups
                        label = label.strip()
                        value = f"{val_str}%"
                    elif i == 0:
                        label, val_str, pct = groups
                        label = label.strip()
                        value = f"{val_str}%"
                    elif i in (1, 2):
                        label, val_str = groups
                        label = label.strip()
                        value = val_str
                    else:
                        continue

                    # Clean label
                    words = label.split()
                    if words and words[0].lower() in _LABEL_STOP:
                        words = words[1:]
                    label = " ".join(words).strip()

                    if not label or len(label) < 2 or len(label) > 40:
                        continue
                    key = label.lower()[:20]
                    if key in seen_labels:
                        continue
                    seen_labels.add(key)

                    color_idx = len(results) % len(CHART_COLORS)
                    results.append({
                        "label":       label.title(),
                        "value":       str(value),
                        "trend":       "",
                        "trend_dir":   "neutral",
                        "description": "",
                        "color":       CHART_COLORS[color_idx],
                    })
                except (ValueError, IndexError):
                    continue

            if len(results) >= 6:
                break

        return results

    @staticmethod
    def _regex_bar(text: str, topic: str) -> Optional[Dict]:
        # Look for repeated "Label: value%" pattern
        PAT = re.compile(
            r'([A-Za-z][A-Za-z\s\-/]{1,28}?)\s*(?::|=|-)\s*(\d+\.?\d*)\s*%',
            re.MULTILINE
        )
        matches = PAT.findall(text)
        if len(matches) >= 3:
            labels = [m[0].strip().title() for m in matches[:8]]
            values = []
            for m in matches[:8]:
                try:
                    values.append(float(m[1]))
                except ValueError:
                    values.append(0.0)
            return {
                "title":  f"{topic.title()} Comparison" if topic else "Data Comparison",
                "labels": labels,
                "values": values,
                "unit":   "%",
                "colors": CHART_COLORS[:len(labels)],
            }
        return None

    @staticmethod
    def _regex_table(text: str) -> Optional[Dict]:
        """Try to extract a Markdown/pipe table from the document."""
        TABLE_ROW = re.compile(r'\|([^|\n]+\|){2,}')
        lines     = text.split('\n')
        table_lines: List[str] = []
        in_table = False

        for line in lines:
            if TABLE_ROW.search(line):
                in_table = True
                table_lines.append(line)
            elif in_table:
                if line.strip().startswith('|') or re.match(r'^[\s|:\-]+$', line.strip()):
                    table_lines.append(line)
                else:
                    break

        if len(table_lines) < 2:
            return None

        # Parse header
        header_line = table_lines[0]
        headers     = [c.strip() for c in header_line.strip().strip('|').split('|') if c.strip()]
        if len(headers) < 2:
            return None

        rows: List[List[str]] = []
        for line in table_lines[2:]:  # skip separator line
            if '|' not in line:
                continue
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) >= 2:
                rows.append(cells[:len(headers)])

        if not rows:
            return None

        return {
            "title":   "Document Data Table",
            "headers": headers[:6],
            "rows":    rows[:12],
        }

    @staticmethod
    def _regex_insights(text: str, topic: str) -> str:
        if not topic:
            for para in re.split(r'\n{2,}', text):
                if len(para.strip()) > 100:
                    return para.strip()[:500]
            return ""
        kws = [w.lower() for w in topic.split() if len(w) > 2]
        best_para = ""
        best_hits = 0
        for para in re.split(r'\n{2,}', text):
            p    = para.strip()
            hits = sum(1 for kw in kws if kw in p.lower())
            if hits > best_hits and len(p) > 80:
                best_hits = hits
                best_para = p
        return best_para[:500]

    @staticmethod
    def _minimal_fallback(query: str) -> Dict:
        return {
            "visualization_type": "dashboard",
            "title":     "Analytics",
            "summary":   "",
            "metrics":   [],
            "bar_chart": None,
            "pie_chart": None,
            "table":     None,
            "insights":  "No numerical data found. Try uploading a document with statistics or metrics.",
            "success":   False,
        }