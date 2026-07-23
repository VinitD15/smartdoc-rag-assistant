import sqlite3
import json
import shutil
from datetime  import datetime
from pathlib   import Path
from typing    import List, Dict, Optional
from contextlib import contextmanager
import threading

from .config import Config


class Database:
    """SQLite database manager with thread-local connections."""

    def __init__(self):
        self.db_path = Config.DB_PATH
        self._local  = threading.local()
        self._init_database()
        print(f"✓ Database initialized: {self.db_path}")

    # Connection 

    @contextmanager
    def get_connection(self):
        if not hasattr(self._local, "conn") or self._local.conn is None:
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        try:
            yield self._local.conn
            self._local.conn.commit()
        except Exception:
            self._local.conn.rollback()
            raise

    # Schema 

    def _init_database(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.executescript("""
                CREATE TABLE IF NOT EXISTS documents (
                    id                TEXT PRIMARY KEY,
                    filename          TEXT NOT NULL,
                    file_type         TEXT NOT NULL,
                    file_size         INTEGER NOT NULL,
                    upload_time       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    processing_status TEXT DEFAULT 'pending',
                    processing_time   REAL,
                    chunks_count      INTEGER DEFAULT 0,
                    pages_count       INTEGER DEFAULT 0,
                    metadata          TEXT,
                    error_message     TEXT
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id      TEXT NOT NULL,
                    chunk_index      INTEGER NOT NULL,
                    text             TEXT NOT NULL,
                    section          TEXT,
                    page_number      INTEGER,
                    char_count       INTEGER,
                    embedding_vector BLOB,
                    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chat_history (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id  TEXT NOT NULL,
                    document_id TEXT,
                    role        TEXT NOT NULL,
                    message     TEXT NOT NULL,
                    timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    metadata    TEXT,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memory (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    key         TEXT NOT NULL,
                    value       TEXT NOT NULL,
                    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS analytics_cache (
                    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id        TEXT NOT NULL,
                    query              TEXT NOT NULL,
                    visualization_type TEXT NOT NULL,
                    result_data        TEXT NOT NULL,
                    created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS document_images (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL,
                    filename    TEXT NOT NULL,
                    url         TEXT NOT NULL,
                    page_number INTEGER,
                    caption     TEXT,
                    width       INTEGER,
                    height      INTEGER,
                    size_kb     REAL,
                    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_document    ON chunks(document_id);
                CREATE INDEX IF NOT EXISTS idx_chat_session       ON chat_history(session_id);
                CREATE INDEX IF NOT EXISTS idx_memory_document    ON memory(document_id);
                CREATE INDEX IF NOT EXISTS idx_doc_images_doc     ON document_images(document_id);
                CREATE INDEX IF NOT EXISTS idx_analytics_document ON analytics_cache(document_id);
            """)

    # Documents

    def add_document(self, doc_id: str, filename: str, file_type: str,
                     file_size: int, metadata: Dict = None) -> bool:
        try:
            with self.get_connection() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO documents "
                    "(id, filename, file_type, file_size, metadata) VALUES (?,?,?,?,?)",
                    (doc_id, filename, file_type, file_size,
                     json.dumps(metadata) if metadata else None),
                )
            return True
        except Exception as e:
            print(f"Error adding document: {e}")
            return False

    def update_document_status(self, doc_id: str, status: str,
                               chunks_count: int = None, pages_count: int = None,
                               processing_time: float = None, error: str = None):
        try:
            with self.get_connection() as conn:
                updates, params = ["processing_status = ?"], [status]
                if chunks_count    is not None: updates.append("chunks_count = ?");    params.append(chunks_count)
                if pages_count     is not None: updates.append("pages_count = ?");     params.append(pages_count)
                if processing_time is not None: updates.append("processing_time = ?"); params.append(processing_time)
                if error           is not None: updates.append("error_message = ?");   params.append(error)
                params.append(doc_id)
                conn.execute(f"UPDATE documents SET {', '.join(updates)} WHERE id = ?", params)
        except Exception as e:
            print(f"Error updating document status: {e}")

    def get_document(self, doc_id: str) -> Optional[Dict]:
        try:
            with self.get_connection() as conn:
                row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
                return dict(row) if row else None
        except Exception as e:
            print(f"Error getting document: {e}")
            return None

    def list_documents(self, limit: int = 50) -> List[Dict]:
        try:
            with self.get_connection() as conn:
                rows = conn.execute(
                    "SELECT * FROM documents ORDER BY upload_time DESC LIMIT ?", (limit,)
                ).fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            print(f"Error listing documents: {e}")
            return []

    def delete_document(self, doc_id: str) -> bool:
        try:
            doc = self.get_document(doc_id)
            if doc:
                stem    = Path(doc.get("filename", "")).stem
                img_dir = Path("static") / "doc-images" / stem
                if img_dir.exists():
                    shutil.rmtree(img_dir, ignore_errors=True)

            with self.get_connection() as conn:
                conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return True
        except Exception as e:
            print(f"Error deleting document: {e}")
            return False

    # Chunks

    def add_chunks_batch(self, doc_id: str, chunks: List[Dict]) -> bool:
        try:
            with self.get_connection() as conn:
                data = [
                    (doc_id, c.get("chunk_index", i), c.get("text", ""),
                     c.get("section"), c.get("page_number"),
                     c.get("char_count", len(c.get("text", ""))))
                    for i, c in enumerate(chunks)
                ]
                conn.executemany(
                    "INSERT INTO chunks (document_id,chunk_index,text,section,page_number,char_count) "
                    "VALUES (?,?,?,?,?,?)", data,
                )
            return True
        except Exception as e:
            print(f"Error adding chunks: {e}")
            return False

    def get_document_chunks(self, doc_id: str) -> List[Dict]:
        try:
            with self.get_connection() as conn:
                rows = conn.execute(
                    "SELECT id,document_id,chunk_index,text,section,page_number,char_count "
                    "FROM chunks WHERE document_id=? ORDER BY chunk_index", (doc_id,)
                ).fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            print(f"Error getting chunks: {e}")
            return []

    #  Chat History 

    def add_chat_message(self, session_id: str, doc_id: Optional[str],
                         role: str, message: str, metadata: Dict = None):
        try:
            with self.get_connection() as conn:
                conn.execute(
                    "INSERT INTO chat_history (session_id,document_id,role,message,metadata) "
                    "VALUES (?,?,?,?,?)",
                    (session_id, doc_id, role, message,
                     json.dumps(metadata) if metadata else None),
                )
        except Exception as e:
            print(f"Error adding chat message: {e}")

    def get_chat_history(self, session_id: str, limit: int = 20) -> List[Dict]:
        try:
            with self.get_connection() as conn:
                rows = conn.execute(
                    "SELECT * FROM chat_history WHERE session_id=? "
                    "ORDER BY timestamp DESC LIMIT ?", (session_id, limit)
                ).fetchall()
                return list(reversed([dict(r) for r in rows]))
        except Exception as e:
            print(f"Error getting chat history: {e}")
            return []

    def clear_chat_history(self, session_id: str):
        try:
            with self.get_connection() as conn:
                conn.execute("DELETE FROM chat_history WHERE session_id=?", (session_id,))
        except Exception as e:
            print(f"Error clearing chat history: {e}")

    # Memory 

    def add_memory(self, doc_id: str, memory_type: str, key: str, value: str):
        try:
            with self.get_connection() as conn:
                row = conn.execute(
                    "SELECT id FROM memory WHERE document_id=? AND memory_type=? AND key=?",
                    (doc_id, memory_type, key)
                ).fetchone()
                if row:
                    conn.execute(
                        "UPDATE memory SET value=?, updated_at=CURRENT_TIMESTAMP "
                        "WHERE document_id=? AND memory_type=? AND key=?",
                        (value, doc_id, memory_type, key),
                    )
                else:
                    conn.execute(
                        "INSERT INTO memory (document_id,memory_type,key,value) VALUES (?,?,?,?)",
                        (doc_id, memory_type, key, value),
                    )
        except Exception as e:
            print(f"Error adding memory: {e}")

    def get_memory(self, doc_id: str, memory_type: str = None) -> List[Dict]:
        try:
            with self.get_connection() as conn:
                if memory_type:
                    rows = conn.execute(
                        "SELECT * FROM memory WHERE document_id=? AND memory_type=? "
                        "ORDER BY updated_at DESC", (doc_id, memory_type)
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM memory WHERE document_id=? ORDER BY updated_at DESC",
                        (doc_id,)
                    ).fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            print(f"Error getting memory: {e}")
            return []

    def clear_memory(self, doc_id: str) -> bool:
        try:
            with self.get_connection() as conn:
                conn.execute("DELETE FROM memory WHERE document_id=?", (doc_id,))
            return True
        except Exception as e:
            print(f"Error clearing memory: {e}")
            return False

    # Analytics Cache 

    def cache_analytics(self, doc_id: str, query: str, viz_type: str, result: Dict):
        try:
            with self.get_connection() as conn:
                conn.execute(
                    "INSERT INTO analytics_cache (document_id,query,visualization_type,result_data) "
                    "VALUES (?,?,?,?)", (doc_id, query, viz_type, json.dumps(result))
                )
        except Exception as e:
            print(f"Error caching analytics: {e}")

    def get_cached_analytics(self, doc_id: str, query: str) -> Optional[Dict]:
        try:
            with self.get_connection() as conn:
                row = conn.execute(
                    "SELECT result_data FROM analytics_cache "
                    "WHERE document_id=? AND query=? "
                    "AND datetime(created_at) > datetime('now','-24 hours') "
                    "ORDER BY created_at DESC LIMIT 1", (doc_id, query)
                ).fetchone()
                return json.loads(row["result_data"]) if row else None
        except Exception as e:
            print(f"Error getting cached analytics: {e}")
            return None

    # Document Images

    def add_document_image(self, doc_id: str, filename: str, url: str,
                           page_number: int = None, caption: str = None,
                           width: int = None, height: int = None, size_kb: float = None) -> bool:
        try:
            with self.get_connection() as conn:
                conn.execute(
                    "INSERT INTO document_images "
                    "(document_id,filename,url,page_number,caption,width,height,size_kb) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (doc_id, filename, url, page_number, caption, width, height, size_kb),
                )
            return True
        except Exception as e:
            print(f"Error adding document image: {e}")
            return False

    def get_document_images(self, doc_id: str) -> List[Dict]:
        try:
            with self.get_connection() as conn:
                rows = conn.execute(
                    "SELECT url,filename,page_number as page,caption,width,height,size_kb "
                    "FROM document_images WHERE document_id=? ORDER BY page_number ASC, id ASC",
                    (doc_id,)
                ).fetchall()
                if rows:
                    return [dict(r) for r in rows]

            # Disk fallback
            doc = self.get_document(doc_id)
            if not doc:
                return []
            stem    = Path(doc["filename"]).stem
            img_dir = Path("static") / "doc-images" / stem
            images  = []
            if img_dir.exists():
                for p in sorted(img_dir.glob("*.png")):
                    parts = p.stem.split("_")
                    try:
                        pnum = int(parts[0].replace("page", ""))
                    except (ValueError, IndexError):
                        pnum = 0
                    images.append({
                        "url":      f"/static/doc-images/{stem}/{p.name}",
                        "filename": p.name,
                        "page":     pnum,
                        "caption":  f"Figure (page {pnum})",
                        "size_kb":  round(p.stat().st_size / 1024, 1),
                    })
            return sorted(images, key=lambda x: x["page"])
        except Exception as e:
            print(f"Error getting document images: {e}")
            return []

    # Stats 

    def get_stats(self) -> Dict:
        try:
            with self.get_connection() as conn:
                stats = {}
                for key, sql in [
                    ("total_documents",     "SELECT COUNT(*) as c FROM documents"),
                    ("processed_documents", "SELECT COUNT(*) as c FROM documents WHERE processing_status='completed'"),
                    ("total_chunks",        "SELECT COUNT(*) as c FROM chunks"),
                    ("total_messages",      "SELECT COUNT(*) as c FROM chat_history"),
                    ("total_images",        "SELECT COUNT(*) as c FROM document_images"),
                    ("total_memories",      "SELECT COUNT(*) as c FROM memory"),
                ]:
                    stats[key] = conn.execute(sql).fetchone()["c"]
                return stats
        except Exception as e:
            print(f"Error getting stats: {e}")
            return {}

    def delete_old_documents(self, days: int = 7) -> int:
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    "DELETE FROM documents WHERE datetime(upload_time) < datetime('now','-'||?||' days')",
                    (days,)
                )
                return cursor.rowcount
        except Exception as e:
            print(f"Error deleting old documents: {e}")
            return 0


# Global singleton
db = Database()