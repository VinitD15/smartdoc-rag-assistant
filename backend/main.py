import sys
import os
import re
import time
import uuid
import json
import asyncio
import traceback
import requests
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional, Dict, List, Any
from urllib.parse import quote

# ── Environment ────
BACKEND_DIR = Path(__file__).parent.absolute()
PROJECT_ROOT = BACKEND_DIR.parent

from dotenv import load_dotenv
load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=True)
load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=True)

_gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
_google_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
_active_source = "GEMINI_API_KEY" if _gemini_key else ("GOOGLE_API_KEY" if _google_key else "none")
_active_key = _gemini_key or _google_key
_masked_key = (
    f"{_active_key[:8]}...{_active_key[-4:]}" if len(_active_key) > 12 else ("<set>" if _active_key else "<missing>")
)
print(f"GEMINI_KEY_SOURCE: {_active_source} ({_masked_key})")
print("USE_GEMINI:", os.getenv("USE_GEMINI"))

os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = "300"


# ── FastAPI ─────
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Query
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

# ── Core ──────────
from core.config import Config, PROMPTS
from core.database import db

# ── Processors ────
from processors.pdf_processor   import PDFProcessor
from processors.excel_processor import ExcelProcessor
from processors.word_processor  import WordProcessor
from processors.ppt_processor   import PPTProcessor
from processors.image_processor import ImageProcessor
from processors.video_processor import VideoProcessor
from processors.text_processor  import TextProcessor

# ── Services ────
from services.embedding_service        import EmbeddingService
from services.vector_store             import VectorStore
from services.llm_service              import LLMService
from services.memory_service           import MemoryService
from services.image_service            import ImageService
from services.web_image_search_service import WebImageSearchService
from services.analytics_service        import AnalyticsService

# ── Features ────
from features.qa_engine            import QAEngine, extract_image_context
from features.summary_engine       import SummaryEngine
from features.ppt_generator        import PPTGenerator
from features.flowchart_generator  import FlowchartGenerator
from features.mindmap_generator    import MindMapGenerator
from features.graph_generator      import GraphGenerator
from features.timeline_generator   import TimelineGenerator
from features.comparison_generator import ComparisonGenerator
from features.podcast_generator    import PodcastGenerator
from features.image_generator      import ImageGenerator
from features.prompt_generator     import PromptGenerator
from features.image_generator_v2   import ImageGeneratorV2
from features.visual_analytics_generator import VisualAnalyticsGenerator
from routes.visual_analytics_routes import router as visual_router

# ── Podcast topic parser (used in endpoint) ───────────────────────────────────
from features.podcast_script_generator import _parse_topic_keywords


# ── Static dirs ───────────────────────────────────────────────────────────────

def _ensure_static_dirs():
    for d in [
        Path("static"),
        Path("static") / "audio",
        Path("static") / "images",
        Path("static") / "doc-images",
    ]:
        d.mkdir(parents=True, exist_ok=True)

_ensure_static_dirs()


# ── Base URL ──────────────────────────────────────────────────────────────────

_API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")


def _abs_url(relative_path: str) -> str:
    return f"{_API_BASE_URL}{relative_path}"


# ── Intent detection  (used by /chat) ─────────────────────────────────────────

_DIAGRAM_TRIGGERS = [
    "flowchart", "flow chart", "flow diagram",
    "mindmap", "mind map", "concept map",
    "er diagram", "uml", "class diagram", "sequence diagram",
    "network diagram", "system diagram", "architecture diagram",
    "process flow", "workflow", "timeline", "comparison chart",
    "bar chart", "pie chart", "line chart", "scatter plot",
    "visualize", "visualise",
    "create chart", "make chart", "generate chart", "draw chart",
    "create diagram", "make diagram", "generate diagram", "draw diagram",
    "create flowchart", "make flowchart", "generate flowchart", "draw flowchart",
    "show graph", "create graph", "make graph", "generate graph",
]

_IMAGE_VERBS = [
    "generate", "create", "make", "draw", "produce",
    "design", "render", "illustrate", "depict", "paint",
]
_IMAGE_NOUNS = [
    "image", "picture", "photo", "illustration",
    "poster", "banner", "artwork", "painting", "portrait",
]

_QA_SIGNALS = {
    "summarize", "summarise", "summary", "explain", "describe", "tell me",
    "what is", "what are", "how does", "how do", "why is", "why does",
    "list", "translate", "anuvad", "translation", "compare", "difference",
    "find", "search", "show me the", "what does", "define", "meaning",
    "according to", "from the document", "in the document", "in this document",
    "mention", "mentioned", "does it", "is there", "are there",
}

# ✨ NEW: Map keywords to visualization types (handles synonyms)
_VIZ_TYPE_KEYWORDS = {
    "flowchart": ["flowchart", "flow chart", "workflow", "process", "steps", "procedure"],
    "comparison": ["comparison", "compare", "vs", "versus", "difference"],
    "mindmap": ["mindmap", "mind map", "concept map", "topics", "breakdown"],
    "timeline": ["timeline", "chronological", "history", "events", "when"],
    "dashboard": ["dashboard", "metrics", "analytics", "kpi", "stats"],
    "graph": ["graph", "network", "relationship", "connection"],
}


def _detect_visualization_type(query: str) -> str:
    """Detect visualization type from query keywords (includes synonyms)"""
    q = query.lower()
    for viz_type, keywords in _VIZ_TYPE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in q:
                return viz_type
    return None


def _detect_intent(query: str) -> str:
    """
    Advanced intent detection that catches typos in generation verbs and routes
    image creation even in doc mode.
    """
    q = query.lower().strip()

    image_keywords = ["image", "diagram", "chart", "figure", "visualize", "picture", "illustration"]
    gen_pattern = r"\b(generate|generata|create|creata|build|biuld|draw|make|visualize)\b"

    # Image generation (with typo tolerance)
    if re.search(gen_pattern, q) and any(kw in q for kw in image_keywords):
        return "image"

    # Diagram/visualization triggers
    if any(t in q for t in _DIAGRAM_TRIGGERS):
        return "diagram"

    analytical_verbs = [
        "summarize", "summarise", "timeline", "compare", "podcast",
        "podcast script", "ppt", "powerpoint", "flowchart", "mind map",
        "analyze metrics", "data metrics", "generate ppt"
    ]
    gen_verb = ["generate", "generata", "create", "make"]
    for verb in analytical_verbs:
        if verb in q and any(gv in q for gv in gen_verb):
            return verb.lower().replace(" ", "_")

    if q.startswith(("summarize", "timeline", "compare")):
        return q.split()[0] + "_generation"

    # Default
    return "qa"


def _extract_style(query: str) -> str:
    q = query.lower()
    if "realistic" in q or "photo"   in q: return "realistic"
    if "anime"     in q or "cartoon" in q: return "anime"
    if "cinematic" in q or "film"    in q: return "cinematic"
    return "digital-art"


