from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import AsyncGenerator, Dict, List, Optional, Tuple

from core.config                 import Config
from core.database               import db
from services.llm_service        import LLMService, USE_GROQ
from services.embedding_service  import EmbeddingService
from services.vector_store       import VectorStore
from services.memory_service     import MemoryService
from processors.document_chunker import DocumentChunker
from services.retrieval_service  import (
    RetrievalService, QueryExpander, BM25,
    CROSS_ENCODER_OK, RERANK_TOP_K,
)

logger = logging.getLogger(__name__)


_GROQ_SAFE_MODE = USE_GROQ   

FEAT_HYDE       = not _GROQ_SAFE_MODE   
FEAT_MULTIQUERY = not _GROQ_SAFE_MODE   
FEAT_REWRITE    = not _GROQ_SAFE_MODE   

logger.info(
    f"RAGPipeline feature flags: "
    f"HyDE={FEAT_HYDE}  MultiQuery={FEAT_MULTIQUERY}  Rewrite={FEAT_REWRITE}  "
    f"(GROQ_SAFE_MODE={_GROQ_SAFE_MODE})"
)

# PROMPTS


HYDE_PROMPT = """\
You are a helpful assistant. Write a SHORT hypothetical passage (3-5 sentences) \
that would perfectly answer this question. Do NOT reference the question itself. \
Write as if you are an expert writing part of a document.

Question: {question}

Hypothetical passage:"""

STANDALONE_PROMPT = """\
Given the conversation history below, rewrite the follow-up question as a \
self-contained question that can be understood without the history.
Return ONLY the rewritten question. No explanation.

History:
{history}

Follow-up: {question}
Standalone question:"""

ANSWER_PROMPT = """\
You are a helpful document Q&A assistant.

INSTRUCTIONS:
- Answer primarily using the document excerpts provided below.
- Be thorough and detailed. Use bullet points for multi-part answers.
- Cite sources as (Page X) or (Page X, Section Y) inline wherever possible.
- If the exact answer is not explicitly stated but can be reasonably inferred from the excerpts, provide the inferred answer and note it as inferred.
- Only if the topic is completely absent from the excerpts, say: "This information is not present in the uploaded document."
- At the very end, on its own line, write one of:
  CONFIDENCE: high   ← if multiple excerpts clearly support the answer
  CONFIDENCE: medium ← if only partial evidence found
  CONFIDENCE: low    ← if answer is inferred or weakly supported

──────────────────────────────
DOCUMENT EXCERPTS:
{context}
──────────────────────────────

QUESTION: {question}

ANSWER:"""

FOLLOWUP_PROMPT = """\
You are a helpful document Q&A assistant continuing a conversation.

CONVERSATION HISTORY:
{history}

INSTRUCTIONS:
- Answer primarily using the document excerpts provided below.
- Cite sources as (Page X) inline where possible.
- If the topic is completely absent from the excerpts, say: "This information is not present in the uploaded document."
- End with one of:  CONFIDENCE: high / medium / low

──────────────────────────────
DOCUMENT EXCERPTS:
{context}
──────────────────────────────

FOLLOW-UP QUESTION: {question}

ANSWER:"""

COMPRESS_PROMPT = """\
Given the question and a document excerpt, return the sentences from the excerpt \
that are relevant or potentially relevant to answering the question.
Be generous — include sentences that provide background context too.
Only return IRRELEVANT if the excerpt is completely unrelated to the question topic.
Return the relevant sentences verbatim. No commentary.

Question: {question}
Excerpt:
{chunk}

Relevant sentences:"""

SUMMARY_PROMPT = """\
Write a clear, structured summary of this document.

DOCUMENT:
{text}

Requirements:
- First line: one sentence stating the document's topic and purpose.
- Then bullet points covering: key findings, data points, conclusions, dates/names.
- Keep under 350 words. Use plain language.

SUMMARY:"""


# CONTEXT ASSEMBLER


