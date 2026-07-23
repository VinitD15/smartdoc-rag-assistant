import os
from pathlib import Path


class Config:
  
    MAX_MEMORY_GB    = 12
    MAX_WORKERS      = 4
    CHUNK_BATCH_SIZE = 50
    BATCH_SIZE       = 10

    UPLOAD_DIR    = Path("uploaded_documents")
    PROCESSED_DIR = Path("processed_data")
    CACHE_DIR     = Path(".cache")

    MAX_FILE_SIZE = {
        "pdf": 500, "docx": 200, "xlsx": 100,
        "pptx": 200, "txt": 50, "image": 50, "video": 1000,
    }

    SUPPORTED_FORMATS = {
        "pdf":        [".pdf"],
        "word":       [".docx", ".doc"],
        "excel":      [".xlsx", ".xls", ".csv"],
        "powerpoint": [".pptx", ".ppt"],
        "text":       [".txt", ".md", ".log"],
        "image":      [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff"],
        "video":      [".mp4", ".avi", ".mov", ".mkv", ".webm"],
    }

    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    GEMINI_API_KEY  = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL    = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    USE_GEMINI      = os.getenv("USE_GEMINI", "false").lower() == "true"

    MODELS = {
        "chat":     os.getenv("CHAT_MODEL",    "qwen2.5:3b"),
        "summary":  os.getenv("SUMMARY_MODEL", "qwen2.5:3b"),
        "ppt":      os.getenv("PPT_MODEL",     "qwen2.5:3b"),
        "podcast":  os.getenv("PODCAST_MODEL", "qwen2.5:3b"),

        "analysis": os.getenv(
            "ANALYSIS_MODEL",
            "llama-3.1-8b-instant" if os.getenv("GROQ_API_KEY") else "qwen2.5:3b",
        ),
        "code":     os.getenv("CODE_MODEL",    "qwen2.5:3b"),
        "vision":   os.getenv("VISION_MODEL",  "llava-phi3"),
    }


    MODEL_PARAMS = {
        "temperature":    0.4,
        "top_p":          0.9,
        "top_k":          40,
        "num_ctx":        4096,
        "num_predict":    400,
        "repeat_penalty": 1.1,
    }

    MODEL_PARAMS_QA = {

        "temperature":    0.1,
        "top_p":          0.9,
        "top_k":          40,
        "num_ctx":        12288,   
        "num_predict":    800,    
        "repeat_penalty": 1.1,
    }

    MODEL_PARAMS_CHAT = {
        "temperature":    0.5,
        "top_p":          0.92,
        "top_k":          50,
        "num_ctx":        4096,
        "num_predict":    400,
        "repeat_penalty": 1.1,
    }

    MODEL_PARAMS_SUMMARY = {
        "temperature":    0.2,
        "top_p":          0.9,
        "top_k":          40,

        "num_ctx":        8192,  
        "num_predict":    600,   
        "repeat_penalty": 1.1,
    }

    MODEL_PARAMS_PPT = {
        "temperature":    0.2,
        "top_p":          0.85,
        "top_k":          30,
        "num_ctx":        8192,    
        "num_predict":    1500,
        "repeat_penalty": 1.1,
    }

    MODEL_PARAMS_ANALYTICS = {
        "temperature":    0.1,
        "top_p":          0.85,
        "top_k":          30,

        "num_ctx":        8192,  
        "num_predict":    800, 
        "repeat_penalty": 1.2,
    }

    MODEL_PARAMS_PODCAST = {
        "temperature":    0.6,
        "top_p":          0.92,
        "top_k":          50,
        "num_ctx":        4096,
        "num_predict":    1200,
        "repeat_penalty": 1.15,
    }

    EMBEDDING_MODEL      = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION  = 384
    EMBEDDING_BATCH_SIZE = 32

    VECTOR_DB_TYPE       = "chroma"
    VECTOR_DB_PATH       = Path("vector_store")
    SIMILARITY_THRESHOLD = 0.3

    TOP_K_RESULTS        = 40     # was 30

    CHUNK_SIZES = {
        "text": 800, "overlap": 150, "min_chunk": 100, "max_chunk": 1500,
    }

    TIMEOUTS = {
        "pdf_page":     30,
        "image_ocr":    60,
        "video_frame":   5,
        "llm_response": 180,      # was 120
        "embedding":    120,
    }

    ENABLE_MEMORY       = True
    MEMORY_MAX_MESSAGES = 50
    CACHE_EMBEDDINGS    = True
    CACHE_EXPIRY_HOURS  = 24

    FEATURES = {
        "qa": True, "summary": True, "ppt_generation": True,
        "flowchart": True, "mindmap": True, "timeline": True,
        "graphs": True, "comparison": True, "image_analysis": True,
        "video_analysis": True, "excel_analysis": True,
        "podcast": True, "ai_image_generation": True,
        "web_image_search": True, "document_figures": True,
    }

    HF_TOKEN        = os.getenv("HUGGINGFACE_TOKEN") or os.getenv("HF_TOKEN", "")
    HF_IMAGE_MODELS = [
        "stabilityai/stable-diffusion-xl-base-1.0",
        "stabilityai/stable-diffusion-2-1",
        "runwayml/stable-diffusion-v1-5",
    ]
    IMAGE_OUTPUT_DIR = Path("static") / "images"

    WEB_IMAGE_SEARCH_MAX_RESULTS     = 3
    WEB_IMAGE_SEARCH_PREFER_DIAGRAMS = True
    WEB_IMAGE_SEARCH_CACHE_SIZE      = 200

    API_HOST    = "0.0.0.0"
    API_PORT    = 8000
    API_WORKERS = 1
    # FIX: API_TIMEOUT 120 → 200 to match new llm_response timeout
    API_TIMEOUT = 200             # was 120

    CORS_ORIGINS = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    LOG_LEVEL  = "INFO"
    LOG_FILE   = Path("logs/app.log")
    LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    DB_PATH      = Path("database/app.db")
    DB_POOL_SIZE = 10

    PIPER_PATH = os.getenv("PIPER_PATH", "piper")

    @classmethod
    def init_directories(cls):
        for d in [
            cls.UPLOAD_DIR, cls.PROCESSED_DIR, cls.CACHE_DIR,
            cls.VECTOR_DB_PATH, cls.LOG_FILE.parent,
            cls.DB_PATH.parent, cls.IMAGE_OUTPUT_DIR,
            Path("static/audio"), Path("static/doc-images"),
        ]:
            Path(d).mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_model_for_task(cls, task: str) -> str:
        return cls.MODELS.get(task, cls.MODELS["chat"])

    @classmethod
    def get_params_for_task(cls, task: str) -> dict:
        mapping = {
            "qa":         cls.MODEL_PARAMS_QA,
            "chat":       cls.MODEL_PARAMS_CHAT,
            "summary":    cls.MODEL_PARAMS_SUMMARY,
            "ppt":        cls.MODEL_PARAMS_PPT,
            "analytics":  cls.MODEL_PARAMS_ANALYTICS,
            "flowchart":  cls.MODEL_PARAMS_ANALYTICS,
            "mindmap":    cls.MODEL_PARAMS_ANALYTICS,
            "timeline":   cls.MODEL_PARAMS_ANALYTICS,
            "comparison": cls.MODEL_PARAMS_ANALYTICS,
            "podcast":    cls.MODEL_PARAMS_PODCAST,
        }
        return mapping.get(task, cls.MODEL_PARAMS).copy()

    @classmethod
    def validate_file(cls, filename: str, size_mb: float):
        ext = Path(filename).suffix.lower()
        for ftype, exts in cls.SUPPORTED_FORMATS.items():
            if ext in exts:
                max_size = cls.MAX_FILE_SIZE.get(ftype, 50)
                if size_mb > max_size:
                    return False, f"File too large ({size_mb:.1f} MB). Max: {max_size} MB"
                return True, "OK"
        return False, f"Unsupported format: {ext}"

    @classmethod
    def hf_token_valid(cls) -> bool:
        return bool(cls.HF_TOKEN and cls.HF_TOKEN.startswith("hf_"))


Config.init_directories()


PROMPTS = {
    "summary": (
        "You are an expert document analyst. Write a clear, concise summary.\n\n"
        "DOCUMENT:\n{content}\n\n"
        "Requirements:\n"
        "- Target: {word_count} words\n"
        "- Use headings where helpful\n"
        "- Cover key points, data, findings, conclusions\n\n"
        "SUMMARY:"
    ),
    "qa": (
        "You are a precise document assistant.\n\n"
        "DOCUMENT EXCERPTS:\n{context}\n\n"
        "QUESTION: {question}\n\n"
        "Answer using the excerpts provided. Cite page numbers (Page X).\n\n"
        "ANSWER:"
    ),
}