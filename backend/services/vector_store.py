import logging
import threading
from typing import Dict, List

import numpy as np

# Compatibility: numpy>=2.0 removed np.float_; ensure chromadb imports still work
if not hasattr(np, "float_"):
    np.float_ = np.float64

import chromadb
from chromadb.config import Settings

from core.config import Config

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self):
        self.lock   = threading.Lock()
        self.client = chromadb.PersistentClient(
            path     = str(Config.VECTOR_DB_PATH),      # always str
            settings = Settings(anonymized_telemetry=False, allow_reset=True),
        )
        try:
            self.collection = self.client.get_or_create_collection(
                name     = "documents",
                metadata = {"hnsw:space": "cosine"},
            )
        except Exception as exc:
            # Auto-heal when the on-disk Chroma schema drifts across versions
            logger.error("Chroma collection init failed (%s); resetting store", exc)
            self.client.reset()
            self.collection = self.client.get_or_create_collection(
                name     = "documents",
                metadata = {"hnsw:space": "cosine"},
            )
        logger.info(f"✓ VectorStore ready  path={Config.VECTOR_DB_PATH}  vectors={self.collection.count()}")

    #  Add 

    def add_document(self, document_id: str, chunks: List[Dict], embeddings) -> bool:
        try:
            if not chunks or embeddings is None:
                logger.warning("No chunks or embeddings to add")
                return False

            emb_list = embeddings.tolist() if isinstance(embeddings, np.ndarray) else list(embeddings)
            if not emb_list or len(chunks) != len(emb_list):
                logger.warning(f"Chunk/embedding mismatch: {len(chunks)} vs {len(emb_list)}")
                return False

            ids, texts, metas, vecs = [], [], [], []
            for i, (chunk, vec) in enumerate(zip(chunks, emb_list)):
                ids.append(f"{document_id}_chunk_{i}")
                texts.append(chunk.get("text", "")[:5000])
                metas.append({
                    "document_id": document_id,
                    "chunk_index": chunk.get("chunk_index", i),
                    "section":     str(chunk.get("section", "Unknown"))[:100],
                    "page_number": int(chunk.get("page_number", 0) or 0),
                    "char_count":  int(chunk.get("char_count", len(chunk.get("text", "")))),
                })
                vecs.append(vec)

            batch_size  = Config.BATCH_SIZE
            total_added = 0
            with self.lock:
                for i in range(0, len(ids), batch_size):
                    end = min(i + batch_size, len(ids))
                    self.collection.add(
                        ids        = ids[i:end],
                        embeddings = vecs[i:end],
                        documents  = texts[i:end],
                        metadatas  = metas[i:end],
                    )
                    total_added += (end - i)

            logger.info(f"✅ Added {total_added} chunks  total_vectors={self.collection.count()}")
            return True

        except Exception as e:
            logger.error(f"VectorStore.add_document error: {e}")
            return False

    #  Search 

    def search(self, document_id: str, query_embedding, top_k: int = 30) -> List[Dict]:
        try:
            if isinstance(query_embedding, np.ndarray):
                query_embedding = query_embedding.tolist()

            # cap to collection size to avoid ChromaDB crash
            total  = self.collection.count()
            safe_k = min(top_k, max(1, total))

            results = self.collection.query(
                query_embeddings = [query_embedding],
                n_results        = safe_k,
                where            = {"document_id": document_id},
            )

            if not results or not results["ids"] or not results["ids"][0]:
                return []

            chunks = []
            for i in range(len(results["ids"][0])):
                chunk = {
                    "id":          results["ids"][0][i],
                    "text":        (results.get("documents") or [[]])[0][i] if results.get("documents") else "",
                    "distance":    (results.get("distances") or [[]])[0][i] if results.get("distances") else 0.0,
                    "document_id": document_id,
                }
                if results.get("metadatas") and results["metadatas"][0]:
                    m = results["metadatas"][0][i]
                    chunk["chunk_index"]  = m.get("chunk_index", i)
                    chunk["section"]      = m.get("section", "Unknown")
                    chunk["page_number"]  = m.get("page_number", 0)
                    chunk["char_count"]   = m.get("char_count", 0)
                chunks.append(chunk)

            logger.info(f"  Vector search: {len(chunks)} hits for doc={document_id[:8]}")
            return chunks

        except Exception as e:
            logger.error(f"VectorStore.search error: {e}")
            return []

    #  Delete 

    def delete_document(self, document_id: str) -> bool:
        try:
            results = self.collection.get(where={"document_id": document_id})
            if results and results["ids"]:
                self.collection.delete(ids=results["ids"])
                logger.info(f"Deleted {len(results['ids'])} vectors for {document_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"VectorStore.delete error: {e}")
            return False

    #  Utils 

    def get_stats(self) -> Dict:
        try:
            return {"total_vectors": self.collection.count(),
                    "collection_name": self.collection.name}
        except Exception as e:
            return {"error": str(e)}

    def reset(self) -> bool:
        try:
            self.client.delete_collection("documents")
            self.collection = self.client.create_collection(
                name="documents", metadata={"hnsw:space": "cosine"}
            )
            return True
        except Exception as e:
            logger.error(f"VectorStore.reset error: {e}")
            return False