class ContextAssembler:
    MAX_CHARS = 14_000

    def assemble(self, chunks: List[Dict]) -> Tuple[str, float]:
        parts:   List[str]   = []
        total:   int         = 0
        scores:  List[float] = []

        for chunk in chunks:
            text    = chunk.get("text", "").strip()
            page    = chunk.get("page_number", "?")
            section = chunk.get("section", "")
            score   = float(chunk.get("relevance_score") or chunk.get("_rrf_score") or 0.0)

            if not text:
                continue

            sec_str = f" | {section}" if section and section not in ("Unknown", "", None) else ""
            block   = f"[Page {page}{sec_str}]\n{text}"

            if total + len(block) > self.MAX_CHARS:
                break

            parts.append(block)
            total += len(block)
            scores.append(score)

        avg_score = sum(scores) / len(scores) if scores else 0.0
        logger.info(f"  Context: {len(parts)} chunks, {total} chars, avg_score={avg_score:.3f}")
        return "\n\n".join(parts), avg_score

    @staticmethod
    def score_to_confidence(avg_score: float, chunk_count: int) -> str:
        if chunk_count >= 3 and avg_score >= 5.0:
            return "high"
        if chunk_count >= 2 and avg_score >= 2.0:
            return "medium"
        return "low"


# 
#  HyDE (only used when FEAT_HYDE is True)


class HyDEExpander:
    def __init__(self, llm: LLMService, embedder: EmbeddingService):
        self.llm      = llm
        self.embedder = embedder

    async def get_hyde_embedding(self, question: str):
        try:
            hyp = await self.llm.generate(
                HYDE_PROMPT.format(question=question),
                temperature=0.3,
                options={"num_predict": 150},
            )
            hyp = (hyp or "").strip()
            if len(hyp) > 40:
                logger.info(f"  HyDE passage ({len(hyp)} chars): {hyp[:80]}…")
                return self.embedder.create_single_embedding(hyp)
        except Exception as e:
            logger.warning(f"  HyDE failed ({e}) — using raw question embedding")
        return self.embedder.create_single_embedding(question)



# Contextual Compression (disabled by default)


class ContextualCompressor:
    COMPRESS_THRESHOLD = 2_000
    MIN_OUTPUT         = 40
    MAX_TO_COMPRESS    = 5

    def __init__(self, llm: LLMService):
        self.llm = llm

    async def compress(self, chunks: List[Dict], question: str) -> List[Dict]:
        compressed = []
        compress_count = 0

        for chunk in chunks:
            text = chunk.get("text", "").strip()

            if len(text) < self.COMPRESS_THRESHOLD or compress_count >= self.MAX_TO_COMPRESS:
                compressed.append(chunk)
                continue

            try:
                result = await self.llm.generate(
                    COMPRESS_PROMPT.format(question=question, chunk=text[:2000]),
                    temperature=0.0,
                    options={"num_predict": 500},
                )
                result = (result or "").strip()
                compress_count += 1

                if result.upper().strip() == "IRRELEVANT":
                    logger.info("  Compression said IRRELEVANT — keeping original chunk")
                    compressed.append(chunk)
                    continue

                if len(result) >= self.MIN_OUTPUT:
                    c = chunk.copy()
                    c["text"] = result
                    compressed.append(c)
                else:
                    compressed.append(chunk)

            except Exception as e:
                logger.warning(f"  Compression failed for chunk: {e}")
                compressed.append(chunk)

        logger.info(f"  Compression: {len(chunks)} → {len(compressed)} chunks")
        return compressed



# Standalone Question Rewriter (only used when FEAT_REWRITE is True)


class StandaloneRewriter:
    def __init__(self, llm: LLMService):
        self.llm = llm

    async def rewrite(self, question: str, history: List[Dict]) -> str:
        # FIX: Skip rewrite on Groq free tier — saves one API call per question
        if not FEAT_REWRITE or not history:
            return question
        history_text = "\n".join(
            f"{t.get('role','').capitalize()}: {t.get('content','')[:200]}"
            for t in history[-4:]
        )
        try:
            rewritten = await self.llm.generate(
                STANDALONE_PROMPT.format(history=history_text, question=question),
                temperature=0.0,
                options={"num_predict": 80},
            )
            rewritten = (rewritten or "").strip()
            if len(rewritten) > 10:
                logger.info(f"  Standalone rewrite: {rewritten[:80]}")
                return rewritten
        except Exception as e:
            logger.warning(f"  Standalone rewrite failed: {e}")
        return question


