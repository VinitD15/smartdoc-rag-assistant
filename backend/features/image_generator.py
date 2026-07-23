import json
import asyncio
import re
from typing import List, Dict, Any, Optional
from core.database import db


class ImageGenerator:
    def __init__(self, llm_service, image_service, web_image_search_service=None):
        self.llm           = llm_service
        self.image_service = image_service
        self.web_search    = web_image_search_service
        print(" Image Generator v3 (Context-Aware + Web Search) initialized")

  
    # FEATURE 1: AI Image Generation from Document Content

    async def generate_from_document(
        self,
        document_id: str,
        user_prompt: str,
        style: str = "realistic",
        use_case: str = "general",
    ) -> Dict[str, Any]:
  
        try:
            chunks = db.get_document_chunks(document_id)
            if not chunks:
                # No document? Generate directly from user prompt
                print(" No chunks found — generating from user prompt directly")
                return await self.image_service.generate_image(
                    prompt=user_prompt, style=style
                )

            context_text = "\n".join([c["text"] for c in chunks[:15]])[:3000]

            # FIX: Prompt explicitly asks for an IMAGE DESCRIPTION, not a document summary
            llm_prompt = f"""You are an AI art director writing Stable Diffusion prompts.

USER REQUEST: "{user_prompt}"

DOCUMENT EXCERPT:
{context_text}

Write a SHORT image generation prompt (max 50 words) that:
- Describes a VISUAL SCENE or OBJECT related to the user's request AND the document topic
- Uses concrete visual details: colors, lighting, composition, subjects, style
- Ends with style keywords like: photorealistic, 8k, sharp focus, professional

Examples of GOOD prompts:
- "Friendly AI robot tutor helping student at desk, digital classroom, warm lighting, photorealistic"
- "Language learning app interface on tablet, student smiling, modern office, sharp focus, 8k"

Output ONLY the prompt. No preamble. No quotes. No explanation."""

            smart_visual_prompt = await self.llm.generate(llm_prompt)
            smart_visual_prompt = smart_visual_prompt.strip().replace('"', '').replace("'", "")

            # Reject LLM output that is clearly a document description, not an image prompt
            BAD_PHRASES = [
                "the document", "this document", "the text", "the paper",
                "the article", "the study", "according to", "discusses",
                "explains how", "the author",
            ]
            if any(p in smart_visual_prompt.lower() for p in BAD_PHRASES):
                print(f"  LLM returned a document summary — using user prompt directly")
                smart_visual_prompt = user_prompt

            print(f" Visual Prompt: {smart_visual_prompt[:100]}…")

            result = await self.image_service.generate_image(
                prompt=smart_visual_prompt,
                style=style,
            )
            result["generated_prompt"] = smart_visual_prompt
            result["mode"]             = "ai_generated"
            return result

        except Exception as e:
            print(f" Image Gen Error: {e}")
            # Fallback: generate from raw user prompt
            try:
                return await self.image_service.generate_image(
                    prompt=user_prompt, style=style
                )
            except Exception:
                return {"success": False, "error": str(e), "images": []}

    
    # FEATURE 2: Web Image Search
  
    async def search_web_for_topic(
        self,
        query:           str,
        max_results:     int  = 3,
        prefer_diagrams: bool = True,
        category:        str  = "Photos",
    ) -> List[Dict]:
        if not self.web_search:
            print(" WebImageSearchService not configured")
            return []
        # FIX: Pass category so _build_search_query behaves correctly
        return await self.web_search.search(
            query           = query,
            max_results     = max_results,
            prefer_diagrams = prefer_diagrams,
            category        = category,
        )

    async def get_images_for_answer(
        self,
        question:    str,
        answer_text: str,
        max_images:  int = 3,
    ) -> List[Dict]:
        if not self.web_search:
            return []
        return await self.web_search.search_for_answer(
            question    = question,
            answer_text = answer_text,
            max_images  = max_images,
        )

    # FEATURE 3: Batch Slide Images (AI Generated)

    async def generate_slide_images(
        self,
        document_id: str,
        num_images:  int = 5,
    ) -> List[Dict]:
        try:
            chunks = db.get_document_chunks(document_id)
            if not chunks:
                return []

            context_text = "\n".join([c["text"] for c in chunks[:30]])[:4000]

            llm_prompt = f"""Analyze the following text and generate {num_images} distinct image prompts
for a professional presentation slide deck.

TEXT CONTENT:
{context_text}

RESPONSE FORMAT — return ONLY a valid JSON array of strings, no markdown, no explanation:
["prompt 1", "prompt 2", ...]

RULES:
- Each prompt must describe a specific VISUAL scene (not abstract words)
- Style: professional, corporate, photorealistic or digital art
- No text or words visible in the images
- Each prompt max 100 words
"""
            response = await self.llm.generate(llm_prompt)

            try:
                clean = response.strip()
                clean = clean.replace("```json", "").replace("```", "").strip()
                start = clean.find("[")
                end   = clean.rfind("]") + 1
                if start != -1 and end > start:
                    clean = clean[start:end]
                prompts_list = json.loads(clean)
                if not isinstance(prompts_list, list):
                    raise ValueError("Not a list")
            except Exception as parse_err:
                print(f" Slide prompt JSON parse failed ({parse_err}), using defaults")
                topic_hint   = context_text[:40].replace("\n", " ")
                prompts_list = [
                    f"Abstract professional presentation background related to {topic_hint}, slide {i + 1}"
                    for i in range(num_images)
                ]

            results = []
            for prompt in prompts_list[:num_images]:
                if not isinstance(prompt, str) or not prompt.strip():
                    continue
                try:
                    img_result = await asyncio.wait_for(
                        self.image_service.generate_image(
                            prompt=prompt.strip(),
                            style="digital-art",
                        ),
                        timeout=90.0,   # FIX: 90s for Pollinations (was 60s)
                    )
                    if img_result.get("success"):
                        img_result["mode"] = "ai_generated"
                        results.append(img_result)
                except asyncio.TimeoutError:
                    print(f" Slide image timeout for: {prompt[:40]}")
                except Exception as e:
                    print(f" Slide image error: {e}")

            return results

        except Exception as e:
            print(f" Slide Image Gen Error: {e}")
            return []


    # FEATURE 4: Get Document Figures (Extracted from PDF/DOCX)
    async def get_document_figures(self, document_id: str) -> List[Dict]:

        try:
            chunks  = db.get_document_chunks(document_id)
            figures = []
            seen_urls: set = set()

            for chunk in chunks:
                meta = chunk.get("metadata") or {}
                for key in ("image_path", "figure_url", "figure_path"):
                    img = meta.get(key)
                    if img and img not in seen_urls:
                        seen_urls.add(img)
                        figures.append({
                            "url":     img if img.startswith("http") else f"/static/{img}",
                            "caption": meta.get("caption", f"Figure from page {chunk.get('page_number', '?')}"),
                            "page":    chunk.get("page_number", 0),
                        })
                for img in (meta.get("images") or []):
                    url = img if isinstance(img, str) else img.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        figures.append({
                            "url":     url if url.startswith("http") else f"/static/{url}",
                            "caption": img.get("caption", "") if isinstance(img, dict) else "",
                            "page":    chunk.get("page_number", 0),
                        })

            if figures:
                return sorted(figures, key=lambda x: x["page"])

            # Fallback: scan static/doc-images
            doc = db.get_document(document_id)
            if doc:
                from pathlib import Path
                stem    = Path(doc["filename"]).stem
                img_dir = Path("static") / "doc-images" / stem
                if img_dir.exists():
                    for img_path in sorted(img_dir.glob("*.png")):
                        parts    = img_path.stem.split("_")
                        page_num = 0
                        try:
                            page_num = int(parts[0].replace("page", ""))
                        except (ValueError, IndexError):
                            pass
                        figures.append({
                            "url":     f"/static/doc-images/{stem}/{img_path.name}",
                            "caption": f"Page {page_num}",
                            "page":    page_num,
                        })

            return figures

        except Exception as e:
            print(f" Could not retrieve document figures: {e}")
            return []