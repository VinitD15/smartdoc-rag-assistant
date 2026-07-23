from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from pydantic import BaseModel
from typing import Optional, Dict, Any
import logging
from services.llm_service import LLMService
from services.image_service import ImageService
from features.prompt_generator import PromptGenerator
from features.visual_analytics_generator import VisualAnalyticsGenerator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/visual-analytics", tags=["visual-analytics"])

# Initialize services (these should be injected from main.py)
llm_service = LLMService()
image_service = ImageService()
prompt_generator = PromptGenerator(llm_service)
visual_gen = VisualAnalyticsGenerator(llm_service, image_service)

# REQUEST MODELS

class VisualRequest(BaseModel):
    """Request to generate a visual"""
    visualization_type: str  # "comparison", "flowchart", "mindmap", "timeline", "dashboard", "graph"
    document_content: str
    analytics_data: Optional[Dict[str, Any]] = None
    user_query: Optional[str] = None
    quality: str = "standard"  # high, standard, artistic, minimal
    style: str = "realistic"

class BatchVisualRequest(BaseModel):
    """Request to generate all visuals at once"""
    document_content: str
    analytics_results: Dict[str, Any]
    quality: str = "standard"
    styles: Optional[Dict[str, str]] = None  # Type-specific styles

class CustomVisualRequest(BaseModel):
    """Request to generate custom visual (auto-detect type)"""
    user_request: str
    document_content: str
    analytics_data: Optional[Dict[str, Any]] = None
    quality: str = "standard"

# ENDPOINTS

@router.post("/generate-visual")
async def generate_visual(request: VisualRequest):
   
    try:
        logger.info(f" Generating {request.visualization_type}...")
        
        # Step 1: Generate optimized prompt
        prompt_config = await prompt_generator.generate_visual_prompt(
            visualization_type=request.visualization_type,
            document_content=request.document_content,
            analytics_data=request.analytics_data or {},
            user_query=request.user_query or "",
            style=request.style
        )
        
        # Step 2: Enhance prompt quality
        enhanced_prompt = await prompt_generator.enhance_prompt_quality(
            prompt_config["prompt"],
            quality_level=request.quality
        )
        
        # Step 3: Generate image
        result = await image_service.generate_image(
            prompt=enhanced_prompt,
            style=request.style
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=500,
                detail=f"Image generation failed: {result.get('error')}"
            )
        
        return {
            "image_url": result.get("images", [{}])[0].get("url") if result.get("images") else result.get("url"),
            "prompt_used": enhanced_prompt,
            "original_prompt": prompt_config["prompt"],
            "keywords": prompt_config.get("keywords", []),
            "visualization_type": request.visualization_type,
            "quality": request.quality,
            "provider": result.get("provider"),
            "status": "success"
        }
    
    except Exception as e:
        logger.error(f"Visual generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate/{viz_type}")
async def generate_by_type(
    viz_type: str,
    document_content: str = Query(...),
    user_query: Optional[str] = None,
    quality: str = "standard"
):
   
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


@router.post("/generate-all")
async def generate_all_visuals(request: BatchVisualRequest):
    
    try:
        logger.info(" Generating all 6 visuals in parallel...")
        
        result = await visual_gen.generate_all_visual_analytics(
            document_content=request.document_content,
            analytics_results=request.analytics_results,
            quality=request.quality
        )
        
        return {
            "status": "complete",
            "generated_count": result.get("generated_count", 0),
            "visuals": {
                "comparison": result.get("visual_comparison"),
                "flowchart": result.get("visual_flowchart"),
                "mindmap": result.get("visual_mindmap"),
                "timeline": result.get("visual_timeline"),
                "dashboard": result.get("visual_dashboard"),
                "graph": result.get("visual_graph"),
            },
            "total_time_seconds": result.get("total_time"),
            "errors": result.get("errors")
        }
    
    except Exception as e:
        logger.error(f"Batch generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-custom")
async def generate_custom_visual(request: CustomVisualRequest):
    
    try:
        logger.info(f" Auto-detecting visual type for: {request.user_request[:50]}...")
        
        result = await visual_gen.generate_custom_visual(
            user_request=request.user_request,
            document_content=request.document_content,
            analytics_data=request.analytics_data or {},
            quality=request.quality
        )
        
        return {
            "image_url": result.get("image_url"),
            "detected_type": result.get("visualization_type"),
            "prompt_used": result.get("prompt_used"),
            "confidence": result.get("confidence"),
            "provider": result.get("provider"),
            "status": "success" if result.get("success") else "partial"
        }
    
    except Exception as e:
        logger.error(f"Custom visual error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/supported-types")
async def get_supported_types():
    """List supported visualization types"""
    return {
        "types": [
            {
                "name": "comparison",
                "description": "Side-by-side comparison of entities",
                "use_cases": ["A/B testing", "product comparison", "feature comparison"]
            },
            {
                "name": "flowchart",
                "description": "Process flow and decision trees",
                "use_cases": ["workflows", "procedures", "algorithms"]
            },
            {
                "name": "mindmap",
                "description": "Hierarchical topic breakdown",
                "use_cases": ["brainstorming", "concepts", "structures"]
            },
            {
                "name": "timeline",
                "description": "Chronological visualization",
                "use_cases": ["history", "project phases", "events"]
            },
            {
                "name": "dashboard",
                "description": "Analytics and KPI overview",
                "use_cases": ["metrics", "performance", "analytics"]
            },
            {
                "name": "graph",
                "description": "Network and relationship diagrams",
                "use_cases": ["networks", "connections", "relationships"]
            }
        ],
        "quality_levels": ["high", "standard", "artistic", "minimal"],
        "default_quality": "standard"
    }


@router.get("/health")
async def health_check():
    """Check if visual analytics service is ready"""
    hf_token_set = bool(image_service.hf_token)
    return {
        "status": "ready",
        "service": "VisualAnalyticsGenerator",
        "hf_token_configured": hf_token_set,
        "image_providers": ["huggingface", "prodia", "pollinations"],
        "primary_provider": "huggingface" if hf_token_set else "prodia"
    }



