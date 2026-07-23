import asyncio
from typing import Dict, Optional, List

from services.llm_service import LLMService
from features.podcast_script_generator import PodcastScriptGenerator
from features.podcast_enhancement import (
    clean_text_universal,
    extract_key_ideas,
)


class EnhancedPodcastGenerator:

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service
        self.script_gen = PodcastScriptGenerator(llm_service)
    
    async def generate_podcast_enhanced(
        self,
        document_id: str,
        text: str,
        duration_minutes: int = 5,
        style: str = "conversational",
        topic: str = "",
        extract_ideas: bool = True,  # NEW: two-stage approach
    ) -> Optional[Dict]:

        
        print("\n" + "="*70)
        print("🎙️  ENHANCED PODCAST GENERATION PIPELINE")
        print("="*70)
        
    
        # STEP 1: UNIVERSAL TEXT CLEANING
    
        
        print("\n Step 1: Universal Text Cleaning...")
        cleaned_text = clean_text_universal(text)
        noise_reduction = 100 * (len(text) - len(cleaned_text)) / len(text)
        print(f"  Removed {noise_reduction:.1f}% noise")
        print(f"  Cleaned text: {len(cleaned_text):,} chars")
        
        
        # STEP 2: EXTRACT KEY IDEAS (optional two-stage approach)
        
        key_ideas = []
        if extract_ideas:
            print("\n Step 2: Extracting Key Ideas...")
            try:
                key_ideas = await extract_key_ideas(
                    self.llm,
                    cleaned_text,
                    topic=topic if topic else None,
                    num_ideas=5
                )
                if key_ideas:
                    print(f"   Extracted {len(key_ideas)} key ideas")
            except Exception as e:
                print(f"   Idea extraction skipped: {e}")

        # STEP 3: GENERATE PODCAST SCRIPT

        
        print("\n Step 3: Generating Podcast Script...")
        try:
            result = await self.script_gen.generate_script(
                text=cleaned_text,  # Use cleaned text (KEY IMPROVEMENT)
                duration_minutes=duration_minutes,
                style=style,
                topic=topic,
            )
            
            if result and result.get('segments'):
                print(f"   Generated {len(result['segments'])} segments")
                print(f"   Word count: {result.get('word_count', 0)}")
                
                # Attach metadata
                result['enhanced_metadata'] = {
                    'cleaning_noise_reduction_percent': noise_reduction,
                    'key_ideas_count': len(key_ideas),
                    'key_ideas': key_ideas,
                    'pipeline_used': 'enhanced_v2',
                }
                
                return result
            else:
                print("    Script generation returned no segments")
                return None
        
        except Exception as e:
            print(f"  ❌ Error: {e}")
            return None



