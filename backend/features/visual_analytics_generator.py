import asyncio
import json
from typing import Dict, Any, Optional, List
from pathlib import Path

from core.config import Config
from features.prompt_generator import PromptGenerator


class VisualAnalyticsGenerator:
    """✨ PHASE 4 NEW FEATURE: Generate visual analytics as images"""
    
    def __init__(self, llm_service, image_service):
        self.llm = llm_service
        self.image_service = image_service
        self.prompt_gen = PromptGenerator(llm_service)
        self.cache_dir = Path("processed_data") / "visual_analytics"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        print("✓ VisualAnalyticsGenerator v1 ready (AI-powered visual analytics)")

    # MAIN API: Generate Visual Analytics


    async def generate_visual_comparison(
        self,
        document_content: str,
        comparison_data: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:

        try:
            # Generate optimized image prompt
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="comparison",
                document_content=document_content,
                analytics_data=comparison_data,
                user_query=user_query,
                style=style,
            )

            # Enhance prompt quality
            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Comparison Image Prompt: {enhanced_prompt[:80]}...")

            # Generate image (skip HuggingFace to preserve credits for actual image generation)
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "comparison",
                "style": style,
                "quality": quality,
                "comparison_data": comparison_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Comparison Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "comparison",
                "fallback": True,
            }

    async def generate_visual_flowchart(
        self,
        document_content: str,
        flowchart_data: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """Generate an AI image of a flowchart process diagram"""
        try:
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="flowchart",
                document_content=document_content,
                analytics_data=flowchart_data,
                user_query=user_query,
                style=style,
            )

            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Flowchart Image Prompt: {enhanced_prompt[:80]}...")

            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "flowchart",
                "style": style,
                "quality": quality,
                "flowchart_data": flowchart_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Flowchart Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "flowchart",
                "fallback": True,
            }

    async def generate_visual_mindmap(
        self,
        document_content: str,
        mindmap_data: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """Generate an AI image of a hierarchical mindmap"""
        try:
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="mindmap",
                document_content=document_content,
                analytics_data=mindmap_data,
                user_query=user_query,
                style=style,
            )

            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Mindmap Image Prompt: {enhanced_prompt[:80]}...")

            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "mindmap",
                "style": style,
                "quality": quality,
                "mindmap_data": mindmap_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Mindmap Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "mindmap",
                "fallback": True,
            }

    async def generate_visual_timeline(
        self,
        document_content: str,
        timeline_data: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """Generate an AI image of a chronological timeline"""
        try:
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="timeline",
                document_content=document_content,
                analytics_data=timeline_data,
                user_query=user_query,
                style=style,
            )

            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Timeline Image Prompt: {enhanced_prompt[:80]}...")

            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "timeline",
                "style": style,
                "quality": quality,
                "timeline_data": timeline_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Timeline Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "timeline",
                "fallback": True,
            }

    async def generate_visual_dashboard(
        self,
        document_content: str,
        dashboard_data: Dict[str, Any],
        user_query: str = "",
        style: str = "modern",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """Generate an AI image of an analytics dashboard"""
        try:
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="dashboard",
                document_content=document_content,
                analytics_data=dashboard_data,
                user_query=user_query,
                style=style,
            )

            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Dashboard Image Prompt: {enhanced_prompt[:80]}...")

            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "dashboard",
                "style": style,
                "quality": quality,
                "dashboard_data": dashboard_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Dashboard Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "dashboard",
                "fallback": True,
            }

    async def generate_visual_graph(
        self,
        document_content: str,
        graph_data: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """Generate an AI image of a network graph"""
        try:
            prompt_config = await self.prompt_gen.generate_visual_prompt(
                visualization_type="graph",
                document_content=document_content,
                analytics_data=graph_data,
                user_query=user_query,
                style=style,
            )

            enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
                prompt_config["prompt"], quality
            )

            print(f" Graph Image Prompt: {enhanced_prompt[:80]}...")

            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": "graph",
                "style": style,
                "quality": quality,
                "graph_data": graph_data,
                "keywords": prompt_config.get("keywords", []),
            }

        except Exception as e:
            print(f" Graph Image Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": "graph",
                "fallback": True,
            }

    # BATCH OPERATION: Generate multiple visualizations at once
  

    async def generate_all_visual_analytics(
        self,
        document_content: str,
        analytics_results: Dict[str, Any],
        user_query: str = "",
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
        """
        Generate visual images for all available analytics in parallel.
        
        Args:
            document_content: Relevant document excerpt
            analytics_results: Dictionary with results from all generators
            user_query: Original user request
            style: Visual style
            quality: Image quality level
        
        Returns:
            {
                "visual_comparison": {...},
                "visual_flowchart": {...},
                "visual_mindmap": {...},
                "visual_timeline": {...},
                "visual_dashboard": {...},
                "status": "complete" or "partial"
            }
        """
        
        results = {}
        tasks = []

        # Queue all image generation tasks
        if "comparison" in analytics_results:
            tasks.append(
                ("visual_comparison", 
                 self.generate_visual_comparison(
                     document_content,
                     analytics_results["comparison"],
                     user_query, style, quality
                 ))
            )

        if "flowchart" in analytics_results:
            tasks.append(
                ("visual_flowchart",
                 self.generate_visual_flowchart(
                     document_content,
                     analytics_results["flowchart"],
                     user_query, style, quality
                 ))
            )

        if "mindmap" in analytics_results:
            tasks.append(
                ("visual_mindmap",
                 self.generate_visual_mindmap(
                     document_content,
                     analytics_results["mindmap"],
                     user_query, style, quality
                 ))
            )

        if "timeline" in analytics_results:
            tasks.append(
                ("visual_timeline",
                 self.generate_visual_timeline(
                     document_content,
                     analytics_results["timeline"],
                     user_query, style, quality
                 ))
            )

        if "graph" in analytics_results:
            tasks.append(
                ("visual_dashboard",
                 self.generate_visual_dashboard(
                     document_content,
                     analytics_results["graph"],
                     user_query, style, quality
                 ))
            )

        # Execute all in parallel
        if tasks:
            print(f" Generating {len(tasks)} visual analytics in parallel...")
            for key, coro in tasks:
                try:
                    result = await coro
                    results[key] = result
                except Exception as e:
                    print(f" Error in {key}: {e}")
                    results[key] = {"error": str(e), "fallback": True}

        results["status"] = "complete" if len(results) == len(tasks) else "partial"
        results["generated_count"] = sum(1 for r in results.values() 
                                        if isinstance(r, dict) and "image_url" in r)

        return results

    # UTILITY: Generate custom visual for user query
  

    async def generate_custom_visual(
        self,
        document_content: str,
        user_request: str,
        analytics_data: Optional[Dict] = None,
        style: str = "infographic",
        quality: str = "high",
    ) -> Dict[str, Any]:
     
        
        # Analyze user request to determine visualization type
        request_lower = user_request.lower()
        
        if any(word in request_lower for word in ["compare", "comparison", "vs", "difference"]):
            viz_type = "comparison"
        elif any(word in request_lower for word in ["flow", "process", "step", "diagram"]):
            viz_type = "flowchart"
        elif any(word in request_lower for word in ["mind", "hierarchy", "structure", "branch"]):
            viz_type = "mindmap"
        elif any(word in request_lower for word in ["time", "timeline", "history", "chronicle"]):
            viz_type = "timeline"
        elif any(word in request_lower for word in ["graph", "network", "relationship", "connection"]):
            viz_type = "graph"
        elif any(word in request_lower for word in ["dashboard", "metric", "analytics", "kpi"]):
            viz_type = "dashboard"
        else:
            viz_type = "infographic"

        # Generate prompt for detected type
        prompt_config = await self.prompt_gen.generate_visual_prompt(
            visualization_type=viz_type,
            document_content=document_content,
            analytics_data=analytics_data,
            user_query=user_request,
            style=style,
        )

        enhanced_prompt = self.prompt_gen.enhance_prompt_quality(
            prompt_config["prompt"], quality
        )

        print(f" Custom Visual ({viz_type}): {enhanced_prompt[:80]}...")

        try:
            # Skip HuggingFace to preserve credits
            image_result = await self.image_service.generate_image(
                prompt=enhanced_prompt,
                style=style,
            )

            return {
                "image_url": image_result.get("url", ""),
                "image_data": image_result,
                "prompt_used": enhanced_prompt,
                "original_prompt": prompt_config["prompt"],
                "visualization_type": viz_type,
                "detected_from_query": user_request,
                "style": style,
                "quality": quality,
            }

        except Exception as e:
            print(f" Custom Visual Gen Error: {e}")
            return {
                "error": str(e),
                "visualization_type": viz_type,
                "fallback": True,
            }