# ✨ NEW: Generate image from analytics visualization (JSON→Image)
async def _generate_image_from_analytics(
    viz_type: str,
    viz_data: Dict[str, Any],
    doc_text: str,
    user_query: str,
) -> Dict[str, Any]:
    """
    Convert analytics JSON visualization to beautiful AI image.
    
    Flow:
    1. Serialize visualization data to human-readable text
    2. Use PromptGenerator to create optimized image prompt
    3. Generate image using ImageService
    4. Return {image_url, prompt, provider}
    """
    try:
        # Step 1: Extract text from visualization data
        if viz_type == "flowchart" and viz_data.get("nodes"):
            nodes_text = ", ".join([n.get("label", f"Step {i}") for i, n in enumerate(viz_data["nodes"][:8])])
            doc_excerpt = f"Process: {nodes_text}"
        elif viz_type == "comparison" and viz_data.get("comparison_data"):
            items = viz_data["comparison_data"].get("items", [])
            items_text = ", ".join([str(i) for i in items[:5]])
            doc_excerpt = f"Comparing: {items_text}"
        elif viz_type == "mindmap" and viz_data.get("topics"):
            topics_text = ", ".join(viz_data["topics"][:6])
            doc_excerpt = f"Topics: {topics_text}"
        elif viz_type == "timeline" and viz_data.get("events"):
            events_text = ", ".join([e.get("name", f"Event {i}") for i, e in enumerate(viz_data["events"][:6])])
            doc_excerpt = f"Timeline: {events_text}"
        elif viz_type == "dashboard" and viz_data.get("metrics"):
            metrics_text = ", ".join([m.get("label", f"Metric {i}") for i, m in enumerate(viz_data["metrics"][:5])])
            doc_excerpt = f"Metrics: {metrics_text}"
        elif viz_type == "graph" and viz_data.get("nodes"):
            nodes_text = ", ".join([n.get("name", f"Node {i}") for i, n in enumerate(viz_data["nodes"][:8])])
            doc_excerpt = f"Nodes: {nodes_text}"
        else:
            doc_excerpt = doc_text[:500]
        
        print(f"      📊 Converting {viz_type} to image prompt: {doc_excerpt[:60]}...")
        
        # Step 2: Generate optimized prompt using PromptGenerator
        prompt_config = await state.prompt_generator.generate_visual_prompt(
            visualization_type=viz_type,
            document_content=doc_excerpt + " " + doc_text[:1500],
            analytics_data=viz_data,
            user_query=user_query,
            style="digital-art"
        )
        
        # Step 3: Enhance prompt
        enhanced_prompt = await state.prompt_generator.enhance_prompt_quality(
            prompt_config["prompt"],
            quality_level="high"
        )
        
        print(f"      🎨 Generating {viz_type} image: {enhanced_prompt[:60]}...")
        
        # Step 4: Generate image
        result = await state.image_service.generate_image(
            prompt=enhanced_prompt,
            style="digital-art"
        )
        
        if result.get("success"):
            image_url = result.get("images", [{}])[0].get("url") if result.get("images") else result.get("url")
            print(f"      ✅ {viz_type} image generated via {result.get('provider', 'unknown')}")
            return {
                "success": True,
                "image_url": image_url,
                "optimized_prompt": enhanced_prompt,
                "provider": result.get("provider", "unknown"),
            }
        else:
            print(f"      ⚠️  Image generation failed: {result.get('error', 'unknown')}")
            return {"success": False, "error": result.get("error", "Image generation failed")}
            
    except Exception as e:
        print(f"      ❌ Image generation error: {str(e)}")
        return {"success": False, "error": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
# POLLINATIONS.AI & IMAGE PROMPTS
# ═══════════════════════════════════════════════════════════════════════════════

_STYLE_PROMPTS_FIXED = {
    "realistic":   "photorealistic, 8k uhd, DSLR, natural lighting, highly detailed, sharp",
    "anime":       "anime style, cel shaded, vibrant colors, studio ghibli, detailed linework",
    "digital-art": "digital art, concept art, vivid colors, trending on artstation, sharp details",
    "cinematic":   "cinematic photography, anamorphic lens, film grain, dramatic lighting, movie still",
    "watercolor":  "watercolor painting, soft edges, flowing colors, artistic, impressionist",
    "sketch":      "pencil sketch, hand drawn, detailed line art, monochrome, artistic",
    "oil-painting":"oil painting, textured brushstrokes, classical art, rich colors, museum quality",
}

_STYLE_NEGATIVE = {
    "realistic":   "cartoon, anime, painting, drawing, blur, low quality, watermark",
    "anime":       "realistic, photo, 3d render, low quality, bad anatomy, watermark",
    "digital-art": "photo, realistic, blurry, amateur, low resolution, watermark",
    "cinematic":   "cartoon, anime, oversaturated, low quality, amateur, watermark",
}

_META_VERBS = {
    "generate", "create", "make", "draw", "produce", "design", "render",
    "illustrate", "depict", "paint", "show", "display", "visualize",
    "give me", "give", "an image", "a picture", "a photo", "an illustration",
    "image of", "picture of", "photo of",
}


def _clean_query_for_prompt(query: str) -> str:
    """
    Strip meta-instruction verbs so the image model gets a clean subject.
    """
    q = query.strip()
    q = re.sub(
        r'(?i)^(generate|create|make|draw|produce|design|render|illustrate|depict|paint|show|display|visualize|give me)\s+',
        '', q
    )
    q = re.sub(
        r'(?i)^(an?\s+)?(image|picture|photo|illustration|artwork|visual|diagram|chart)\s+(of\s+)?',
        '', q
    )
    q = re.sub(r'(?i)^(me\s+)?(an?\s+)?(image|picture|photo|illustration)\s+(of\s+)?', '', q)
    
    return q.strip() or query.strip()


def _extract_relevant_doc_snippet(query: str, doc_context: str, max_chars: int = 100) -> str:
    """
    Extract ONLY the most query-relevant sentence from doc_context.
    Returns empty string if nothing relevant found.
    """
    if not doc_context or not query:
        return ""

    query_words = set(re.findall(r'\b\w{4,}\b', query.lower()))
    if not query_words:
        return ""

    sentences = re.split(r'[.!?]\s+', doc_context)
    best_sentence = ""
    best_score = 0

    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) < 20:
            continue
        lower = sentence.lower()
        score = sum(1 for w in query_words if w in lower)
        if score >= 2 and score > best_score:
            best_score = score
            best_sentence = sentence

    if best_sentence:
        return best_sentence[:max_chars].rstrip(',;:')
    return ""


def _build_image_prompt_fixed(user_query: str, style: str, doc_context: str = "") -> str:
    visual_subject = _clean_query_for_prompt(user_query)
    content_words = re.findall(r'\b\w{4,}\b', visual_subject.lower())
    is_vague = len(content_words) < 4

    enrichment = ""
    if is_vague and doc_context:
        enrichment = _extract_relevant_doc_snippet(visual_subject, doc_context, max_chars=80)

    style_suffix = _STYLE_PROMPTS_FIXED.get(style, _STYLE_PROMPTS_FIXED["digital-art"])

    if enrichment:
        prompt = f"{visual_subject}, {enrichment}, {style_suffix}"
    else:
        prompt = f"{visual_subject}, {style_suffix}"

    return prompt

# Alias for backwards compatibility with other endpoints (like /generate_image)
_build_image_prompt = _build_image_prompt_fixed


