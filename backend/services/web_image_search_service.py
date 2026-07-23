import httpx
import asyncio
import re
import time
import logging
from typing import List, Dict, Optional
from urllib.parse import quote_plus, quote

logger = logging.getLogger(__name__)

# CURATED FALLBACKS — Wikipedia/Wikimedia only (allow hotlinking)
CURATED_TOPIC_IMAGES = {
    "neural network": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/4/46/Colored_neural_network.svg/800px-Colored_neural_network.svg.png",
            "title":  "Neural Network Diagram",
            "source": "Wikipedia",
        },
    ],
    "attention mechanism": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/1/10/Attention_conceptual.png/800px-Attention_conceptual.png",
            "title":  "Attention Mechanism",
            "source": "Wikipedia",
        },
    ],
    "transformer": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6a/Transformer_attentionhead_schematic.png/800px-Transformer_attentionhead_schematic.png",
            "title":  "Transformer Architecture",
            "source": "Wikipedia",
        },
    ],
    "machine learning": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fe/Kernel_Machine.svg/800px-Kernel_Machine.svg.png",
            "title":  "Machine Learning Concept",
            "source": "Wikipedia",
        },
    ],
    "deep learning": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/4/46/Colored_neural_network.svg/800px-Colored_neural_network.svg.png",
            "title":  "Deep Neural Network",
            "source": "Wikipedia",
        },
    ],
    "reinforcement learning": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1b/Reinforcement_learning_diagram.svg/800px-Reinforcement_learning_diagram.svg.png",
            "title":  "Reinforcement Learning",
            "source": "Wikipedia",
        },
    ],
    "convolutional": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/6/63/Typical_cnn.png/800px-Typical_cnn.png",
            "title":  "Convolutional Neural Network",
            "source": "Wikipedia",
        },
    ],
    "decision tree": [
        {
            "url":    "https://upload.wikimedia.org/wikipedia/commons/thumb/2/25/Cart_tree_titanic_survivors.png/800px-Cart_tree_titanic_survivors.png",
            "title":  "Decision Tree",
            "source": "Wikipedia",
        },
    ],
}

# Picsum as guaranteed fallback
_PICSUM = "https://picsum.photos/seed/{seed}/1024/576"

# Wikimedia Commons API (tier-2 — actual topic-relevant images)
_WIKIMEDIA_SEARCH = (
    "https://commons.wikimedia.org/w/api.php"
    "?action=query&list=search&srnamespace=6&format=json"
    "&srsearch={q}&srlimit={n}&srprop=snippet"
)
_WIKIMEDIA_INFO = (
    "https://commons.wikimedia.org/w/api.php"
    "?action=query&titles={titles}&prop=imageinfo&iiprop=url&format=json"
)

# Domains known to block hotlinking — skip in DDG results
_BLOCKED_HOTLINK_DOMAINS = [
    "miro.medium.com",
    "towards",
    "substack",
    "researchgate",   # blocks CORS
    "semanticscholar", # blocks CORS
    "s3.amazonaws.com/media-p.slid.es",  # expired often
]

_CACHE_TTL = 3600  # 60 minutes


