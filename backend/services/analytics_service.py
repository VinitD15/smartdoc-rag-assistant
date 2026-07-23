from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from services.llm_service import LLMService
from services.vector_store import VectorStore
from services.embedding_service import EmbeddingService
from features.flowchart_generator  import FlowchartGenerator
from features.mindmap_generator    import MindMapGenerator
from features.timeline_generator   import TimelineGenerator
from features.comparison_generator import ComparisonGenerator
from features.graph_generator      import GraphGenerator
from features.metrics_generator    import MetricsGenerator
from utils.topic_extraction import extract_topic, filter_text_for_topic, build_weighted_keywords  # ✨ UNIVERSAL



_ROUTING_TABLE: List[Tuple[str, int, List[str]]] = [
    ("flowchart", 10, [
        "flowchart", "flow chart", "flow diagram",
        "process flow", "workflow", "decision tree",
        "draw the process", "map the process",
        "draw flow", "show flow", "how does", "steps to",
        "how is", "how do", "process of",
    ]),
    ("mindmap", 20, [
        "mind map", "mindmap", "mind-map",
        "concept map", "brainstorm", "topic map",
        "idea map", "knowledge map", "concept diagram",
        "map of", "branches of", "overview of", "map out",
    ]),
    ("timeline", 30, [
        "timeline", "time line", "chronology",
        "history", "milestones", "roadmap", "gantt",
        "sequence of events", "over time", "chronological",
        "when did", "dates of", "years of", "order of events",
    ]),
    ("comparison", 40, [
        "compar", "versus", " vs ", "difference between",
        "contrast", "pros and cons", "advantages and disadvantages",
        "side by side", "distinguish", "similarities", "compare",
    ]),
    ("process", 50, [
        "process steps", "show steps", "step by step",
        "step-by-step", "phases of", "stages of", "procedure",
        "methodology", "approach", "instructions",
        "guide", "walkthrough", "how to",
    ]),
    ("graph", 55, [
        "relationship graph", "network graph", "dependency graph",
        "entity map", "node graph", "link map",
        "cause and effect", "influence map", "connections between",
    ]),
    ("dashboard", 60, [
        "metric", "metrics", "chart", "bar chart", "pie chart",
        "statistic", "stat", "number", "figure", "data point",
        "kpi", "percentage", "ratio", "count", "total",
        "extract data", "show data", "visualize data",
        "analyze", "analyse", "dashboard", "analytics",
        "accuracy", "precision", "recall", "f1", "score",
        "performance", "benchmark", "result", "rate",
        "distribution", "breakdown", "summary of data",
    ]),
]

_DEFAULT_VIZ = "dashboard"

# TOPIC EXTRACTION PATTERNS


_STRIP_PREFIXES = [
    # verb phrases: "create a mindmap of" → strip "create a"
    r"^(create|make|generate|draw|build|show|give me|produce|render)\s+(a|an|the)?\s*",
    r"^(show me|tell me about)\s+(a|an|the)?\s*",
    # viz type + preposition: "mindmap of X" → strip "mindmap of"
    r"^(flowchart|mindmap|mind map|mind-map|timeline|time line|chart|graph|"
    r"diagram|analytics|dashboard|visualization|visualisation|analysis|overview|map|"
    r"concept map|process map|flow chart|flow diagram|topic map|idea map|mental map|"
    r"metrics?)\s+(of|for|about|on|regarding)\s+",
    # bare preposition: "of X" → strip "of"
    r"^(of|for|about|on|regarding)\s+",
    # "the process of X"
    r"^(the\s+)?process\s+(of|for)\s+",
    # "the topic of X"
    r"^(the\s+)?(topic|subject|concept)\s+(of|on)\s+",
    # leading articles
    r"^(a|an|the)\s+",
]

_STRIP_SUFFIXES = [
    r"\s+(flowchart|mindmap|mind map|mind-map|timeline|chart|graph|diagram|"
    r"visualization|dashboard|analysis|overview|map)\s*$",
    r"\s+(of the document|from the document|in the document)\s*$",
    r"\s+please\s*$",
    r"\s+for me\s*$",
    r"\s+from this\s*$",
]

_GENERIC_TOPICS = {
    "document", "the document", "this document", "text", "the text",
    "file", "the file", "it", "this", "everything", "all", "topic",
    "me", "data", "the data", "mindmap", "mind map", "flowchart",
    "timeline", "chart", "graph", "dashboard", "analytics",
    "visualization", "analysis", "overview", "concept map",
}

