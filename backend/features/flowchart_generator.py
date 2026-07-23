import json
import re
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from core.config import Config
from features.deduplication_utils import SemanticDeduplicator
from utils.topic_extraction import extract_topic, filter_text_for_topic

ANALYSIS_MODEL = Config.MODELS.get('analysis', 'qwen2.5:3b')

# ── Canvas geometry ────────────────────────────────────────────────────────────
MAIN_X    = 500
ROW_H     = 155
BRANCH_DX = 310
NODE_W    = 200
NODE_H    = 70
GROUP_PAD = 42

NODE_SHAPES = {
    "start":    "pill",
    "end":      "pill",
    "process":  "rect",
    "decision": "diamond",
    "data":     "cylinder",
}
VALID_TYPES = set(NODE_SHAPES.keys())

NODE_STYLES = {
    "start":    {"fill": "#CCFBF1", "stroke": "#0D9488", "text": "#134E4A"},
    "end":      {"fill": "#FFE4E6", "stroke": "#E11D48", "text": "#881337"},
    "process":  {"fill": "#DBEAFE", "stroke": "#1D4ED8", "text": "#1E3A8A"},
    "decision": {"fill": "#FEF9C3", "stroke": "#CA8A04", "text": "#713F12"},
    "data":     {"fill": "#FEE2E2", "stroke": "#DC2626", "text": "#7F1D1D"},
}
NODE_STYLES_GROUPED = {
    **NODE_STYLES,
    "process": {"fill": "#DCFCE7", "stroke": "#16A34A", "text": "#14532D"},
    "data":    {"fill": "#FEF3C7", "stroke": "#D97706", "text": "#78350F"},
}
GROUP_COLORS = [
    {"fill": "#F0F9FF", "stroke": "#0EA5E9", "label_bg": "#0EA5E9"},
    {"fill": "#F0FDF4", "stroke": "#22C55E", "label_bg": "#22C55E"},
    {"fill": "#FFF7ED", "stroke": "#F97316", "label_bg": "#F97316"},
    {"fill": "#FDF4FF", "stroke": "#A855F7", "label_bg": "#A855F7"},
]

# ── Domain detection keywords ──────────────────────────────────────────────────
_DOMAIN_PATTERNS = {
    'education': [
        'learn', 'study', 'student', 'teacher', 'class', 'lesson', 'school',
        'photosynthesis', 'mitosis', 'cell', 'nucleus', 'ecosystem', 'chapter',
        'textbook', 'ncert', 'cbse', 'curriculum', 'grade', 'course', 'topic',
        'concept', 'theory', 'explain', 'understand', 'knowledge',
    ],
    'business': [
        'customer', 'order', 'invoice', 'payment', 'product', 'service', 'sale',
        'employee', 'manager', 'approval', 'department', 'procurement', 'vendor',
        'contract', 'onboarding', 'hr', 'recruitment', 'hiring', 'workflow',
        'request', 'authorize', 'budget', 'expense',
    ],
    'finance': [
        'transaction', 'account', 'bank', 'loan', 'credit', 'debit', 'audit',
        'balance', 'ledger', 'fund', 'invest', 'revenue', 'profit', 'loss',
        'tax', 'compliance', 'risk', 'portfolio', 'asset', 'liability',
    ],
    'methodology': [
        'research', 'method', 'methodology', 'data collection', 'analysis',
        'survey', 'experiment', 'hypothesis', 'sample', 'observation',
        'qualitative', 'quantitative', 'literature review', 'conclusion',
        'finding', 'result', 'abstract', 'thesis', 'paper', 'journal',
    ],
    'technical': [
        'api', 'server', 'database', 'request', 'response', 'authentication',
        'deploy', 'build', 'test', 'debug', 'error', 'exception', 'log',
        'config', 'install', 'module', 'function', 'code', 'software', 'system',
    ],
    'science': [
        'photosynthesis', 'respiration', 'reaction', 'molecule', 'atom',
        'enzyme', 'protein', 'dna', 'rna', 'cell', 'organism', 'species',
        'chemical', 'element', 'compound', 'energy', 'force', 'gravity',
        'evolution', 'reproduction', 'cycle', 'phase',
    ],
}

_DOMAIN_STEP_HINTS = {
    'education':   "Focus on conceptual steps: what happens first, what causes what, what the outcome is.",
    'business':    "Focus on who does what, approval steps, and what happens when conditions are met or not.",
    'finance':     "Focus on transaction stages, verification steps, approval gates, and exception handling.",
    'methodology': "Focus on research stages: planning, data collection, analysis, and reporting.",
    'technical':   "Focus on system interactions: requests, processing, decisions, and responses.",
    'science':     "Focus on the biological/chemical sequence: inputs, transformations, outputs, conditions.",
}

# ── FIX 3: ordered-structure regex used in chunk scoring ──────────────────────
_ORDERED_MARKER_RE = re.compile(
    r'(\b(first|second|third|fourth|fifth|then|next|finally|'
    r'step\s*\d+|phase\s*\d+|stage\s*\d+)\b'
    r'|\b\d+[.)]\s+\w)',          # "1. Collect" / "2) Prepare"
    re.IGNORECASE,
)

_GENERIC_STEP_RE = re.compile(
    r'^(step|process|action|task|item|node|do\s+something|'
    r'collect\s+data|process\s+data|handle\s+it|perform\s+action|'
    r'execute|run\s+process|continue)\s*\d*\.?$',
    re.IGNORECASE,
)

