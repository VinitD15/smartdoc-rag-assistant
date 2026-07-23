# Software Requirements Specification (SRS)
## Smart Document AI Assistant

**Document Version:** 1.0  
**Last Updated:** March 22, 2026  
**Status:** Active/Production  
**Author:** Development Team

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Purpose & Objectives](#2-purpose--objectives)
3. [Scope](#3-scope)
4. [Users & Actors](#4-users--actors)
5. [System Architecture Overview](#5-system-architecture-overview)
6. [Technology Stack](#6-technology-stack)
7. [Functional Requirements](#7-functional-requirements)
8. [Non-Functional Requirements](#8-non-functional-requirements)
9. [API Specification](#9-api-specification)
10. [Data & Storage Requirements](#10-data--storage-requirements)
11. [Configuration & Dependencies](#11-configuration--dependencies)
12. [Constraints & Assumptions](#12-constraints--assumptions)
13. [Security & Privacy](#13-security--privacy)
14. [Performance Requirements](#14-performance-requirements)
15. [Testing Strategy](#15-testing-strategy)
16. [Deployment & Operations](#16-deployment--operations)
17. [Risks & Mitigation](#17-risks--mitigation)
18. [Acceptance Criteria](#18-acceptance-criteria)
19. [Appendices](#19-appendices)

---

## 1. Executive Summary

**Smart Document AI Assistant** is an intelligent document processing and retrieval system that allows users to upload various document formats (PDF, Word, text, images, video) and interact with them through an AI-powered interface. The system enables users to chat with documents, extract summaries, generate presentations, create analytics visuals, extract and search images, and generate podcasts—all from a single uploaded document.

**Key Value Propositions:**
- One-click document upload with automatic processing
- Natural language chat with document context (RAG - Retrieval Augmented Generation)
- Automatic summary generation with pagination
- PowerPoint outline generation with optional AI images
- Analytics insights with visualizations (6 types: comparison, flowchart, mindmap, timeline, dashboard, graph)
- AI image generation grounded in document content
- Text-to-speech podcast generation
- Complete web UI for end-users; REST API for integrations

**Target Audience:** Content analysts, researchers, business professionals, developers integrating document AI into their apps.

---

## 2. Purpose & Objectives

### 2.1 Purpose
To provide a comprehensive, easy-to-use platform for document analysis and knowledge extraction with conversational AI, visual analytics, and multimedia generation capabilities.

### 2.2 Objectives
- **O1:** Enable users to upload and process diverse document formats without manual preprocessing
- **O2:** Provide real-time conversational access to document content via RAG
- **O3:** Auto-generate summaries, slides, analytics, images, and audio outputs in minutes
- **O4:** Expose a clean REST API for third-party integrations
- **O5:** Support fallback mechanisms for external AI providers to ensure reliability
- **O6:** Store all data locally for privacy and control

---

## 3. Scope

### 3.1 In Scope
- **File Handling:** Upload and persist PDF, DOCX, TXT, images, and video files
- **Data Processing:** Extract text, chunk & embed with Sentence Transformers, store in Chroma vector DB
- **Chat & RAG:** Streaming question-answering grounded to uploaded documents + free-chat mode
- **Intent Detection:** Auto-switch to image/diagram generation when user requests visualization
- **Summaries:** Generate multi-page summaries with optional custom prompts
- **Slides:** Generate PowerPoint outline with auto-generated titles/descriptions and optional slide images
- **Analytics:** Textual insights from content + visual representations (6 chart types)
- **Image Generation:** Document-grounded images, web image search, extracted image gallery
- **Podcasts:** Generate audio with selectable voices and speeds
- **Admin Tools:** List/delete documents, reset vector store, check system health and model status
- **Health & Status Monitoring:** Real-time service readiness and dependency checks

### 3.2 Out of Scope (Current Release)
- User authentication and role-based access control
- Multi-tenancy or workspace isolation
- Bill tracking, quotas, or rate limiting per user
- SLA guarantees or uptime contracts
- Offline/edge deployment or client-side processing
- Real-time collaboration or shared editing
- Advanced security features (encryption at rest, audit trails)
- Auto-scaling or load balancing infrastructure

---

## 4. Users & Actors

### 4.1 Primary Users
| Role | Description | Key Needs |
|------|-------------|-----------|
| **End Users** | Non-technical professionals who need to analyze documents | Simple UI, quick results, clear error messages |
| **Content Analysts** | Professionals generating reports, summaries, insights | Batch processing, multi-document analysis, export |
| **Developers/Integrators** | Teams building applications using this system | Comprehensive API docs, SDKs, webhook support |
| **System Operators** | Administrators running and maintaining the service | Health checks, logging, reset tools, scaling info |

### 4.2 Actor Interactions
```
End User → Upload Document
         → Wait for Processing
         → Use Dashboard (Chat, Summary, Slides, Analytics, Podcast, Images)
         → Download/Export Results

Developer / integrator → Call /upload API
                      → Poll /documents/{id}/status
                      → Call action endpoints (/chat, /summary, etc.)
                      → Download results via /download/{id}

System Operator → Monitor /health and /visual-analytics/health
                → Call admin endpoints (reset, cleanup, stats)
                → Review logs, manage storage
```

---

## 5. System Architecture Overview

### 5.1 High-Level Architecture

```
┌─────────────────────────────────────────┐
│         Frontend (Next.js + React)       │
│  Landing Page → Dashboard (6 Tabs)      │
│  Upload UI → Status Poll → Results      │
└──────────────────┬──────────────────────┘
                   │
                   │ HTTP REST API
                   │ (port 8000)
                   ▼
┌─────────────────────────────────────────────┐
│       Backend (FastAPI + Uvicorn)            │
│                                               │
│  ┌─────────────────────────────────────┐   │
│  │ Route Handlers & Controllers        │   │
│  │ (upload, chat, summary, slides...)  │   │
│  └────────┬────────────────────────────┘   │
│           │                                 │
│  ┌────────▼──────────────────────────┐    │
│  │ Core Services                      │    │
│  │ • Embedding Service (ST)           │    │
│  │ • Image Service                    │    │
│  │ • Prompt Generator                 │    │
│  │ • Visual Analytics Generator       │    │
│  │ • Document Processor               │    │
│  └────────┬─────────────────────────┘    │
│           │                               │
│  ┌────────▼──────────────────────────┐   │
│  │ Data Layer                         │   │
│  │ • Chroma Vector Store (SQLite)    │   │
│  │ • Local File Storage              │   │
│  └────────────────────────────────────┘   │
└─────────────────────────────────────────────┘
                   │
        ┌──────────┼──────────┐
        ▼          ▼          ▼
    HuggingFace  Prodia   Pollinations
    (Images)    (Fallback) (Fallback)
```

### 5.2 Component Breakdown

| Component | Purpose | Key Files |
|-----------|---------|-----------|
| **Frontend** | User-facing web interface | `src/app/page.js`, `src/app/dashboard/page.js`, components in `src/components/` |
| **API Server** | FastAPI entry point, route handling | `backend/main.py` |
| **Config** | Environment and model settings | `backend/core/config.py` |
| **Database** | Vector embeddings and metadata | `backend/core/database.py`, `vector_store/` directory |
| **Services** | Business logic (embedding, image, generation) | `backend/services/` folder |
| **Features** | Specialized generators (analytics, ppt, podcast, mindmap, etc.) | `backend/features/` folder |
| **Utilities** | Helper functions, decorators, logging | `backend/utils/` folder |
| **Storage** | Uploaded files, processed data, generated images | `uploaded_documents/`, `processed_data/`, `static/images/` |

---

## 6. Technology Stack

### 6.1 Backend
| Layer | Technology | Version | Purpose |
|-------|-----------|---------|---------|
| **Framework** | FastAPI | Latest | REST API framework, async support |
| **Server** | Uvicorn | Latest | ASGI application server |
| **Language** | Python | 3.10+ | Core backend implementation |
| **Vector DB** | Chroma | Latest | Embeddings storage and search |
| **Embeddings** | sentence-transformers | Latest | Document chunking and similarity |
| **ML/DL** | PyTorch, Transformers (HuggingFace) | Latest | Model inference for embeddings, LLM |
| **LLM (Primary)** | Qwen 2.5 (local/remote) | Latest | Text generation and chat |
| **LLM (Optional)** | Groq API, Ollama | Latest | Alternative fast inference |
| **Image Gen (Primary)** | HuggingFace (FLUX.1-schnell) | Latest | AI image generation |
| **Image Gen (Fallback)** | Prodia, Pollinations | Latest | Fallback providers |
| **TTS** | Proprietary/Local model | Latest | Podcast audio generation |
| **Data Format** | JSON | Standard | API payloads |
| **Task Queue** | asyncio (built-in) | N/A | Async task handling |

### 6.2 Frontend
| Layer | Technology | Version | Purpose |
|-------|-----------|---------|---------|
| **Framework** | Next.js | 16+ | React framework, SSR with App Router |
| **UI** | React | 19+ | Component-based UI |
| **Styling** | Tailwind CSS | Latest | Utility-first CSS |
| **State** | React Hooks (useState, useEffect) | N/A | Client-side state management |
| **HTTP Client** | Fetch API / Axios | N/A | API calls |
| **Build Tool** | Next.js built-in | N/A | Webpack, Babel, etc. |

### 6.3 Infrastructure
| Component | Technology | Notes |
|-----------|-----------|-------|
| **Containerization** | Docker | Optional; Dockerfile provided |
| **Orchestration** | Docker Compose | Optional; docker-compose.yml provided |
| **Storage (Files)** | Local Filesystem | `/uploaded_documents/`, `/processed_data/`, `/static/images/` |
| **Storage (Vectors)** | Chroma SQLite | `vector_store/chroma.sqlite3` |
| **External APIs** | HuggingFace, Prodia, Pollinations, Groq, Ollama | Image/LLM providers |

---

## 7. Functional Requirements

### 7.1 Document Upload & Processing (FR-1)

**FR-1.1: File Upload**
- User shall be able to upload documents in formats: PDF, DOCX, TXT, PNG, JPG, MP4 (short clips)
- Frontend sends file to `POST /upload` with multipart form data
- Server validates file type, size, and integrity
- Returns upload ID for tracking

**FR-1.2: Processing Pipeline**
- Server asynchronously extracts text from uploaded file
- Chunks text into semantic segments (default ~500 tokens per chunk)
- Generates embeddings for each chunk using sentence-transformers
- Stores embeddings + text in Chroma vector DB
- Updates document status: `uploading` → `processing` → `completed`
- User can poll `GET /documents/{id}/status` for progress

**FR-1.3: Status Tracking**
- `GET /documents/{id}/status` returns JSON with status, progress %, embeddings count, errors (if any)
- UI continuously polls until status is `completed` or `failed`

**FR-1.4: File Management**
- `GET /documents/` lists all uploaded documents with metadata
- `GET /download/{id}` returns original file for download
- `DELETE /documents/{id}` removes file and embeddings

### 7.2 Chat & Question Answering (FR-2)

**FR-2.1: RAG Chat**
- `POST /chat` accepts user query + document ID
- Retrieves top-k similar chunks from vector DB
- Passes query + retrieved context to LLM
- Streams response token-by-token
- Cites source chunks in response metadata

**FR-2.2: Free Chat (No Document)**
- If no document ID provided, LLM answers from general knowledge
- Operates in same streaming mode

**FR-2.3: Intent Detection**
- Analyzes user query for intent (chat, diagram, image, summary, etc.)
- If intent is `diagram` or `image`, automatically routes to visual/image generation
- Allows seamless multi-modal conversation

**FR-2.4: Streaming Response**
- Returns HTTP 200 with `Content-Type: text/event-stream`
- Each token streamed as SSE (Server-Sent Event)
- Frontend continuously reads and displays tokens

### 7.3 Summaries (FR-3)

**FR-3.1: Auto Summary**
- `POST /summary` accepts document ID + optional page limit
- Reads all embeddings for the document
- Passes to LLM with system prompt: "Summarize this document in [page_limit] pages"
- Returns paginated summary (JSON array of pages)

**FR-3.2: Custom Summaries**
- Optional user prompt for custom summary style (e.g., "Technical Overview", "Executive Brief")

### 7.4 Slide Generation (FR-4)

**FR-4.1: PPT Outline**
- `POST /generate_ppt` accepts document ID + optional title, custom prompt
- LLM generates slide structure: [title, slide 1 breakdown, slide 2 breakdown, ...]
- Returns JSON outline

**FR-4.2: Slide Images (Optional)**
- If user requests images for slides, endpoint calls image generation for each slide
- Attaches images to slide data
- Returns complete PPT ready for client rendering or export to PPTX

### 7.5 Analytics (FR-5)

**FR-5.1: Textual Analytics**
- `POST /analytics` returns key metrics: word count, entities, themes, sentiment, recommendations
- Extracted via LLM analysis of document

**FR-5.2: Visual Analytics (6 Chart Types)**
- `POST /visual-analytics/generate-visual` accepts:
  - `visualization_type`: comparison, flowchart, mindmap, timeline, dashboard, graph
  - `document_content`: text excerpt or full doc
  - `user_query`: user question or focus
  - `quality`: high, standard, artistic, minimal
- Generates image prompt tailored to type (via `PromptGenerator`)
- Calls image generation service with provider fallback (HF → Prodia → Pollinations)
- Returns image URL + prompt used

**FR-5.3: Supported Types Endpoint**
- `GET /visual-analytics/supported-types` lists all 6 types, quality levels, examples

### 7.6 Image Generation (FR-6)

**FR-6.1: Doc-Grounded Image Generation**
- `POST /generate_image` accepts document excerpt + user description
- Creates image prompt blending document context + user intent
- Calls primary image provider (HuggingFace FLUX.1-schnell)
- Falls back to Prodia, then Pollinations if primary fails
- Saves image locally to `static/images/`
- Returns accessible URL

**FR-6.2: Web Image Search**
- `POST /search_images` accepts search query
- Calls external image search API (e.g., Bing, unsplash)
- Returns URLs of relevant images

**FR-6.3: Extract Doc Images**
- `GET /extracted_images/{id}` returns list of images extracted from uploaded document
- Stores in gallery for user browsing

### 7.7 Podcast Generation (FR-7)

**FR-7.1: TTS Podcast**
- `POST /generate_podcast` accepts document ID + voice selection (male, female, varied) + speed (slow, normal, fast)
- Converts document summary to natural speech
- Returns audio URL + duration

### 7.8 Admin & Maintenance (FR-8)

**FR-8.1: Health Checks**
- `GET /health` returns backend readiness: embedding service, LLM, vector DB status
- `GET /visual-analytics/health` returns image generation service status + HF token presence

**FR-8.2: Model Status**
- Endpoint shows loaded models, available providers, current configuration

**FR-8.3: Vector Store Reset**
- `POST /admin/reset_vector_store` clears all embeddings (dangerous; use with caution)

**FR-8.4: Cleanup Old Documents**
- `POST /admin/cleanup?days=30` deletes documents and embeddings older than N days

**FR-8.5: Statistics**
- `GET /admin/stats` returns total docs, embeddings, storage used, uptime

---

## 8. Non-Functional Requirements

### 8.1 Reliability (NR-1)
- System shall have **99.0% availability** during business hours (subject to external provider uptime)
- Any failed operation shall return clear error message with root cause (not generic 500 error)
- Image generation shall always fall back to alternative provider if primary fails
- No silent failures; all errors logged and reported to client

### 8.2 Performance (NR-2)

| Operation | Target Latency | Notes |
|-----------|----------------|-------|
| File upload (< 10MB) | < 5 seconds | Network-dependent |
| Text extraction & embedding | < 30 seconds per 1000 tokens | Background async |
| Status poll | < 1 second | Database query |
| Chat response first token | < 3 seconds | LLM inference |
| Chat streaming | > 20 tokens/sec | Streaming rate |
| Summary generation | 30–60 seconds | Depends on doc length |
| PPT generation | 45–120 seconds | With optional images |
| Image generation (HF) | 30–60 seconds | Provider-dependent |
| Image generation (Fallback) | 45–120 seconds | Slower but reliable |
| Podcast generation | 60–300 seconds | Depends on doc length |

### 8.3 Scalability (NR-3)
- Backend shall support **minimum 5 concurrent uploads**
- Dashboard shall support **minimum 10 concurrent dashboard users**
- Batch visual generation shall process **6 images in parallel without timeout**
- No hard architectural limits; can scale horizontally with load balancer + multiple backend instances

### 8.4 Usability (NR-4)
- Upload process shall complete in **< 3 clicks** from landing page to dashboard
- All error messages in plain English, actionable (not "Internal Server Error")
- Dashboard tabs shall load **within 2 seconds**
- Progress indicators for long-running tasks (image generation, podcast, etc.)

### 8.5 Maintainability (NR-5)
- Code shall follow style guide (PEP 8 for Python, ESLint rules for JavaScript)
- All endpoints documented in code comments and OpenAPI schema
- Logs shall be structured JSON for easy parsing
- Configuration via environment variables (no hardcoded secrets)

### 8.6 Observability (NR-6)
- All services shall log startup status and readiness
- Errors logged with stack traces, context, and user-facing message
- Optional: metrics endpoint for Prometheus scraping
- Health checks expose service dependencies and their status

---

## 9. API Specification

### 9.1 Base URL & Auth
- **Base URL:** `http://127.0.0.1:8000` (development), configurable for production
- **Authentication:** None (current); add API key or OAuth for security in future
- **Content-Type:** `application/json` (except file uploads, which use `multipart/form-data`)

### 9.2 Core Endpoints

#### **Health & Status**

```
GET /health
Response (200):
{
  "status": "ok",
  "embedding_service": "ready",
  "vector_store": "ready",
  "llm_service": "ready",
  "uptime_seconds": 3600
}

GET /visual-analytics/health
Response (200):
{
  "status": "ready",
  "hf_token_configured": true,
  "primary_provider": "huggingface",
  "backup_providers": ["prodia", "pollinations"]
}
```

#### **Document Management**

```
POST /upload
Body: multipart/form-data { file }
Response (200):
{
  "id": "doc_abc123xyz",
  "filename": "report.pdf",
  "status": "uploading"
}

GET /documents/{id}/status
Response (200):
{
  "id": "doc_abc123xyz",
  "status": "completed",
  "progress": 100,
  "total_chunks": 42,
  "created_at": "2026-03-22T10:00:00Z",
  "errors": null
}

GET /documents
Response (200):
{
  "documents": [
    { "id": "...", "filename": "...", "status": "...", "created_at": "..." }
  ]
}

GET /download/{id}
Response (200): File binary, Content-Disposition: attachment

DELETE /documents/{id}
Response (200):
{
  "message": "Document deleted",
  "id": "doc_abc123xyz"
}
```

#### **Chat & RAG**

```
POST /chat
Body:
{
  "message": "What are the key findings?",
  "document_id": "doc_abc123xyz",
  "stream": true
}
Response (200): text/event-stream
data: {"token": "The", "full_text": "The", "metadata": {...}}
data: {"token": " key", "full_text": "The key", ...}
...
```

#### **Summaries**

```
POST /summary
Body:
{
  "document_id": "doc_abc123xyz",
  "page_limit": 3,
  "style": "executive"
}
Response (200):
{
  "pages": [
    "Page 1 summary text...",
    "Page 2 summary text...",
    "..."
  ]
}
```

#### **Slides**

```
POST /generate_ppt
Body:
{
  "document_id": "doc_abc123xyz",
  "title": "Quarterly Report",
  "include_images": true,
  "custom_prompt": "Create a technical deep-dive"
}
Response (200):
{
  "slides": [
    {
      "title": "Quarterly Report Q1 2026",
      "content": "...",
      "image_url": "http://..."
    },
    ...
  ]
}
```

#### **Analytics (Text)**

```
POST /analytics
Body:
{
  "document_id": "doc_abc123xyz",
  "analysis_type": "summary"
}
Response (200):
{
  "word_count": 5420,
  "entity_count": 34,
  "sentiment": "positive",
  "key_themes": ["innovation", "growth", "sustainability"],
  "recommendations": ["Follow up on action items", "Review budget impact"]
}
```

#### **Analytics (Visual)**

```
POST /visual-analytics/generate-visual
Body:
{
  "visualization_type": "comparison",
  "document_content": "Product A: 10K units, 2x faster. Product B: 15K units, standard.",
  "user_query": "Compare performance",
  "quality": "standard"
}
Response (200):
{
  "image_url": "http://127.0.0.1:8000/static/images/img_xyz.jpg",
  "prompt_used": "Create an infographic comparing...",
  "provider": "huggingface",
  "generation_time_ms": 45000,
  "status": "success"
}

GET /visual-analytics/supported-types
Response (200):
{
  "types": [
    { "name": "comparison", "description": "...", "examples": [...] },
    { "name": "flowchart", "description": "...", "examples": [...] },
    ...
  ]
}
```

#### **Images**

```
POST /generate_image
Body:
{
  "document_id": "doc_abc123xyz",
  "prompt": "A futuristic city based on the innovation themes in the document",
  "quality": "high"
}
Response (200):
{
  "image_url": "http://127.0.0.1:8000/static/images/img_abc.jpg",
  "generation_time_ms": 52000
}

GET /extracted_images/{id}
Response (200):
{
  "images": [
    { "filename": "img_1.png", "url": "...", "page": 2 },
    ...
  ]
}

POST /search_images
Body:
{
  "query": "renewable energy",
  "limit": 10
}
Response (200):
{
  "results": [
    { "title": "...", "url": "...", "source": "..." },
    ...
  ]
}
```

#### **Podcast**

```
POST /generate_podcast
Body:
{
  "document_id": "doc_abc123xyz",
  "voice": "female",
  "speed": "normal"
}
Response (200):
{
  "audio_url": "http://127.0.0.1:8000/static/audio/podcast_xyz.mp3",
  "duration_seconds": 240,
  "generation_time_ms": 180000
}
```

#### **Admin**

```
GET /admin/stats
Response (200):
{
  "total_documents": 42,
  "total_embeddings": 1850,
  "storage_used_mb": 512,
  "uptime_hours": 48
}

POST /admin/reset_vector_store
Body: { "confirm": true }
Response (200):
{
  "message": "Vector store reset successful",
  "embeddings_deleted": 1850
}

POST /admin/cleanup
Body: { "days": 30 }
Response (200):
{
  "documents_deleted": 5,
  "embeddings_deleted": 210
}
```

### 9.3 Error Responses

All errors follow standard HTTP status codes:

```
{
  "status": "error",
  "error_code": "INVALID_FILE_TYPE",
  "message": "File type 'exe' not supported. Supported types: pdf, docx, txt, png, jpg, mp4",
  "details": {...}
}

Status Codes:
- 400: Bad Request (invalid input, malformed JSON)
- 409: Conflict (document already exists, incompatible operation)
- 411: Length Required (missing Content-Length header)
- 420: Enhance Your Calm (rate limit; retry after N seconds)
- 413: Payload Too Large (file > size limit)
- 500: Internal Server Error (unexpected backend issue)
- 503: Service Unavailable (dependency down, all image providers failing)
- 504: Gateway Timeout (operation took too long; retry)
```

---

## 10. Data & Storage Requirements

### 10.1 Uploaded Files Storage

**Path:** `backend/uploaded_documents/`

| Item | Format | Example |
|------|--------|---------|
| Original files | PDF, DOCX, TXT, PNG, JPG, MP4 | `doc_abc123xyz.pdf` |
| Extracted text | Plain text | `doc_abc123xyz_extracted.txt` |
| Metadata | JSON | `doc_abc123xyz_metadata.json` |

**Retention Policy:** By default, indefinite; admin can cleanup documents older than N days.

### 10.2 Processed Data Storage

**Path:** `backend/processed_data/`

| Item | Format | Purpose |
|------|--------|---------|
| Chunks | JSON (text + metadata) | Semantic segments for embedding |
| Analytics results | JSON | Generated insights |
| Generated images | PNG/JPG | Analytics visuals, slide images |
| Podcasts | MP3/WAV | Audio outputs |

### 10.3 Vector Store

**Location:** `backend/vector_store/chroma.sqlite3`

- Stores embeddings (1536-dim vectors from sentence-transformers)
- Stores chunk text and document metadata
- Schema: documents, embeddings, metadatas
- Persistence: SQLite file persistent across restarts

### 10.4 Static Assets

**Path:** `backend/static/images/`, `backend/static/audio/`

- Generated images named with UUID: `img_xxxx.jpg`
- Generated audio named with UUID: `podcast_xxx.mp3`
- Served via FastAPI `StaticFiles` mount

### 10.5 Data Retention

| Data | Retention | Notes |
|------|-----------|-------|
| Uploaded files | User defined (default: indefinite) | Deleted on request or admin cleanup |
| Embeddings | Same as uploaded file | Auto-deleted with document |
| Generated images/audio | Same as source document | Cleaned up with document |
| Logs | 30 days rolling | Can be archived separately |
| Temporary files | Until task complete | Auto-purged on completion |

### 10.6 Size & Scaling Limits

| Limit | Value | Rationale |
|-------|-------|-----------|
| Max file upload | 500 MB | Reasonable for PDF/video |
| Max concurrent uploads | Limited by server resources | 5 minimum |
| Max embeddings per doc | 10,000 chunks | Depends on file size |
| Vector store max size | 100GB+ | SQLite can handle; filesystem limits apply |
| Static file expiry | None (manual cleanup) | Operator responsibility |

---

## 11. Configuration & Dependencies

### 11.1 Environment Variables

```bash
# Backend Configuration
HF_TOKEN=your_huggingface_token_here              # REQUIRED for best image quality
GROQ_API_KEY=xxx                                   # Optional; for fast LLM inference
OLLAMA_BASE_URL=http://localhost:11434             # Optional; for local LLM
API_BASE_URL=http://127.0.0.1:8000                 # Backend URL (default)
CORS_ORIGINS=http://localhost:3000                 # Frontend URL for CORS

# LLM Model Selection
LLM_MODEL=qwen2.5                                   # Default LLM model
CONTEXT_SIZE=4096                                   # Max context tokens
TEMPERATURE=0.7                                     # LLM creativity (0-1)

# Embedding Model
EMBEDDING_MODEL=all-MiniLM-L6-v2                   # Sentence-transformers model

# Image Generation
IMAGE_QUALITY_DEFAULT=standard                      # Default: high, standard, artistic, minimal
IMAGE_PROVIDER_PRIMARY=huggingface                  # Primary: huggingface, prodia, pollinations
IMAGE_TIMEOUT_SECONDS=120                           # Max wait for image generation

# Podcast/TTS
VOICE_OPTIONS=male,female,varied                    # Available voices
SPEECH_RATE=1.0                                     # Speaking speed multiplier

# File Upload
MAX_UPLOAD_SIZE_MB=500                              # Maximum file size
ALLOWED_EXTENSIONS=pdf,docx,txt,png,jpg,mp4         # Supported formats

# Storage Paths
UPLOAD_DIR=backend/uploaded_documents               # Where to store uploads
STATIC_DIR=backend/static                           # Where to serve static files
VECTOR_STORE_DIR=backend/vector_store               # Chroma database location

# Production
DEBUG=false                                          # Set to true for development
LOG_LEVEL=INFO                                       # DEBUG, INFO, WARNING, ERROR
```

### 11.2 Python Dependencies (Backend)

**File:** `backend/requirements.txt`

```
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
python-multipart>=0.0.6
pydantic>=2.0.0
sentence-transformers>=2.2.0
chromadb>=0.4.0
torch>=2.0.0
transformers>=4.35.0
pydantic-settings>=2.0.0
httpx>=0.25.0
pillow>=10.0.0
pydub>=0.25.1
requests>=2.31.0
```

### 11.3 Frontend Dependencies

**File:** `package.json`

```json
{
  "dependencies": {
    "next": "^16.0.0",
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  },
  "devDependencies": {
    "tailwindcss": "^3.0.0",
    "postcss": "^8.0.0"
  }
}
```

### 11.4 Docker Setup

**Files:** `Dockerfile`, `docker-compose.yml`

```yaml
# Example docker-compose.yml
version: '3.8'
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - HF_TOKEN=${HF_TOKEN}
      - DEBUG=false
    volumes:
      - ./backend/uploaded_documents:/app/uploaded_documents
      - ./backend/vector_store:/app/vector_store
      - ./backend/static:/app/static

  frontend:
    build: .
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 12. Constraints & Assumptions

### 12.1 Constraints

| Constraint | Impact | Mitigation |
|-----------|--------|-----------|
| Single-tenant, no auth | Risk if exposed; suitable for internal/demo use | Add auth layer in future; not required for MVP |
| Local filesystem storage | Not suitable for distributed/cloud deployments | Use S3 or cloud storage adapter if needed |
| Synchronous LLM calls | Can block if LLM service slow | Implement job queues with Celery/Redis for scale |
| No request queuing | High load may cause timeouts | Implement load balancer + multiple instances |
| Chroma SQLite (not production DB) | Single-write, limited concurrency | Migrate to PostgreSQL with pgvector for prod |
| External image provider dependency | Downtime = degraded UX (though fallback helps) | Keep fallback providers reliable |

### 12.2 Assumptions

1. **Internet connectivity:** HuggingFace, Prodia, Pollinations APIs are reachable
2. **User files are safe:** Assumes uploaded files don't contain malware; no antivirus scanning
3. **LLM context is sufficient:** Assumes default 4096 tokens covers most documents
4. **Embeddings are stable:** Assumes sentence-transformers model won't change mid-workflow
5. **Local storage is sufficient:** Assumes filesystem has space; no auto-cleanup if disk fills
6. **Single backend instance:** Assumes no horizontal scaling (yet); works fine for < 10 concurrent users
7. **Browser supports modern JavaScript:** Assumes ES6+, fetch API, EventSource (SSE)

---

## 13. Security & Privacy

### 13.1 Data Security

| Aspect | Current | Recommended for Production |
|--------|---------|---------------------------|
| **Authentication** | None | JWT or OAuth2 |
| **Authorization** | No roles | RBAC (admin, user, viewer) |
| **Encryption in Transit** | HTTP (dev) | HTTPS with TLS 1.3 |
| **Encryption at Rest** | None | AES-256 for sensitive files |
| **API Keys** | Via env var | HashiCorp Vault or AWS Secrets |
| **Rate Limiting** | None | 100 requests/min per IP |
| **Input Validation** | Pydantic models | Add file type verification, size checks |
| **SQL Injection** | N/A (no SQL) | Chroma uses parameterized queries |
| **XSS Protection** | React auto-escapes | Add CSP headers, sanitize user input |
| **CSRF Tokens** | None | Add SameSite cookies, CSRF headers |

### 13.2 Privacy

- **Data Residency:** All data stored locally by default; no external backups without user consent
- **Third-party Sharing:** Document content sent to HuggingFace/Prodia/Pollinations for image gen (document this clearly)
- **LLM Inference:** If using Groq or Ollama APIs, queries may be logged by those providers (disclose in privacy policy)
- **User Content:** Users retain ownership; can delete anytime via API

### 13.3 Compliance Notes

- **GDPR:** Ensure "right to deletion" via `/documents/{id}` endpoint; audit logging of deletions
- **CCPA:** Provide data download/portability via `/download/{id}` endpoint
- **SOC 2:** Would require formal audit, access controls, incident response plan (out of current scope)

### 13.4 Recommended Security Hardening (Future)

1. Add API key authentication
2. Implement rate limiting (Flask-Limiter)
3. Enable HTTPS in production
4. Add audit logging for sensitive operations
5. Implement Content Security Policy headers
6. Add file type verification (magic bytes check, not just extension)
7. Set up WAF (Web Application Firewall)

---

## 14. Performance Requirements

### 14.1 Response Time SLAs

| Endpoint | P50 | P95 | P99 |
|----------|-----|-----|-----|
| `/health` | < 50ms | < 100ms | < 200ms |
| `POST /chat` (first token) | 2s | 5s | 10s |
| `POST /chat` (streaming) | > 20 tokens/sec | > 15 tokens/sec | > 10 tokens/sec |
| `POST /summary` | 30s | 60s | 120s |
| `POST /generate_ppt` | 45s | 90s | 180s |
| `POST /visual-analytics/generate-visual` | 40s | 80s | 150s |
| `POST /generate_image` | 45s | 100s | 180s |
| `POST /generate_podcast` | 60s | 180s | 300s |
| `POST /upload` (50MB file) | 5s | 10s | 20s |

### 14.2 Throughput Requirements

- **Minimum Concurrent Users:** 10
- **Minimum Concurrent Uploads:** 5
- **Minimum Concurrent Chat Sessions:** 10
- **Batch Image Generation (6 images):** Must complete in < 400 seconds

### 14.3 Resource Usage

| Resource | Target | Notes |
|----------|--------|-------|
| Memory (backend) | < 4GB per instance | Embedding models + LLM in memory |
| CPU | < 80% average | Async I/O, multi-threaded workloads |
| Disk I/O | < 100 MB/s sustained | File uploads, vector DB writes |
| Network | Bandwidth-dependent | Image generation downloads, LLM API calls |

### 14.4 Caching Strategy

- **Embeddings:** Cached in Chroma; persist across sessions
- **User queries:** No built-in caching (considered stateless)
- **Generated images:** Stored in filesystem; reusable if same prompt seen again (future optimization)
- **LLM responses:** Not cached (depends on query freshness)

### 14.5 Load Testing Plan

- **Tool:** Apache JMeter or Locust
- **Scenarios:**
  - 10 concurrent users uploading 10MB files simultaneously
  - 10 concurrent users chatting with same document
  - Sequential: upload → status poll → chat → summary → visual analytics
- **Acceptance Criteria:** P95 response time meets SLAs above; no 5xx errors

---

## 15. Testing Strategy

### 15.1 Unit Testing

**Scope:** Core business logic (embedding, chunking, prompt generation, etc.)

```python
# Example: test_prompt_generator.py
def test_prompt_generator_comparison():
    pg = PromptGenerator()
    prompt = pg.generate("comparison", "Apple vs Samsung")
    assert "infographic" in prompt.lower() or "compare" in prompt.lower()

def test_prompt_generator_flowchart():
    pg = PromptGenerator()
    prompt = pg.generate("flowchart", "User login process")
    assert "diagram" in prompt.lower() or "flow" in prompt.lower()
```

**Target:** 80%+ code coverage for `backend/services/` and `backend/features/`

### 15.2 Integration Testing

**Scope:** End-to-end workflows (upload → embedding → chat)

```python
# Example: test_upload_and_chat.py
def test_upload_and_analyze():
    # 1. Upload a test PDF
    # 2. Poll status until "completed"
    # 3. Chat with document
    # 4. Verify response cites document content
    pass

def test_image_generation_fallback():
    # 1. Mock HF API to fail with 503
    # 2. Call /visual-analytics/generate-visual
    # 3. Verify fallback to Prodia triggered
    # 4. Verify image returned successfully
    pass
```

### 15.3 Performance Testing

- **Baseline:** Measure P50/P95/P99 for each endpoint
- **Regression:** Re-test on each release
- **Load:** Simulate 10+ concurrent users
- **Soak:** Run for 1 hour at steady load; check memory leaks

### 15.4 Security Testing

- **Input Validation:** Test with malicious files, oversized uploads, SQL injection attempts
- **Auth Bypass:** Verify admin endpoints reject unauthenticated requests (when auth added)
- **Dependency Scan:** Regular `pip audit` and npm audit
- **SAST:** Optional: SonarQube or Snyk for static analysis

### 15.5 User Acceptance Testing (UAT)

**Test Cases:**
1. **Upload & Chat:** User uploads PDF, chats with it, verifies cited answers
2. **Multi-modal:** User requests diagram in chat; system generates visual
3. **Batch Export:** User generates PPT, summary, images; downloads all
4. **Error Handling:** User uploads unsupported file; receives clear error message

### 15.6 Browser/Client Testing

| Browser | Version | Status |
|---------|---------|--------|
| Chrome | Latest | ✅ Supported |
| Firefox | Latest | ✅ Supported |
| Safari | Latest | ✅ Supported |
| Edge | Latest | ✅ Supported |
| Mobile (iOS) | Latest | ⚠️ Limited (file upload may require app) |
| Mobile (Android) | Latest | ⚠️ Limited (file upload may require app) |

---

## 16. Deployment & Operations

### 16.1 Development Environment

**Setup (Windows):**
```powershell
# Backend setup
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Set HF_TOKEN environment variable
$env:HF_TOKEN = "your_token_here"
python main.py

# Frontend setup (in new terminal)
npm install
npm run dev

# Access at http://localhost:3000
```

**Setup (Linux/Mac):**
```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export HF_TOKEN="your_token_here"
python main.py

# Frontend
npm install
npm run dev
```

### 16.2 Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up --build

# Or manually:
docker build -t smrt-doc-backend ./backend
docker build -t smrt-doc-frontend .

docker run -p 8000:8000 -e HF_TOKEN=xxx smrt-doc-backend
docker run -p 3000:3000 smrt-doc-frontend
```

### 16.3 Production Checklist

- [ ] Set all required environment variables (HF_TOKEN, etc.)
- [ ] Enable HTTPS (reverse proxy with Let's Encrypt)
- [ ] Configure firewall rules (allow 80, 443; restrict 8000, 3000)
- [ ] Set up monitoring/alerting (Prometheus, Grafana, or similar)
- [ ] Configure log aggregation (ELK, Splunk, or file rotation)
- [ ] Set up automated backups for `vector_store/` and uploads
- [ ] Enable rate limiting (nginx or Python middleware)
- [ ] Test health endpoints from monitoring service
- [ ] Document runbooks for common issues (HF token expiry, disk full, service hang)
- [ ] Set up on-call rotation and incident response process

### 16.4 Monitoring & Observability

**Key Metrics:**
- Backend uptime %
- Mean response time by endpoint
- P95 latency for image generation
- Vector DB size (MB)
- Disk usage (uploads + processed)
- Error rate by endpoint
- LLM API call latency
- Image provider fallback rate

**Alerting Thresholds:**
- Backend down → alert immediately
- P95 latency > 2x baseline → investigate
- Disk usage > 80% → alert ops
- Vector DB size > 50GB → plan migration
- Error rate > 5% → page on-call

### 16.5 Scheduled Maintenance

| Task | Frequency | Effort |
|------|-----------|--------|
| Backup vector store | Daily | Automated script |
| Log rotation | Weekly | Automated |
| Old document cleanup | Monthly | `POST /admin/cleanup?days=90` |
| Dependency updates | Monthly | Security review + testing |
| Full system restart | As needed | < 5 min downtime |

---

## 17. Risks & Mitigation

### 17.1 Identified Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|-----------|
| HuggingFace API downtime | Medium | High | Use Prodia/Pollinations fallback; cache results |
| Disk fills up (large uploads) | Low | High | Set MAX_UPLOAD_SIZE, auto-cleanup old docs |
| LLM too slow (cold start) | Medium | Medium | Pre-warm models on startup; async processing |
| Chroma DB corruption | Low | High | Daily backups; migration plan to PostgreSQL |
| Memory leak in backend | Low | Medium | Monitor memory over time; restart nightly |
| User uploads malware | Low | High | Add file type verification; antivirus scan (future) |
| Unauthorized API access | High (no auth) | High | Add authentication; API key management system |
| Sensitive data exposure | Medium | High | Encrypt in transit (HTTPS); at-rest encryption (future) |
| Concurrent request limits exceeded | Medium | Medium | Implement queuing; horizontal scaling |

### 17.2 Mitigation Strategies

1. **Redundancy:** Image provider fallback (HF → Prodia → Pollinations)
2. **Monitoring:** Health checks, uptime monitoring, alerting
3. **Backups:** Daily backups of vector store and uploads
4. **Rate Limiting:** Implement per-IP/per-user limits (future)
5. **Error Handling:** Clear error messages; automatic retry with exponential backoff
6. **Documentation:** Runbooks for common issues and recovery procedures
7. **Testing:** Load testing before production release
8. **Authentication:** Add in next phase before public exposure

---

## 18. Acceptance Criteria

### 18.1 Functional Acceptance

- [x] **Upload:** User can upload PDF, DOCX, TXT, PNG, JPG, MP4 < 500MB
- [x] **Status Polling:** UI polls `/documents/{id}/status` every 1 second; completes in < 60s
- [x] **Chat:** User can ask questions; system streams answers with document citations
- [x] **Intent Detection:** Chat detects "show me a diagram" and routes to visual generation
- [x] **Summary:** System generates multi-page summary in < 120 seconds
- [x] **Slides:** System generates PPT outline with optional images in < 180 seconds
- [x] **Analytics (Text):** System returns metrics, themes, sentiment in < 60 seconds
- [x] **Analytics (Visual):** System generates one of 6 chart types as image in < 150 seconds
- [x] **Image Generation:** System generates doc-grounded image; HF primary, fallback to Prodia/Pollinations
- [x] **Podcast:** System generates audio in selectable voices; plays in browser
- [x] **Download:** User can download original file or generated assets
- [x] **Admin:** System provides health check, stats, cleanup endpoints
- [x] **Error Handling:** System returns clear error messages (not generic 500 errors)

### 18.2 Non-Functional Acceptance

- [x] **Performance:** P95 latencies meet SLAs defined in Section 14.1
- [x] **Scalability:** System handles 10 concurrent users without degradation
- [x] **Reliability:** Image generation fallback triggers and succeeds in < 150 seconds
- [x] **Usability:** Upload-to-chat flow completes in < 3 minutes
- [x] **Observability:** Health endpoints provide service status; logs are structured
- [x] **Security:** API keys in env vars; no hardcoded secrets; basic input validation

### 18.3 UAT Sign-Off

**Testers:** Product manager, 2–3 end users, developer

**Verification:** Each user completes:
1. Upload document
2. Wait for processing
3. Chat with document (verify cited answers)
4. Generate summary, slides, image, podcast
5. Download results
6. Confirm UX is intuitive and error messages are clear

**Sign-Off:** All 4 users successfully complete all tasks; no critical bugs reported.

---

## 19. Appendices

### 19.1 Appendix A: Architecture Diagrams

#### Data Flow: Upload & Embedding Pipeline
```
User Upload (File)
    ↓
FastAPI /upload endpoint
    ↓
Store raw file → uploaded_documents/
    ↓
Extract text (PDF/DOCX parser)
    ↓
Chunk text (semantic; ~500 tokens/chunk)
    ↓
Generate embeddings (sentence-transformers)
    ↓
Store embeddings + text → Chroma SQLite
    ↓
Update status → completed
    ↓
User polls status endpoint → sees "completed"
```

#### Data Flow: Chat & RAG
```
User Query
    ↓
FastAPI /chat endpoint
    ↓
Embed query (same model as document chunks)
    ↓
Retrieve top-k similar chunks from Chroma
    ↓
Pass query + chunks to LLM
    ↓
LLM generates answer
    ↓
Stream tokens to client via SSE
    ↓
Client displays tokens in real-time
```

#### Data Flow: Visual Analytics Generation
```
User requests visual (e.g., "comparison")
    ↓
Extract/summarize relevant content
    ↓
PromptGenerator creates image prompt
    ↓
ImageService calls HuggingFace FLUX.1-schnell
    ↓
If HF times out or fails:
    → Retry HF (20s wait)
    → Try Prodia
    → Try Pollinations
    ↓
Save image → static/images/img_xyz.jpg
    ↓
Return URL + provider info
    ↓
Client displays image
```

### 19.2 Appendix B: Example API Workflows

#### Workflow 1: Upload & Analyze
```
1. POST /upload (file: report.pdf)
   Response: { "id": "doc_123", "status": "uploading" }

2. GET /documents/doc_123/status (poll every 1s)
   Response: { "status": "processing", "progress": 50 }
   Response: { "status": "processing", "progress": 100 }
   Response: { "status": "completed", "total_chunks": 42 }

3. POST /chat
   Body: { "message": "What are key findings?", "document_id": "doc_123" }
   Response: SSE stream of tokens

4. POST /summary
   Body: { "document_id": "doc_123", "page_limit": 2 }
   Response: { "pages": ["Page 1 summary...", "Page 2 summary..."] }

5. POST /visual-analytics/generate-visual
   Body: { "visualization_type": "comparison", ... }
   Response: { "image_url": "http://localhost:8000/static/images/img_xyz.jpg" }

6. POST /generate_podcast
   Body: { "document_id": "doc_123", "voice": "female" }
   Response: { "audio_url": "http://localhost:8000/static/audio/podcast_xyz.mp3" }

7. GET /download/doc_123
   Response: Binary PDF file
```

#### Workflow 2: Multi-step Dashboard
```
User lands on http://localhost:3000/dashboard?doc=doc_123

Tab 1 - Chat:
  Input: "Compare A and B"
  System detects intent → "image" → auto-generates visual

Tab 2 - Summary:
  Generated on-demand; shown as paginated text

Tab 3 - Slides:
  "Generate with images" checkbox
  Output: JSON array of slides with image URLs

Tab 4 - Analytics:
  Textual insights + 6 visual types to choose from

Tab 5 - Podcast:
  Select voice + speed
  Generate → play in browser

Tab 6 - Images:
  Extracted images from document + web search results
```

### 19.3 Appendix C: File Structure

```
project-root/
├── backend/
│   ├── main.py                          # FastAPI entry point
│   ├── requirements.txt                 # Python dependencies
│   ├── Dockerfile
│   ├── core/
│   │   ├── config.py                   # Configuration & settings
│   │   ├── database.py                 # Chroma initialization
│   │   └── __init__.py
│   ├── features/
│   │   ├── audio_processor.py
│   │   ├── comparison_generator.py
│   │   ├── deduplication_utils.py
│   │   ├── flowchart_generator.py
│   │   ├── generator_cache.py
│   │   ├── graph_generator.py
│   │   ├── image_generator.py
│   │   ├── image_generator_v2.py
│   │   ├── metrics_generator.py
│   │   ├── mindmap_generator.py
│   │   ├── podcast_generator.py
│   │   ├── prompt_generator.py
│   │   ├── visual_analytics_generator.py
│   │   └── __init__.py
│   ├── routes/                          # Route handlers (may be combined in main.py)
│   ├── services/                        # Embedding, image, LLM services
│   ├── utils/                           # Helper functions
│   ├── uploaded_documents/              # Uploaded files storage
│   ├── processed_data/                  # Processed text, metrics, images
│   ├── vector_store/                    # Chroma SQLite DB
│   ├── static/                          # Generated images, audio
│   │   ├── images/
│   │   └── audio/
│   └── logs/                            # Server logs
├── src/                                 # Frontend source
│   ├── app/
│   │   ├── page.js                     # Landing page (upload)
│   │   ├── dashboard/
│   │   │   └── page.js                 # Dashboard (6 tabs)
│   │   └── layout.js
│   ├── components/                      # Reusable React components
│   ├── utils/                           # Frontend helpers
│   └── styles/                          # CSS
├── public/                              # Static assets (favicon, etc.)
├── package.json                         # Frontend dependencies
├── next.config.mjs                      # Next.js configuration
├── tsconfig.json                        # TypeScript (if used)
├── tailwind.config.js                   # Tailwind CSS config
├── postcss.config.js                    # PostCSS config
├── docker-compose.yml
├── Dockerfile                           # Frontend Dockerfile
├── README.md                            # Quick start guide
├── SRS.md                               # This file
└── docs/                                # Additional documentation
    └── SRS.md
```

### 19.4 Appendix D: Model & Provider Information

**Embedding Model:**
- Model: `all-MiniLM-L6-v2` (sentence-transformers)
- Dimensions: 384
- License: Apache 2.0
- Performance: Fast, suitable for semantic search

**LLM Primary:**
- Model: Qwen 2.5
- Context: 4096 tokens
- Provider: Local or via API (configurable)
- License: Compatible with most uses

**LLM Optional:**
- Groq API: Fast inference (optional)
- Ollama: Local LLM (optional)

**Image Generation Primary:**
- Model: FLUX.1-schnell
- Provider: HuggingFace
- Speed: 30–60 seconds
- Cost: Free (with HF_TOKEN)
- Quality: High (8K photorealistic)

**Image Generation Fallbacks:**
- Prodia: Mid-range quality, 45–90 seconds
- Pollinations: Good fallback, 45–120 seconds

**TTS (Podcast):**
- Provider: Built-in or third-party
- Voices: Male, Female, Varied
- Speeds: Slow, Normal, Fast

### 19.5 Appendix E: Configuration Examples

**Development Config:**
```python
# backend/core/config.py
DEBUG = True
LOG_LEVEL = "DEBUG"
HF_TOKEN = os.getenv("HF_TOKEN", "")  # Must set or image gen fails
CORS_ORIGINS = ["http://localhost:3000"]
API_BASE_URL = "http://127.0.0.1:8000"
DATABASE_URL = "sqlite:///./vector_store/chroma.sqlite3"
MAX_UPLOAD_SIZE_MB = 500
LLM_MODEL = "qwen2.5"
CONTEXT_SIZE = 4096
TEMPERATURE = 0.7
```

**Production Config:**
```python
DEBUG = False
LOG_LEVEL = "INFO"
HF_TOKEN = os.getenv("HF_TOKEN")  # Required
CORS_ORIGINS = ["https://yourdomain.com"]
API_BASE_URL = "https://api.yourdomain.com"
DATABASE_URL = "postgresql://user:pass@db/vector_db"  # Use PostgreSQL
MAX_UPLOAD_SIZE_MB = 1000
RATE_LIMIT_PER_MINUTE = 100
SSL_CERT_PATH = "/etc/ssl/certs/cert.pem"
SSL_KEY_PATH = "/etc/ssl/private/key.pem"
```

### 19.6 Appendix F: Glossary

| Term | Definition |
|------|-----------|
| **RAG** | Retrieval Augmented Generation; retrieving relevant docs before LLM inference |
| **Embedding** | Numerical vector representation of text, used for semantic search |
| **Chunk** | Semantic segment of document (typically 500 tokens) |
| **Vector Store** | Database (Chroma) storing embeddings + metadata for fast retrieval |
| **Fallback** | Alternate provider triggered if primary fails |
| **SSE** | Server-Sent Events; streaming protocol for real-time updates |
| **SLA** | Service Level Agreement; response time targets |
| **P50/P95/P99** | Percentile latencies (50th, 95th, 99th percentile) |
| **LLM** | Large Language Model (Qwen 2.5, Groq, etc.) |
| **TTS** | Text-to-Speech; converts text to audio |
| **Intent** | User's underlying goal (chat, image, diagram, etc.) |
| **CI/CD** | Continuous Integration / Continuous Deployment |

---

## Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-03-22 | Dev Team | Initial SRS document; comprehensive coverage of all requirements |

---

## Sign-Off

**Prepared by:** Development Team  
**Reviewed by:** [Product Manager] _______________  
**Approved by:** [Project Lead] _______________  
**Date:** ________________________

---

**End of SRS Document**