def _pollinations_once(full_prompt: str, style: str) -> dict:
    images_dir = Path("static") / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    negative       = _STYLE_NEGATIVE.get(style, "")
    encoded_prompt = quote(full_prompt, safe="")
    seed           = int(time.time() * 1000) % 99999

    params = {
        "model":   "flux",
        "width":   1024,
        "height":  1024,
        "seed":    seed,
        "nologo":  "true",
        "enhance": "true",
        "safe":    "false",
    }
    if negative:
        params["negative"] = negative

    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}"

    try:
        resp = requests.get(url, params=params, timeout=90, stream=True)

        if resp.status_code != 200:
            return {
                "success":          False, "url": None,
                "optimized_prompt": full_prompt,
                "status_code":      resp.status_code,
                "error":            f"Pollinations HTTP {resp.status_code}",
            }

        content_type = resp.headers.get("content-type", "")
        if "image" not in content_type:
            return {
                "success":          False, "url": None,
                "optimized_prompt": full_prompt,
                "error":            f"Expected image, got {content_type}",
            }

        filename  = f"img_{uuid.uuid4().hex[:12]}.jpg"
        save_path = images_dir / filename

        with open(save_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        file_size = save_path.stat().st_size
        if file_size < 2000:
            save_path.unlink(missing_ok=True)
            return {
                "success":          False, "url": None,
                "optimized_prompt": full_prompt,
                "error":            f"Pollinations returned empty image ({file_size}B)",
            }

        image_url = _abs_url(f"/static/images/{filename}")
        print(f"   OK Pollinations saved {file_size // 1024}KB -> {image_url}")
        return {
            "success":          True,
            "url":              image_url,
            "optimized_prompt": full_prompt,
            "error":            None,
        }

    except requests.Timeout:
        return {"success": False, "url": None, "optimized_prompt": full_prompt,
                "error": "Pollinations timed out (90s)"}
    except Exception as e:
        return {"success": False, "url": None, "optimized_prompt": full_prompt, "error": str(e)}


def _pollinations_generate(full_prompt: str, style: str = "realistic") -> dict:
    last_error = "Unknown error"

    for attempt in range(1, 4):
        if attempt > 1:
            wait = 2 ** (attempt - 1)
            print(f"   Pollinations retry {attempt}/3 in {wait}s...")
            time.sleep(wait)

        print(f"   Pollinations.ai -> {full_prompt[:70]}...")
        result = _pollinations_once(full_prompt, style)

        if result["success"]:
            return result

        last_error  = result["error"]
        status_code = result.get("status_code", 0)

        if isinstance(status_code, int) and 400 <= status_code < 500 and status_code != 429:
            print(f"   Pollinations {status_code} -- not retrying")
            break

        print(f"   Attempt {attempt} failed: {last_error}")

    return {
        "success":          False,
        "url":              None,
        "optimized_prompt": full_prompt,
        "error":            last_error,
    }


# ── Retrieval helpers ─────────────────────────────────────────────────────────

def _score_chunk_bm25(query_tokens: set, chunk_text: str) -> float:
    if not query_tokens: return 0.0
    text_lower = chunk_text.lower()
    hits = sum(1 for t in query_tokens if t in text_lower)
    return hits / len(query_tokens)


def _score_exact_match(query: str, chunk_text: str) -> float:
    score       = 0.0
    text_lower  = chunk_text.lower()
    query_lower = query.lower()
    numbers = re.findall(r'\d+\.?\d*\.?\d*%?', query)
    for num in numbers:
        if num in chunk_text: score += 0.5
    if re.search(r'table\s*[\d\.]+', query_lower) and re.search(r'table\s*[\d\.]+', text_lower): score += 0.8
    if re.search(r'fig(?:ure)?\s*[\d\.]+', query_lower) and re.search(r'fig(?:ure)?\s*[\d\.]+', text_lower): score += 0.8
    if any(kw in query_lower for kw in ("table","accuracy","result","score","%","performance")):
        if "|" in chunk_text and "[page" in text_lower: score += 0.6
    query_words = query_lower.split()
    for i in range(len(query_words) - 2):
        phrase = " ".join(query_words[i:i+3])
        if phrase in text_lower: score += 0.3
    return score


def _get_best_chunks(query, doc_id, embedding_service, vector_store, all_chunks, top_k=6):
    try:
        q_emb       = embedding_service.create_single_embedding(query)
        vector_hits = vector_store.search(doc_id, q_emb, top_k=25)
        if not vector_hits:
            return all_chunks[:top_k]
        query_tokens = {w for w in query.lower().split() if len(w) > 2}
        scored = []
        for chunk in vector_hits:
            text        = chunk.get("text", "")
            vec_score   = 1.0 - chunk.get("distance", 0.5)
            bm25_score  = _score_chunk_bm25(query_tokens, text)
            exact_score = _score_exact_match(query, text)
            combined    = (0.50 * vec_score + 0.25 * bm25_score + 0.25 * exact_score)
            scored.append((combined, chunk))
        scored.sort(key=lambda x: x[0], reverse=True)
        best = [c for _, c in scored[:top_k]]
        best.sort(key=lambda c: (c.get("page_number", 0), c.get("chunk_index", 0)))
        return best
    except Exception:
        return all_chunks[:top_k]


def _create_overlapping_chunks(raw_chunks):
    if not raw_chunks: return []
    avg_len = sum(len(c.get("text","")) for c in raw_chunks) / len(raw_chunks)
    if avg_len < 300: return raw_chunks
    OVERLAP_CHARS = 200
    result = []
    for i, chunk in enumerate(raw_chunks):
        text = chunk.get("text","").strip()
        if not text: continue
        if chunk.get("chunk_type") == "table":
            result.append({**chunk, "chunk_index": i}); continue
        if i > 0:
            prev = raw_chunks[i-1]
            if prev.get("chunk_type") != "table":
                prev_text = prev.get("text","")
                if prev_text:
                    overlap_prefix = prev_text[-OVERLAP_CHARS:].strip()
                    if not text.startswith(overlap_prefix[:50]):
                        text = overlap_prefix + " " + text
        result.append({**chunk, "text": text, "chunk_index": i})
    return result


def _normalise_images(raw) -> List[Dict]:
    if isinstance(raw, dict):
        items = raw.get("images") or raw.get("gallery") or raw.get("urls") or []
    else:
        items = raw or []
    result = []
    for item in items:
        if isinstance(item, str):
            result.append({"url": item, "provider": "unknown"})
        elif isinstance(item, dict) and item.get("url"):
            result.append({"url": item["url"], "provider": item.get("provider","unknown")})
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# APP STATE
# ═══════════════════════════════════════════════════════════════════════════════

class AppState:
    def __init__(self):
        self.pdf_processor    = None
        self.excel_processor  = None
        self.word_processor   = None
        self.ppt_processor    = None
        self.image_processor  = None
        self.video_processor  = None
        self.text_processor   = None

        self.embedding_service = None
        self.vector_store      = None
        self.llm_service       = None
        self.memory_service    = None
        self.image_service     = None
        self.web_image_search  = None
        self.analytics_service = None

        self.qa_engine            = None
        self.summary_engine       = None
        self.ppt_generator        = None
        self.flowchart_generator  = None
        self.mindmap_generator    = None
        self.graph_generator      = None
        self.timeline_generator   = None
        self.comparison_generator = None
        self.podcast_generator    = None
        self.image_generator      = None
        self.prompt_generator     = None
        self.image_generator_v2   = None
        self.visual_analytics_gen = None

        self._current_session: Dict = {}

    @property
    def current_session(self) -> Dict:
        return dict(self._current_session)

    def set_session(self, key: str, value: Any):
        self._current_session[key] = value

    def initialize(self):
        print("\n" + "="*70)
        print("INITIALIZING SMART DOCUMENT AI v3.6")
        print("="*70)
        try:
            print("\nServices...")
            self.embedding_service = EmbeddingService()
            self.vector_store      = VectorStore()
            self.llm_service       = LLMService()
            self.memory_service    = MemoryService()
            self.image_service     = ImageService()
            self.web_image_search  = WebImageSearchService()
            self.analytics_service = AnalyticsService(
                vector_store=self.vector_store,
                embedding_service=self.embedding_service,
            )

            print("\nProcessors...")
            self.pdf_processor   = PDFProcessor()
            self.excel_processor = ExcelProcessor()
            self.word_processor  = WordProcessor()
            self.ppt_processor   = PPTProcessor()
            self.image_processor = ImageProcessor(self.llm_service)
            self.video_processor = VideoProcessor(self.llm_service)
            self.text_processor  = TextProcessor()

            print("\nFeatures...")
            self.image_generator = ImageGenerator(
                self.llm_service,
                self.image_service,
                web_image_search_service=self.web_image_search,
            )
            self.qa_engine = QAEngine(
                self.llm_service,
                self.vector_store,
                image_generator=self.image_generator,
            )
            self.summary_engine = SummaryEngine(
                self.llm_service,
                image_generator=self.image_generator,
            )
            self.ppt_generator = PPTGenerator(
                self.llm_service,
                image_generator=self.image_generator,
            )
            self.flowchart_generator  = FlowchartGenerator(self.llm_service)
            self.mindmap_generator    = MindMapGenerator(self.llm_service)
            self.graph_generator      = GraphGenerator(self.llm_service)
            self.timeline_generator   = TimelineGenerator(self.llm_service)
            self.comparison_generator = ComparisonGenerator(self.llm_service)
            self.podcast_generator    = PodcastGenerator(self.llm_service)
            
            # ✨ NEW: Visual Analytics Generators
            self.prompt_generator     = PromptGenerator(self.llm_service)
            self.image_generator_v2   = ImageGeneratorV2(
                self.llm_service,
                self.prompt_generator,
                self.image_service
            )
            self.visual_analytics_gen = VisualAnalyticsGenerator(
                self.llm_service,
                self.image_service
            )

            print("\n" + "="*70)
            print("ALL SERVICES READY")
            print("="*70 + "\n")

        except Exception as e:
            print(f"\nINIT FAILED: {e}")
            traceback.print_exc()
            sys.exit(1)


state = AppState()


class SessionStore:
    """Lightweight in-memory session→document mapping (per-user scoping)."""

    def __init__(self):
        self._sessions: Dict[str, str] = {}

    def set(self, session_id: Optional[str], document_id: str):
        if session_id:
            self._sessions[session_id] = document_id

    def get(self, session_id: Optional[str]) -> Optional[str]:
        return self._sessions.get(session_id) if session_id else None

    def clear(self, session_id: Optional[str]):
        if session_id and session_id in self._sessions:
            self._sessions.pop(session_id, None)


session_store = SessionStore()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _resolve_document_id(provided_id: Optional[str], session_id: Optional[str] = None) -> str:
    """Return a valid document_id, preferring session-scoped mapping over global state."""
    doc_id = provided_id or session_store.get(session_id) or state.current_session.get("document_id")
    if not doc_id:
        raise HTTPException(400, "No document loaded. Please upload a file first.")

    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found. Please re-upload the file.")

    # Prevent use while still processing
    if doc.get("status") == "processing":
        raise HTTPException(409, "Document is still processing. Please retry in a moment.")

    # Remember active doc for session + global fallback
    session_store.set(session_id, doc_id)
    state.set_session("document_id", doc_id)
    return doc_id


# ═══════════════════════════════════════════════════════════════════════════════
# LIFESPAN
# ═══════════════════════════════════════════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    state.initialize()
    yield
    print("\nShutting down gracefully...")


# ═══════════════════════════════════════════════════════════════════════════════
# APP
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(
    title       = "Smart Document AI",
    description = "Advanced document processing with AI",
    version     = "3.6.0",
    lifespan    = lifespan,
)

app.mount("/static", StaticFiles(directory="static"), name="static")

# Expose visual analytics endpoints (comparison/flowchart/mindmap/etc.)
app.include_router(visual_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = Config.CORS_ORIGINS,
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)


# ═══════════════════════════════════════════════════════════════════════════════
# PROCESSOR MAP
# ═══════════════════════════════════════════════════════════════════════════════

_PROCESSOR_MAP = {
    'pdf':  lambda: state.pdf_processor,
    'xlsx': lambda: state.excel_processor,
    'xls':  lambda: state.excel_processor,
    'csv':  lambda: state.excel_processor,
    'docx': lambda: state.word_processor,
    'doc':  lambda: state.word_processor,
    'pptx': lambda: state.ppt_processor,
    'ppt':  lambda: state.ppt_processor,
    'jpg':  lambda: state.image_processor,
    'jpeg': lambda: state.image_processor,
    'png':  lambda: state.image_processor,
    'gif':  lambda: state.image_processor,
    'bmp':  lambda: state.image_processor,
    'tiff': lambda: state.image_processor,
    'mp4':  lambda: state.video_processor,
    'avi':  lambda: state.video_processor,
    'mov':  lambda: state.video_processor,
    'mkv':  lambda: state.video_processor,
    'txt':  lambda: state.text_processor,
    'md':   lambda: state.text_processor,
    'log':  lambda: state.text_processor,
}


def get_processor(file_type: str):
    factory = _PROCESSOR_MAP.get(file_type)
    return factory() if factory else None


# ═══════════════════════════════════════════════════════════════════════════════
# BACKGROUND: DOCUMENT PROCESSING
# ═══════════════════════════════════════════════════════════════════════════════

async def _process_document(doc_id: str, filepath: str, file_type: str):
    t0 = time.time()
    try:
        print(f"\n{'='*70}\nPROCESSING: {doc_id}\n{'='*70}")
        db.update_document_status(doc_id, "processing")

        processor = get_processor(file_type)
        if not processor:
            raise ValueError(f"No processor for '{file_type}'")

        result = processor.process(filepath)
        if "error" in result:
            raise Exception(result["error"])

        raw_chunks = result.get("chunks", [])
        chunks     = _create_overlapping_chunks(raw_chunks)

        if chunks:
            table_count = sum(1 for c in chunks if c.get("chunk_type") == "table")
            print(f"   Saving {len(chunks)} chunks  (tables: {table_count}) ...")
            db.add_chunks_batch(doc_id, chunks)

            print(f"   Embedding {len(chunks)} chunks...")
            texts = [c["text"] for c in chunks]
            try:
                embeddings = state.embedding_service.create_embeddings(texts)
                added = state.vector_store.add_document(doc_id, chunks, embeddings)
                if not added:
                    raise RuntimeError("Vector store rejected embeddings")
            except Exception as embed_err:
                print(f"   ❌ Embedding failed: {embed_err}")
                raise

        if result.get("text"):
            state.memory_service.add_document_summary(doc_id, result["text"][:2000])

        elapsed = time.time() - t0
        db.update_document_status(
            doc_id, "completed",
            chunks_count    = len(chunks),
            pages_count     = result.get("pages", result.get("metadata", {}).get("slide_count", 0)),
            processing_time = elapsed,
        )
        print(f"\nDONE: {doc_id}  ({elapsed:.1f}s, {len(chunks)} chunks)\n")

    except Exception as e:
        print(f"\nFAILED: {doc_id} -- {e}\n")
        traceback.print_exc()
        db.update_document_status(doc_id, "failed", error=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# REQUEST MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class ChatRequest(BaseModel):
    query:       str
    document_id: Optional[str] = None
    session_id:  Optional[str] = None
    strict_mode: Optional[bool] = True
    free_mode:   bool = False


class ChatImagesRequest(BaseModel):
    question:    str
    answer_text: str
    document_id: Optional[str] = None
    session_id:  Optional[str] = None


class AnalyticsRequest(BaseModel):
    query:              Optional[str] = None
    document_id:        Optional[str] = None
    visualization_type: Optional[str] = None
    mode:               str = "visualize"  # ✨ NEW: "visualize" (JSON) or "image_gen" (AI image)
    session_id:         Optional[str] = None


class AnalyzeDocumentRequest(BaseModel):
    document_id: Optional[str] = None
    session_id:  Optional[str] = None


class SummaryRequest(BaseModel):
    document_id:  Optional[str] = None
    summary_type: str = "full"
    length_pages: int = 3
    topic:        Optional[str] = None
    session_id:   Optional[str] = None


class PPTRequest(BaseModel):
    document_id: Optional[str] = None
    num_slides:  int = 6
    image_mode:  str = "web"
    topic:       Optional[str] = None
    session_id:  Optional[str] = None


# ── CHANGE 1: Added voice_pair field ─────────────────────────────────────────
class PodcastGenerateRequest(BaseModel):
    document_id:      str
    duration_minutes: int = 5
    style:            str = "conversational"
    voice_type:       str = "default"
    voice_pair:       str = "american"        # ← NEW
    topic:            Optional[str] = None


class ImageGenerateRequest(BaseModel):
    prompt:      str
    document_id: Optional[str] = None
    style:       str = "realistic"
    use_case:    str = "general"
    mode:        str = "generate"


class SlideImagesRequest(BaseModel):
    document_id: str
    num_images:  int = 5


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/")
async def root():
    return {
        "status":   "running",
        "version":  "3.6.0",
        "system":   "Smart Document AI",
        "models":   Config.MODELS,
        "features": [
            "chat", "chat_images", "summary", "analytics",
            "podcast", "image_generation", "web_image_search", "document_images",
            "free_mode_toggle", "topic_summary", "topic_ppt", "topic_podcast",
        ],
    }


@app.get("/health")
async def health_check():
    return {
        "status":        "healthy",
        "ollama":        state.llm_service.check_ollama() if state.llm_service else False,
        "database":      db.get_stats(),
        "image_service": state.image_service.get_stats() if state.image_service else {},
        "features":      Config.FEATURES,
    }


@app.get("/llm/status")
async def llm_status():
    if not state.llm_service:
        return {"status": "initializing"}
    status = state.llm_service.describe_provider()
    status.update({"use_groq": status.get("provider") == "groq"})
    return status


# ── Upload ────────────────────────────────────────────────────────────────────

@app.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
):
    try:
        content    = await file.read()
        size_mb    = len(content) / (1024 * 1024)
        valid, msg = Config.validate_file(file.filename, size_mb)
        if not valid:
            raise HTTPException(400, msg)

        doc_id    = str(uuid.uuid4())
        file_type = Path(file.filename).suffix.lower().lstrip(".")

        if not get_processor(file_type):
            raise HTTPException(400, f"Unsupported file type: {file_type}")

        save_path = Config.UPLOAD_DIR / f"{doc_id}_{file.filename}"
        save_path.write_bytes(content)

        db.add_document(
            doc_id    = doc_id,
            filename  = file.filename,
            file_type = file_type,
            file_size = len(content),
            metadata  = {"original_size_mb": round(size_mb, 3)},
        )

        # Remember the most recently uploaded document for session-scoped requests
        state.set_session("document_id", doc_id)

        est = max(30, min(int(size_mb * (
            10 if file_type == "pdf"
            else 5 if file_type in ("mp4","avi","mov","mkv")
            else 3
        )), 600))

        background_tasks.add_task(_process_document, doc_id, str(save_path), file_type)

        return {
            "success":                True,
            "document_id":            doc_id,
            "filename":               file.filename,
            "file_type":              file_type,
            "size_mb":                round(size_mb, 2),
            "estimated_time_seconds": est,
            "status":                 "processing",
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, f"Upload failed: {e}")


# ── Chat ──────────────────────────────────────────────────────────────────────

@app.post("/chat")
async def chat(request: ChatRequest):
    try:
        query     = request.query.strip()
        doc_id_in = request.document_id or state.current_session.get("document_id")
        doc_id    = None
        session_id = request.session_id or str(uuid.uuid4())

        if not query:
            raise HTTPException(400, "Query cannot be empty")

        if not request.free_mode:
            doc_id = _resolve_document_id(doc_id_in, session_id)
        elif doc_id_in:
            # Free mode can still be grounded to the active document if provided
            doc_id = _resolve_document_id(doc_id_in, session_id)

        if not doc_id and not request.free_mode:
            raise HTTPException(400, "No document loaded")
        db.add_chat_message(session_id, doc_id or "free", "user", query)

        intent = _detect_intent(query)
        print(
            f"\n{'-'*60}\n"
            f"intent={intent}  free_mode={request.free_mode}  query={query[:80]}\n"
            f"{'-'*60}"
        )

        # ── DIAGRAM ──────────────────────────────────────────────────────────
        if intent == "diagram" and doc_id:
            try:
                chunks = db.get_document_chunks(doc_id)
                if not chunks:
                    raise HTTPException(404, "Document not found")

                text = "\n\n".join(c["text"] for c in chunks if c.get("text"))

                result = await asyncio.wait_for(
                    state.analytics_service.generate_visualization(
                        text_context = text,
                        user_query   = query,
                        document_id  = doc_id,
                    ),
                    timeout=60,
                )

                if not result or result.get("visualization_type") == "error":
                    raise ValueError(result.get("message", "Diagram generation failed"))

                db.add_chat_message(session_id, doc_id, "assistant",
                                    f"[Diagram: {result.get('visualization_type')}]")
                return JSONResponse(content={
                    "type":               "diagram",
                    "visualization_type": result.get("visualization_type"),
                    "data":               result,
                })

            except asyncio.TimeoutError:
                return JSONResponse(content={
                    "type":  "error",
                    "error": "Diagram generation timed out. Try the Analytics tab for complex charts.",
                })
            except HTTPException:
                raise
            except Exception as e:
                return JSONResponse(content={
                    "type":  "error",
                    "error": f"Could not generate diagram: {str(e)}",
                })

        # ── IMAGE ─────────────────────────────────────────────────────────────
        if intent == "image":
            try:
                style = _extract_style(query)

                # ── Step 1: Build a clean, user-query-anchored prompt ─────────
                doc_context = ""
                if doc_id:
                    try:
                        doc_context = await extract_image_context(
                            doc_id, query, state.vector_store, db
                        )
                    except Exception:
                        pass

                final_prompt = _build_image_prompt_fixed(query, style, doc_context)
                print(f"   Image prompt (cleaned): {final_prompt[:100]}...")

                # ── Step 2: Check if user wants a VISUALIZATION type image ────
                detected_viz = _detect_visualization_type(query)

                if detected_viz and doc_id:
                    try:
                        chunks = db.get_document_chunks(doc_id)
                        if chunks:
                            doc_text = "\n\n".join(c["text"] for c in chunks if c.get("text"))

                            prompt_config = await state.prompt_generator.generate_visual_prompt(
                                visualization_type = detected_viz,
                                document_content   = doc_text,
                                analytics_data     = {},
                                user_query         = query,
                                style              = style,
                            )

                            enhanced_prompt = await state.prompt_generator.enhance_prompt_quality(
                                prompt_config["prompt"],
                                quality_level = "standard",
                                style         = style,
                            )
                            final_prompt = enhanced_prompt
                            print(f"   Viz prompt ({detected_viz}): {final_prompt[:100]}...")
                    except Exception as e:
                        print(f"   ⚠️  Viz prompt failed ({e}), using cleaned query prompt")

                # ── Step 3: Generate image using the final prompt ─────────────
                visual_subject = _clean_query_for_prompt(query)
                content_words  = re.findall(r"\b\w{4,}\b", visual_subject.lower())
                is_doc_only    = len(content_words) < 3 and doc_id

                if is_doc_only and doc_id:
                    result = await state.image_generator.generate_from_document(
                        document_id = doc_id,
                        user_prompt = final_prompt,
                        style       = style,
                        use_case    = "general",
                    )
                else:
                    result = await state.image_service.generate_image(
                        prompt = final_prompt,
                        style  = style,
                        model  = "flux",
                        count  = 1,
                    )

                image_url = (
                    result.get("url") or
                    (result.get("images") or [{}])[0].get("url")
                )

                db.add_chat_message(
                    session_id, doc_id or "free", "assistant",
                    f"[Image generated: {image_url}]"
                )
                return JSONResponse(content={
                    "type":             "image",
                    "success":          result.get("success", bool(image_url)),
                    "url":              image_url,
                    "optimized_prompt": final_prompt,
                    "provider":         result.get("provider", "unknown"),
                    "error":            result.get("error"),
                })

            except Exception as e:
                traceback.print_exc()
                return JSONResponse(content={
                    "type":    "image",
                    "success": False,
                    "url":     None,
                    "error":   str(e),
                })

        # ── QA (default) — streaming ───────────────────────────────────────────
        async def generate():
            t_start       = time.time()
            full_response = ""
            try:
                start_time = time.time()
                async for token in state.qa_engine.answer_stream(
                    question    = query,
                    chunks      = [],
                    document_id = doc_id,
                    free_mode   = request.free_mode,
                ):
                    if time.time() - start_time > 120:
                        msg = "\n\n[Response timeout after 120s]"
                        full_response += msg
                        yield msg
                        break
                    full_response += token
                    yield token

                elapsed = time.time() - t_start
                print(f"Done in {elapsed:.1f}s  ({len(full_response)} chars)")
                print(f"{'-'*50}\n")
                db.add_chat_message(session_id, doc_id or "free", "assistant", full_response)

            except Exception as e:
                print(f"Chat error: {e}")
                traceback.print_exc()
                msg = f"Sorry, I encountered an error: {str(e)}"
                if not full_response:
                    db.add_chat_message(session_id, doc_id or "free", "assistant", msg)
                    yield msg

        return StreamingResponse(generate(), media_type="text/plain")

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


# ── Chat Images ───────────────────────────────────────────────────────────────

@app.post("/chat_images")
async def chat_images(request: ChatImagesRequest):
    try:
        doc_id = _resolve_document_id(request.document_id, request.session_id)
        result = await state.qa_engine.get_images_for_question(
            question    = request.question,
            answer_text = request.answer_text,
            doc_id      = doc_id,
        )
        return result
    except Exception as e:
        return {"images": [], "doc_images": [], "error": str(e)}


# ── Summary ───────────────────────────────────────────────────────────────────

@app.post("/summary")
async def generate_summary(request: SummaryRequest):
    try:
        doc_id = _resolve_document_id(request.document_id, request.session_id)
        chunks = db.get_document_chunks(doc_id)
        if not chunks:
            raise HTTPException(404, "Document not found")

        text  = "\n\n".join(c["text"] for c in chunks)
        topic = (request.topic or "").strip() or None

        try:
            result = await asyncio.wait_for(
                state.summary_engine.generate(
                    text,
                    summary_type   = request.summary_type,
                    length_pages   = request.length_pages,
                    document_id    = doc_id,
                    include_images = True,
                    topic          = topic,
                ),
                timeout=180
            )
        except asyncio.TimeoutError:
            raise HTTPException(504, "Summary generation timeout (>3min)")

        return {
            "success":          result.get("success", True),
            "summary":          result.get("final_summary", ""),
            "length_pages":     request.length_pages,
            "topic":            result.get("topic"),
            "images":           result.get("images", []),
            "document_figures": result.get("document_figures", []),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


# ── Analytics Analysis ───────────────────────────────────────────────────────

@app.post("/analyze")
async def analyze_document(request: AnalyzeDocumentRequest):
    """
    Analyze document structure and suggest visualizations.
    Runs before generation to help user decide what to generate.
    """
    try:
        doc_id = _resolve_document_id(request.document_id, request.session_id)

        chunks = db.get_document_chunks(doc_id)
        if not chunks:
            raise HTTPException(404, "Document not found or still processing.")

        text = "\n\n".join(c["text"] for c in chunks if c.get("text"))
        if len(text.strip()) < 50:
            raise HTTPException(422, "Document too short to analyze")

        analysis = state.analytics_service.analyze_document_structure(text)
        return {
            "status": "ok",
            "document_id": doc_id,
            **analysis
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


# ── Analytics ─────────────────────────────────────────────────────────────────

@app.post("/analytics")
async def generate_analytics(request: AnalyticsRequest):
    """
    Generate analytics/visualizations for a document query.
    
    Three modes (auto-detected):
    1. mode="image_gen": Generates ONLY AI image from document
    2. mode="visualize" (default): Returns JSON visualization + optional AI image
    
    Auto-detection: If user asks for "image", automatically use image_gen mode
    Works with: Any document type (PDF, DOCX, TXT, PPT, Excel, Videos, etc.)
    """
    try:
        doc_id = _resolve_document_id(request.document_id, request.session_id)

        query = (request.query or "").strip()
        if not query:
            raise HTTPException(400, "Query cannot be empty")

        chunks = db.get_document_chunks(doc_id)
        if not chunks:
            raise HTTPException(404, "Document not found or still processing.")

        text = "\n\n".join(c["text"] for c in chunks if c.get("text"))
        
        if len(text.strip()) < 50:
            raise HTTPException(422, "Document has too little text to analyze.")

        # ✨ AUTO-DETECT: If user asks for "image", automatically use image_gen mode
        q_lower = query.lower()
        image_keywords = ["image", "picture", "visual", "visualize", "artwork", "generate image", "create image"]
        is_image_request = any(kw in q_lower for kw in image_keywords)
        
        # Auto-switch to image_gen mode if user asks for image
        if is_image_request and request.mode == "visualize":
            print(f"\n🔄 AUTO-DETECTED: User asking for image → Switching to image_gen mode")
            request.mode = "image_gen"

        # ✨ NEW MODE: Image Generation from Document
        if request.mode == "image_gen":
            # Use dedicated ImageGeneratorV2
            result = await state.image_generator_v2.generate_from_document(
                document_content=text,
                user_query=query,
                style="digital-art",
                quality="high"
            )
            
            if result.get("success"):
                return {
                    "success": True,
                    "type": "image",
                    "mode": "image_gen",
                    "document_id": doc_id,
                    "query": query,
                    "image_url": result["image_url"],
                    "optimized_prompt": result["optimized_prompt"],
                    "provider": result["provider"],
                    "generated_at": time.time(),
                }
            else:
                raise HTTPException(500, f"Image generation failed: {result.get('error')}")

        # ── DEFAULT MODE: Visualization (JSON + optional image)
        q_lower    = query.lower()
        is_diagram = any(w in q_lower for w in (
            "flowchart","flow","mind map","mindmap","timeline","compar","process","steps"
        ))

        # ── CACHE LOOKUP (with document context) ──────────────────────────────
        cache_hit = False
        result = None
        
        if not is_diagram:
            cached = db.get_cached_analytics(doc_id, query)
            if cached:
                cache_hit = True
                result = cached
                print(f"Analytics cache HIT for doc={doc_id}, query={query[:50]!r}")
        
        # ── GENERATION (if not cached) ────────────────────────────────────────
        if not cache_hit:
            print(f"Analytics cache MISS for doc={doc_id}, query={query[:50]!r} — generating")
            result = await state.analytics_service.generate_visualization(
                text_context = text,
                user_query   = query,
                document_id  = doc_id,
            )

            # ── CACHE STORAGE (for future requests) ───────────────────────────
            viz_type = result.get("visualization_type", "unknown")
            if viz_type != "error" and not is_diagram:
                db.cache_analytics(doc_id, query, viz_type, result)
                print(f"Analytics cached for doc={doc_id} query={query[:50]!r} (type={viz_type})")

        # ── VALIDATE RESULT ────────────────────────────────────────────────────
        # Ensure visualization_type is always present
        if not isinstance(result, dict):
            result = {}
        
        if "visualization_type" not in result or result["visualization_type"] is None:
            result["visualization_type"] = "dashboard"  # Safe fallback
            print(f"⚠️  WARNING: Missing visualization_type in result, using fallback: dashboard")
        
        # ── RESPONSE with metadata ────────────────────────────────────────────
        response = {
            **result,
            "document_id": doc_id,
            "cache_hit": cache_hit,
            "cached_at": time.time() if cache_hit else None,
        }
        
        # ✨ ANALYTICS RETURNS STRUCTURED DATA ONLY (no image generation)
        # Images are only generated via /image-generation endpoint
        
        return response

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


# ── PowerPoint ────────────────────────────────────────────────────────────────

@app.post("/generate_ppt")
async def generate_ppt_endpoint(request: PPTRequest):
    try:
        doc_id = _resolve_document_id(request.document_id, request.session_id)
        chunks = db.get_document_chunks(doc_id)
        if not chunks:
            raise HTTPException(404, "Document not found")

        text  = "\n\n".join(c["text"] for c in chunks)
        topic = (request.topic or "").strip() or None

        try:
            result = await asyncio.wait_for(
                state.ppt_generator.generate(
                    text,
                    num_slides     = request.num_slides,
                    document_id    = doc_id,
                    include_images = True,
                    image_mode     = request.image_mode,
                    topic          = topic,
                ),
                timeout=180
            )
        except asyncio.TimeoutError:
            raise HTTPException(504, "PPT generation timeout (>3min)")

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


# ── Document Images ───────────────────────────────────────────────────────────

@app.get("/document_images/{document_id}")
async def get_document_images(document_id: str):
    try:
        doc = db.get_document(document_id)
        if not doc:
            raise HTTPException(404, "Document not found")

        source_stem = Path(doc["filename"]).stem
        img_dir     = Path("static") / "doc-images" / source_stem
        images      = []

        if img_dir.exists():
            for img_path in sorted(img_dir.glob("*.png")):
                parts    = img_path.stem.split("_")
                page_num = 0
                try:
                    page_num = int(parts[0].replace("page",""))
                except (ValueError, IndexError):
                    pass

                images.append({
                    "url":      _abs_url(f"/static/doc-images/{source_stem}/{img_path.name}"),
                    "filename": img_path.name,
                    "page":     page_num,
                    "size_kb":  round(img_path.stat().st_size / 1024, 1),
                })

        images.sort(key=lambda x: x["page"])

        return {
            "success":       True,
            "document_id":   document_id,
            "document_name": doc["filename"],
            "images":        images,
            "count":         len(images),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


# ── Image Generation ──────────────────────────────────────────────────────────

@app.post("/generate_image")
async def generate_image(request: ImageGenerateRequest):
    try:
        if request.mode == "search":
            result = await state.image_service.web_search(request.prompt, max_results=12)
            images = _normalise_images(result)
            return {
                "success":          True,
                "images":           images,
                "gallery":          [i["url"] for i in images],
                "optimized_prompt": request.prompt,
                "provider":         result.get("provider","web_search"),
            }

        if request.document_id:
            doc_context = await extract_image_context(
                request.document_id, request.prompt, state.vector_store, db
            )
            grounded = _build_image_prompt(request.prompt, request.style, doc_context)

            result = await state.image_generator.generate_from_document(
                document_id = request.document_id,
                user_prompt = grounded,
                style       = request.style,
                use_case    = request.use_case,
            )
            if "images" not in result:
                result["images"] = _normalise_images(result.get("gallery",[]))
            if result.get("images") and "url" not in result:
                result["url"] = result["images"][0]["url"]
            return result

        print(f"\n{'-'*50}")
        print(f"IMAGE GEN  style={request.style}  prompt={request.prompt[:60]}...")

        # ✅ PRIORITY: HuggingFace (FLUX.1-schnell) → Prodia → Pollinations (fallback)
        # Use image_service.generate_image() which respects this priority order
        svc_result = await state.image_service.generate_image(
            prompt            = request.prompt,
            style             = request.style,
            model             = "flux",
            count             = 1,
            skip_pollinations = False,  # Let image_service handle all providers
        )
        images = _normalise_images(svc_result)

        if images:
            return {
                "success":          True,
                "url":              images[0]["url"],
                "optimized_prompt": svc_result.get("optimized_prompt", request.prompt),
                "provider":         svc_result.get("provider","image_service"),
            }

        return {
            "success":          False,
            "url":              None,
            "optimized_prompt": request.prompt,
            "error":            svc_result.get("error") or "All image providers failed",
        }

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


@app.post("/generate_slide_images")
async def generate_slide_images(request: SlideImagesRequest):
    try:
        results = await state.image_generator.generate_slide_images(
            document_id = request.document_id,
            num_images  = request.num_images,
        )
        return {"success": True, "count": len(results), "images": results}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


@app.get("/generated_images")
async def list_generated_images():
    try:
        images = state.image_service.list_generated_images(limit=100)
        return {"success": True, "count": len(images), "images": images}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.delete("/generated_images/{filename}")
async def delete_generated_image(filename: str):
    try:
        if state.image_service.delete_image(filename):
            return {"success": True, "message": "Image deleted"}
        raise HTTPException(404, "Image not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/image_stats")
async def get_image_stats():
    try:
        return state.image_service.get_stats()
    except Exception as e:
        raise HTTPException(500, str(e))


# ── Image Search ──────────────────────────────────────────────────────────────

@app.get("/image_search")
async def image_search(
    q:        str = Query(...),
    max:      int = Query(12),
    category: str = Query("Photos"),
):
    if not q.strip():
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Query cannot be empty", "images": []},
        )
    try:
        result = await state.image_service.web_search(q.strip(), max_results=max)
        images = _normalise_images(result)

        if not images:
            svc_result = await state.web_image_search.search(
                query       = q.strip(),
                max_results = max,
                category    = category,
            )
            images = _normalise_images(svc_result)

        return {
            "success":  True,
            "images":   images,
            "urls":     [i["url"] for i in images],
            "provider": result.get("provider","image_service"),
        }
    except Exception as e:
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e), "images": []},
        )


