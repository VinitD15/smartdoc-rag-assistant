import re
from typing import List, Dict, Set, Tuple
from difflib import SequenceMatcher


class SemanticDeduplicator:
  
    
    # Similarity threshold for considering items as duplicates (0.0-1.0)
    SIMILARITY_THRESHOLD = 0.65
    
    @staticmethod
    def string_similarity(a: str, b: str) -> float:
        """Calculate string similarity ratio (0.0-1.0)."""
        if not a or not b:
            return 0.0
        a_lower = a.lower().strip()
        b_lower = b.lower().strip()
        
        # Exact match
        if a_lower == b_lower:
            return 1.0
        
        # Use SequenceMatcher for detailed comparison
        ratio = SequenceMatcher(None, a_lower, b_lower).ratio()
        return ratio
    
    @staticmethod
    def word_overlap_similarity(a: str, b: str) -> float:
        """Calculate word-level overlap (0.0-1.0)."""
        if not a or not b:
            return 0.0
        
        words_a = set(a.lower().split())
        words_b = set(b.lower().split())
        
        if not words_a or not words_b:
            return 0.0
        
        intersection = len(words_a & words_b)
        union = len(words_a | words_b)
        
        return intersection / union if union > 0 else 0.0
    
    @staticmethod
    def semantic_similarity(a: str, b: str) -> float:

        # Strategy 1: Direct string similarity
        string_sim = SemanticDeduplicator.string_similarity(a, b)
        if string_sim >= 0.95:
            return string_sim
        
        # Strategy 2: Word overlap
        word_sim = SemanticDeduplicator.word_overlap_similarity(a, b)
        
        # Strategy 3: Common prefix (for time periods, sequential items)
        a_prefix = a[:4].lower() if len(a) >= 4 else a.lower()
        b_prefix = b[:4].lower() if len(b) >= 4 else b.lower()
        prefix_match = 1.0 if a_prefix == b_prefix and len(a_prefix) > 2 else 0.0
        
        # Weighted average: string (50%), word overlap (40%), prefix (10%)
        combined = (string_sim * 0.5) + (word_sim * 0.4) + (prefix_match * 0.1)
        return combined
    
    @staticmethod
    def deduplicate_list(items: List[str], threshold: float = None) -> List[str]:

        if threshold is None:
            threshold = SemanticDeduplicator.SIMILARITY_THRESHOLD
        
        if not items:
            return []
        
        deduplicated = []
        for item in items:
            is_duplicate = False
            for existing in deduplicated:
                similarity = SemanticDeduplicator.semantic_similarity(item, existing)
                if similarity >= threshold:
                    is_duplicate = True
                    break
            
            if not is_duplicate and item.strip():
                deduplicated.append(item)
        
        return deduplicated
    
    @staticmethod
    def deduplicate_dicts(items: List[Dict], key: str, threshold: float = None) -> List[Dict]:

        if threshold is None:
            threshold = SemanticDeduplicator.SIMILARITY_THRESHOLD
        
        if not items:
            return []
        
        deduplicated = []
        for item in items:
            if not isinstance(item, dict) or key not in item:
                continue
            
            value = str(item.get(key, ""))
            is_duplicate = False
            
            for existing in deduplicated:
                existing_value = str(existing.get(key, ""))
                similarity = SemanticDeduplicator.semantic_similarity(value, existing_value)
                if similarity >= threshold:
                    is_duplicate = True
                    break
            
            if not is_duplicate and value.strip():
                deduplicated.append(item)
        
        return deduplicated
    
    @staticmethod
    def remove_substrings(items: List[str]) -> List[str]:

        result = []
        sorted_items = sorted(items, key=len, reverse=True)  # Longer items first
        
        for item in sorted_items:
            is_substring = False
            for existing in result:
                if item.lower() in existing.lower() and item.lower() != existing.lower():
                    is_substring = True
                    break
            
            if not is_substring:
                result.append(item)
        
        return sorted(result, key=lambda x: items.index(x) if x in items else len(items))


class CachingDeduplicator(SemanticDeduplicator):

    
    def __init__(self, cache_size: int = 1000):
        """Initialize with cache size."""
        self.cache_size = cache_size
        self.similarity_cache: Dict[Tuple[str, str], float] = {}
        self.dedup_cache: Dict[Tuple[tuple, float], List[str]] = {}
    
    def semantic_similarity_cached(self, a: str, b: str) -> float:
        """Calculate similarity with caching."""
        key = tuple(sorted([a.lower(), b.lower()]))
        
        if key in self.similarity_cache:
            return self.similarity_cache[key]
        
        result = self.semantic_similarity(a, b)
        
        # Implement simple LRU eviction
        if len(self.similarity_cache) >= self.cache_size:
            self.similarity_cache.pop(next(iter(self.similarity_cache)))
        
        self.similarity_cache[key] = result
        return result
    
    def deduplicate_list_cached(self, items: List[str], threshold: float = None) -> List[str]:
        """Deduplicate with caching."""
        if threshold is None:
            threshold = self.SIMILARITY_THRESHOLD
        
        cache_key = (tuple(items), threshold)
        if cache_key in self.dedup_cache:
            return self.dedup_cache[cache_key]
        
        result = self.deduplicate_list(items, threshold)
        
        if len(self.dedup_cache) >= self.cache_size:
            self.dedup_cache.pop(next(iter(self.dedup_cache)))
        
        self.dedup_cache[cache_key] = result
        return result
    
    def clear_cache(self):
        """Clear all caches."""
        self.similarity_cache.clear()
        self.dedup_cache.clear()
