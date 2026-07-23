import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


# LIGHTWEIGHT TEXT HELPERS  (kept for backwards compat + keyword fallback)

_STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "have", "has", "do", "does", "did", "will", "would", "could", "should",
    "may", "might", "must", "can", "this", "that", "these", "those",
    "i", "you", "he", "she", "it", "we", "they", "what", "which", "who",
    "about", "also", "some", "its", "into", "more", "over", "such",
}


def detect_topic_from_query(query: str) -> str:

    cleaned = re.sub(
        r"^(podcast\s+(on|about)|generate\s+podcast|create\s+podcast|"
        r"topic\s+(on|about)|chapter\s+(on|about)|story\s+(on|about))\s*:?\s*",
        "",
        query,
        flags=re.IGNORECASE,
    ).strip()
    topic = cleaned.split("\n")[0][:80].strip(".,;:")
    return topic if topic else query[:50]


def extract_topic_keywords(text: str, num_keywords: int = 5) -> List[str]:
    """Top-N content words by frequency (lightweight, no NLP dependency)."""
    words    = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    freq: Dict[str, int] = {}
    for w in words:
        if len(w) > 3 and w not in _STOP_WORDS:
            freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True)[:num_keywords]]


# EMBEDDING HELPERS

def _cosine(a, b) -> float:
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))


def _embed(text: str, embedder) -> Optional[np.ndarray]:
    """Call the embedder with whatever API it exposes."""
    if embedder is None:
        return None
    try:
        vec = embedder.create_single_embedding(text[:512])
        return np.asarray(vec, dtype=np.float32)
    except Exception:
        return None


def _embed_batch(texts: List[str], embedder) -> List[Optional[np.ndarray]]:
    """Batch embed; falls back to individual calls if no batch API."""
    if embedder is None:
        return [None] * len(texts)
    texts = [t[:512] for t in texts]
    try:
        if hasattr(embedder, "create_embeddings"):
            mat = embedder.create_embeddings(texts)
            return [np.asarray(row, dtype=np.float32) for row in mat]
        if hasattr(embedder, "embed_batch"):
            mat = embedder.embed_batch(texts)
            return [np.asarray(row, dtype=np.float32) for row in mat]
    except Exception:
        pass
    return [_embed(t, embedder) for t in texts]


# EMBEDDING-BASED FILTER  (primary class)

class EmbeddingBasedFilter:
 
    def __init__(
        self,
        embedder,
        cosine_threshold:   float = 0.22,
        centroid_threshold: float = 0.80,
        min_keep:           int   = 3,
    ):
        self.embedder            = embedder
        self.cosine_threshold    = cosine_threshold
        self.centroid_threshold  = centroid_threshold
        self.min_keep            = min_keep

    # Public methods

    def filter(
        self,
        chunks:           List[Dict],
        query:            str,
        topic:            Optional[str] = None,
    ) -> List[Dict]:
     
        if not chunks:
            return chunks

        ref_text = f"{topic}: {query}" if topic else query
        ref_emb  = _embed(ref_text, self.embedder)

        if ref_emb is None:
            # No embedder available — use keyword fallback
            return _keyword_filter(chunks, query, self.cosine_threshold, self.min_keep)

        # Step 1 — cosine gate
        chunks = self._cosine_gate(chunks, ref_emb)

        # Step 2 — centroid gate
        chunks = self._centroid_gate(chunks)

        return chunks

    def similarity_scores(self, chunks: List[Dict], query: str) -> List[float]:

        ref_emb = _embed(query, self.embedder)
        if ref_emb is None:
            return [0.0] * len(chunks)
        embs = _embed_batch([c.get("text", "") for c in chunks], self.embedder)
        return [_cosine(ref_emb, e) if e is not None else 0.0 for e in embs]

    #  Private methods 

    def _cosine_gate(self, chunks: List[Dict], ref_emb: np.ndarray) -> List[Dict]:
        texts = [c.get("text", "") for c in chunks]
        embs  = _embed_batch(texts, self.embedder)

        for chunk, emb in zip(chunks, embs):
            chunk["_topic_sim"] = _cosine(ref_emb, emb) if emb is not None else 0.0
            chunk["_chunk_emb"] = emb  # cache for centroid gate

        kept = [c for c in chunks if c["_topic_sim"] >= self.cosine_threshold]

        if len(kept) < self.min_keep:
            # Relax threshold
            relaxed = min(self.cosine_threshold * 0.7, 0.15)
            kept = [c for c in chunks if c["_topic_sim"] >= relaxed]

        if len(kept) < self.min_keep:
            kept = sorted(chunks, key=lambda c: c["_topic_sim"], reverse=True)[: self.min_keep]

        removed = len(chunks) - len(kept)
        if removed:
            print(f"  Cosine gate: {len(chunks)} → {len(kept)} chunks ({removed} removed)")
        return kept

    def _centroid_gate(self, chunks: List[Dict]) -> List[Dict]:
        if len(chunks) < 3:
            return chunks

        embs_valid = [
            (i, np.asarray(c["_chunk_emb"], dtype=np.float32))
            for i, c in enumerate(chunks)
            if c.get("_chunk_emb") is not None
        ]
        if len(embs_valid) < 2:
            return chunks

        indices, embs = zip(*embs_valid)
        centroid = np.mean(np.stack(embs), axis=0)
        dists    = [_cosine(centroid, e) for e in embs]
        mean_d   = float(np.mean(dists))

        # Map back: non-embedded chunks get mean_d so they pass by default
        centroid_sim = {idx: d for idx, d in zip(indices, dists)}
        for i, c in enumerate(chunks):
            c["_centroid_sim"] = centroid_sim.get(i, mean_d)

        kept = [
            c for c in chunks
            if c["_centroid_sim"] >= self.centroid_threshold * mean_d
        ]

        if len(kept) < self.min_keep:
            kept = sorted(chunks, key=lambda c: c.get("_centroid_sim", 0), reverse=True)[
                : self.min_keep
            ]

        removed = len(chunks) - len(kept)
        if removed:
            print(f"  Centroid gate: {len(chunks)} → {len(kept)} chunks ({removed} removed)")
        return kept