# ── Per-domain example JSON snippets 

_DOMAIN_EXAMPLES_FULL = {
    'education': """{
  "title": "Photosynthesis Process",
  "groups": [{"id":"g1","label":"Light Reactions","node_ids":["2","3"]}],
  "nodes": [
    {"id":"1","label":"Sunlight Absorbed","type":"start","description":"Chlorophyll absorbs light"},
    {"id":"2","label":"Water Split","type":"process","description":"H2O to O2 and H+"},
    {"id":"3","label":"Enough ATP?","type":"decision","description":"Sufficient ATP made?"},
    {"id":"4","label":"Calvin Cycle","type":"process","description":"CO2 fixed to glucose"},
    {"id":"5","label":"Glucose Released","type":"end","description":"Stored as starch"}
  ],
  "edges": [
    {"from":"1","to":"2","label":""},{"from":"2","to":"3","label":""},
    {"from":"3","to":"4","label":"Yes"},{"from":"3","to":"2","label":"No"},
    {"from":"4","to":"5","label":""}
  ]
}""",
    'business': """{
  "title": "Purchase Order Approval",
  "groups": [{"id":"g1","label":"Submission","node_ids":["2","3"]}],
  "nodes": [
    {"id":"1","label":"Request Raised","type":"start","description":"Employee submits request"},
    {"id":"2","label":"Fill PO Form","type":"process","description":"Complete purchase order"},
    {"id":"3","label":"Budget Available?","type":"decision","description":"Check budget"},
    {"id":"4","label":"Manager Approves","type":"process","description":"Approval step"},
    {"id":"5","label":"Order Placed","type":"end","description":"Vendor notified"}
  ],
  "edges": [
    {"from":"1","to":"2","label":""},{"from":"2","to":"3","label":""},
    {"from":"3","to":"4","label":"Yes"},{"from":"3","to":"1","label":"No"},
    {"from":"4","to":"5","label":""}
  ]
}""",
    'general': """{
  "title": "General Process Flow",
  "groups": [],
  "nodes": [
    {"id":"1","label":"Start","type":"start","description":"Process begins"},
    {"id":"2","label":"Collect Input","type":"process","description":"Gather required data"},
    {"id":"3","label":"Input Valid?","type":"decision","description":"Check validity"},
    {"id":"4","label":"Process Data","type":"process","description":"Core operation"},
    {"id":"5","label":"Store Result","type":"data","description":"Save output"},
    {"id":"6","label":"End","type":"end","description":"Process complete"}
  ],
  "edges": [
    {"from":"1","to":"2","label":""},{"from":"2","to":"3","label":""},
    {"from":"3","to":"4","label":"Yes"},{"from":"3","to":"2","label":"No"},
    {"from":"4","to":"5","label":""},{"from":"5","to":"6","label":""}
  ]
}""",
}

for _d in ('finance', 'methodology', 'technical', 'science'):
    _DOMAIN_EXAMPLES_FULL[_d] = _DOMAIN_EXAMPLES_FULL['general']


_SCHEMA_SKELETON = """{
  "title": "3-7 word specific title",
  "groups": [{"id":"g1","label":"Phase Name","node_ids":["2","3"]}],
  "nodes": [
    {"id":"1","label":"Real term from steps","type":"start","description":"brief"},
    {"id":"2","label":"Real term from steps","type":"process","description":"brief"},
    {"id":"3","label":"Question from steps?","type":"decision","description":"brief"},
    {"id":"4","label":"Real term from steps","type":"end","description":"brief"}
  ],
  "edges": [
    {"from":"1","to":"2","label":""},
    {"from":"2","to":"3","label":""},
    {"from":"3","to":"4","label":"Yes"},
    {"from":"3","to":"2","label":"No"}
  ]
}"""


def _detect_domain(text: str, query: str) -> str:
    combined = (text[:2000] + " " + query).lower()
    scores: Dict[str, int] = {}
    for domain, keywords in _DOMAIN_PATTERNS.items():
        scores[domain] = sum(1 for kw in keywords if kw in combined)
    best = max(scores, key=lambda d: scores[d])
    return best if scores[best] >= 2 else 'general'


