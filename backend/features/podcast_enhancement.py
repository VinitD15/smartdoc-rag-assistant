import re
from typing import List, Dict, Optional
import asyncio


def clean_text_universal(raw_text: str) -> str:
    """
    Universal text cleaning for ANY document type.
    Works for: textbooks, research papers, books, reports, articles.

    """
    
    lines = raw_text.split('\n')
    cleaned = []
    
    # Patterns to remove
    patterns_to_remove = [
        r'^Fig\.?\s*\d+',              # Figure references
        r'^Table\s*\d+',               # Table references
        r'^\s*\[\d+\]\s*',             # Citations [1], [2]
        r'^\s*Page\s*\d+\s*$',         # Page numbers
        r'^\s*[–—]\s*$',               # Divider lines
        r'^\s*\d+\s*$',                # Just numbers
        r'^(ABSTRACT|KEYWORDS|REFERENCES|BIBLIOGRAPHY|APPENDIX|INDEX)',
        r'^(Figure|Table|Chart|Graph|Image|Photo)\s*\d+',
        r'^\s*©\s*\d+',                # Copyright notices
        r'^\s*DOI:',                   # DOI references
        r'^\s*http\S+',                # URLs
    ]
    
    prev_blank = False
    for line in lines:
        stripped = line.strip()
        
        # Skip empty lines (but keep one blank)
        if not stripped:
            if not prev_blank:
                cleaned.append('')
            prev_blank = True
            continue
        
        prev_blank = False
        
        # Skip if matches any removal pattern
        skip = False
        for pat in patterns_to_remove:
            if re.match(pat, stripped, re.IGNORECASE):
                skip = True
                break
        
        if skip:
            continue
        
        # Remove inline figure/table references in middle of text
        cleaned_line = re.sub(r'\s*Fig\.?\s*\d+\.?\d*\s*', ' ', line, flags=re.IGNORECASE)
        cleaned_line = re.sub(r'\s*Table\s*\d+\.?\d*\s*', ' ', cleaned_line, flags=re.IGNORECASE)
        cleaned_line = re.sub(r'\s*\[\d+\]\s*', ' ', cleaned_line)
        cleaned_line = re.sub(r'\s+', ' ', cleaned_line)  # Normalize spaces
        
        if cleaned_line.strip():
            cleaned.append(cleaned_line.strip())
    
    return '\n'.join(cleaned).strip()


def extract_paragraphs_by_quality(text: str, min_words: int = 20) -> List[str]:
    """Extract high-quality paragraphs from cleaned text."""
    
    # Split by double newlines (paragraph breaks)
    paras = re.split(r'\n{2,}', text)
    
    quality_paras = []
    for para in paras:
        s = para.strip()
        if not s:
            continue
        
        words = s.split()
        
        # Too short
        if len(words) < min_words:
            continue
        
        # Too long to be a single coherent thought
        if len(words) > 400:
            continue
        
        # Skip if mostly questions (likely exercise)
        question_ratio = s.count('?') / max(1, len(s.split('.')))
        if question_ratio > 0.4:
            continue
        
        # Skip if mostly numbers (likely data table)
        digit_ratio = sum(1 for c in s if c.isdigit()) / len(s)
        if digit_ratio > 0.3:
            continue
        
        quality_paras.append(s)
    
    return quality_paras


async def extract_key_ideas(
    llm_service,
    text: str,
    topic: Optional[str] = None,
    num_ideas: int = 6
) -> List[str]:
 
    
    # Limit text to avoid token limits
    excerpt = text[:2500]
    
    topic_line = f"The document is about: {topic}\n" if topic else ""
    
    prompt = f"""Extract {num_ideas} main ideas from this document.

{topic_line}
Only extract ideas that are:
- Clear and specific
- Not metadata, headers, or figure references
- Substantive and important
- In the document (no invented knowledge)

Document:
{excerpt}

Return exactly {num_ideas} ideas, one per line, starting with "1.", "2.", etc.
Keep each idea to 1-2 sentences.
Start your answer immediately with "1.":
"""
    
    try:
        response = await llm_service.generate(
            prompt,
            system="Extract key ideas from the document. Be specific and factual. Return only the ideas.",
            options={'temperature': 0.7, 'num_predict': 800}
        )
        
        if not response:
            return []
        
        # Parse response
        ideas = []
        for line in response.strip().split('\n'):
            line = line.strip()
            if not line:
                continue
            # Remove number prefix if present
            line = re.sub(r'^[\d.]+\s+', '', line)
            if line and len(line) > 10:
                ideas.append(line)
        
        return ideas[:num_ideas]
    
    except Exception as e:
        print(f"⚠️ Error extracting ideas: {e}")
        return []


def ideas_to_context_string(ideas: List[str]) -> str:
    """Convert extracted ideas into context for podcast generation."""
    
    if not ideas:
        return "(No specific ideas extracted)"
    
    lines = ["KEY IDEAS FROM DOCUMENT:"]
    for i, idea in enumerate(ideas, 1):
        lines.append(f"{i}. {idea}")
    
    return '\n'.join(lines)


# Usage example:
async def test_enhanced_cleaning(llm_service, sample_text: str):
    """Test the enhanced cleaning and idea extraction."""
    
    print("\n" + "="*70)
    print("🧹 TESTING UNIVERSAL TEXT CLEANING")
    print("="*70)
    
    cleaned = clean_text_universal(sample_text)
    print(f"Original: {len(sample_text)} chars")
    print(f"Cleaned:  {len(cleaned)} chars")
    print(f"Removed:  {len(sample_text) - len(cleaned)} chars ({100 * (len(sample_text) - len(cleaned)) / len(sample_text):.1f}%)")
    
    print("\n" + "="*70)
    print(" TESTING KEY IDEA EXTRACTION")
    print("="*70)
    
    ideas = await extract_key_ideas(llm_service, cleaned, num_ideas=5)
    if ideas:
        print(f"\n Extracted {len(ideas)} key ideas:\n")
        for i, idea in enumerate(ideas, 1):
            print(f"{i}. {idea[:100]}...")
    else:
        print("No ideas extracted")
    
    return cleaned, ideas
