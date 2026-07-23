import asyncio
from typing import Dict, Any, Optional
from pathlib import Path

from core.config import Config


class ImageGeneratorV2:

    
    def __init__(self, llm_service, prompt_generator, image_service):

        self.llm = llm_service
        self.prompt_gen = prompt_generator
        self.image_service = image_service
        self.cache_dir = Path("processed_data") / "generated_images"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        print("✓ ImageGeneratorV2 ready (Dedicated AI image generation)")

    # ─────────────────────────────────────────────────────────────────────────
    # MAIN API: Generate image from document
    # ─────────────────────────────────────────────────────────────────────────

    async def generate_from_document(
        self,
        document_content: str,
        user_query: str = "",
        style: str = "digital-art",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """
        Generate AI image from document content.
        
        Flow:
        1. Extract relevant content from document
        2. Use PromptGenerator to create optimized prompt
        3. Generate image using ImageService (HF→Prodia→Pollinations)
        4. Return image URL + metadata
        
        Args:
            document_content: Full or excerpt from document
            user_query: User's request/query
            style: Visual style (digital-art, realistic, anime, cinematic)
            quality: Quality level (high, standard, artistic, minimal)
            
        Returns:
            {
                "success": bool,
                "image_url": str or None,
                "optimized_prompt": str,
                "provider": str,
                "style": str,
                "quality": str,
                "error": str or None
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"🎨 ImageGeneratorV2: Generating AI image from document")
            print(f"{'='*60}")
            print(f"   Query: {user_query[:60] if user_query else 'generic visualization'}...")
            print(f"   Style: {style} | Quality: {quality}")
            
            # Step 1: Prepare document excerpt
            doc_excerpt = document_content[:2000] if len(document_content) > 2000 else document_content
            print(f"\n    Document excerpt: {len(doc_excerpt)} chars")
            
            # Step 2: Generate optimized image prompt
            print(f"   Generating optimized image prompt...")
            
            # Detect visualization type from query if available
            viz_type = self._detect_visualization_type(user_query) or "infographic"
            
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type=viz_type,
                document_content=doc_excerpt,
                analytics_data={},
                user_query=user_query,
                style=style
            )
            
            print(f"   Prompt (type={viz_type}): {prompt_config['prompt'][:80]}...")
            
            # Step 3: Enhance prompt quality
            print(f"   Enhancing prompt quality ({quality})...")
            enhanced_prompt = await self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"],
                quality_level=quality
            )
            
            print(f"   Enhanced: {enhanced_prompt[:80]}...")
            
            # Step 4: Generate image
            print(f"    Generating image...")
            print(f"      Provider priority: HuggingFace → Prodia → Pollinations")
            
            result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style
            )
            
            # Step 5: Extract and return result
            if not result.get("success"):
                print(f"    Image generation failed: {result.get('error', 'unknown')}")
                return {
                    "success": False,
                    "image_url": None,
                    "optimized_prompt": enhanced_prompt,
                    "provider": None,
                    "style": style,
                    "quality": quality,
                    "error": result.get("error", "Image generation failed"),
                }
            
            # Extract image URL
            image_url = None
            if result.get("images") and isinstance(result["images"], list):
                image_url = result["images"][0].get("url") if result["images"][0] else None
            elif result.get("url"):
                image_url = result["url"]
            
            if not image_url:
                print(f"    No image URL in response")
                return {
                    "success": False,
                    "image_url": None,
                    "optimized_prompt": enhanced_prompt,
                    "provider": result.get("provider"),
                    "style": style,
                    "quality": quality,
                    "error": "No image URL returned",
                }
            
            print(f"    SUCCESS: Image generated via {result.get('provider', 'unknown')}")
            print(f"   URL: {image_url[:80]}...")
            print(f"{'='*60}\n")
            
            return {
                "success": True,
                "image_url": image_url,
                "optimized_prompt": enhanced_prompt,
                "provider": result.get("provider", "unknown"),
                "style": style,
                "quality": quality,
                "error": None,
            }
            
        except Exception as e:
            print(f"    Error: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "success": False,
                "image_url": None,
                "optimized_prompt": "",
                "provider": None,
                "style": style,
                "quality": quality,
                "error": str(e),
            }

    # Batch image generation (for slideshows, galleries, etc.)

    async def generate_batch(
        self,
        document_content: str,
        num_images: int = 3,
        style: str = "digital-art",
        quality: str = "standard",
    ) -> Dict[str, Any]:
        """
        Generate multiple images from same document (for galleries/slideshows).
        
        Args:
            document_content: Document text
            num_images: Number of images to generate (default: 3)
            style: Visual style
            quality: Quality level
            
        Returns:
            {
                "success": bool,
                "images": [{"url": str, "prompt": str, "provider": str}, ...],
                "total_generated": int,
                "failed_count": int,
                "error": str or None
            }
        """
        print(f"\n{'='*60}")
        print(f"🎨 ImageGeneratorV2: Batch generation ({num_images} images)")
        print(f"{'='*60}")
        
        images = []
        failed = 0
        
        for i in range(num_images):
            print(f"\n   Image {i+1}/{num_images}...")
            
            # Vary the query slightly for diversity
            query_variants = [
                "detailed visualization",
                "professional infographic",
                "conceptual diagram",
                "summary illustration",
                "analytical representation",
            ]
            variant_query = query_variants[i % len(query_variants)]
            
            result = await self.generate_from_document(
                document_content=document_content,
                user_query=variant_query,
                style=style,
                quality=quality,
            )
            
            if result["success"]:
                images.append({
                    "url": result["image_url"],
                    "prompt": result["optimized_prompt"],
                    "provider": result["provider"],
                })
            else:
                failed += 1
            
            # Small delay between generations to avoid rate limiting
            if i < num_images - 1:
                await asyncio.sleep(1)
        
        print(f"\n{'='*60}")
        print(f" Batch complete: {len(images)} succeeded, {failed} failed")
        print(f"{'='*60}\n")
        
        return {
            "success": len(images) > 0,
            "images": images,
            "total_generated": len(images),
            "failed_count": failed,
            "error": None if images else "All batch generations failed",
        }

    # Utility: Detect visualization type from query

    def _detect_visualization_type(self, query: str) -> Optional[str]:
        """Detect visualization type from query keywords"""
        
        q = query.lower() if query else ""
        
        # Map keywords to visualization types
        viz_keywords = {
            "flowchart": ["flowchart", "flow chart", "workflow", "process", "steps"],
            "comparison": ["comparison", "compare", "vs", "versus", "difference"],
            "mindmap": ["mindmap", "mind map", "concept map", "breakdown"],
            "timeline": ["timeline", "chronological", "history", "events"],
            "dashboard": ["dashboard", "metrics", "analytics", "kpi"],
            "graph": ["graph", "network", "relationship", "connection"],
        }
        
        for viz_type, keywords in viz_keywords.items():
            for keyword in keywords:
                if keyword in q:
                    return viz_type
        
        return None

    # ─────────────────────────────────────────────────────────────────────────
    # Utility: Get generation stats
    # ─────────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        """Return generator statistics"""
        cache_files = list(self.cache_dir.glob("*.jpg")) + list(self.cache_dir.glob("*.png"))
        
        return {
            "generator": "ImageGeneratorV2",
            "status": "ready",
            "cached_images": len(cache_files),
            "cache_dir": str(self.cache_dir),
        }
