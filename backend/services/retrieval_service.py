from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import numpy as np

from core.database              import db
from services.llm_service       import LLMService
from services.embedding_service import EmbeddingService
from services.vector_store      import VectorStore

logger = logging.getLogger(__name__)

#  Config
VECTOR_TOP_K         = 80
BM25_TOP_K           = 50
TAIL_PIN_N           = 10
TAIL_PIN_MIN_SCORE   = 0.01  
RERANK_TOP_K         = 30
RRF_K                = 60
RRF_VEC_W            = 0.6
RRF_BM25_W           = 0.4


TOPIC_COSINE_THRESH  = 0.22   
TOPIC_COSINE_RELAX   = 0.15   
CENTROID_THRESH      = 0.80   
TOPIC_MIN_CHUNKS     = 3      

# CrossEncoder      
try:
    from sentence_transformers import CrossEncoder as _CE
    _cross_encoder   = _CE("cross-encoder/ms-marco-MiniLM-L-6-v2")
    CROSS_ENCODER_OK = True
    logger.info("✓ CrossEncoder loaded")
except Exception as _err:
    _cross_encoder   = None
    CROSS_ENCODER_OK = False
    logger.warning(f"CrossEncoder unavailable ({_err}) — using RRF fallback")


# HELPERS

def _cosine(a, b) -> float:
    """Cosine similarity between two vectors (numpy-free-safe)."""
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    denom = (np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9
    return float(np.dot(a, b) / denom)


# CROSS ENCODER RERANKER

class CrossEncoderReranker:
    def rerank(
        self, query: str, chunks: List[Dict], top_k: int = RERANK_TOP_K
    ) -> List[Dict]:
        if not chunks:
            return []
        cands = chunks[:min(len(chunks), 80)]
        if CROSS_ENCODER_OK and _cross_encoder:
            try:
                pairs  = [[query, c.get("text", "")[:512]] for c in cands]
                scores = _cross_encoder.predict(pairs)
                for c, s in zip(cands, scores):
                    c["relevance_score"] = float(s)
            except Exception as e:
                logger.warning(f"CrossEncoder predict failed: {e} — using RRF fallback")
                for c in cands:
                    c["relevance_score"] = c.get("_rrf_score", 0.0) * 10
        else:
            for c in cands:
                c["relevance_score"] = c.get("_rrf_score", 0.0) * 10
        cands.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
        return cands[:top_k]


# BM25 

class BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.corpus:  List[List[str]] = []
        self.idf:     Dict[str, float] = {}
        self.doc_len: List[int]        = []
        self.avg_len: float            = 0.0
        self.n:       int              = 0

    def _tok(self, text: str) -> List[str]:
        unigrams = re.findall(r'[\w\.]+', text.lower())
        bigrams  = [f"{a}_{b}" for a, b in zip(unigrams, unigrams[1:])]
        return unigrams + bigrams

    def index(self, docs: List[str]) -> None:
        self.corpus  = [self._tok(d) for d in docs]
        self.n       = len(self.corpus)
        self.doc_len = [len(d) for d in self.corpus]
        self.avg_len = sum(self.doc_len) / max(self.n, 1)
        df: Dict[str, int] = defaultdict(int)
        for doc in self.corpus:
            for w in set(doc):
                df[w] += 1
        self.idf = {
            w: math.log((self.n - f + 0.5) / (f + 0.5) + 1)
            for w, f in df.items()
        }

    def score(self, query: str, idx: int) -> float:
        tokens = self._tok(query)
        doc    = self.corpus[idx]
        dl     = self.doc_len[idx]
        tf: Dict[str, int] = defaultdict(int)
        for w in doc:
            tf[w] += 1
        s = 0.0
        for t in tokens:
            if t not in self.idf:
                continue
            f   = tf[t]
            num = f * (self.k1 + 1)
            den = f + self.k1 * (1 - self.b + self.b * dl / max(self.avg_len, 1))
            s  += self.idf[t] * num / (den + 1e-9)
        return s

    def search(self, query: str, top_k: int = 20) -> List[Tuple[int, float]]:
        scored = [(i, self.score(query, i)) for i in range(self.n)]
        scored.sort(key=lambda x: x[1], reverse=True)
        top = [(i, s) for i, s in scored[:top_k] if s > 0]
        if top:
            max_s = top[0][1]
            min_s = top[-1][1]
            rng   = max(max_s - min_s, 1e-9)
            top   = [(i, (s - min_s) / rng) for i, s in top]
        return top


# RRF (weighted)

def reciprocal_rank_fusion(
    *ranked_lists_with_weights: Tuple[List[str], float],
    k: int = RRF_K,
) -> List[Tuple[str, float]]:
    scores: Dict[str, float] = defaultdict(float)
    for lst, weight in ranked_lists_with_weights:
        for rank, item in enumerate(lst):
            scores[item] += weight / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


# RETRIEVAL SERVICE

class RetrievalService:
    def __init__(
        self,
        llm:          LLMService,
        embedder:     EmbeddingService,
        vector_store: VectorStore,
    ):
        self.llm          = llm
        self.embedder     = embedder
        self.vector_store = vector_store
        self.reranker     = CrossEncoderReranker()
        self._bm25_cache: Dict[str, Tuple[BM25, List[Dict]]] = {}
        logger.info("✓ RetrievalService v4 ready (cosine topic filter + centroid consistency)")

    def invalidate_cache(self, document_id: str) -> None:
        self._bm25_cache.pop(document_id, None)
        logger.info(f"  BM25 cache invalidated for {document_id[:8]}")

    # Embedding helpers 

    def _embed_texts(self, texts: List[str]) -> List[np.ndarray]:
        """
        Batch-embed a list of texts.
        Tries the batch API first; falls back to individual calls.
        Returns a list of 1-D float32 numpy arrays.
        """
        texts = [t[:512] for t in texts]   # safety truncation
        try:
            if hasattr(self.embedder, "create_embeddings"):
                # EmbeddingService.create_embeddings returns ndarray (N, dim)
                result = self.embedder.create_embeddings(texts)
                return [np.asarray(row, dtype=np.float32) for row in result]
            if hasattr(self.embedder, "embed_batch"):
                result = self.embedder.embed_batch(texts)
                return [np.asarray(row, dtype=np.float32) for row in result]
        except Exception as e:
            logger.debug(f"Batch embed failed ({e}), falling back to individual")
        return [
            np.asarray(self.embedder.create_single_embedding(t), dtype=np.float32)
            for t in texts
        ]

    #  BM25 helpers

    def _get_bm25(self, document_id: str, vec_results: List[Dict]) -> Tuple[BM25, List[Dict]]:
        if document_id in self._bm25_cache:
            bm25, corpus = self._bm25_cache[document_id]
            logger.info(f"  BM25 cache hit: {len(corpus)} chunks")
            return bm25, corpus

        all_db = db.get_document_chunks(document_id)
        corpus = all_db if all_db else vec_results
        bm25   = BM25()
        bm25.index([c.get("text", "") for c in corpus])
        self._bm25_cache[document_id] = (bm25, corpus)
        logger.info(f"  BM25 index built: {len(corpus)} chunks")
        return bm25, corpus

    # Topic filter (FIX: replaces missing step)

    def _cosine_filter(
        self,
        chunks:          List[Dict],
        query_embedding: np.ndarray,
        threshold:       float = TOPIC_COSINE_THRESH,
        min_keep:        int   = TOPIC_MIN_CHUNKS,
    ) -> List[Dict]:
        
        if not chunks:
            return chunks

        texts = [c.get("text", "") for c in chunks]
        embs  = self._embed_texts(texts)
        q_vec = np.asarray(query_embedding, dtype=np.float32)

        for chunk, emb in zip(chunks, embs):
            chunk["_topic_sim"] = _cosine(q_vec, emb)

        filtered = [c for c in chunks if c["_topic_sim"] >= threshold]

        if len(filtered) < min_keep:
            logger.warning(
                f"  Cosine filter (threshold={threshold:.2f}) kept only "
                f"{len(filtered)}/{len(chunks)} chunks — relaxing to {TOPIC_COSINE_RELAX:.2f}"
            )
            filtered = [c for c in chunks if c["_topic_sim"] >= TOPIC_COSINE_RELAX]

        if len(filtered) < min_keep:
            # Last resort: take the top min_keep by similarity regardless of threshold
            logger.warning(
                f"  Relaxed filter still only kept {len(filtered)} — "
                f"using top-{min_keep} fallback"
            )
            filtered = sorted(chunks, key=lambda c: c["_topic_sim"], reverse=True)[:min_keep]

        removed = len(chunks) - len(filtered)
        if removed:
            logger.info(
                f"  Cosine topic filter: {len(chunks)} → {len(filtered)} chunks "
                f"({removed} off-topic removed)"
            )
        return filtered

    def _centroid_consistency_filter(
        self,
        chunks:    List[Dict],
        threshold: float = CENTROID_THRESH,
        min_keep:  int   = TOPIC_MIN_CHUNKS,
    ) -> List[Dict]:
       
        if len(chunks) < 3:
            return chunks

        # Collect embeddings (already computed if cosine filter ran)
        embs = []
        need_recompute = False
        for c in chunks:
            if "_chunk_emb" in c:
                embs.append(np.asarray(c["_chunk_emb"], dtype=np.float32))
            else:
                need_recompute = True
                break

        if need_recompute:
            texts = [c.get("text", "") for c in chunks]
            embs  = self._embed_texts(texts)
            for c, e in zip(chunks, embs):
                c["_chunk_emb"] = e

        centroid = np.mean(np.stack(embs), axis=0)
        dists    = [_cosine(centroid, e) for e in embs]
        mean_d   = float(np.mean(dists))

        kept = []
        for chunk, d in zip(chunks, dists):
            chunk["_centroid_sim"] = d
            # Keep if similarity >= threshold * mean similarity
            if d >= threshold * mean_d:
                kept.append(chunk)

        if len(kept) < min_keep:
            # Relax: return top min_keep by centroid similarity
            kept = sorted(chunks, key=lambda c: c.get("_centroid_sim", 0), reverse=True)[:min_keep]

        removed = len(chunks) - len(kept)
        if removed:
            logger.info(f"  Centroid consistency filter: removed {removed} outlier chunks")
        return kept

    #  Public API

    async def retrieve(
        self,
        document_id:      str,
        query:            str,
        parent_store:     Optional[Dict[int, Dict]] = None,
        top_k:            int  = RERANK_TOP_K,
        use_reranking:    bool = True,
        use_topic_filter: bool = True,
        topic:            Optional[str] = None,
    ) -> List[Dict]:
        return self._retrieve_core(
            document_id=document_id,
            query=query,
            query_embedding=self.embedder.create_single_embedding(query),
            parent_store=parent_store,
            top_k=top_k,
            use_reranking=use_reranking,
            use_topic_filter=use_topic_filter,
            topic=topic,
        )

    def retrieve_sync(
        self,
        document_id:      str,
        query:            str,
        parent_store:     Optional[Dict[int, Dict]] = None,
        top_k:            int  = RERANK_TOP_K,
        use_reranking:    bool = True,
        use_topic_filter: bool = True,
        topic:            Optional[str] = None,
    ) -> List[Dict]:
        return self._retrieve_core(
            document_id=document_id,
            query=query,
            query_embedding=self.embedder.create_single_embedding(query),
            parent_store=parent_store,
            top_k=top_k,
            use_reranking=use_reranking,
            use_topic_filter=use_topic_filter,
            topic=topic,
        )

    #  Core pipeline 

    def _retrieve_core(
        self,
        document_id:      str,
        query:            str,
        query_embedding,
        parent_store:     Optional[Dict[int, Dict]],
        top_k:            int,
        use_reranking:    bool,
        use_topic_filter: bool = True,
        topic:            Optional[str] = None,
    ) -> List[Dict]:

    
        effective_query_str = f"{topic}: {query}" if topic else query
        if topic:
            effective_embedding = np.asarray(
                self.embedder.create_single_embedding(effective_query_str),
                dtype=np.float32,
            )
            logger.info(f"  Topic-biased embedding: '{topic}'")
        else:
            effective_embedding = np.asarray(query_embedding, dtype=np.float32)

        # Step 1: Vector search (use original query embedding for recall)
        vec_results = self.vector_store.search(
            document_id, query_embedding, top_k=VECTOR_TOP_K
        )
        if not vec_results:
            logger.warning(f"  Vector search returned nothing for doc={document_id[:8]}")
            return []

        # Step 2: BM25 search
        bm25, corpus = self._get_bm25(document_id, vec_results)
        bm25_hits    = bm25.search(query, top_k=BM25_TOP_K)
        bm25_results = []
        for idx, score in bm25_hits:
            if idx < len(corpus):
                c = corpus[idx].copy()
                c["_bm25_score"] = score
                bm25_results.append(c)

        # Step 3: Tail pin — 
     
        sorted_corpus     = sorted(corpus, key=lambda c: c.get("chunk_index") or 0)
        tail_candidates   = sorted_corpus[-TAIL_PIN_N:]

        # Step 4: Assign RRF IDs
        for i, c in enumerate(vec_results):
            c["_rrf_id"] = c.get("id") or f"v{i}"
        for c in bm25_results:
            c["_rrf_id"] = c.get("id") or f"b{c.get('chunk_index', 0)}"

        # Step 5: Weighted RRF fusion
        fused_scores = reciprocal_rank_fusion(
            ([c["_rrf_id"] for c in vec_results],  RRF_VEC_W),
            ([c["_rrf_id"] for c in bm25_results], RRF_BM25_W),
        )

        id_map: Dict[str, Dict] = {}
        for c in vec_results + bm25_results:
            id_map.setdefault(c["_rrf_id"], c)

        fused_chunks: List[Dict] = []
        for cid, rrf_score in fused_scores:
            if cid in id_map:
                id_map[cid]["_rrf_score"] = rrf_score
                fused_chunks.append(id_map[cid])

        # Step 6: Add tail chunks — ONLY if they have a meaningful RRF score
        seen_texts = {c.get("text", "")[:60] for c in fused_chunks}
        for tc in tail_candidates:
            key = tc.get("text", "")[:60]
            if key not in seen_texts:
                # Compute whether this tail chunk appeared in BM25 or vector results
                tc_id = tc.get("id", "")
                rrf   = id_map.get(tc_id, {}).get("_rrf_score", 0.0)
                if rrf >= TAIL_PIN_MIN_SCORE:   # FIX: only pin if it earned a score
                    tc = tc.copy()
                    tc["_rrf_score"] = rrf
                    tc["_tail_pin"]  = True
                    fused_chunks.append(tc)
                    seen_texts.add(key)

        # Step 7: Rerank
        if use_reranking and len(fused_chunks) > top_k:
            final = self.reranker.rerank(query, fused_chunks, top_k=top_k)
        else:
            final = fused_chunks[:top_k]


        if use_topic_filter:
            pre = len(final)
            final = self._cosine_filter(final, effective_embedding)
            final = self._centroid_consistency_filter(final)
            if len(final) < pre:
                logger.info(
                    f"  Topic filter total: {pre} → {len(final)} chunks kept"
                )

        # Step 8: Parent expansion
        if parent_store:
            final = self._expand_parents(final, parent_store)

        # Step 9: Dedup + sort
        final = self._dedup_sort(final)
        pages = sorted({c.get("page_number") for c in final if c.get("page_number")})
        logger.info(f"  Retrieved {len(final)} chunks  pages={pages}")
        return final

    # Post-processing helpers 

    def _expand_parents(
        self, chunks: List[Dict], parent_store: Dict[int, Dict]
    ) -> List[Dict]:
        expanded, seen = [], set()
        for c in chunks:
            pidx = c.get("parent_index")
            if pidx is not None and pidx in parent_store and pidx not in seen:
                p = parent_store[pidx].copy()
                p["relevance_score"] = c.get("relevance_score", 0)
                p["_source"] = "parent_expanded"
                expanded.append(p)
                seen.add(pidx)
            else:
                expanded.append(c)
        return expanded

    @staticmethod
    def _dedup_sort(chunks: List[Dict]) -> List[Dict]:
        seen_txt: List[str] = []
        unique: List[Dict]  = []
        for c in chunks:
            txt     = c.get("text", "")
            words_c = set(txt.split())
            duplicate = any(
                len(words_c & set(s.split())) / max(len(words_c | set(s.split())), 1) > 0.88
                for s in seen_txt
            )
            if not duplicate:
                unique.append(c)
                seen_txt.append(txt)
        unique.sort(key=lambda c: (
            c.get("page_number") or 0,
            c.get("chunk_index") or 0,
        ))
        return unique


# QUERY EXPANDER


class QueryExpander:
    PROMPT = (
        "You are a search query optimizer.\n"
        "Original question: {query}\n\n"
        "Generate 3 alternative phrasings that capture the same intent.\n"
        "Output ONLY 3 lines, one phrasing per line. No numbering. No commentary.\n"
        "Make each phrasing meaningfully different — vary vocabulary, not just word order."
    )

    def __init__(self, llm: LLMService):
        self.llm = llm

    async def expand(self, query: str) -> List[str]:
        try:
            resp = await self.llm.generate(
                self.PROMPT.format(query=query),
                temperature=0.4,
                options={"num_predict": 120},
            )
            variants = [l.strip() for l in resp.strip().splitlines() if len(l.strip()) > 10]
            result   = [query] + variants[:3]
            logger.info(f"  Query expanded: {len(result)} variants")
            return result
        except Exception as e:
            logger.warning(f"Query expansion failed: {e}")
            return [query]