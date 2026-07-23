"""
Universal Topic Extraction & Filtering Utility
===============================================

Provides shared, consistent topic extraction and text filtering for ALL visualization generators.
This ensures every file (flowchart, mindmap, summary, ppt, etc.) uses the same improved logic.

Key Features:
- Preserves full topic phrases (doesn't break them into fragments)
- Multi-word phrase extraction (2-word, 3-word combinations)
- Phrase-length weighted scoring (longer phrases score higher = more relevant)
- Consistent filtering across all generators
"""

import re
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

# Stop words to skip during individual keyword extraction
_STOP = {
    "a", "an", "the", "and", "or", "but", "is", "are", "was", "were",
    "be", "been", "am", "have", "has", "had", "do", "does", "did",
    "will", "would", "could", "should", "may", "might", "must", "can",
    "of", "in", "on", "at", "to", "for", "with", "by", "from", "as",
    "it", "its", "this", "that", "these", "those", "i", "you", "he", "she", "we", "they",
    "what", "which", "who", "when", "where", "why", "how", "not", "no", "yes",
}


def extract_topic(query: str) -> str:
    """
    Extract the main topic from a user query.
    
    Examples:
        "create a flowchart of xyz" → "xyz"
        "generate timeline about world war 2" → "world war 2"
        "show me a mindmap of ai language coach working" → "ai language coach working"
        "compare x and y" → "x and y"
    
    ✨ IMPROVED: Preserves full multi-word phrases instead of breaking them apart.
    """
    if not query or len(query.strip()) < 2:
        return ""

    # Remove common visualization type keywords
    query_lower = query.lower()
    viz_prefixes = [
        "create a flowchart of", "create flowchart of",
        "make a flowchart of", "make flowchart of",
        "generate a flowchart of", "generate flowchart of",
        "create a mindmap of", "create mindmap of",
        "make a mindmap of", "make mindmap of",
        "generate a mindmap of", "generate mindmap of",
        "create a timeline of", "create timeline of",
        "make a timeline of", "make timeline of",
        "generate a timeline of", "generate timeline of",
        "create a timeline about", "make a timeline about",
        "generate a timeline about",
        "create a dashboard of", "create dashboard of",
        "make a dashboard of", "make dashboard of",
        "generate a dashboard of", "generate dashboard of",
        "compare", "comparison of", "comparison between",
        "summarize", "summary of", "summary about",
        "show me", "tell me about", "explain",
        "create a graph of", "create graph of",
        "generate a graph of", "generate graph of",
        "make a graph of", "make graph of",
    ]

    topic = query
    for prefix in viz_prefixes:
        if query_lower.startswith(prefix):
            topic = query[len(prefix):].strip()
            break

    # Remove trailing question marks or periods
    topic = topic.rstrip("?.,;!").strip()

    # Reject if result is just a viz type name
    _VIZ_NAMES = {
        "flowchart", "mindmap", "mind map", "timeline", "dashboard",
        "analytics", "graph", "comparison", "process", "chart", "diagram",
        "metrics", "flow chart", "flow diagram", "mind-map",
    }
    if topic.lower() in _VIZ_NAMES:
        return ""

    # ✨ KEEP the full topic phrase to preserve meaning
    # Don't strip stop words here - filtering will handle it
    # Example: "working of ai language coach" stays intact
    # The filter will find paragraphs mentioning these key phrase components
    
    return topic


