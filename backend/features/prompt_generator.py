import re
import json
from typing import Dict, Any, Optional, List

from core.config import Config


#  Style-aware quality modifier map

_QUALITY_BY_STYLE = {
    # Visual style → best quality modifiers for that style
    "realistic":   ", photorealistic, 8k uhd, DSLR quality, sharp focus, highly detailed",
    "anime":       ", anime style, detailed linework, vibrant colors, cel shaded, studio quality",
    "digital-art": ", digital art, trending on artstation, sharp details, vivid colors, 4k",
    "cinematic":   ", cinematic photography, film grain, anamorphic lens, dramatic lighting",
    "watercolor":  ", watercolor painting, soft edges, flowing colors, artistic, professional illustration",
    "sketch":      ", pencil sketch, detailed line art, hand drawn, professional illustration",
    "oil-painting": ", oil painting, textured brushstrokes, classical art style, museum quality",
    "infographic": ", clean professional infographic, flat design, readable typography, vector art",
}

_QUALITY_LEVEL_SUFFIX = {
    "high":     ", masterpiece, award winning, ultra detailed, 8k",
    "standard": ", professional quality, clean, well composed",
    "artistic": ", artistic, creative interpretation, stylized",
    "minimal":  ", minimalist, clean lines, simple, elegant",
}


