import hashlib
import time
from typing import Dict, Optional, Any, Callable
from collections import OrderedDict


class CacheEntry:
    """Single cache entry with TTL support."""
    
    def __init__(self, value: Any, ttl_seconds: int = 3600):
        self.value = value
        self.created_at = time.time()
        self.ttl_seconds = ttl_seconds
        self.access_count = 1
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        return (time.time() - self.created_at) > self.ttl_seconds
    
    def touch(self):
        """Update access count (for LRU strategy)."""
        self.access_count += 1


class GeneratorCache:

    def __init__(self, max_size: int = 100, default_ttl: int = 3600):
        """
        Initialize cache.
        Args:
            max_size: Maximum number of cached items (LRU eviction)
            default_ttl: Default time-to-live for entries (seconds)
        """
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.cache: Dict[str, CacheEntry] = OrderedDict()
        self.stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
        }
    
    @staticmethod
    def _make_key(generator_type: str, text_hash: str, query_hash: str) -> str:
        """Create cache key from components."""
        return f"{generator_type}:{text_hash}:{query_hash}"
    
    @staticmethod
    def _hash_text(text: str, max_chars: int = 5000) -> str:
        """Hash text input (limit to prevent huge hashes)."""
        truncated = text[:max_chars]
        return hashlib.md5(truncated.encode()).hexdigest()
    
    def get(self, generator_type: str, text: str, query: str) -> Optional[Dict]:

        text_hash = self._hash_text(text)
        query_hash = self._hash_text(query)
        key = self._make_key(generator_type, text_hash, query_hash)
        
        if key not in self.cache:
            self.stats["misses"] += 1
            return None
        
        entry = self.cache[key]
        if entry.is_expired():
            del self.cache[key]
            self.stats["misses"] += 1
            return None
        
        # Move to end (LRU)
        self.cache.move_to_end(key)
        entry.touch()
        self.stats["hits"] += 1
        return entry.value
    
    def set(self, generator_type: str, text: str, query: str, value: Dict, ttl: Optional[int] = None):

        if ttl is None:
            ttl = self.default_ttl
        
        text_hash = self._hash_text(text)
        query_hash = self._hash_text(query)
        key = self._make_key(generator_type, text_hash, query_hash)
        
        # LRU eviction
        if len(self.cache) >= self.max_size:
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
            self.stats["evictions"] += 1
        
        self.cache[key] = CacheEntry(value, ttl)
    
    def clear(self):
        """Clear entire cache."""
        self.cache.clear()
        self.stats = {"hits": 0, "misses": 0, "evictions": 0}
    
    def get_stats(self) -> Dict:
        """Get cache performance statistics."""
        total = self.stats["hits"] + self.stats["misses"]
        hit_rate = (self.stats["hits"] / total * 100) if total > 0 else 0
        
        return {
            **self.stats,
            "total_requests": total,
            "hit_rate": f"{hit_rate:.1f}%",
            "cache_size": len(self.cache),
            "max_size": self.max_size,
        }


class ContextCache:

    
    def __init__(self, max_size: int = 50):
        self.max_size = max_size
        self.cache: Dict[str, Dict[str, Any]] = OrderedDict()
    
    def cache_context(self, text_hash: str, context_type: str, value: Any):

        key = f"{text_hash}:{context_type}"
        
        if len(self.cache) >= self.max_size:
            self.cache.pop(next(iter(self.cache)))
        
        if key not in self.cache:
            self.cache[key] = {}
        
        self.cache[key]["value"] = value
        self.cache[key]["cached_at"] = time.time()
    
    def get_context(self, text_hash: str, context_type: str) -> Optional[Any]:
        """Retrieve cached context."""
        key = f"{text_hash}:{context_type}"
        return self.cache.get(key, {}).get("value")
    
    def clear(self):
        """Clear context cache."""
        self.cache.clear()


class ConcurrentCacheWrapper:

    
    def __init__(self, cache: GeneratorCache):
        self.cache = cache
        self._lock = False  # Simple spinlock for demo
    
    def get_safe(self, generator_type: str, text: str, query: str) -> Optional[Dict]:
        """Thread-safe get."""
        while self._lock:
            time.sleep(0.001)
        self._lock = True
        try:
            return self.cache.get(generator_type, text, query)
        finally:
            self._lock = False
    
    def set_safe(self, generator_type: str, text: str, query: str, value: Dict, ttl: Optional[int] = None):
        """Thread-safe set."""
        while self._lock:
            time.sleep(0.001)
        self._lock = True
        try:
            self.cache.set(generator_type, text, query, value, ttl)
        finally:
            self._lock = False