# PARENT CHUNK STORE


class ParentChunkStore:
    def __init__(self):
        self._store: Dict[str, Dict[int, Dict]] = {}
        try:
            self._cache_dir = Path(str(Config.VECTOR_DB_PATH)) / "parent_chunks"
            self._cache_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"ParentChunkStore cache dir failed: {e}")
            self._cache_dir = None

    def _path(self, doc_id: str) -> Optional[Path]:
        if not self._cache_dir:
            return None
        return self._cache_dir / f"{doc_id.replace('/', '_')}.json"

    def save(self, doc_id: str, parent_chunks: List[Dict]) -> None:
        self._store[doc_id] = {c["chunk_index"]: c for c in parent_chunks}
        p = self._path(doc_id)
        if p:
            try:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(
                        {str(k): v for k, v in self._store[doc_id].items()},
                        f, ensure_ascii=False,
                    )
            except Exception as e:
                logger.warning(f"ParentChunkStore write failed: {e}")

    def get(self, doc_id: str) -> Optional[Dict[int, Dict]]:
        if doc_id in self._store:
            return self._store[doc_id]
        p = self._path(doc_id)
        if p and p.exists():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    loaded = {int(k): v for k, v in json.load(f).items()}
                self._store[doc_id] = loaded
                return loaded
            except Exception as e:
                logger.warning(f"ParentChunkStore read failed: {e}")
        return None

    def clear(self, doc_id: str) -> None:
        self._store.pop(doc_id, None)
        p = self._path(doc_id)
        if p and p.exists():
            try:
                p.unlink()
            except Exception:
                pass

    def get_with_neighbors(
        self, doc_id: str, chunk_index: int, window: int = 1
    ) -> List[Dict]:
        store = self.get(doc_id)
        if not store:
            return []
        result = []
        for offset in range(-window, window + 1):
            neighbor = store.get(chunk_index + offset)
            if neighbor:
                result.append(neighbor)
        return result


_parent_store = ParentChunkStore()


# SMART RETRIEVER


class SmartRetriever:
    SECTION_KEYWORDS = {
        "abstract", "introduction", "overview", "conclusion", "summary",
        "methodology", "method", "result", "discussion", "reference",
        "literature", "background", "objective", "scope", "limitation",
        "chapter", "section", "problem", "statement",
    }

    def __init__(
        self,
        retriever:    RetrievalService,
        vector_store: VectorStore,
        embedder:     EmbeddingService,
        llm:          LLMService,
    ):
        self.retriever    = retriever
        self.vector_store = vector_store
        self.embedder     = embedder
        self.hyde         = HyDEExpander(llm, embedder)
        self.expander     = QueryExpander(llm)

    def _is_section_query(self, query: str) -> bool:
        q = query.lower()
        return (
            re.match(r'^\d+[\.\d]*', q) is not None
            or any(kw in q for kw in self.SECTION_KEYWORDS)
        )

    def _leading_chunks(self, doc_id: str, n: int = 3) -> List[Dict]:
        try:
            seed    = self.embedder.create_single_embedding(
                "introduction abstract overview summary title"
            )
            results = self.vector_store.search(doc_id, seed, top_k=20)
            results.sort(key=lambda c: c.get("chunk_index", 9999))
            return results[:n]
        except Exception:
            return []

    async def retrieve_smart(
        self,
        document_id:    str,
        question:       str,
        parent_store:   Optional[Dict] = None,
        top_k:          int  = RERANK_TOP_K,
        use_reranking:  bool = True,
        use_hyde:       bool = FEAT_HYDE,       
        use_multiquery: bool = FEAT_MULTIQUERY, 
    ) -> List[Dict]:

        all_chunks: List[Dict] = []
        seen_ids:   set        = set()

        # HyDE retrieval (skipped on Groq free tier)
        if use_hyde:
            try:
                hyde_emb = await self.hyde.get_hyde_embedding(question)
                hyde_results = self.vector_store.search(document_id, hyde_emb, top_k=top_k)
                for c in hyde_results:
                    cid = c.get("id") or str(c.get("chunk_index", id(c)))
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        all_chunks.append(c)
            except Exception as e:
                logger.warning(f"  HyDE retrieval failed: {e}")

        # Multi-Query (skipped on Groq free tier)
        if use_multiquery:
            try:
                variants = await self.expander.expand(question)
            except Exception:
                variants = [question]
        else:
            variants = [question]

        for variant in variants:
            try:
                chunks = await self.retriever.retrieve(
                    document_id=document_id,
                    query=variant,
                    parent_store=parent_store,
                    top_k=top_k,
                    use_reranking=use_reranking,
                )
                for c in chunks:
                    cid = c.get("id") or str(c.get("chunk_index", id(c)))
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        all_chunks.append(c)
            except Exception as e:
                logger.warning(f"  Multi-query variant failed: {e}")

        # Fallback: widen search if too few results
        if len(all_chunks) < 5:
            logger.warning("  Too few results — widening search to top_k=80")
            try:
                extra = await self.retriever.retrieve(
                    document_id=document_id, query=question,
                    parent_store=parent_store, top_k=80, use_reranking=False,
                )
                for c in extra:
                    cid = c.get("id") or str(c.get("chunk_index", id(c)))
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        all_chunks.append(c)
            except Exception as e:
                logger.warning(f"  Widened search failed: {e}")

        # Add leading chunks
        for c in self._leading_chunks(document_id, n=3):
            cid = c.get("id") or str(c.get("chunk_index", id(c)))
            if cid not in seen_ids:
                seen_ids.add(cid)
                all_chunks.append(c)

        # Sort: relevance first, then page order
        primary_ids = {
            c.get("id") or str(c.get("chunk_index", id(c)))
            for c in all_chunks[:top_k]
        }
        all_chunks.sort(key=lambda c: (
            0 if (c.get("id") or str(c.get("chunk_index", id(c)))) in primary_ids else 1,
            -(c.get("relevance_score") or c.get("_rrf_score") or 0),
            c.get("page_number", 0),
        ))

        return all_chunks[:top_k]