class PromptGenerator:
    """
    v6.0: Generate AI image prompts from user queries + optional document context.
    
    Core principle: user_query is ALWAYS the anchor. Document/analytics data
    only enriches — it never overrides what the user asked for.
    """

    def __init__(self, llm_service):
        self.llm = llm_service
        self.params = Config.get_params_for_task("analysis")
        self.params.update({
            "num_ctx":     4096,
            "temperature": 0.3,   # lower = more literal, fewer hallucinations
            "num_predict": 300,   # prompts don't need to be long
        })
        self.max_retries = 2
        print("✓ PromptGenerator v6.0 ready (user-query-anchored prompts)")

    # SAFE LLM HELPERS

    async def _safe_llm_call(self, prompt: str, max_length: int = 300) -> Optional[str]:
        """Safe LLM call with retry. Returns None if all attempts fail."""
        for attempt in range(self.max_retries):
            try:
                response = await self.llm.generate(prompt)
                if response:
                    response = str(response).strip().strip('"\'')
                    if self._validate_llm_output(response, max_length):
                        return response
            except Exception as e:
                print(f"  ⚠️ PromptGenerator LLM attempt {attempt+1} failed: {e}")
        return None

    def _validate_llm_output(self, text: str, max_length: int = 300) -> bool:
        if not text or not isinstance(text, str):
            return False
        text = text.strip()
        if len(text) < 10 or len(text) > max_length:
            return False
        refusal = ["i'm sorry", "cannot", "unable", "not able", "inappropriate",
                   "i cannot", "i am unable", "as an ai"]
        if any(p in text.lower() for p in refusal):
            return False
        return True

    def _safe_string_list(self, items: Any) -> List[str]:
        """Convert any list of items to strings (prevents dict-join TypeError)."""
        if not items:
            return []
        if not isinstance(items, list):
            items = [items]
        result = []
        for item in items:
            if isinstance(item, dict):
                value = (item.get("label") or item.get("name") or
                         item.get("title") or item.get("text") or "")
                if value:
                    result.append(str(value).strip())
            elif item:
                result.append(str(item).strip())
        return [s for s in result if s]

    # QUERY ANALYSIS

    def _clean_query(self, query: str) -> str:

        q = query.strip()
        # Remove leading generation verbs
        q = re.sub(
            r'(?i)^(generate|create|make|draw|produce|design|render|illustrate|'
            r'depict|paint|show|display|visualize|give me|get me)\s+',
            '', q
        )
        # Remove "a/an image/picture/photo of" prefix
        q = re.sub(
            r'(?i)^(an?\s+)?(image|picture|photo|illustration|artwork|visual|'
            r'diagram|chart|flowchart|mindmap|mind map)\s+(of\s+|for\s+|showing\s+)?',
            '', q
        )
        # Second-pass for "me a ..." patterns
        q = re.sub(
            r'(?i)^(me\s+)?(an?\s+)?(image|picture|photo|illustration)\s+(of\s+)?',
            '', q
        )
        return q.strip() or query.strip()

    def _is_specific_query(self, query: str) -> bool:
   
        clean = self._clean_query(query)
        words = re.findall(r'\b\w{4,}\b', clean.lower())
        stop  = {"with", "that", "this", "from", "document", "file", "data",
                 "show", "about", "using", "based"}
        content_words = [w for w in words if w not in stop]
        return len(content_words) >= 3

    def _query_anchored_llm_prompt(
        self,
        viz_type: str,
        user_query: str,
        enrichment: str = "",
        style: str = "digital-art",
    ) -> str:
  
        clean_subject = self._clean_query(user_query)
        if enrichment:
            context_line = f"Additional context from document: {enrichment[:120]}"
        else:
            context_line = ""

        return (
            f'Write a 40-60 word image generation prompt for a {viz_type} visualization.\n'
            f'Subject (MUST appear in prompt): "{clean_subject}"\n'
            f'{context_line}\n'
            f'Style: {style}\n'
            f'Rules: Start with the subject. No meta-instructions. Vivid visual description only.\n'
            f'Output ONLY the prompt, nothing else.'
        )



    def _get_fallback_prompt(self, viz_type: str, user_query: str, style: str = "digital-art") -> str:
        """
        Build fallback prompt from the user's actual query,
        not from a hardcoded generic template.
        """
        clean_subject = self._clean_query(user_query)
        style_suffix  = _QUALITY_BY_STYLE.get(style, _QUALITY_BY_STYLE["digital-art"])

        viz_layout = {
            "comparison":  "side-by-side infographic layout showing",
            "flowchart":   "process flowchart diagram illustrating",
            "mindmap":     "radial mind map diagram visualizing",
            "timeline":    "horizontal timeline infographic depicting",
            "dashboard":   "analytics dashboard with charts and metrics for",
            "graph":       "network relationship diagram connecting concepts of",
            "infographic": "professional infographic presenting",
        }

        layout = viz_layout.get(viz_type, viz_layout["infographic"])
        return f"{layout} {clean_subject}, professional design{style_suffix}"

    # MAIN PUBLIC API

    async def generate_visual_prompt(
        self,
        visualization_type: str,
        document_content:   str,
        analytics_data:     Optional[Dict[str, Any]] = None,
        user_query:         str = "",
        style:              str = "digital-art",
    ) -> Dict[str, Any]:

        dispatch = {
            "comparison": self._generate_comparison_prompt,
            "flowchart":  self._generate_flowchart_prompt,
            "mindmap":    self._generate_mindmap_prompt,
            "timeline":   self._generate_timeline_prompt,
            "dashboard":  self._generate_dashboard_prompt,
            "graph":      self._generate_graph_prompt,
        }
        handler = dispatch.get(visualization_type, self._generate_generic_prompt)
        return await handler(document_content, analytics_data, user_query, style)


    async def _generate_comparison_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []


        if not self._is_specific_query(user_query):
            entities = []
            if analytics_data and "entities" in analytics_data:
                entities = self._safe_string_list(analytics_data["entities"])[:3]
            elif document_content:
                extract_p = (
                    f'Extract 2-3 key concepts to compare from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY comma-separated items, max 50 chars.'
                )
                result = await self._safe_llm_call(extract_p, max_length=100)
                if result:
                    entities = [e.strip() for e in result.split(",") if e.strip()][:3]

            if entities:
                enrichment = " vs ".join(entities)
                keywords   = entities

        # Build the final prompt with user_query as anchor
        llm_instruction = self._query_anchored_llm_prompt(
            "side-by-side comparison infographic", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("comparison", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "comparison",
            "aspect_ratio":        "16:9",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "high contrast, clean layout, professional typography",
        }

    async def _generate_flowchart_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query):
            steps = []
            if analytics_data and "nodes" in analytics_data:
                steps = self._safe_string_list(analytics_data["nodes"])[:5]
            elif document_content:
                extract_p = (
                    f'Extract 4-5 main process steps from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY steps, one per line, max 60 chars each.'
                )
                result = await self._safe_llm_call(extract_p, max_length=200)
                if result:
                    steps = [s.strip() for s in result.split("\n") if s.strip()][:5]

            if steps:
                enrichment = " → ".join(steps[:3])
                keywords   = steps[:3]

        llm_instruction = self._query_anchored_llm_prompt(
            "process flowchart diagram", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("flowchart", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "flowchart",
            "aspect_ratio":        "16:9",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "clear connections, readable nodes, professional diagram",
        }

    async def _generate_mindmap_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query):
            branches = []
            if analytics_data and "branches" in analytics_data:
                # BUG 4b FIX: type-safe extraction (was causing "dict found" error)
                branches = self._safe_string_list(analytics_data["branches"])[:5]
            elif document_content:
                extract_p = (
                    f'Extract 5-6 key topics from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY topics, one per line, max 40 chars each.'
                )
                result = await self._safe_llm_call(extract_p, max_length=200)
                if result:
                    branches = [t.strip() for t in result.split("\n") if t.strip()][:6]

            if branches:
                enrichment = ", ".join(branches[:4])
                keywords   = branches[:4]

        llm_instruction = self._query_anchored_llm_prompt(
            "radial mind map diagram", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("mindmap", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "mindmap",
            "aspect_ratio":        "1:1",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "radial layout, clear hierarchy, colorful nodes",
        }

    async def _generate_timeline_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query):
            events = []
            if analytics_data and "events" in analytics_data:
                events = self._safe_string_list(analytics_data["events"])[:5]
            elif document_content:
                extract_p = (
                    f'Extract 5-7 key events in chronological order from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY events, one per line, max 50 chars each.'
                )
                result = await self._safe_llm_call(extract_p, max_length=250)
                if result:
                    events = [e.strip() for e in result.split("\n") if e.strip()][:7]

            if events:
                enrichment = " → ".join(events[:3])
                keywords   = events[:3]

        llm_instruction = self._query_anchored_llm_prompt(
            "horizontal timeline infographic", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("timeline", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "timeline",
            "aspect_ratio":        "21:9",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "horizontal layout, clear dates, milestone markers",
        }

    async def _generate_dashboard_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query):
            metrics = []
            if analytics_data and "metrics" in analytics_data:
                metrics = self._safe_string_list(analytics_data["metrics"])[:4]
            elif document_content:
                extract_p = (
                    f'Extract 4-5 key metrics or KPIs from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY metric names, one per line, max 40 chars each.'
                )
                result = await self._safe_llm_call(extract_p, max_length=200)
                if result:
                    metrics = [m.strip() for m in result.split("\n") if m.strip()][:5]

            if metrics:
                enrichment = ", ".join(metrics[:3])
                keywords   = metrics[:3]

        llm_instruction = self._query_anchored_llm_prompt(
            "analytics dashboard with KPI cards and charts", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("dashboard", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "dashboard",
            "aspect_ratio":        "16:9",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "professional layout, readable charts, corporate colors",
        }

    async def _generate_graph_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query):
            nodes = []
            if analytics_data and "nodes" in analytics_data:
                nodes = self._safe_string_list(analytics_data["nodes"])[:6]
            elif document_content:
                extract_p = (
                    f'Extract 6-8 key entities or concepts from:\n'
                    f'"{document_content[:400]}"\n'
                    f'Return ONLY entity names, one per line, max 30 chars each.'
                )
                result = await self._safe_llm_call(extract_p, max_length=200)
                if result:
                    nodes = [n.strip() for n in result.split("\n") if n.strip()][:8]

            if nodes:
                enrichment = ", ".join(nodes[:4])
                keywords   = nodes[:4]

        llm_instruction = self._query_anchored_llm_prompt(
            "network relationship diagram", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("graph", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "graph",
            "aspect_ratio":        "1:1",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "connected nodes, clear relationships, visual depth",
        }

    async def _generate_generic_prompt(
        self,
        document_content: str,
        analytics_data:   Optional[Dict],
        user_query:       str,
        style:            str,
    ) -> Dict[str, Any]:

        enrichment = ""
        keywords   = []

        if not self._is_specific_query(user_query) and document_content:
            extract_p = (
                f'Extract 3 key visual concepts from:\n'
                f'"{document_content[:400]}"\n'
                f'Return ONLY concepts, one per line, max 40 chars each.'
            )
            result = await self._safe_llm_call(extract_p, max_length=150)
            if result:
                points = [p.strip() for p in result.split("\n") if p.strip()][:3]
                enrichment = " | ".join(points)
                keywords   = points

        llm_instruction = self._query_anchored_llm_prompt(
            "professional infographic", user_query, enrichment, style
        )
        prompt_text = await self._safe_llm_call(llm_instruction, max_length=250)

        if not prompt_text:
            prompt_text = self._get_fallback_prompt("infographic", user_query, style)

        return {
            "prompt":              prompt_text,
            "style":               style,
            "visualization_type":  "infographic",
            "aspect_ratio":        "16:9",
            "keywords":            keywords or [self._clean_query(user_query)],
            "quality_hints":       "professional design, clear information hierarchy",
        }

    # UTILITY METHODS

    async def enhance_prompt_quality(
        self,
        prompt:        str,
        quality_level: str = "standard",
        style:         str = "digital-art",
    ) -> str:
        # Get style-specific suffix (most important — carries the style voice)
        style_suffix   = _QUALITY_BY_STYLE.get(style, _QUALITY_BY_STYLE["digital-art"])
        # Get quality-level suffix (secondary)
        quality_suffix = _QUALITY_LEVEL_SUFFIX.get(quality_level, _QUALITY_LEVEL_SUFFIX["standard"])

        # Don't double-append if style modifiers already in prompt
        if any(mod in prompt for mod in ["photorealistic", "digital art", "anime style", "cinematic"]):
            # Prompt already has style info — just add quality suffix
            return prompt + quality_suffix

        return prompt + style_suffix + quality_suffix

    def extract_keywords(self, prompt: str) -> List[str]:
        """Extract key visual elements from prompt for tagging."""
        keywords = re.findall(r'\b[a-z]{3,}\b', prompt.lower())
        stop_words = {
            "the", "and", "for", "with", "from", "that", "this", "you",
            "are", "was", "were", "has", "have", "had", "not", "but",
        }
        keywords = [kw for kw in keywords if kw not in stop_words]
        return list(dict.fromkeys(keywords))[:10]   # preserve order, deduplicate