# KEYWORD FALLBACK  (used when no embedder is available)


def _keyword_similarity(query: str, chunk_text: str) -> float:
    """Jaccard similarity on top-5 content keywords (fast, no ML required)."""
    qk = set(extract_topic_keywords(query, 3))
    ck = set(extract_topic_keywords(chunk_text, 5))
    if not qk or not ck:
        return 0.0
    score = len(qk & ck) / len(qk | ck)
    # Boost if the detected topic name appears verbatim in the chunk
    topic = detect_topic_from_query(query)
    if topic.lower() in chunk_text.lower():
        score = min(1.0, score + 0.3)
    return score


def _keyword_filter(
    chunks:     List[Dict],
    query:      str,
    threshold:  float,
    min_keep:   int,
) -> List[Dict]:
    scored = []
    for chunk in chunks:
        text = (
            chunk.get("page_content", "")
            or chunk.get("text", "")
            or str(chunk)
        )
        scored.append((chunk, _keyword_similarity(query, text)))

    kept = [c for c, s in scored if s >= threshold]
    if len(kept) < min_keep:
        kept = [c for c, _ in sorted(scored, key=lambda x: x[1], reverse=True)[:min_keep]]
    return kept


# BACKWARDS-COMPATIBLE PUBLIC API

def calculate_semantic_similarity(
    query: str,
    chunk: str,
    embeddings_func=None,     # kept for backwards compat — ignored
    embedder=None,            # NEW: pass your EmbeddingService here
) -> float:

    if embedder is not None:
        q_emb = _embed(query, embedder)
        c_emb = _embed(chunk, embedder)
        if q_emb is not None and c_emb is not None:
            return _cosine(q_emb, c_emb)
    return _keyword_similarity(query, chunk)


def filter_chunks_by_topic(
    chunks:               List[Dict],
    query:                str,
    similarity_threshold: float = 0.22,
    max_chunks:           int   = 5,
    embedder=None,        # NEW: pass your EmbeddingService here
) -> List[Dict]:
   
    if not chunks:
        return []

    if embedder is not None:
        f = EmbeddingBasedFilter(
            embedder,
            cosine_threshold=similarity_threshold,
            min_keep=min(2, max_chunks),
        )
        result = f.filter(chunks, query)
        # Respect max_chunks
        if len(result) > max_chunks:
            result = sorted(result, key=lambda c: c.get("_topic_sim", 0), reverse=True)[
                :max_chunks
            ]
        _print_filter_summary(chunks, result)
        return result

    # Keyword fallback 
    scored = []
    for chunk in chunks:
        content = (
            chunk.get("page_content", "")
            if isinstance(chunk, dict)
            else str(chunk)
        ) or chunk.get("text", "")

        sim = _keyword_similarity(query, content)
        scored.append({"original": chunk, "similarity": sim})

    relevant = [s for s in scored if s["similarity"] >= similarity_threshold]
    if len(relevant) < 2:
        relevant = sorted(scored, key=lambda x: x["similarity"], reverse=True)[:max_chunks]
    else:
        relevant = sorted(relevant, key=lambda x: x["similarity"], reverse=True)[:max_chunks]

    result = [s["original"] for s in relevant]
    _print_filter_summary(chunks, result)
    return result