# MAIN RAG PIPELINE

class RAGPipeline:
    def __init__(self):
        self.llm          = LLMService()
        self.embedder     = EmbeddingService()
        self.vector_store = VectorStore()
        self.memory       = MemoryService()
        self.chunker      = DocumentChunker()
        self.retriever    = RetrievalService(self.llm, self.embedder, self.vector_store)
        self.expander     = QueryExpander(self.llm)
        self.assembler    = ContextAssembler()
        self.parent_store = _parent_store
        self.compressor   = ContextualCompressor(self.llm)
        self.rewriter     = StandaloneRewriter(self.llm)
        self.smart        = SmartRetriever(
            self.retriever, self.vector_store, self.embedder, self.llm
        )
        logger.info(
            f" RAGPipeline ready "
            f"(HyDE={'ON' if FEAT_HYDE else 'OFF'}, "
            f"MultiQuery={'ON' if FEAT_MULTIQUERY else 'OFF'}, "
            f"Rewrite={'ON' if FEAT_REWRITE else 'OFF'})"
        )


    # INGEST


    async def ingest(
        self, document_id: str, raw_text: str, generate_summary: bool = True
    ) -> Dict:
        logger.info(f"📥 INGEST {document_id[:8]}  {len(raw_text):,} chars")

        if not raw_text or len(raw_text.strip()) < 50:
            return {"success": False, "error": "Text too short or empty"}

        try:
            child_chunks, parent_chunks = self.chunker.chunk(raw_text)
            if not child_chunks:
                return {"success": False, "error": "Chunking produced no output"}
            logger.info(f"  Chunks: {len(child_chunks)} child, {len(parent_chunks)} parent")

            embeddings = self.embedder.create_embeddings(
                [c["text"] for c in child_chunks]
            )
            if len(embeddings) == 0:
                return {"success": False, "error": "Embedding failed — check model"}

            ok = self.vector_store.add_document(document_id, child_chunks, embeddings)
            if not ok:
                return {"success": False, "error": "Vector store write failed"}

            db.add_chunks_batch(document_id, child_chunks)
            self.parent_store.save(document_id, parent_chunks)
            self.retriever.invalidate_cache(document_id)

            summary = ""
            if generate_summary:
                summary = await self._generate_summary(raw_text)
                if summary:
                    self.memory.add_document_summary(document_id, summary)

            pages = len({c.get("page_number", 0) for c in child_chunks})
            logger.info(
                f" Ingested: {len(child_chunks)} chunks, "
                f"{len(parent_chunks)} parents, {pages} pages"
            )
            return {
                "success":       True,
                "child_chunks":  len(child_chunks),
                "parent_chunks": len(parent_chunks),
                "pages_covered": pages,
                "summary":       summary,
            }

        except Exception as e:
            logger.error(f"Ingest error: {e}", exc_info=True)
            return {"success": False, "error": str(e)}


    # ANSWER (non-streaming)


    async def answer(
        self,
        document_id:          str,
        question:             str,
        conversation_history: Optional[List[Dict]] = None,
        use_query_expansion:  bool = FEAT_MULTIQUERY,  # FIX: off on Groq
        use_reranking:        bool = True,
        use_compression:      bool = False,
        use_hyde:             bool = FEAT_HYDE,         # FIX: off on Groq
    ) -> Dict:
        logger.info(f"❓ {question[:80]}  doc={document_id[:8]}")

        retrieval_question = await self.rewriter.rewrite(question, conversation_history or [])
        parent_map = self.parent_store.get(document_id)

        raw_chunks = await self.smart.retrieve_smart(
            document_id=document_id,
            question=retrieval_question,
            parent_store=parent_map,
            top_k=RERANK_TOP_K,
            use_reranking=use_reranking,
            use_hyde=use_hyde,
            use_multiquery=use_query_expansion,
        )

        if not raw_chunks:
            logger.warning("  SmartRetriever returned nothing — trying direct retrieval")
            raw_chunks = await self.retriever.retrieve(
                document_id=document_id,
                query=question,
                top_k=30,
                use_reranking=False,
            )

        if not raw_chunks:
            return {
                "answer":      "I could not find relevant information in the document. Please ensure the document was ingested correctly.",
                "sources":     [],
                "chunks_used": 0,
                "confidence":  "low",
            }

        if use_compression and len(raw_chunks) > 0:
            chunks = await self.compressor.compress(raw_chunks, retrieval_question)
            if not chunks:
                chunks = raw_chunks
        else:
            chunks = raw_chunks

        context, avg_score = self.assembler.assemble(chunks)

        if not context.strip():
            logger.error("  Context is empty after assembly!")
            return {
                "answer":      "Document content could not be assembled for this query. Try rephrasing.",
                "sources":     [],
                "chunks_used": 0,
                "confidence":  "low",
            }

        if conversation_history:
            prompt = FOLLOWUP_PROMPT.format(
                history  = self._format_history(conversation_history),
                context  = context,
                question = question,
            )
        else:
            prompt = ANSWER_PROMPT.format(context=context, question=question)

        answer_text = await self.llm.generate(
            prompt, options=Config.MODEL_PARAMS_QA
        )

        if not answer_text or not answer_text.strip():
            answer_text = "The model did not return a response. Please try again."

        confidence, answer_text = self._extract_confidence(answer_text, avg_score, len(chunks))

        self.memory.add_key_insight(
            document_id, f"Q: {question[:50]}", f"A: {answer_text[:200]}"
        )

        return {
            "answer":      answer_text,
            "sources":     self._extract_sources(chunks),
            "chunks_used": len(chunks),
            "confidence":  confidence,
        }

    # ANSWER STREAM


    async def answer_stream(
        self,
        document_id:          str,
        question:             str,
        conversation_history: Optional[List[Dict]] = None,
        use_reranking:        bool = True,
        use_compression:      bool = False,
        use_hyde:             bool = FEAT_HYDE,   # FIX: off on Groq
    ) -> AsyncGenerator[str, None]:

        retrieval_question = await self.rewriter.rewrite(question, conversation_history or [])
        parent_map = self.parent_store.get(document_id)

        raw_chunks = await self.smart.retrieve_smart(
            document_id=document_id,
            question=retrieval_question,
            parent_store=parent_map,
            top_k=RERANK_TOP_K,
            use_reranking=use_reranking,
            use_hyde=use_hyde,
            use_multiquery=FEAT_MULTIQUERY,
        )

        if not raw_chunks:
            raw_chunks = await self.retriever.retrieve(
                document_id=document_id,
                query=question,
                top_k=30,
                use_reranking=False,
            )

        if not raw_chunks:
            yield "I could not find relevant information in the document."
            return

        chunks = raw_chunks
        if use_compression:
            compressed = await self.compressor.compress(raw_chunks, retrieval_question)
            chunks = compressed if compressed else raw_chunks

        context, _ = self.assembler.assemble(chunks)

        if not context.strip():
            yield "Document content could not be assembled. Please try rephrasing your question."
            return

        if conversation_history:
            prompt = FOLLOWUP_PROMPT.format(
                history  = self._format_history(conversation_history),
                context  = context,
                question = question,
            )
        else:
            prompt = ANSWER_PROMPT.format(context=context, question=question)

        collected: List[str] = []

        async for token in self.llm.generate_stream(
            prompt, options=Config.MODEL_PARAMS_QA
        ):
            collected.append(token)
            yield token

        full_answer = "".join(collected)
        if full_answer.strip():
            self.memory.add_key_insight(
                document_id, f"Q: {question[:50]}", f"A: {full_answer[:200]}"
            )


    # HELPERS

    async def _generate_summary(self, text: str) -> str:
        try:
            return await self.llm.generate(
                SUMMARY_PROMPT.format(text=text[:6000]),
                options=Config.MODEL_PARAMS_SUMMARY,
            )
        except Exception as e:
            logger.warning(f"Summary generation failed: {e}")
            return ""

    @staticmethod
    def _extract_confidence(
        answer_text: str, avg_score: float, chunk_count: int
    ) -> Tuple[str, str]:
        confidence = ContextAssembler.score_to_confidence(avg_score, chunk_count)
        cleaned = answer_text

        match = re.search(r'\bCONFIDENCE:\s*(high|medium|low)\b', answer_text, re.I)
        if match:
            confidence = match.group(1).lower()
            cleaned = answer_text[:match.start()].rstrip()

        return confidence, cleaned

    @staticmethod
    def _extract_sources(chunks: List[Dict]) -> List[Dict]:
        seen: set      = set()
        sources: List  = []
        ranked = sorted(
            chunks,
            key=lambda c: -(c.get("relevance_score") or c.get("_rrf_score") or 0)
        )
        for c in ranked:
            p = c.get("page_number", 0)
            if p not in seen:
                seen.add(p)
                sources.append({
                    "page":    p,
                    "section": c.get("section", "Unknown"),
                    "excerpt": (c.get("text") or "")[:150] + "…",
                    "score":   round(
                        float(c.get("relevance_score") or c.get("_rrf_score") or 0), 3
                    ),
                })
        return sorted(sources, key=lambda s: s["page"])

    @staticmethod
    def _format_history(history: List[Dict]) -> str:
        lines = []
        for t in (history or [])[-6:]:
            role    = t.get("role", "user").capitalize()
            content = (t.get("content") or "")[:300]
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def get_document_summary(self, document_id: str) -> str:
        return self.memory.get_context(document_id)

    def delete_document(self, document_id: str) -> bool:
        self.vector_store.delete_document(document_id)
        self.parent_store.clear(document_id)
        self.memory.clear_memory(document_id)
        self.retriever.invalidate_cache(document_id)
        logger.info(f"🗑️  Deleted {document_id}")
        return True

    def health_check(self) -> Dict:
        return {
            "llm":           self.llm.check_ollama(),
            "embedding":     self.embedder.test_embedding(),
            "vector_store":  self.vector_store.get_stats(),
            "cross_encoder": CROSS_ENCODER_OK,
            "chunker":       "ready",
            "retriever":     "ready",
            "features": {
                "hyde":               FEAT_HYDE,
                "multi_query":        FEAT_MULTIQUERY,
                "compression":        False,
                "confidence":         True,
                "standalone_rewrite": FEAT_REWRITE,
                "groq_safe_mode":     _GROQ_SAFE_MODE,
            },
        }