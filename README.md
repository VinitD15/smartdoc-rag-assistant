#  Smart Document AI Assistant

A full-stack, RAG-powered web app that lets you upload a document and instantly **chat with it, summarize it, turn it into slides, generate visuals, or listen to it as a podcast** — instead of reading it end to end.

Built with **Next.js (React)** on the frontend and **FastAPI (Python)** on the backend, using Retrieval-Augmented Generation (RAG) with a local vector database so answers stay grounded in the uploaded document.

---

##  Screenshots

### Landing Page
![Landing Page](public/landing-page.png)

### Chat / Q&A
![Q&A](public/qa.png)

### Summarization
![Summary](public/summary.png)

### Flowchart Generator
![Flowchart](public/flowchart.png)

### Mind Map Generator
![Mindmap](public/mindmap.png)

### ER Graph Generator
![ER Graph](public/er-graph.png)

### Timeline Generator
![Timeline Generator](public/timeline-generator.png)

### Comparison Generator
![Comparison Generator](public/comparison-generator.png)

### AI Image Generation
![Image Generation](public/image-generation.png)

### Podcast Generator
![Podcast Generator](public/podcast-generator.png)

---

##  Features

###  Document Understanding
- **Multi-format ingestion**: PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), and plain text — each with a dedicated processor.
  - Video files are parsed by extracting keyframes and analyzing them with an AI vision model.
  - Images are processed with **OCR (Tesseract)** *and* AI vision captioning.
  - Excel sheets are chunked and their numeric columns are analyzed automatically.
- Text is chunked, embedded, and stored in a local vector database (Chroma DB) for fast semantic retrieval.

### 💬 Chat & Q&A
- Real-time, streaming chat answers grounded only in the uploaded document (RAG).
- **Embedding-based topic filtering** — a relevance gate that scores retrieved chunks against the query so answers stay on-topic instead of pulling in loosely related content.
- **Per-document conversational memory** — the assistant remembers document summaries, key insights, and extracted facts across a session so follow-up questions stay contextual.
- **In-chat image generation** — ask it to generate an image (e.g. "generate an image of this") and it will create one grounded strictly in the uploaded document's content, not general/outside knowledge.


###  Content Generation
- **Summarization** — configurable-length summaries of long documents.
- **Slide generation** — converts document content into structured slide decks (titles + bullet points), exportable via `pptxgenjs`.
- **Visual generation** — flowcharts, mind maps (with flashcard mode), timelines, comparison charts, and relationship graphs generated directly from document content.
- **Analytics dashboards** — a dedicated visual-analytics engine that classifies the query, routes it to the right chart generator, and returns structured, validated dashboard data (metrics, charts, summaries).
- **AI image generation** with a multi-provider fallback chain (primary generator → backup services), plus a separate **web image search** fallback (DuckDuckGo → Wikimedia → curated → placeholder) so image results never come back empty.
- **Podcast / audio generation** — turns summaries into natural-sounding narrated audio using text-to-speech, with a text-cleaning pass that works across textbooks, papers, and reports, and topic-keyword extraction to script multi-speaker conversations.

###  Reliability Engineering
- **Multi-provider LLM routing with automatic failover**: Groq (fast inference) → local Ollama (offline backup) → Google Gemini (fallback), with request throttling to respect provider rate limits.
- **Response caching (TTL-based)** for generated visuals/content to avoid redundant regeneration.
- **Deduplication utilities** to filter near-duplicate generated content.
- Document lifecycle management: upload status tracking, download, delete, and admin endpoints to reset the vector store or run cleanup.

---

##  Architecture

```
User (Web Browser)
      │  request/response
      ▼
Frontend — Next.js / React (chat, upload, dashboard, visualizations)
      │  HTTP/JSON            ▲ streaming
      ▼                       │
Backend — FastAPI (routing, orchestration, RAG logic)
      │
      ├── Document Processing Service (chunking + embedding) ──► Local Storage
      │
      ├── Vector Database (Chroma DB) ──► TTS Engine ──► Audio Output
      │
      └── External AI APIs (Groq LLM, Ollama, Gemini, Hugging Face images)
                 │ if primary fails
                 ▼
          Fallback services (backup LLM / image providers)
```

The system follows a standard RAG flow: documents are chunked → embedded → stored in a vector database → retrieved at query time → passed to an LLM to generate a grounded response.

---

##  Tech Stack

