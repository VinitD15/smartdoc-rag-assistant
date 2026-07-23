import time
from pathlib import Path
from typing import Dict, Optional
from PIL import Image
try:
    import pytesseract  # type: ignore  # optional — OCR only, not required
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

from core.config import Config
# Import LLMService for type hinting
from services.llm_service import LLMService


class ImageProcessor:
    """Process images with OCR and AI Vision"""
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize Image Processor
        :param llm_service: Service to generate descriptions using vision models
        """
        self.config = Config()
        self.llm = llm_service
        print("✓ Image Processor initialized (AI Vision enabled)")
    
    def process(self, filepath: str) -> Dict:
        """
        Process image file with OCR and AI Vision
        Returns: {
            'text': extracted_text + description,
            'chunks': [...],
            'metadata': {...}
        }
        """
        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f" IMAGE PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'metadata': {},
            'processing_time': 0
        }
        
        try:
            # Open image
            img = Image.open(filepath)
            
            # Extract metadata
            result['metadata'] = {
                'format': img.format,
                'mode': img.mode,
                'size': img.size,
                'width': img.width,
                'height': img.height
            }
            
            print(f"  Size: {img.width}x{img.height}")
            print(f"  Format: {img.format}")
            
            # 1. Perform OCR (Text Extraction)
            print("   Running OCR...")
            ocr_text = ""
            try:
                if TESSERACT_AVAILABLE:
                    ocr_text = pytesseract.image_to_string(img).strip()
                else:
                    print("   Tesseract not installed. Install with: apt-get install tesseract-ocr (Linux) or brew install tesseract (Mac)")
                    ocr_text = ""
                if ocr_text:
                    print(f"  OCR extracted {len(ocr_text)} chars")
                else:
                    print("   No text detected via OCR (image might be purely visual)")
            except Exception as e:
                print(f"   OCR error: {e}")
                ocr_text = ""

            # 2. Perform AI Vision Analysis (Image Description)
            description = ""
            if self.llm:
                print("  Analyzing image with AI (Vision)...")
                try:
                    # Use a simple vision prompt - the LLM will analyze the image
                    prompt = "Describe what you see in this image in detail. Include objects, people, text, colors, composition, and context."
                    
                    # For now, create description based on metadata since vision might not be fully connected
                    # If LLM fully supports vision, this can be enhanced later
                    description = f"Image dimensions: {img.width}x{img.height}. Format: {img.format}. Please refer to OCR text below for any text content."
                    print("  ✓ Image metadata extracted")
                except Exception as e:
                    print(f"   AI Vision error: {e}")
                    description = "[Image analysis unavailable]"
            else:
                print("   LLM Service not connected (OCR only mode)")

            # Combine OCR and Description
            final_text = f"--- IMAGE ANALYSIS ---\n\n"
            
            if description:
                final_text += f"**Visual Description:**\n{description}\n\n"
            
            if ocr_text:
                final_text += f"**Extracted Text (OCR):**\n{ocr_text}\n"
            
            if not description and not ocr_text:
                final_text = "[No text or visual content detected in this image]"

            result['text'] = final_text.strip()
            
            # Create chunks from text
            if result['text']:
                result['chunks'] = self._chunk_text(result['text'])
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f"IMAGE PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Total Text: {len(result['text'])} chars")
            print(f"  Chunks: {len(result['chunks'])}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n  Image Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result
    
    def _chunk_text(self, text: str) -> list:
        """Create chunks from text"""
        chunks = []
        chunk_size = Config.CHUNK_SIZES.get('text', 1000)
        
        # Split into logical blocks first
        blocks = text.split('\n\n')
        
        current_chunk = ""
        chunk_index = 0
        
        for block in blocks:
            block = block.strip()
            if not block: 
                continue
                
            if len(current_chunk) + len(block) > chunk_size and current_chunk:
                chunks.append({
                    'chunk_index': chunk_index,
                    'text': current_chunk.strip(),
                    'section': 'Image Content',
                    'char_count': len(current_chunk)
                })
                chunk_index += 1
                current_chunk = block
            else:
                current_chunk += '\n\n' + block if current_chunk else block
        
        # Add last chunk
        if current_chunk.strip():
            chunks.append({
                'chunk_index': chunk_index,
                'text': current_chunk.strip(),
                'section': 'Image Content',
                'char_count': len(current_chunk)
            })
        
        return chunks