class WebImageSearchService:
    def __init__(self):
        self.headers = {
            "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        }
        self._cache: Dict[str, tuple] = {}
        logger.info("✓ Web Image Search Service v3 initialized")

    async def search(
        self,
        query:           str,
        max_results:     int  = 3,
        safe_search:     bool = True,
        prefer_diagrams: bool = True,
        category:        str  = "Photos",
    ) -> List[Dict]:
        if not query or not query.strip():
            return []

        # Only enhance query when appropriate, never blindly
        search_query = self._build_search_query(query, prefer_diagrams, category)
        cache_key    = f"{search_query}:{max_results}:{category}"

        # Check cache with TTL
        if cache_key in self._cache:
            ts, cached = self._cache[cache_key]
            if time.time() - ts < _CACHE_TTL:
                logger.info("📷 Cache hit: %s", search_query)
                return cached

        # Check curated images first (Wikipedia — always hotlink-safe)
        curated = self._check_curated(query)
        if curated:
            logger.info("📷 Curated images for: %s", query)
            results = curated[:max_results]
            self._cache[cache_key] = (time.time(), results)
            return results

        results: List[Dict] = []

        # Tier 1: DuckDuckGo
        results = await self._ddg_image_search(search_query, max_results)

        # Tier 2: Wikimedia Commons (NOT Lexica — Lexica is an AI art prompt search engine)
        if not results:
            logger.info("DDG failed → trying Wikimedia for: %s", search_query)
            results = await self._wikimedia_search(query, max_results)

        # Tier 3: DDG with simplified query (strip category suffixes)
        if not results:
            simplified = query.strip()
            if simplified != search_query:
                logger.info("Trying simplified query: %s", simplified)
                results = await self._ddg_image_search(simplified, max_results)

        # Tier 4: Picsum (never returns empty)
        if not results:
            logger.info("All searches failed → Picsum fallback for: %s", query)
            results = self._picsum_fallback(query, max_results)

        self._cache[cache_key] = (time.time(), results)
        return results

    async def search_for_answer(
        self,
        question:    str,
        answer_text: str,
        max_images:  int = 3,
    ) -> List[Dict]:
        query = self._extract_topic_query(question, answer_text)
        logger.info("🔍 Answer images: '%s' → '%s'", question[:50], query)
        return await self.search(query, max_results=max_images, prefer_diagrams=True)

    #  DUCKDUCKGO
   
    async def _ddg_image_search(self, query: str, max_results: int) -> List[Dict]:
        async with httpx.AsyncClient(
            headers=self.headers, timeout=15.0, follow_redirects=True
        ) as client:
            try:
                token_url  = f"https://duckduckgo.com/?q={quote_plus(query)}&iax=images&ia=images"
                token_resp = await client.get(token_url)
                vqd = self._extract_vqd(token_resp.text)
                if not vqd:
                    logger.warning("DDG: could not extract vqd token")
                    return []
            except Exception as e:
                logger.warning("DDG token fetch failed: %s", e)
                return []

            try:
                params = {
                    "l":   "us-en",
                    "o":   "json",
                    "q":   query,
                    "vqd": vqd,
                    "f":   ",,,,,",
                    "p":   "1",
                }
                img_resp = await client.get("https://duckduckgo.com/i.js", params=params)
                if img_resp.status_code != 200:
                    logger.warning("DDG i.js HTTP %s", img_resp.status_code)
                    return []

                data    = img_resp.json()
                results = []
                for item in data.get("results", [])[:max_results * 4]:
                    width  = item.get("width",  0)
                    height = item.get("height", 0)
                    url    = item.get("image",  "")
                    if not url or width < 200 or height < 150:
                        continue
                    if any(d in url for d in _BLOCKED_HOTLINK_DOMAINS):
                        continue
                    results.append({
                        "url":       url,
                        "title":     item.get("title",     query),
                        "source":    item.get("url",       ""),
                        "thumbnail": item.get("thumbnail", ""),
                        "width":     width,
                        "height":    height,
                    })
                    if len(results) >= max_results:
                        break

                logger.info(" DDG: %d images for '%s'", len(results), query)
                return results

            except Exception as e:
                logger.warning("DDG image fetch failed: %s", e)
                return []

    def _extract_vqd(self, html: str) -> Optional[str]:
        """Updated for DDG 2024 format changes."""
        patterns = [
            r'vqd=(["\'])([^"\']+)\1',
            r'vqd\\?=\\?"([^"\\]+)',
            r'"vqd"\s*:\s*"([^"]+)"',
            r'vqd="([^"]+)"',
            r"vqd='([^']+)'",
            r'vqd=([\d\-]+)',
            r'"vqd":"([^"]+)"',
        ]
        for pattern in patterns:
            match = re.search(pattern, html)
            if match:
                token = match.group(match.lastindex)
                if token and len(token) > 4:
                    return token
        return None

    # WIKIMEDIA COMMONS (tier-2)
    async def _wikimedia_search(self, query: str, max_results: int = 5) -> List[Dict]:
 
        try:
            search_url = _WIKIMEDIA_SEARCH.format(
                q=quote(query, safe=""),
                n=min(max_results * 2, 20)
            )
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    search_url,
                    headers={"User-Agent": "SmartDocAI/1.0 (educational project)"}
                )
                if resp.status_code != 200:
                    return []

                hits   = resp.json().get("query", {}).get("search", [])
                titles = [h["title"] for h in hits if h.get("title", "").startswith("File:")]
                if not titles:
                    return []

                # Resolve titles to image URLs
                info_url = _WIKIMEDIA_INFO.format(
                    titles=quote("|".join(titles[:max_results]), safe="|:")
                )
                info_resp = await client.get(
                    info_url,
                    headers={"User-Agent": "SmartDocAI/1.0 (educational project)"}
                )
                if info_resp.status_code != 200:
                    return []

                pages   = info_resp.json().get("query", {}).get("pages", {})
                results = []
                for page in pages.values():
                    info = page.get("imageinfo", [{}])
                    if not info:
                        continue
                    img_url = info[0].get("url", "")
                    # Only raster formats — skip SVG/OGV
                    if img_url and any(
                        img_url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")
                    ):
                        results.append({
                            "url":       img_url,
                            "title":     page.get("title", query),
                            "source":    "commons.wikimedia.org",
                            "thumbnail": img_url,
                            "width":     800,
                            "height":    600,
                        })
                    if len(results) >= max_results:
                        break

                logger.info("Wikimedia: %d images for '%s'", len(results), query)
                return results

        except Exception as e:
            logger.warning("Wikimedia error: %s", e)
            return []

    # HELPERS


    def _picsum_fallback(self, query: str, count: int = 4) -> List[Dict]:
        return [
            {
                "url":       _PICSUM.format(seed=f"{query}{i}"),
                "title":     f"Photo {i + 1}",
                "source":    "picsum.photos",
                "thumbnail": _PICSUM.format(seed=f"{query}{i}"),
                "width":     1024,
                "height":    576,
            }
            for i in range(count)
        ]

    def _build_search_query(self, query: str, prefer_diagrams: bool, category: str) -> str:
  
        q = query.strip()

        if category == "Diagrams":
            if "diagram" not in q.lower() and "chart" not in q.lower():
                return f"{q} diagram"
            return q

        if category == "Icons":
            return f"{q} icon"

        if category == "Clip Art":
            return f"{q} clipart"

        if category == "Stickers":
            return f"{q} sticker"

        # Photos / default — return exactly as typed
        # Only add diagram if explicitly searching for a diagram
        if prefer_diagrams and "diagram" not in q.lower():
            explicit_diagram_triggers = [
                "how does", "how do", "explain the architecture",
                "show the pipeline", "data flow", "system design",
            ]
            if any(trigger in q.lower() for trigger in explicit_diagram_triggers):
                return f"{q} diagram"

        return q

    def _extract_topic_query(self, question: str, answer_text: str) -> str:
  
        # Remove question prefixes
        clean = re.sub(
            r'^(what\s+(is|are|does|do)|how\s+(does|do|is|are)|'
            r'explain\s+(the\s+|a\s+)?|describe\s+(the\s+)?|'
            r'tell\s+me\s+about\s+(the\s+)?|what\'s\s+(a\s+|the\s+)?|'
            r'define\s+|summarize\s+|show\s+me\s+)',
            '',
            question.lower().strip(),
            flags=re.IGNORECASE
        ).strip().strip('?.,!')

        # Remove trailing "work(s)" / "mean(s)" etc.
        clean = re.sub(r'\s+(work|works|mean|means|do|does)\s*$', '', clean).strip()

        # Common acronym expansions
        expansions = {
            "rag":  "retrieval augmented generation",
            "llm":  "large language model",
            "nlp":  "natural language processing",
            "ml":   "machine learning",
            "dl":   "deep learning",
            "cnn":  "convolutional neural network",
            "rnn":  "recurrent neural network",
            "gpt":  "generative pretrained transformer",
            "bert": "bidirectional encoder representations",
            "ai":   "artificial intelligence",
        }
        for acronym, full in expansions.items():
            if clean == acronym or clean.startswith(f"{acronym} "):
                clean = full + clean[len(acronym):]
                break

        words = clean.split()[:6]
        base  = " ".join(words).strip("?.,!")

        return base if base else "artificial intelligence diagram"

    def _check_curated(self, query: str) -> Optional[List[Dict]]:
        """Check curated topic images (Wikipedia — always hotlink-safe)."""
        query_lower = query.lower()
        for topic, images in CURATED_TOPIC_IMAGES.items():
            if topic in query_lower or query_lower in topic:
                return images
        return None

    def clear_cache(self):
        self._cache.clear()