# ── Podcast ───────────────────────────────────────────────────────────────────

@app.post("/generate_podcast")
async def generate_podcast_endpoint(request: PodcastGenerateRequest):
    try:
        print(f"\n{'='*70}")
        print(f"PODCAST REQUEST  doc={request.document_id}  topic='{request.topic}'")
        print(f"{'='*70}")

        # ── 1. Validate document exists and is fully ready ────────────────────
        doc = db.get_document(request.document_id)
        if not doc:
            raise HTTPException(
                404,
                f"Document '{request.document_id}' not found. Please upload a document first."
            )

        status = doc.get("processing_status", "unknown")
        if status == "processing":
            raise HTTPException(
                202,
                "Document is still being processed. Please wait a moment and try again."
            )
        if status == "failed":
            raise HTTPException(
                422,
                "Document processing failed. Please re-upload the document."
            )
        if status not in ("completed", "done", "ready"):
            raise HTTPException(
                422,
                f"Document status is '{status}'. Only completed documents can be used."
            )

        # ── 2. Load chunks for THIS document only (prevents cross-doc bleed) ──
        chunks = db.get_document_chunks(request.document_id)
        if not chunks:
            raise HTTPException(
                404,
                "No content found for this document. "
                "It may still be processing or failed to process. "
                "Check /documents/{id}/status."
            )

        print(f"  Loaded {len(chunks)} chunks from: {doc.get('filename', request.document_id)}")

        # ── 3. Build text: deduplicate chunks, preserve order ──────────────────
        seen_keys: set = set()
        unique_texts: List[str] = []
        for chunk in chunks:
            chunk_text = (chunk.get("text") or "").strip()
            if not chunk_text:
                continue
            # 100-char prefix as dedup key catches near-identical overlapping chunks
            key = chunk_text[:100].lower()
            if key not in seen_keys:
                seen_keys.add(key)
                unique_texts.append(chunk_text)

        text = "\n\n".join(unique_texts)

        if len(text.strip()) < 100:
            raise HTTPException(
                400,
                "Document has too little extractable text for podcast generation. "
                "Please ensure it contains readable text content."
            )

        print(f"  Text: {len(text)} chars from {len(unique_texts)} unique chunks")

        # ── 4. Parse and clean the topic string ───────────────────────────────
        # Converts "Prepare a podcast on the topic of Coorg it should contain
        # all the important topics" → clean topic "Coorg"
        topic_raw = (request.topic or "").strip()
        if topic_raw:
            topic_clean, keywords = _parse_topic_keywords(topic_raw)
            print(f"  Topic: '{topic_raw}' → '{topic_clean}'  keywords={keywords[:6]}")
        else:
            topic_clean = ""
            keywords    = []

        # ── 5. Generate podcast ───────────────────────────────────────────────
        # Timeout scales with duration: each minute of audio needs ~25s of TTS
        # Add 120s base for script generation + LLM call
        podcast_timeout = max(300, 120 + (request.duration_minutes * 35))
        print(f"  Timeout set to {podcast_timeout}s for {request.duration_minutes}min podcast")

        try:
            # ── CHANGE 2: pass voice_pair through to the generator ────────────
            result = await asyncio.wait_for(
                state.podcast_generator.generate_podcast(
                    document_id      = request.document_id,
                    text             = text,
                    duration_minutes = request.duration_minutes,
                    style            = request.style,
                    tts_provider     = "auto",
                    add_music        = False,
                    topic            = topic_clean,
                    voice_pair       = request.voice_pair,   # ← NEW
                ),
                timeout=float(podcast_timeout),
            )
        except asyncio.TimeoutError:
            raise HTTPException(
                504,
                f"Podcast generation timed out (>{podcast_timeout}s). "
                "The TTS service may be slow. Try again or use a shorter duration."
            )

        if not result or not result.get("success"):
            raise HTTPException(
                500,
                f"Podcast generation failed: {result.get('error', 'unknown error')}"
            )

        script = result.get("script")
        if not script or not script.get("segments"):
            raise HTTPException(500, "Script generation produced no segments.")

        if len(script["segments"]) < 4:
            raise HTTPException(
                500,
                f"Script too short ({len(script['segments'])} segments). "
                "The document may have insufficient content on this topic."
            )

        # ── 6. Assign TTS voices ──────────────────────────────────────────────
        voice_map = {
            "default":      {"host1": "nova",    "host2": "alloy"},
            "professional": {"host1": "alloy",   "host2": "nova"},
            "energetic":    {"host1": "echo",    "host2": "shimmer"},
        }
        voices = voice_map.get(request.voice_type, voice_map["default"])
        for seg in script["segments"]:
            seg["voice"] = voices.get(seg.get("speaker", "host1"), "alloy")

        total_words = sum(len(s["text"].split()) for s in script["segments"])

        print(f"\nPODCAST DONE")
        print(f"  Segments     : {len(script['segments'])}")
        print(f"  Words        : {total_words}")
        print(f"  Document     : {doc.get('filename', '')}")
        print(f"  Topic        : '{topic_clean}'")
        print(f"  Voice pair   : '{request.voice_pair}'")

        # ── CHANGE 3: include voice_pair in the response ──────────────────────
        return {
            "success":            True,
            "job_id":             result.get("podcast_id", str(uuid.uuid4())),
            "status":             "completed",
            "script":             script,
            "estimated_duration": int((total_words / 150) * 60),
            "word_count":         total_words,
            "segments_count":     len(script["segments"]),
            "audio_url":          result.get("audio_url"),
            "topic":              topic_clean,
            "voice_pair":         request.voice_pair,          # ← NEW
            "document_filename":  doc.get("filename", ""),
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


# ── Documents ─────────────────────────────────────────────────────────────────

@app.get("/documents")
async def list_documents():
    docs = db.list_documents(limit=50)
    return {"count": len(docs), "documents": docs}


@app.get("/documents/{document_id}/status")
async def get_document_status(document_id: str):
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return {
        "document_id":     document_id,
        "filename":        doc["filename"],
        "status":          doc["processing_status"],
        "chunks_count":    doc["chunks_count"],
        "processing_time": doc["processing_time"],
    }


@app.get("/documents/{document_id}/download")
async def download_document(document_id: str):
    try:
        doc = db.get_document(document_id)
        if not doc:
            raise HTTPException(404, "Document not found in database")

        file_path = Config.UPLOAD_DIR / f"{document_id}_{doc['filename']}"
        if not file_path.exists():
            file_path = Config.UPLOAD_DIR / f"{document_id}"
            if not file_path.exists():
                raise HTTPException(404, "File not found on server")

        media_type  = "application/octet-stream"
        fname_lower = doc["filename"].lower()
        if fname_lower.endswith(".pdf"):             media_type = "application/pdf"
        elif fname_lower.endswith((".jpg",".jpeg")): media_type = "image/jpeg"
        elif fname_lower.endswith(".png"):           media_type = "image/png"

        return FileResponse(path=file_path, filename=doc["filename"], media_type=media_type)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/documents/{document_id}/status")
async def document_status(document_id: str):
    """Lightweight status check to allow clients to poll until processing completes."""
    try:
        doc = db.get_document(document_id)
        if not doc:
            raise HTTPException(404, "Document not found")
        return {
            "document_id": document_id,
            "status": doc.get("status"),
            "chunks": doc.get("chunks_count"),
            "filename": doc.get("filename"),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@app.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    try:
        state.vector_store.delete_document(document_id)

        for f in Config.UPLOAD_DIR.glob(f"{document_id}_*"):
            f.unlink(missing_ok=True)

        doc = db.get_document(document_id)
        if doc:
            stem    = Path(doc["filename"]).stem
            img_dir = Path("static") / "doc-images" / stem
            if img_dir.exists():
                import shutil
                shutil.rmtree(img_dir, ignore_errors=True)

        db.delete_document(document_id)
        return {"success": True, "message": "Document deleted"}
    except Exception as e:
        raise HTTPException(500, str(e))


# ── Admin / Stats ─────────────────────────────────────────────────────────────

@app.post("/admin/reset_vectors")
async def reset_vectors():
    try:
        state.vector_store.reset()
        return {"success": True, "message": "Vector store reset"}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/admin/cleanup")
async def cleanup_old_data(days: int = 7):
    try:
        deleted = db.delete_old_documents(days)
        return {"success": True, "deleted_count": deleted}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/stats")
async def get_statistics():
    return {
        "database":     db.get_stats(),
        "vector_store": state.vector_store.get_stats(),
        "system": {
            "memory_allocated_gb": Config.MAX_MEMORY_GB,
            "max_workers":         Config.MAX_WORKERS,
        },
        "supported_formats": Config.SUPPORTED_FORMATS,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# ✨ NEW: VISUAL ANALYTICS ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

class VisualRequest(BaseModel):
    """Request to generate a visual (comparison, flowchart, mindmap, etc.)"""
    visualization_type: str
    document_content: str
    analytics_data: Optional[Dict[str, Any]] = None
    user_query: Optional[str] = None
    quality: str = "standard"
    style: str = "realistic"


@app.post("/visual-analytics/health")
async def visual_analytics_health():
    """Check if visual analytics service is ready"""
    hf_token_set = bool(state.image_service.hf_token if state.image_service else False)
    return {
        "status": "ready",
        "service": "VisualAnalyticsGenerator",
        "hf_token_configured": hf_token_set,
        "image_providers": ["huggingface", "prodia", "pollinations"],
        "primary_provider": "huggingface" if hf_token_set else "prodia"
    }


@app.post("/visual-analytics/generate-visual")
async def generate_visual(request: VisualRequest):
    """
    Generate a single visual (comparison, flowchart, mindmap, timeline, dashboard, graph)
    
    Flow:
    1. PromptGenerator converts analytics data → optimized image prompts
    2. ImageService generates image (PRIORITY: HuggingFace FLUX.1-schnell → Prodia → Pollinations)
    """
    try:
        print(f"🎨 Generating {request.visualization_type}...")
        
        # Step 1: Generate optimized prompt
        prompt_config = await state.prompt_generator.generate_visual_prompt(
            visualization_type=request.visualization_type,
            document_content=request.document_content,
            analytics_data=request.analytics_data or {},
            user_query=request.user_query or "",
            style=request.style
        )
        
        # Step 2: Enhance prompt quality
        enhanced_prompt = await state.prompt_generator.enhance_prompt_quality(
            prompt_config["prompt"],
            quality_level=request.quality
        )
        
        # Step 3: Generate image (uses HF→Prodia→Pollinations priority)
        result = await state.image_service.generate_image(
            prompt=enhanced_prompt,
            style=request.style
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=500,
                detail=f"Image generation failed: {result.get('error')}"
            )
        
        image_url = result.get("images", [{}])[0].get("url") if result.get("images") else result.get("url")
        
        return {
            "image_url": image_url,
            "prompt_used": enhanced_prompt,
            "original_prompt": prompt_config["prompt"],
            "keywords": prompt_config.get("keywords", []),
            "visualization_type": request.visualization_type,
            "quality": request.quality,
            "provider": result.get("provider"),
            "status": "success"
        }
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Visual generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/visual-analytics/generate/{viz_type}")
async def generate_by_type(
    viz_type: str,
    document_content: str = Query(...),
    user_query: Optional[str] = None,
    quality: str = "standard"
):
    """Quick endpoint: Generate specific visualization type"""
    valid_types = ["comparison", "flowchart", "mindmap", "timeline", "dashboard", "graph"]
    if viz_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid type: {viz_type}. Must be one of {valid_types}"
        )
    
    request = VisualRequest(
        visualization_type=viz_type,
        document_content=document_content,
        user_query=user_query,
        quality=quality
    )
    
    return await generate_visual(request)


@app.get("/visual-analytics/supported-types")
async def get_supported_types():
    """List all supported visualization types"""
    return {
        "types": [
            {"name": "comparison", "description": "Side-by-side comparison", "use_cases": ["A/B testing", "product comparison"]},
            {"name": "flowchart", "description": "Process flow diagrams", "use_cases": ["workflows", "procedures"]},
            {"name": "mindmap", "description": "Hierarchical topic breakdown", "use_cases": ["brainstorming", "concepts"]},
            {"name": "timeline", "description": "Chronological visualization", "use_cases": ["history", "project phases"]},
            {"name": "dashboard", "description": "Analytics dashboard", "use_cases": ["metrics", "KPIs"]},
            {"name": "graph", "description": "Network diagrams", "use_cases": ["connections", "relationships"]}
        ],
        "quality_levels": ["high", "standard", "artistic", "minimal"],
        "default_quality": "standard",
        "image_providers": {
            "primary": "huggingface (FLUX.1-schnell) - FREE",
            "secondary": "prodia - FREE",
            "fallback": "pollinations - FREE"
        }
    }


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "="*70)
    print("SMART DOCUMENT AI v3.6 -- STARTING SERVER")
    print(f"    RAM: {Config.MAX_MEMORY_GB}GB | Host: {Config.API_HOST}:{Config.API_PORT}")
    print(f"    Image base URL: {_API_BASE_URL}")
    print("="*70 + "\n")

    uvicorn.run(
        "main:app",
        host               = Config.API_HOST,
        port               = Config.API_PORT,
        workers            = 1,
        reload             = False,
        log_level          = Config.LOG_LEVEL.lower(),
        timeout_keep_alive = 600,
    )