**Frontend**
- Next.js 16 / React 19, Tailwind CSS
- `recharts` for analytics charts, `@react-pdf-viewer` for in-browser PDF viewing
- `pptxgenjs`, `jspdf`, `docx` for client-side export of generated slides/documents
- `xlsx`, `mammoth` for client-side spreadsheet/Word parsing

**Backend**
- FastAPI (Python), served with Uvicorn
- Chroma DB (vector store) + `sentence-transformers` (embeddings)
- Groq API (Llama 3.1 inference), Google Gemini API, local Ollama — as a 3-tier LLM fallback chain
- Hugging Face, Prodia, Pollinations — AI image generation with fallback
- Kokoro-ONNX and Piper — offline text-to-speech engines
- OpenCV for video frame extraction, Tesseract for OCR

**Infra**
- Docker / Docker Compose for containerized deployment (backend + Ollama)

---

##  Getting Started

### Frontend
```bash
npm install
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```
Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

### Backend
```bash
cd backend
pip install -r requirements.txt
```

You'll also need to download a few model files that aren't stored in this repo (they're large and gitignored). See **[Model Setup](#-model-setup)** below.

Then run the backend:
```bash
python main.py
# or, with Docker:
docker-compose up
```

###  Model Setup

These files must be downloaded manually before running the backend:

| File | Size | Location | Source |
|---|---|---|---|
| `kokoro-v1.0.onnx` | ~310MB | `backend/` | [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) |
| `voices-v1.0.bin` | ~27MB | `backend/` | [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) |
| `en_US-amy-medium.onnx` | ~61MB | `backend/models/tts/` | [piper-voices (HF)](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/amy/medium) |
| `en_US-lessac-medium.onnx` | ~61MB | `backend/models/tts/` | [piper-voices (HF)](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium) |

```bash
# Kokoro TTS
cd backend
wget https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
wget https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

# Piper voices
mkdir -p models/tts && cd models/tts
wget "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx?download=true" -O en_US-amy-medium.onnx
wget "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx?download=true" -O en_US-lessac-medium.onnx

# Local LLM models via Ollama (Docker)
./setup_models.sh
```

> SQLite databases (`*.db`) are created automatically on first run and are gitignored, since they're runtime data rather than source code.

---

##  Key API Endpoints

| Endpoint | Description |
|---|---|
| `POST /upload` | Upload and process a document |
| `POST /chat` | Ask a question about a document (streamed response) |
| `POST /summary` | Generate a document summary |
| `POST /generate_ppt` | Generate a slide deck from document content |
| `POST /generate_image` | Generate an AI image from a prompt |
| `GET /image_search` | Web image search with multi-source fallback |
| `POST /generate_podcast` | Generate narrated audio from a summary |
| `POST /visual-analytics/generate-visual` | Generate an analytics dashboard/chart |
| `GET /documents` | List uploaded documents |
| `GET /stats` | System usage stats |
| `POST /admin/reset_vectors` | Reset the vector database |

---

##  Project Structure

```
├── src/                      # Next.js frontend (chat UI, dashboard, visualizations)
├── backend/
│   ├── main.py                # FastAPI app + route orchestration
│   ├── core/                  # Config and database setup
│   ├── processors/            # Per-file-type document parsers (PDF, Word, Excel, PPT, image, video, text)
│   ├── services/               # Embeddings, vector store, LLM routing, memory, image search, analytics
│   ├── features/               # Generators: summary, slides, flowcharts, mindmaps, graphs, timelines,
│   │                            #   comparisons, podcasts, images, prompts, visual analytics
│   └── routes/                 # Additional route modules
└── docker-compose.yml
```

---

##  Learn More

To learn more about the technologies behind this project:

- [Next.js Documentation](https://nextjs.org/docs) — learn about Next.js features and API.
- [FastAPI Documentation](https://fastapi.tiangolo.com/) — learn about building APIs with FastAPI.
- [Chroma DB](https://docs.trychroma.com/) — the vector database used for retrieval.

---

##  Known Limitations

- No user authentication/login system yet.
- Data (documents, database) is stored locally, not in the cloud.
- Depends on external AI APIs for some features — response quality and speed vary by provider and internet availability.
- Large files require more system memory to process.

##  Future Enhancements

- User authentication and account management
- Cloud-based storage
- Voice input for hands-free interaction
- Multi-document / cross-document querying
- Deployment