def build_weighted_keywords(topic: str) -> List[str]:
    """
    Build keyword list from topic with multi-word phrase prioritization.
    
    Strategy:
    1. Extract 3-word phrases (highest priority)
    2. Extract 2-word phrases (medium priority)
    3. Add individual non-stop words (lower priority)
    4. Add full topic phrase as fallback
    
    Returns: List of keywords ordered by specificity (longer/more specific first)
    
    Example:
        topic = "ai language coach working"
        Result = [
            "ai language coach",           # full phrase
            "language coach working",      # 3-word
            "ai language coach",           # 3-word again (overlaps ok)
            "ai language",                 # 2-word
            "language coach",              # 2-word
            "coach working",               # 2-word
            "language",                    # individual (long enough)
            "coach",                       # individual
            "working"                      # individual
        ]
    """
    if not topic or len(topic.strip()) < 2:
        return []

    # Split and clean
    raw_words = [
        w.lower().rstrip(".,;!?")
        for w in topic.split()
        if len(w) > 2
    ]

    if not raw_words:
        return [topic.lower()]

    keywords: List[str] = []

    # 3-word phrases (highest priority)
    for i in range(len(raw_words) - 2):
        kw = " ".join(raw_words[i:i+3])
        if kw not in keywords:
            keywords.append(kw)

    # 2-word phrases (medium priority)
    for i in range(len(raw_words) - 1):
        kw = " ".join(raw_words[i:i+2])
        if kw not in keywords:
            keywords.append(kw)

    # Individual words (lower priority) - skip stop words
    for w in raw_words:
        if w not in _STOP and len(w) > 2 and w not in keywords:
            keywords.append(w)

    # Full topic as fallback
    topic_lower = topic.lower()
    if topic_lower not in keywords:
        keywords.append(topic_lower)

    return keywords


def filter_text_for_topic(text: str, topic: str, min_filtered: int = 300, max_context: int = 4000) -> str:
    """
    Return only the portions of the document relevant to `topic`.

    Algorithm:
      1. Extract keywords from topic (with multi-word phrase prioritization)
      2. Score every paragraph: hits = weighted sum of keywords found
      3. Sort paragraphs by score descending
      4. Return top-scoring paragraphs up to max_context chars
      5. If result < min_filtered chars, topic was not found → return full text (truncated)
      6. Prepend header lines that mention the topic

    Multi-word phrases get higher weights:
      - "ai language coach" (3 words) = weight 3
      - "language coach" (2 words) = weight 2
      - "coach" (1 word) = weight 1

    This ensures generators receive FOCUSED content, not the whole document.
    
    Args:
        text: Full document text
        topic: Topic to filter for
        min_filtered: Minimum chars to consider filter successful (default 300)
        max_context: Maximum chars to return (default 4000)
    
    Returns:
        Filtered text with paragraphs ordered by relevance to topic
    """
    if not topic or len(topic.strip()) < 2:
        return text[:max_context]

    keywords = build_weighted_keywords(topic)
    if not keywords:
        return text[:max_context]

    # Split into paragraphs (handle various newline styles)
    paragraphs = re.split(r'\n{2,}|\n(?=\s*\n)', text)

    # Score and collect paragraphs
    scored: List[Tuple[int, str]] = []
    for para in paragraphs:
        para = para.strip()
        if len(para) < 15:
            continue
        
        p_lower = para.lower()
        
        # Score: weighted by keyword length (longer = more specific = higher weight)
        hits = 0
        for kw in keywords:
            if kw in p_lower:
                weight = len(kw.split())  # "ai language coach" = weight 3
                hits += weight
        
        if hits > 0:
            scored.append((hits, para))

    # Sort by relevance (highest score first)
    scored.sort(key=lambda x: x[0], reverse=True)

    filtered_parts: List[str] = [p for _, p in scored]

    # Extract header context (first 30 lines that mention keywords)
    header_lines: List[str] = []
    for line in text.split('\n')[:30]:
        l = line.strip()
        if not l or len(l) < 5:
            continue
        l_lower = l.lower()
        if any(kw in l_lower for kw in keywords):
            header_lines.append(l)
            if len(header_lines) >= 5:
                break

    # Combine: header first, then relevance-sorted paragraphs
    if header_lines:
        header_section = "TOPIC CONTEXT:\n" + "\n".join(header_lines)
        filtered_parts = [header_section] + filtered_parts

    filtered = "\n\n".join(filtered_parts)

    # Check if we got meaningful results
    if len(filtered.strip()) < min_filtered:
        logger.warning(
            "Topic '%s' filter returned only %d chars — using full text",
            topic, len(filtered)
        )
        return text[:max_context]

    logger.info(
        "Filtered: %d → %d chars (topic='%s', keywords=%d, phrase_weight=yes)",
        len(text), len(filtered), topic, len(keywords)
    )

    # Truncate to max if needed
    if len(filtered) > max_context:
        filtered = filtered[:max_context]
        # Try to end at paragraph boundary
        last_newline = filtered.rfind('\n\n')
        if last_newline > max_context * 0.8:
            filtered = filtered[:last_newline]

    return filtered
