import os
os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = "300"

import logging
import threading
import numpy as np
from typing import List

import torch
from sentence_transformers import SentenceTransformer

from core.config import Config

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self):
        self.lock       = threading.Lock()
        self.model_name = Config.EMBEDDING_MODEL
        self.device     = "cuda" if torch.cuda.is_available() else "cpu"
        self.batch_size = Config.EMBEDDING_BATCH_SIZE

        logger.info(f"Loading embedding model: {self.model_name} on {self.device}...")
        for attempt in range(3):
            try:
                self.model = SentenceTransformer(self.model_name, device=self.device)
                logger.info(f"✓ Embedding Service ready  dim={Config.EMBEDDING_DIMENSION}  device={self.device}")
                break
            except Exception as e:
                logger.error(f"Load attempt {attempt+1} failed: {e}")
                if attempt == 2:
                    raise

    def _clean(self, texts: List[str]) -> List[str]:
        out = []
        for i, t in enumerate(texts):
            if t is None:
                out.append(" ")
            elif isinstance(t, str):
                out.append((t[:2000].strip() or " "))
            else:
                out.append((str(t)[:2000].strip() or " "))
        return out

    def create_embeddings(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.array([])
        cleaned = self._clean(texts)
        try:
            with self.lock:
                embeddings = self.model.encode(
                    cleaned,
                    batch_size         = self.batch_size,
                    show_progress_bar  = len(cleaned) > 50,
                    convert_to_numpy   = True,
                    normalize_embeddings = True,
                )
            logger.info(f"✓ Embedded {len(embeddings)} chunks, shape={embeddings.shape}")
            return embeddings
        except Exception as e:
            logger.error(f"Embedding error: {e}")
            return np.array([])

    def create_single_embedding(self, text: str) -> np.ndarray:
        if not text or not isinstance(text, str):
            text = " "
        result = self.create_embeddings([text])
        if len(result) == 0:
            return np.zeros(Config.EMBEDDING_DIMENSION)
        return result[0]

    def test_embedding(self) -> bool:
        try:
            emb = self.create_single_embedding("test sentence")
            return emb.shape[0] == Config.EMBEDDING_DIMENSION
        except Exception:
            return False


# Thread-safe singleton
_instance: "EmbeddingService | None" = None
_lock = threading.Lock()

def get_embedding_service() -> EmbeddingService:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = EmbeddingService()
    return _instance