import time
from pathlib import Path
from typing import List, Dict
from docx import Document
import re

from core.config import Config


class WordProcessor:
    """Process Word documents"""
    
    def __init__(self):
        self.config = Config()
        print("✓ Word Processor initialized")
    
    def process(self, filepath: str) -> Dict:
        """
        Process Word document
        Returns: {
            'text': full_text,
            'chunks': [...],
            'tables': [...],
            'metadata': {...},
            'sections': [...]
        }
        """
        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f" WORD PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'tables': [],
            'metadata': {},
            'sections': [],
            'pages': 0,
            'processing_time': 0
        }
        
        try:
            doc = Document(filepath)
            
            # Extract metadata
            core_props = doc.core_properties
            result['metadata'] = {
                'title': core_props.title or '',
                'author': core_props.author or '',
                'subject': core_props.subject or '',
                'created': str(core_props.created) if core_props.created else '',
                'modified': str(core_props.modified) if core_props.modified else ''
            }
            
            # Extract text from paragraphs
            all_text = []
            current_section = "Main Content"
            chunk_index = 0
            
            for para in doc.paragraphs:
                text = para.text.strip()
                
                if not text:
                    continue
                
                # Check if this is a heading (section)
                if para.style.name.startswith('Heading'):
                    current_section = text
                    result['sections'].append(text)
                    all_text.append(f"\n[{text}]\n")
                else:
                    all_text.append(text)
                
                # Create chunk from paragraph
                if len(text) > Config.CHUNK_SIZES['min_chunk']:
                    result['chunks'].append({
                        'chunk_index': chunk_index,
                        'text': text,
                        'section': current_section,
                        'char_count': len(text)
                    })
                    chunk_index += 1
            
            # Extract tables
            for table_idx, table in enumerate(doc.tables):
                table_data = []
                for row in table.rows:
                    row_data = [cell.text for cell in row.cells]
                    table_data.append(row_data)
                
                if table_data:
                    result['tables'].append({
                        'table_index': table_idx,
                        'data': table_data,
                        'text_representation': self._table_to_text(table_data)
                    })
            
            # Combine all text
            result['text'] = '\n'.join(all_text)
            
            # Estimate pages (rough: 500 words per page)
            word_count = len(result['text'].split())
            result['pages'] = max(1, word_count // 500)
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f" WORD PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Paragraphs: {len(doc.paragraphs)}")
            print(f"  Text length: {len(result['text']):,} characters")
            print(f"  Chunks: {len(result['chunks'])}")
            print(f"  Tables: {len(result['tables'])}")
            print(f"  Sections: {len(result['sections'])}")
            print(f"  Estimated pages: {result['pages']}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n Word Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result
    
    def _table_to_text(self, table: List[List]) -> str:
        """Convert table to markdown-style text"""
        if not table or len(table) == 0:
            return ""
        
        lines = []
        
        # Header
        if len(table) > 0:
            header = ' | '.join(str(cell) for cell in table[0])
            lines.append(header)
            lines.append('-' * len(header))
        
        # Rows
        for row in table[1:]:
            row_text = ' | '.join(str(cell) for cell in row)
            lines.append(row_text)
        
        return '\n'.join(lines)