_STOP = frozenset({
    "the","a","an","and","or","of","in","on","at","to","for","with",
    "by","is","are","was","were","be","been","this","that","these","those",
    "it","its","my","our","their","your","we","they","he","she",
})


class AnalyticsService:

    # Maximum chars to send to any generator
    _MAX_CONTEXT    = 120_000
    # Minimum filtered chars before falling back to full text
    _MIN_FILTERED   = 500

    def __init__(self, vector_store: VectorStore | None = None,
                 embedding_service: EmbeddingService | None = None) -> None:
        self.llm = LLMService()
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self._generators: Dict[str, Any] = {
            "flowchart":  FlowchartGenerator(self.llm),
            "mindmap":    MindMapGenerator(self.llm),
            "timeline":   TimelineGenerator(self.llm),
            "comparison": ComparisonGenerator(self.llm),
            "process":    self._make_process_generator(),
            "dashboard":  MetricsGenerator(self.llm),
            "graph":      GraphGenerator(self.llm),
        }
        logger.info("✓ AnalyticsService v6 ready — %d generators", len(self._generators))

    # ANALYSIS LAYER — "THINK BEFORE ACTING"

    def analyze_document_structure(self, text: str) -> Dict[str, Any]:
        """
        Analyze the document to determine its structure and suggest visualizations.

        Returns:
          {
            "file_type": "text|csv|numbers|structured",
            "has_dates": bool,
            "has_numbers": bool,
            "has_process_keywords": bool,
            "has_hierarchical_structure": bool,
            "numeric_count": int,
            "date_count": int,
            "avg_line_length": float,
            "appears_tabular": bool,
            "suggestions": ["flowchart", "mindmap", "metrics", "graph", ...],
            "confidence": 0.0-1.0,
            "summary": "human readable description"
          }
        """
        if not text or len(text.strip()) < 50:
            return {
                "file_type": "empty",
                "suggestions": [],
                "error": "Document too short to analyze",
                "confidence": 0.0,
            }

        # Data extraction
        lines = text.split('\n')
        avg_line = sum(len(line) for line in lines) / len(lines) if lines else 0

        # Numeric pattern: any number (int, float, percentage)
        numbers = re.findall(r'-?\d+\.?\d*%?', text)
        numeric_count = len(numbers)

        # Date patterns: YYYY-MM-DD, DD/MM/YYYY, months, quarters, etc.
        date_patterns = re.findall(
            r'\d{4}-\d{2}-\d{2}|'
            r'\d{1,2}/\d{1,2}/\d{2,4}|'
            r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4}|'
            r'\b(Q[1-4]|Quarter [1-4])\s*\d{4}\b|'
            r'\b(Week|Month|Year)\s+\d{1,4}\b',
            text, re.IGNORECASE
        )
        date_count = len(date_patterns)

        # Process keywords: step, phase, stage, procedure, process, workflow, etc.
        process_keywords = [
            'step', 'phase', 'stage', 'procedure', 'process', 'workflow',
            'stage', 'then', 'next', 'finally', 'first', 'second', 'third',
            'methodology', 'approach', 'execution', 'implementation'
        ]
        process_matches = sum(
            text.lower().count(kw) for kw in process_keywords
        )
        has_process = process_matches >= 3

        # Hierarchical structure: multiple heading levels, nested structure
        headings = len(re.findall(r'^#+\s+|^\d+\.\s+|^[-*]\s+', text, re.MULTILINE))
        has_hierarchy = headings >= 3

        # Tabular appearance: pipes, consistent columns, comma-separated
        appears_tabular = (
            '|' in text or
            text.count(',') > text.count('\n') or
            all(line.count(',') == lines[0].count(',')
                for line in lines[:min(5, len(lines))] if line.strip() and ',' in lines[0])
        )

        #  File type detection 
        has_numbers = numeric_count >= 5
        has_dates = date_count >= 2

        if appears_tabular and has_numbers:
            file_type = "csv"
        elif has_numbers and numeric_count >= 20:
            file_type = "numbers"
        elif has_dates:
            file_type = "timeline"
        elif has_hierarchy:
            file_type = "structured"
        else:
            file_type = "text"

        # Visualization suggestions 
        suggestions = []
        confidence_votes = []

        if has_hierarchy or has_process:
            suggestions.append("mindmap")
            confidence_votes.append(0.9 if has_hierarchy else 0.7)

        if has_process:
            suggestions.append("flowchart")
            confidence_votes.append(0.85)

        if has_numbers:
            suggestions.append("metrics")
            confidence_votes.append(0.9 if numeric_count >= 10 else 0.6)

        if has_dates:
            suggestions.append("timeline")
            confidence_votes.append(0.85)

        # Always suggest graph for entity relationships
        if file_type in ["structured", "text"] and len(text.split()) > 100:
            suggestions.append("graph")
            confidence_votes.append(0.6)

        # Default: comparison or mindmap
        if not suggestions:
            if file_type == "text":
                suggestions = ["mindmap", "flowchart"]
                confidence_votes = [0.6, 0.6]
            else:
                suggestions = ["metrics", "mindmap"]
                confidence_votes = [0.7, 0.6]

        avg_confidence = (sum(confidence_votes) / len(confidence_votes)
                          if confidence_votes else 0.5)

        # Remove duplicates while preserving order
        suggestions = list(dict.fromkeys(suggestions))

        # Summary
        summary_parts = []
        if file_type == "csv":
            summary_parts.append(f"Spreadsheet-like data with {numeric_count} numbers")
        elif file_type == "numbers":
            summary_parts.append(f"Highly numeric content ({numeric_count} data points)")
        elif file_type == "timeline":
            summary_parts.append(f"Time-based data with {date_count} dates")
        elif file_type == "structured":
            summary_parts.append(f"Well-organized content with {headings} sections")
        else:
            summary_parts.append("Text document")

        if has_process:
            summary_parts.append("Contains procedural content")

        summary = ". ".join(summary_parts) or "Mixed content"

        result = {
            "file_type": file_type,
            "has_dates": has_dates,
            "has_numbers": has_numbers,
            "has_process_keywords": has_process,
            "has_hierarchical_structure": has_hierarchy,
            "numeric_count": numeric_count,
            "date_count": date_count,
            "avg_line_length": round(avg_line, 1),
            "appears_tabular": appears_tabular,
            "suggestions": suggestions,
            "confidence": round(avg_confidence, 2),
            "summary": summary,
        }

        logger.info(
            "Document analysis: %s (file_type=%s, confidence=%.2f, suggestions=%s)",
            summary, file_type, avg_confidence, suggestions
        )
        return result

    # PUBLIC API

    async def generate_visualization(self, text_context: str,
                                      user_query: str,
                                      document_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Main entry point called from the API route.
        """
        logger.info("Query: %r", user_query)

        if not text_context or not text_context.strip():
            return self._error_payload("No document text available.", user_query)

        # Step 1: route query to correct generator
        viz_type = self._route(user_query)
        logger.info("Routed → %s", viz_type)

        # Step 2: extract the specific topic from the query
        topic = extract_topic(user_query)
        logger.info("Topic extracted: %r", topic)

        # Step 3: build grounded context (prefer vector store over full text)
        rag_text, ctx_meta = self._retrieve_context(document_id, text_context, user_query, topic)
        base_context = rag_text if rag_text.strip() else text_context

        # If no specific topic was detected, avoid narrowing context to a small RAG slice
        # so mindmaps can draw from the full document.
        if not topic or not topic.strip():
            base_context = text_context
            ctx_meta = {"source": "full_text", "chunks_used": None}

        # Step 4: filter document text to only topic-relevant paragraphs
        # This is LAYER 1 of topic enforcement
        filtered_text = filter_text_for_topic(base_context, topic, min_filtered=self._MIN_FILTERED, max_context=self._MAX_CONTEXT)
        logger.info("Text: %d → %d chars (topic=%r, source=%s)",
                len(base_context), len(filtered_text), topic, ctx_meta.get("source","full_text"))

        # Step 5: call the generator with filtered text
        gen = self._generators.get(viz_type)
        if not gen:
            return self._error_payload(f"No generator for {viz_type}", user_query)

        try:
            if viz_type == "timeline":
                result = await gen.generate(filtered_text, user_query, full_text=base_context)
            elif viz_type == "comparison":
                result = await gen.generate(filtered_text, user_query, full_text=base_context)
            else:
                result = await gen.generate(filtered_text, user_query)
        except Exception as exc:
            logger.error("Generator %s error: %s", viz_type, exc, exc_info=True)
            return self._error_payload(str(exc), user_query)

        if not result or not isinstance(result, dict):
            return self._error_payload("Generator returned empty result.", user_query)

        result.setdefault("visualization_type", viz_type)
        result.setdefault("query", user_query)
        result.setdefault("context_source", ctx_meta.get("source", "full_text"))
        if ctx_meta.get("chunks_used") is not None:
            result.setdefault("chunks_used", ctx_meta.get("chunks_used"))
        if ctx_meta.get("fallback_to_full_text"):
            result.setdefault("note", "Vector retrieval was unavailable; visualization used broader document context.")
        return result

    # CONTEXT RETRIEVAL 
    def _retrieve_context(self, document_id: Optional[str],
                           full_text: str,
                           query: str,
                           topic: str) -> Tuple[str, Dict[str, Any]]:
        """Prefer vector store context for grounding; fallback to full text."""
        meta = {"source": "full_text", "chunks_used": None, "fallback_to_full_text": False}

        if not document_id or not self.vector_store or not self.embedding_service:
            return "", meta

        try:
            search_text   = (f"{topic} {query}".strip() or query or topic or "document")
            query_embed   = self.embedding_service.create_single_embedding(search_text)
            retrieved     = self.vector_store.search(document_id, query_embed, top_k=20)
            chunk_texts   = [(c.get("text") or "").strip() for c in retrieved if (c.get("text") or "").strip()]

            if chunk_texts:
                meta.update({
                    "source": "vector_store",
                    "chunks_used": len(chunk_texts),
                    "document_id": document_id,
                })
                return "\n\n".join(chunk_texts), meta

        except Exception as exc:
            logger.error("Context retrieval failed for %s: %s", document_id, exc)

        meta["fallback_to_full_text"] = True
        return "", meta

    # ROUTING

    @staticmethod
    def _route(query: str) -> str:
        q_lower       = query.lower()
        best_key      = _DEFAULT_VIZ
        best_priority = 9_999

        for key, priority, patterns in _ROUTING_TABLE:
            if priority >= best_priority:
                continue
            if any(p in q_lower for p in patterns):
                best_priority = priority
                best_key      = key

        return best_key



    def _make_process_generator(self):
        llm = self.llm

        class _ProcessGen:
            PROMPT = (
                "You are a process-documentation assistant.\n"
                "Read the text and return ONLY a JSON object:\n\n"
                '{{\n'
                '  "visualization_type": "process",\n'
                '  "title": "Short Process Title",\n'
                '  "phases": [\n'
                '    {{"name": "Phase Name", "steps": ["Step 1 (≤12 words)", "Step 2"]}}\n'
                '  ],\n'
                '  "insights": "One-sentence summary"\n'
                '}}\n\n'
                "Rules:\n"
                "• 3-6 phases, each with 2-5 action steps.\n"
                "• Use ONLY real content from the document — no placeholders.\n"
                "• User query: {query}\n\n"
                "Document:\n{context}"
            )

            async def generate(self, context: str, query: str) -> Dict:
                prompt = self.PROMPT.format(query=query, context=context[:10_000])
                try:
                    raw     = await llm.generate(prompt)
                    cleaned = re.sub(r"```(?:json)?|```", "", raw or "").strip()
                    s, e    = cleaned.find("{"), cleaned.rfind("}")
                    if s != -1 and e > s:
                        cleaned = cleaned[s:e+1]
                    data = json.loads(cleaned)
                    data.setdefault("visualization_type", "process")
                    return data
                except Exception as exc:
                    logger.error("ProcessGen error: %s", exc)
                    return {
                        "visualization_type": "process",
                        "title": "Process Overview",
                        "phases": [
                            {"name": "Error",
                             "steps": ["Try rephrasing: 'show process steps for X'"]}
                        ],
                        "insights": "Process extraction failed — please try again.",
                    }

        return _ProcessGen()

    # UTILITIES

    @staticmethod
    def _error_payload(message: str, query: str) -> Dict[str, Any]:
        return {
            "visualization_type": "error",
            "title": "Generation Failed",
            "error": message,
            "query": query,
        }

    def health_check(self) -> Dict[str, Any]:
        return {
            "status":     "ok",
            "generators": list(self._generators.keys()),
            "llm_ready":  self.llm is not None,
        }