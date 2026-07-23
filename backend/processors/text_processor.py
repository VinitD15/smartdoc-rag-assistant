import time
from pathlib import Path
from typing import List, Dict

from core.config import Config


class TextProcessor:
    """Process plain text files"""
    
    def __init__(self):
        self.config = Config()
        print("✓ Text Processor initialized")
    
    def process(self, filepath: str) -> Dict:
        """
        Process text file
        Returns: {
            'text': full_text,
            'chunks': [...],
            'metadata': {...}
        }
        """
        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f" TEXT PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'metadata': {},
            'processing_time': 0
        }
        
        try:
            # Read file with encoding detection
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    text = f.read()
            except UnicodeDecodeError:
                with open(filepath, 'r', encoding='latin-1') as f:
                    text = f.read()
            
            result['text'] = text
            
            # Metadata
            result['metadata'] = {
                'filename': Path(filepath).name,
                'size': len(text),
                'lines': len(text.split('\n')),
                'words': len(text.split())
            }
            
            # Create chunks
            result['chunks'] = self._chunk_text(text)
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f" TEXT PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Lines: {result['metadata']['lines']}")
            print(f"  Words: {result['metadata']['words']}")
            print(f"  Characters: {len(text):,}")
            print(f"  Chunks: {len(result['chunks'])}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n Text Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result
    
    def _chunk_text(self, text: str) -> List[Dict]:
        """Create chunks from text"""
        chunks = []
        chunk_size = Config.CHUNK_SIZES['text']
        overlap = Config.CHUNK_SIZES['overlap']
        
        # Split into paragraphs
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        
        if not paragraphs:
            # Split by lines if no paragraphs
            paragraphs = [l.strip() for l in text.split('\n') if l.strip()]
        
        current_chunk = ""
        chunk_index = 0
        
        for para in paragraphs:
            if len(current_chunk) + len(para) > chunk_size and current_chunk:
                chunks.append({
                    'chunk_index': chunk_index,
                    'text': current_chunk.strip(),
                    'section': 'Text Content',
                    'char_count': len(current_chunk)
                })
                chunk_index += 1
                
                # Overlap
                words = current_chunk.split()
                overlap_words = words[-overlap//5:] if len(words) > overlap//5 else []
                current_chunk = ' '.join(overlap_words) + ' ' + para
            else:
                current_chunk += '\n\n' + para if current_chunk else para
        
        # Last chunk
        if current_chunk.strip():
            chunks.append({
                'chunk_index': chunk_index,
                'text': current_chunk.strip(),
                'section': 'Text Content',
                'char_count': len(current_chunk)
            })
        
        return chunks
