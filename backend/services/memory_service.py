import logging
import threading
from typing import Dict

from core.database import db

logger = logging.getLogger(__name__)


class MemoryService:
    def __init__(self):
        self.lock = threading.Lock()
        logger.info("✓ MemoryService ready")

    def _ok(self, **kwargs) -> bool:
        return all(bool(v) for v in kwargs.values())

    def add_document_summary(self, doc_id: str, summary: str) -> bool:
        if not self._ok(doc_id=doc_id, summary=summary):
            return False
        try:
            with self.lock:
                db.add_memory(doc_id, "summary", "main", summary[:2000])
            return True
        except Exception as e:
            logger.error(f"add_document_summary: {e}")
            return False

    def add_key_insight(self, doc_id: str, key: str, value: str) -> bool:
        if not self._ok(doc_id=doc_id, key=key, value=value):
            return False
        try:
            with self.lock:
                db.add_memory(doc_id, "insight", key, value)
            return True
        except Exception as e:
            logger.error(f"add_key_insight: {e}")
            return False

    def add_fact(self, doc_id: str, fact: str) -> bool:
        if not self._ok(doc_id=doc_id, fact=fact):
            return False
        try:
            from datetime import datetime
            key = f"fact_{int(datetime.now().timestamp())}"
            with self.lock:
                db.add_memory(doc_id, "fact", key, fact)
            return True
        except Exception as e:
            logger.error(f"add_fact: {e}")
            return False

    def get_context(self, doc_id: str) -> str:
        if not doc_id:
            return ""
        try:
            with self.lock:
                memories = db.get_memory(doc_id)
            if not memories:
                return ""
            parts = []
            for m in memories[:10]:
                v = m.get("value", "")
                if v:
                    parts.append(f"{m.get('memory_type','').upper()}: {v}")
            return "\n".join(parts)
        except Exception as e:
            logger.error(f"get_context: {e}")
            return ""

    def clear_memory(self, doc_id: str) -> bool:
        if not doc_id:
            return False
        try:
            with self.lock:
                db.clear_memory(doc_id)
            return True
        except Exception as e:
            logger.error(f"clear_memory: {e}")
            return False