class FlowchartGenerator:
    def __init__(self, llm_service):
        self.llm    = llm_service
        self.params = Config.get_params_for_task('analytics')
        self.params.update({
            'num_ctx':     16384,
            'temperature': 0.2,
            # FIX 1: default num_predict raised; overridden per-attempt below
            'num_predict': 4096,
        })
        print(f"✓ FlowchartGenerator v4 ready — model: {ANALYSIS_MODEL}")

    # PUBLIC ENTRY
    async def generate(self, text: str, query: str = "") -> Dict:
        cleaned_text = self._clean_text(text)
        chunks       = self._chunk_document(cleaned_text)
        retrieved_text, retrieval_meta = await self._retrieve_relevant_chunks(
            chunks, query, extract_topic(query) or "process", top_k=4,
        )
        debug_meta: Dict[str, Any] = {"retrieval": retrieval_meta}

        focused = retrieved_text if retrieved_text.strip() else cleaned_text
        domain  = _detect_domain(focused, query)
        topic   = extract_topic(query) or "the document process"

        validation = self._validate_process_content(focused, query)
        if not validation["has_process"]:
            print(f"  Flowchart validation failed: {validation['reason']}")
            return {
                "visualization_type": "flowchart",
                "error":      validation["reason"],
                "suggestion": validation["suggestion"],
                "title":      topic,
            }

        print(f"  Flowchart domain: {domain}, topic: '{topic}' "
              f"(confidence: {validation['confidence']})")

        # Stage 1 — plain-text step extraction
        steps_text = await self._stage1_extract_steps(focused, query, domain, topic)
        debug_meta["stage1_steps"] = steps_text
        print(f"  Stage-1 steps ({len(steps_text)} chars)")

        try:
            steps_text = self._validate_steps(steps_text, topic)
        except ValueError as ve:
            print(f"  Stage-1 quality gate failed: {ve} — skipping to content fallback")
            fallback = self._content_fallback(focused, topic, domain)
            fallback.setdefault("debug", {}).update(debug_meta)
            return fallback

        # Stage 2 — JSON generation with differentiated retries
        max_attempts = 2
        for attempt in range(1, max_attempts + 1):
            print(f"  Flowchart generation attempt {attempt}/{max_attempts}")

            
            if attempt == 1:
                node_cap   = 10
                token_hint = ""
                num_pred   = 4096      
                example    = _DOMAIN_EXAMPLES_FULL.get(domain, _DOMAIN_EXAMPLES_FULL['general'])
            else:
                node_cap   = 6
                token_hint = (
                    "IMPORTANT: Output MUST be under 1200 tokens. "
                    "Use at most 6 nodes. Be very concise in descriptions."
                )
                num_pred   = 1400

            prompt = self._build_json_prompt(
                steps_text, focused, domain, topic, query,
                max_nodes=node_cap, token_hint=token_hint, example=example,
            )

            try:
                response = await self.llm.generate(
                    prompt,
                    model   = ANALYSIS_MODEL,
                    options = {**self.params, 'num_predict': num_pred},
                )
                response_text = str(response or "")
                debug_meta["raw_llm"] = response_text[:500]

                if self._looks_truncated(response_text):
                    print("  Retry due to truncated output")
                    if attempt < max_attempts:
                        continue

                data = self._parse_json(response_text)
                if self._validate(data, topic):
                    data   = self._post_process_flowchart(data)
                    result = self._finalize(data)
                    result.setdefault("debug", {}).update(debug_meta)
                    print(f"  Flowchart LLM: {len(result['nodes'])} nodes, "
                          f"{len(result['edges'])} edges")
                    return result

                print("  Flowchart: LLM output invalid")
                if attempt < max_attempts:
                    continue

            except Exception as exc:
                debug_meta.setdefault("errors", []).append(str(exc))
                print(f"  Flowchart LLM error: {exc}")
                if attempt < max_attempts:
                    continue
                break

        fallback = self._content_fallback(focused, topic, domain)
        fallback.setdefault("debug", {}).update(debug_meta)
        return fallback


    @staticmethod
    def _validate_steps(steps: str, topic: str) -> str:

        lines = [
            l.strip()
            for l in steps.splitlines()
            if re.match(r'^\d+[.)]\s+', l.strip())
        ]

        if len(lines) < 5:
            raise ValueError(
                f"only {len(lines)} numbered steps found for '{topic}' "
                f"(need ≥ 5)"
            )

        # Strip the leading number to check the actual label text
        def _label(line: str) -> str:
            return re.sub(r'^\d+[.)]\s*', '', line).strip()

        generic_count = sum(
            1 for l in lines if _GENERIC_STEP_RE.match(_label(l))
        )

        if generic_count > len(lines) // 2:
            raise ValueError(
                f"{generic_count}/{len(lines)} steps are generic placeholders "
                f"for '{topic}'"
            )

        return '\n'.join(lines)

    # VALIDATION PHASE

    @staticmethod
    def _validate_process_content(text: str, query: str) -> Dict:
        text_lower = text.lower()
        process_keywords = [
            'step', 'steps', 'stage', 'phase', 'process', 'procedure',
            'workflow', 'method', 'methodology', 'approach',
            'first', 'second', 'third', 'then', 'next', 'finally',
            'follow', 'sequence', 'order', 'progression',
            'execute', 'implement', 'perform', 'do', 'run',
            'start', 'begin', 'end', 'finish', 'complete',
            'algorithm', 'recipe', 'guide', 'walkthrough', 'tutorial',
            'decision', 'if ', 'else', 'condition', 'check',
            'loop', 'repeat', 'iterate', 'cycle', 'circular',
        ]
        keyword_matches = sum(text_lower.count(kw) for kw in process_keywords)
        query_lower     = query.lower()
        has_flowchart_query = any(
            w in query_lower
            for w in ['flowchart', 'flow chart', 'process', 'steps', 'how', 'procedure']
        )
        has_process = keyword_matches >= 3 or (has_flowchart_query and keyword_matches >= 1)
        confidence  = min(0.95, 0.5 + (keyword_matches * 0.1))

        if has_process:
            return {
                "has_process": True,
                "confidence":  round(confidence, 2),
                "reason":      f"Found {keyword_matches} process-related terms",
                "suggestion":  None,
            }
        return {
            "has_process": False,
            "confidence":  0.0,
            "reason":      (
                f"No clear process flow detected "
                f"(only {keyword_matches} process keywords found)"
            ),
            "suggestion": (
                "This document doesn't describe a process. "
                "Try asking for a mindmap, metrics analysis, or timeline instead."
            ),
        }

    # TEXT CLEANING

    @staticmethod
    def _clean_text(text: str) -> str:
        lines   = text.split('\n')
        cleaned = []
        for line in lines:
            s = line.strip()
            if not s:
                continue
            s = re.sub(r'^\s*(?:page\s*\d+|-\s*\d+\s*-|\d+)\s*$', '', s, flags=re.IGNORECASE)
            s = re.sub(r'\s+(?:page\s*\d+|-\s*\d+\s*-)$', '', s, flags=re.IGNORECASE)
            if re.match(r'^(fig|figure|table|fig\.|tbl\.|\d+\.\d+\s*)', s, re.IGNORECASE):
                if len(s.split()) < 15:
                    continue
            if any(kw in s.lower() for kw in ['reprint', 'copyright', 'all rights', 'source:', 'retrieved from']):
                continue
            if re.match(r'^[\[\(](\d+|ref\d+)[]\)].*$', s, re.IGNORECASE):
                continue
            s = re.sub(r'\s*\[\d+\]\s*$', '', s)
            s = re.sub(r'\s*\(.*?ref.*?\)\s*$', '', s, flags=re.IGNORECASE)
            if not s or len(s) < 10:
                continue
            s = re.sub(r'\s{2,}', ' ', s)
            cleaned.append(s)
        result = '\n'.join(cleaned)
        result = re.sub(r'\n{3,}', '\n\n', result)
        return result.strip()

    # SEMANTIC CHUNKING
    @staticmethod
    def _chunk_document(text: str, chunk_size: int = 850, overlap: int = 120) -> List[str]:
        if not text or len(text) < chunk_size:
            return [text]
        chunks    = []
        sentences = re.split(r'(?<=[.!?])\s+', text)
        current   = ""
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            test = (current + " " + sentence).strip()
            if len(test) > chunk_size and current:
                chunks.append(current)
                overlap_text = current[-overlap:] if len(current) >= overlap else current
                current = overlap_text + " " + sentence
            else:
                current = test
        if current.strip():
            chunks.append(current)
        return chunks


    async def _retrieve_relevant_chunks(
        self,
        chunks: List[str],
        query:  str,
        topic:  str,
        top_k:  int = 4,
    ) -> Tuple[str, Dict[str, Any]]:
        if not chunks:
            return "", {"strategy": "none", "chunks_used": 0}

        # Try semantic retrieval first
        try:
            if hasattr(self.llm, 'embed_text'):
                search_embedding = await self.llm.embed_text(f"{topic} {query}")
                scored = []
                for chunk in chunks:
                    emb  = await self.llm.embed_text(chunk)
                    denom = (len(search_embedding) ** 0.5
                             * (sum(x * x for x in emb) ** 0.5 + 1e-10))
                    sim  = sum(a * b for a, b in zip(search_embedding, emb)) / denom
                    scored.append((sim, chunk))
                top = sorted(scored, key=lambda x: x[0], reverse=True)[:top_k]
                return '\n\n'.join(c for _, c in top), {
                    "strategy": "semantic", "chunks_used": len(top),
                }
        except Exception as e:
            print(f"  Semantic retrieval failed: {e}, using keyword fallback")

  
        query_words   = set(re.findall(r'\b\w{3,}\b', query.lower()))
        topic_words   = set(re.findall(r'\b\w{3,}\b', topic.lower()))
        search_words  = query_words | topic_words

        PROCESS_BOOST_WORDS = {
            'step', 'process', 'flow', 'then', 'next',
            'if', 'decision', 'check', 'procedure', 'stage',
        }

        scored = []
        for chunk in chunks:
            chunk_words    = set(re.findall(r'\b\w{3,}\b', chunk.lower()))
            matches        = len(chunk_words & search_words)
            process_boost  = len([w for w in chunk_words if w in PROCESS_BOOST_WORDS])
   
            order_boost    = len(_ORDERED_MARKER_RE.findall(chunk)) * 3
            score          = matches + (process_boost * 2) + order_boost
            scored.append((score, chunk))

        top = sorted(scored, key=lambda x: x[0], reverse=True)[:top_k]
        if not top:
            top = [(0, c) for c in chunks[:top_k]]

        return '\n\n'.join(c for _, c in top), {
            "strategy": "keyword", "chunks_used": len(top),
        }

    # POST-PROCESSING
    @staticmethod
    def _post_process_flowchart(data: Dict) -> Dict:
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])

        valid_nodes  = []
        seen_labels: Set[str] = set()
        placeholder  = re.compile(
            r'^(step\s*\d+|node|process|action|task|item)$', re.IGNORECASE
        )

        for node in nodes:
            label = str(node.get("label", "")).strip()
            if not label or label.lower() == "label":
                continue
            if placeholder.match(label):
                continue
            trimmed = ' '.join(label.split()[:8]).rstrip('.,;')
            if trimmed.lower() in seen_labels:
                continue
            seen_labels.add(trimmed.lower())
            node["label"] = trimmed
            valid_nodes.append(node)
            if len(valid_nodes) >= 25:
                break

        valid_ids   = {n.get("id") for n in valid_nodes}
        valid_edges = [
            e for e in edges
            if e.get("from") in valid_ids and e.get("to") in valid_ids
        ]

        seen_e:   Set[Tuple] = set()
        uniq_edges = []
        for e in valid_edges:
            key = (e.get("from"), e.get("to"))
            if key not in seen_e:
                seen_e.add(key)
                uniq_edges.append(e)

        out_count: Dict[str, int] = {}
        final_edges = []
        for e in uniq_edges:
            frm = e.get("from")
            if out_count.get(frm, 0) < 6:
                final_edges.append(e)
                out_count[frm] = out_count.get(frm, 0) + 1

        data["nodes"] = valid_nodes
        data["edges"] = final_edges
        return data

    # STAGE 1 — plain-text step extraction
    async def _stage1_extract_steps(
        self, text: str, query: str, domain: str, topic: str
    ) -> str:
        hint   = _DOMAIN_STEP_HINTS.get(domain, "Focus on the main sequence of actions and decision points.")
        q_line = f'User question: "{query}"' if query.strip() else ""
        prompt = (
            f"You are creating a flowchart about: {topic}\n"
            f"{q_line}\n"
            f"{hint}\n\n"
            "List ALL the steps, decisions, and actions in this process as a numbered list.\n"
            "Include decision points as questions (e.g. '3. Is the input valid?').\n"
            "Use real names and terms from the document. Max 8 words per step. List 6-10 items.\n"
            "Write ONLY the numbered list — no headings, no explanation.\n\n"
            f"DOCUMENT:\n{text[:3000]}\n\n"
            f"NUMBERED STEPS FOR '{topic}' FLOWCHART:"
        )
        try:
            result = await self.llm.generate(
                prompt,
                model   = ANALYSIS_MODEL,
                options = {**self.params, 'num_predict': 500, 'temperature': 0.1},
            )
            return (result or "").strip()
        except Exception as exc:
            print(f"  Stage-1 failed: {exc}")
            return ""


    @staticmethod
    def _build_json_prompt(
        steps_text: str,
        full_text:  str,
        domain:     str,
        topic:      str,
        query:      str,
        max_nodes:  int = 10,
        token_hint: str = "",
        example:    str = "",
    ) -> str:
        context  = steps_text.strip() if steps_text.strip() else full_text[:2000]
        q_line   = f'User request: "{query}"' if query.strip() else ""

        # Use supplied example, or fall back to domain default
        if not example:
            example = _DOMAIN_EXAMPLES_FULL.get(domain, _DOMAIN_EXAMPLES_FULL['general'])

        token_hint_line = f"\n{token_hint}" if token_hint else ""

        return (
            f"Convert these workflow steps into a JSON flowchart for: {topic}\n"
            f"{q_line}\n"
            f"Domain: {domain}{token_hint_line}\n\n"
            f"WORKFLOW STEPS:\n{context}\n\n"
            f"OUTPUT RULES:\n"
            f"- title: 3-7 words describing THIS specific process (NOT a generic title)\n"
            f"- nodes: 5-{max_nodes} nodes, types ONLY: start, end, process, decision, data\n"
            f"- Exactly one 'start' node and one 'end' node\n"
            f"- labels: REAL terms from the steps above (NOT 'Step 1', 'Node A')\n"
            f"- decision nodes MUST have two edges: one labeled 'Yes', one labeled 'No'\n"
            f"- groups: optional phases/stages (0-3 groups)\n"
            f"- Return ONLY the JSON. No markdown. No explanation.\n\n"
            f"EXAMPLE FORMAT (structure only — do NOT copy this content):\n"
            f"{example}\n\n"
            f"JSON for \"{topic}\":\n{{"
        )

    # VALIDATION
    @staticmethod
    def _validate(data: Optional[Dict], topic: str = "") -> bool:
        if not data or not isinstance(data, dict):
            return False
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])
        if len(nodes) < 3 or not edges:
            return False

        title = (data.get("title") or "").upper()
        BAD_TITLES = {
            "TITLE", "PROCESS TITLE", "YOUR TITLE",
            "PHOTOSYNTHESIS PROCESS",
            "PURCHASE ORDER APPROVAL",
            "GENERAL PROCESS FLOW",
            "LOAN APPLICATION PROCESS",
        }
        if title in BAD_TITLES:
            return False

        placeholder = re.compile(
            r'^(step\s*\d+|node\s*[a-z\d]*|process\s*[a-z\d]*|label|'
            r'action\s*\d+|task\s*\d+|item\s*\d+)$',
            re.IGNORECASE,
        )
        bad = sum(
            1 for n in nodes
            if placeholder.match(str(n.get("label", "")).strip())
        )
        if bad > len(nodes) // 2:
            return False

        return True


    def _content_fallback(self, text: str, topic: str, domain: str) -> Dict:

        print(f"  Building content fallback for: {topic}")
        sentences = []
        for line in text.split('\n'):
            s = line.strip()
            if not s or len(s) < 15 or len(s) > 300:
                continue
            if s.endswith('?') and len(s.split()) > 3:
                sentences.append(('decision', s.rstrip('?')))
                continue
            PROCESS_RE = re.compile(
                r'\b(first|then|next|after|once|when|if|finally|'
                r'step|phase|stage|begin|start|end|complete|'
                r'process|create|generate|collect|analyze|evaluate|'
                r'submit|approve|review|verify|check|update|send)\b',
                re.IGNORECASE,
            )
            if PROCESS_RE.search(s):
                sentences.append(('process', s))

        picked: List[Tuple[str, str, str]] = []
        seen:   Set[str] = set()
        for stype, s in sentences:
            key = s[:50].lower()
            if key in seen:
                continue
            seen.add(key)
            label = ' '.join(s.split()[:7]).rstrip('.,;')
            picked.append((stype, label, s))
            if len(picked) >= 7:
                break

        if len(picked) < 3:
            for line in text.split('\n')[:30]:
                s = line.strip()
                if len(s) > 15:
                    label = ' '.join(s.split()[:7]).rstrip('.,;')
                    picked.append(('process', label, s))
                if len(picked) >= 6:
                    break

        # Build nodes
        nodes_raw = [
            {"id": "1", "label": "Start", "type": "start",
             "description": f"Begin {topic}"},
        ]
        for i, (stype, label, desc) in enumerate(picked, 2):
            nodes_raw.append({
                "id":          str(i),
                "label":       label,
                "type":        stype,
                "description": ' '.join(desc.split()[:10]),
            })
        end_id = str(len(nodes_raw) + 1)
        nodes_raw.append({
            "id": end_id, "label": "End", "type": "end",
            "description": f"Complete {topic}",
        })

    
        edges_raw = []
        for i in range(1, len(nodes_raw)):
            frm = nodes_raw[i - 1]
            to  = nodes_raw[i]

            if frm["type"] == "decision":
                # "Yes" → normal forward progression
                edges_raw.append({"from": frm["id"], "to": to["id"], "label": "Yes"})

               
                retry_id = next(
                    (
                        nodes_raw[j]["id"]
                        for j in range(i - 2, -1, -1)
                        if nodes_raw[j]["type"] == "process"
                    ),
                    nodes_raw[0]["id"],   # fall back to start if no process node found
                )
                edges_raw.append({"from": frm["id"], "to": retry_id, "label": "No"})
            else:
                edges_raw.append({"from": frm["id"], "to": to["id"], "label": ""})

        data = {
            "title":  f"{topic.title()} Flow" if topic else "Process Flowchart",
            "groups": [],
            "nodes":  nodes_raw,
            "edges":  edges_raw,
        }
        data = self._post_process_flowchart(data)
        return self._finalize(data)

    def _calculate_confidence_flowchart(
        self, nodes: List[Dict], edges: List[Dict]
    ) -> float:
        score      = 0.5
        node_count = len(nodes)
        if node_count >= 8:   score += 0.25
        elif node_count >= 5: score += 0.15
        elif node_count >= 3: score += 0.10

        edge_count = len(edges)
        if edge_count >= node_count - 1: score += 0.15
        if edge_count >= node_count:     score += 0.10

        decision_nodes = sum(1 for n in nodes if n.get("type") == "decision")
        if decision_nodes > 0:           score += 0.10

        connected: Set[str] = set()
        for e in edges:
            connected.add(e.get("from"))
            connected.add(e.get("to"))
        if max(0, node_count - len(connected)) == 0:
            score += 0.10

        return min(1.0, score)

    def _deduplicate_nodes(self, nodes: List[Dict]) -> List[Dict]:
        if len(nodes) <= 1:
            return nodes
        deduped = []
        for node in nodes:
            current = node.get("label", "").lower().strip()
            is_dup  = any(
                SemanticDeduplicator.semantic_similarity(current, e.get("label", "").lower().strip()) >= 0.72
                for e in deduped
            )
            if not is_dup and current:
                deduped.append(node)
        return deduped

    def _finalize(self, data: Dict) -> Dict:
        nodes = []
        for n in data.get("nodes", []):
            nid   = str(n.get("id", ""))
            ntype = str(n.get("type", "process")).lower().strip()
            if ntype not in VALID_TYPES:
                ntype = "process"
            label = str(n.get("label", "Step")).strip()
            if not label or label.startswith("<"):
                label = f"Step {nid}"
            nodes.append({
                "id":          nid,
                "label":       " ".join(label.split()[:8]),
                "type":        ntype,
                "description": " ".join(str(n.get("description", "")).split()[:12]),
            })

        if not nodes:
            return self._hardcoded_fallback()

        nodes = self._deduplicate_nodes(nodes)

        types_present = {n["type"] for n in nodes}
        if "start" not in types_present:
            nodes[0]["type"] = "start"
        if "end" not in types_present:
            nodes[-1]["type"] = "end"

        nmap = {n["id"]: n for n in nodes}

        valid_edges: List[Dict] = []
        seen_e: Set[Tuple[str, str]] = set()
        for e in data.get("edges", []):
            u, v = str(e.get("from", "")), str(e.get("to", ""))
            if u not in nmap or v not in nmap or u == v:
                continue
            key = (u, v)
            if key in seen_e:
                continue
            seen_e.add(key)
            valid_edges.append({"from": u, "to": v, "label": str(e.get("label", ""))})

        for n in nodes:
            if n["type"] == "decision":
                out = [e for e in valid_edges if e["from"] == n["id"]]
                has_yes = any(e["label"].lower() in ("yes", "y", "true") for e in out)
                has_no  = any(e["label"].lower() in ("no", "n", "false") for e in out)
                if out and not has_yes:
                    out[0]["label"] = "Yes"
                if len(out) > 1 and not has_no:
                    out[1]["label"] = "No"

        raw_groups  = data.get("groups", []) or []
        group_map:   Dict[str, str]  = {}
        groups_meta: Dict[str, Dict] = {}
        for i, g in enumerate(raw_groups):
            gid  = str(g.get("id", f"g{i}"))
            nids = [str(x) for x in g.get("node_ids", []) if str(x) in nmap]
            if not nids:
                continue
            col = GROUP_COLORS[i % len(GROUP_COLORS)]
            groups_meta[gid] = {
                "id": gid, "label": str(g.get("label", f"Phase {i+1}")),
                "node_ids": nids, **col,
            }
            for nid in nids:
                group_map[nid] = gid

        adj:   Dict[str, List[str]] = {n["id"]: [] for n in nodes}
        radj:  Dict[str, List[str]] = {n["id"]: [] for n in nodes}
        indeg: Dict[str, int]       = {n["id"]: 0  for n in nodes}
        for e in valid_edges:
            u, v = e["from"], e["to"]
            adj[u].append(v)
            radj[v].append(u)
            indeg[v] += 1

        level:    Dict[str, int] = {}
        start_id = next((n["id"] for n in nodes if n["type"] == "start"), nodes[0]["id"])
        end_id   = next((n["id"] for n in nodes if n["type"] == "end"), None)

        seeds = [n["id"] for n in nodes if indeg[n["id"]] == 0 and n["id"] != end_id]
        if not seeds:
            seeds = [start_id]

        queue   = deque(seeds)
        visited = set(seeds)
        for s in seeds:
            level[s] = 0

        while queue:
            cur = queue.popleft()
            for nxt in adj[cur]:
                if nxt == end_id:
                    continue
                new_lvl = level.get(cur, 0) + 1
                if nxt not in visited:
                    level[nxt] = new_lvl
                    visited.add(nxt)
                    queue.append(nxt)
                else:
                    level[nxt] = max(level[nxt], new_lvl)

        max_reached = max(level.values(), default=0)
        for n in nodes:
            if n["id"] not in level:
                parents   = radj[n["id"]]
                level[n["id"]] = (
                    max(level.get(p, 0) for p in parents) + 1
                    if parents else max_reached + 1
                )

        if end_id:
            level[end_id] = max(level.values(), default=0) + 1

        main_path: Set[str] = {start_id}
        if end_id:
            cur = end_id
            main_path.add(cur)
            for _ in range(len(nodes) + 5):
                parents = [
                    p for p in radj.get(cur, [])
                    if level.get(p, 0) < level.get(cur, 99)
                ]
                if not parents:
                    break
                cur = max(parents, key=lambda p: level.get(p, -1))
                main_path.add(cur)
                if cur == start_id:
                    break

        by_level: Dict[int, List[str]] = {}
        for nid in nmap:
            by_level.setdefault(level.get(nid, 0), []).append(nid)

        positions: Dict[str, Tuple[int, int]] = {}
        for lvl in sorted(by_level.keys()):
            ids        = by_level[lvl]
            y          = 90 + lvl * ROW_H
            main_ids   = [n for n in ids if n in main_path]
            branch_ids = [n for n in ids if n not in main_path]

            if len(main_ids) == 1:
                positions[main_ids[0]] = (MAIN_X, y)
            elif len(main_ids) > 1:
                total_w = (len(main_ids) - 1) * BRANCH_DX
                sx = MAIN_X - total_w // 2
                for i, nid in enumerate(main_ids):
                    positions[nid] = (sx + i * BRANCH_DX, y)

            placed: Dict[str, int] = {}
            for nid in branch_ids:
                parent = next(
                    (p for p in radj.get(nid, []) if p in positions), None
                )
                px     = positions[parent][0] if parent else MAIN_X
                count  = placed.get(parent or "_", 0)
                side   = 1 if count % 2 == 0 else -1
                offset = BRANCH_DX * (count // 2 + 1)
                positions[nid] = (px + side * offset, y)
                placed[parent or "_"] = count + 1

        for n in nodes:
            if n["id"] not in positions:
                positions[n["id"]] = (MAIN_X, 90 + level.get(n["id"], 0) * ROW_H)

        finalized_groups = []
        for gid, gm in groups_meta.items():
            mids = [n for n in gm["node_ids"] if n in positions]
            if not mids:
                continue
            xs = [positions[n][0] for n in mids]
            ys = [positions[n][1] for n in mids]
            finalized_groups.append({
                **gm,
                "x": min(xs) - NODE_W // 2 - GROUP_PAD,
                "y": min(ys) - NODE_H // 2 - GROUP_PAD - 24,
                "w": max(xs) - min(xs) + NODE_W + GROUP_PAD * 2,
                "h": max(ys) - min(ys) + NODE_H + GROUP_PAD * 2 + 24,
            })

        result_nodes = []
        for n in nodes:
            nid      = n["id"]
            ntype    = n["type"]
            in_group = nid in group_map
            style    = (NODE_STYLES_GROUPED if in_group else NODE_STYLES).get(
                ntype, NODE_STYLES["process"]
            )
            x, y = positions.get(nid, (MAIN_X, 90))
            result_nodes.append({
                **n,
                "shape":  NODE_SHAPES.get(ntype, "rect"),
                "x": x, "y": y,
                "fill":   style["fill"],  "stroke": style["stroke"],
                "text":   style["text"],  "top":    style["stroke"],
                "bot":    style["text"],  "group":  group_map.get(nid),
            })

        all_xs   = [positions[n["id"]][0] for n in nodes]
        canvas_w = max(1100, max(all_xs) + NODE_W // 2 + 180)
        canvas_h = 120 + (max(level.values(), default=0) + 2) * ROW_H

        return {
            "visualization_type": "flowchart",
            "title":      data.get("title", "Process Flowchart"),
            "nodes":      result_nodes,
            "edges":      valid_edges,
            "groups":     finalized_groups,
            "canvas_w":   canvas_w,
            "canvas_h":   canvas_h,
            "success":    True,
            "confidence": round(
                self._calculate_confidence_flowchart(nodes, valid_edges), 2
            ),
        }


    @staticmethod
    def _parse_json(response) -> Optional[Dict]:
        if isinstance(response, dict):
            return response

        text = str(response or "")
        m    = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
        raw  = m.group(1) if m else None

        if not raw:
            s, e = text.find('{'), text.rfind('}')
            if s == -1 or e <= s:
                return None
            raw = text[s:e + 1]

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        fixed = raw
        fixed = re.sub(r',\s*([\]}])',  r'\1',   fixed)
        fixed = re.sub(r"'([^']*)'",    r'"\1"', fixed)
        fixed = re.sub(r'//[^\n]*',     '',      fixed)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            pass

        fixed2 = re.sub(
            r'(?<!["\w])(\b[a-zA-Z_]\w*\b)(?!\s*["\w])\s*:', r'"\1":', fixed
        )
        try:
            return json.loads(fixed2)
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _looks_truncated(text: str) -> bool:
        if not text:
            return True
        clean = re.sub(r"```(?:json)?|```", "", text).strip()
        if "{" not in clean or "}" not in clean:
            return True
        if clean.count("{") != clean.count("}"):
            return True
        if clean.count("[") != clean.count("]"):
            return True
        tail = re.sub(r"\s+$", "", clean)
        return not tail or tail[-1] not in ("}", "]")

    def _hardcoded_fallback(self) -> Dict:
        def sty(t, grouped=False):
            st = (NODE_STYLES_GROUPED if grouped else NODE_STYLES).get(
                t, NODE_STYLES["process"]
            )
            return {
                "fill": st["fill"], "stroke": st["stroke"], "text": st["text"],
                "top":  st["stroke"], "bot": st["text"],
                "shape": NODE_SHAPES.get(t, "rect"),
            }

        nodes = [
            {"id": "1", "label": "Start",        "type": "start",    "description": "Process begins",   "x": MAIN_X,           "y": 90,           "group": None, **sty("start")},
            {"id": "2", "label": "Collect Input", "type": "process",  "description": "Gather data",      "x": MAIN_X,           "y": 90 + ROW_H,   "group": "g1", **sty("process", True)},
            {"id": "3", "label": "Input Valid?",  "type": "decision", "description": "Check validity",   "x": MAIN_X,           "y": 90 + ROW_H*2, "group": "g1", **sty("decision", True)},
            {"id": "4", "label": "Handle Error",  "type": "process",  "description": "Log error",        "x": MAIN_X+BRANCH_DX, "y": 90 + ROW_H*2, "group": "g1", **sty("process", True)},
            {"id": "5", "label": "Process Data",  "type": "process",  "description": "Core processing",  "x": MAIN_X,           "y": 90 + ROW_H*3, "group": "g2", **sty("process", True)},
            {"id": "6", "label": "Store Result",  "type": "data",     "description": "Save to database", "x": MAIN_X,           "y": 90 + ROW_H*4, "group": "g2", **sty("data", True)},
            {"id": "7", "label": "End",           "type": "end",      "description": "Process complete", "x": MAIN_X,           "y": 90 + ROW_H*5, "group": None, **sty("end")},
        ]
        edges = [
            {"from": "1", "to": "2", "label": ""},
            {"from": "2", "to": "3", "label": ""},
            {"from": "3", "to": "5", "label": "Yes"},
            {"from": "3", "to": "2", "label": "No"},    # FIX 5 applied here too
            {"from": "4", "to": "2", "label": "Retry"},
            {"from": "5", "to": "6", "label": ""},
            {"from": "6", "to": "7", "label": ""},
        ]
        groups = [
            {
                "id": "g1", "label": "Validation",
                "node_ids": ["2", "3", "4"],
                "x": MAIN_X - NODE_W//2 - GROUP_PAD,
                "y": 90 + ROW_H - NODE_H//2 - GROUP_PAD - 24,
                "w": NODE_W + BRANCH_DX + GROUP_PAD*2,
                "h": ROW_H*2 + NODE_H + GROUP_PAD*2 + 24,
                "fill": "#F0F9FF", "stroke": "#0EA5E9", "label_bg": "#0EA5E9",
            },
            {
                "id": "g2", "label": "Processing",
                "node_ids": ["5", "6"],
                "x": MAIN_X - NODE_W//2 - GROUP_PAD,
                "y": 90 + ROW_H*3 - NODE_H//2 - GROUP_PAD - 24,
                "w": NODE_W + GROUP_PAD*2,
                "h": ROW_H + NODE_H + GROUP_PAD*2 + 24,
                "fill": "#F0FDF4", "stroke": "#22C55E", "label_bg": "#22C55E",
            },
        ]
        return {
            "visualization_type": "flowchart",
            "title":    "Document Process Flow",
            "nodes":    nodes,
            "edges":    edges,
            "groups":   groups,
            "canvas_w": MAIN_X * 2 + 200,
            "canvas_h": 90 + ROW_H * 7,
            "success":  True,
        }