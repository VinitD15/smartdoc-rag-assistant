import time
from pathlib import Path
from typing import List, Dict
from pptx import Presentation

from core.config import Config


class PPTProcessor:
    """Process uploaded PowerPoint presentations for RAG/Analysis"""
    
    def __init__(self):
        self.config = Config()
        print("✓ PowerPoint Processor initialized")
    
    def process(self, filepath: str) -> Dict:
        """
        Process PowerPoint file
        Returns: {
            'text': full_text,
            'chunks': [...],
            'slides': [...],
            'metadata': {...}
        }
        """
        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f" POWERPOINT PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'slides': [],
            'metadata': {},
            'processing_time': 0
        }
        
        try:
            # Load the presentation
            prs = Presentation(filepath)
            
            # Extract metadata
            core_props = prs.core_properties
            result['metadata'] = {
                'title': core_props.title or 'Untitled Presentation',
                'author': core_props.author or 'Unknown',
                'subject': core_props.subject or '',
                'slide_count': len(prs.slides)
            }
            
            all_text = []
            chunk_index = 0
            
            # Process each slide
            for slide_num, slide in enumerate(prs.slides, 1):
                slide_text_parts = []
                slide_title = ""
                
                # Extract text from shapes
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        clean_text = shape.text.strip()
                        
                        if clean_text:
                            # Heuristic: The first non-empty text is often the title
                            if not slide_title:
                                slide_title = clean_text
                            
                            slide_text_parts.append(clean_text)
                
                # Combine all text on this slide
                full_slide_text = '\n'.join(slide_text_parts)
                
                if full_slide_text:
                    # Create a formatted block for the full text context
                    slide_context = f"[SLIDE {slide_num}: {slide_title or 'Untitled'}]\n{full_slide_text}"
                    all_text.append(slide_context)
                    
                    # Create a chunk for this slide
                    result['chunks'].append({
                        'chunk_index': chunk_index,
                        'text': full_slide_text,
                        'section': f'Slide {slide_num}',
                        'page_number': slide_num,
                        'char_count': len(full_slide_text)
                    })
                    chunk_index += 1
                    
                    # Store slide info for potential frontend display
                    result['slides'].append({
                        'slide_number': slide_num,
                        'title': slide_title or f'Slide {slide_num}',
                        'text': full_slide_text
                    })
            
            # Combine all text into a single string for summary generation
            result['text'] = '\n\n---\n\n'.join(all_text)
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f" POWERPOINT PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Slides: {len(prs.slides)}")
            print(f"  Text length: {len(result['text']):,} characters")
            print(f"  Chunks: {len(result['chunks'])}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n  PowerPoint Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result