def ensure_topic_consistency(
    chunks:  List[Dict],
    embedder=None,        # NEW: pass your EmbeddingService here
) -> Tuple[List[Dict], bool]:

    if len(chunks) < 2:
        return chunks, True

    if embedder is not None:
        texts = [
            (chunk.get("page_content", "") or chunk.get("text", "") or str(chunk))
            for chunk in chunks
        ]
        embs = _embed_batch(texts, embedder)
        valid = [(c, e) for c, e in zip(chunks, embs) if e is not None]
        if len(valid) < 2:
            return chunks, True

        cs, es = zip(*valid)
        centroid = np.mean(np.stack(es), axis=0)
        sims     = [_cosine(centroid, e) for e in es]
        mean_sim = float(np.mean(sims))
        min_sim  = float(np.min(sims))

        # Consistent if the worst chunk is still 65% as similar as the average
        is_consistent = min_sim >= 0.65 * mean_sim
        if not is_consistent:
            print(f" Topic Consistency Warning (embedding): min_sim={min_sim:.2f} mean={mean_sim:.2f}")
            print("    Some chunks may be from different topics!")
        return chunks, is_consistent

    # Keyword fallback 
    chunk_keywords = []
    all_keywords   = []
    for chunk in chunks:
        content = (
            chunk.get("page_content", "") if isinstance(chunk, dict) else str(chunk)
        )
        kws = extract_topic_keywords(content, 4)
        chunk_keywords.append(set(kws))
        all_keywords.extend(kws)

    common_kws        = chunk_keywords[0]
    for kws in chunk_keywords[1:]:
        common_kws = common_kws & kws

    consistency_score = len(common_kws) / max(1, len(all_keywords) // len(chunks))
    is_consistent     = consistency_score > 0.2

    if not is_consistent:
        print(f"Topic Consistency Warning: {consistency_score:.2f}")
        print("    Chunks may be from different topics!")

    return chunks, is_consistent


def _print_filter_summary(original: List[Dict], final: List[Dict]) -> None:
    removed = len(original) - len(final)
    print(f"\n📊 Topic Filter Results:")
    print(f"  Input chunks: {len(original)}")
    print(f"  Filtered chunks: {len(final)}")
    print(f"  Removed: {removed} (off-topic or low relevance)")
    if final:
        sims = [c.get("_topic_sim", 0.0) for c in final]
        print(f"  Top relevance: {max(sims):.2f}")
        print(f"  Min relevance: {min(sims):.2f}")

# INTEGRATION WRAPPER 

def retrieve_topic_aware(
    vectorstore,
    query:                str,
    k:                    int   = 5,
    similarity_threshold: float = 0.22,
    embedder=None,        # NEW: pass your EmbeddingService here for best results
) -> List:

    initial_k = min(k * 3, 20)   # fetch more to filter

    try:
        results = vectorstore.similarity_search_with_score(query, k=initial_k)
        chunks  = [doc for doc, _ in results]
    except Exception:
        chunks = vectorstore.similarity_search(query, k=initial_k)

    if not chunks:
        return []

    filtered = filter_chunks_by_topic(
        chunks,
        query,
        similarity_threshold=similarity_threshold,
        max_chunks=k,
        embedder=embedder,
    )

    consistent_chunks, is_consistent = ensure_topic_consistency(filtered, embedder=embedder)

    if not is_consistent:
        print("  WARNING: Retrieved chunks may be from different topics!")
        print("    Reduce initial_k or lower similarity_threshold to filter more aggressively.")

    return consistent_chunks



# DEBUG HELPERS  (unchanged from v1)

def analyze_chunk_topics(chunks: List) -> Dict[str, List[str]]:
    """Group chunks by detected topic — useful for debugging topic mixing."""
    topics: Dict[str, List[str]] = {}
    for i, chunk in enumerate(chunks):
        content  = chunk.get("page_content", str(chunk)) if isinstance(chunk, dict) else str(chunk)
        keywords = extract_topic_keywords(content, 3)
        topic_name = keywords[0] if keywords else f"topic_{i}"
        topics.setdefault(topic_name, []).append(f"Chunk {i}: {content[:100]}...")
    return topics


def print_topic_analysis(chunks: List, embedder=None) -> None:
    """Print analysis of topics in retrieved chunks, with optional embedding similarity."""
    topics = analyze_chunk_topics(chunks)
    print("\n TOPIC ANALYSIS OF RETRIEVED CHUNKS:")
    print("=" * 70)
    for topic, chunk_list in topics.items():
        print(f"\n Topic: {topic.upper()}")
        for chunk_desc in chunk_list:
            print(f"   • {chunk_desc}")
    print(f"\n Summary: {len(topics)} different topics detected")
    if len(topics) > 1:
        print("  WARNING: Multiple topics mixed in retrieved chunks!")
        print("   This will result in incoherent podcast / answer.")
    else:
        print(" Good: All chunks belong to same topic")
    if embedder is not None:
        print("\n Embedding similarities:")
        texts = [
            (c.get("page_content", "") or c.get("text", "") or str(c))
            for c in chunks
        ]
        embs = _embed_batch(texts, embedder)
        valid = [(t, e) for t, e in zip(texts, embs) if e is not None]
        if len(valid) >= 2:
            _, embs_v = zip(*valid)
            centroid  = np.mean(np.stack(embs_v), axis=0)
            for i, (t, e) in enumerate(valid):
                print(f"   Chunk {i}: centroid_sim={_cosine(centroid, e):.3f}  '{t[:60]}...'")
    print("=" * 70)