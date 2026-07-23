import os
import shutil
from typing import Optional, List, Tuple

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from langchain_ollama import OllamaLLM, OllamaEmbeddings
from langchain_chroma import Chroma
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ================= CONFIG =================

OLLAMA_MODEL = "qwen2.5:3b-instruct-q4_K_M"
OLLAMA_EMBED_MODEL = "nomic-embed-text"

VECTOR_STORE_PATH = "./chroma_db_local"
UPLOAD_DIR = "./uploaded_files"

SIMILARITY_THRESHOLD = 0.35
TOP_K = 3

os.makedirs(UPLOAD_DIR, exist_ok=True)

# ================= RAG ENGINE =================

class LocalRAGService:
    def __init__(self):
        print("🟢 Initializing RAG Engine...")

        self.embeddings = OllamaEmbeddings(model=OLLAMA_EMBED_MODEL)

        self.llm = OllamaLLM(
            model=OLLAMA_MODEL,
            temperature=0.0,
            num_ctx=2048,
            num_predict=300,
            repeat_penalty=1.1,
            top_p=0.9,
            num_thread=max(1, os.cpu_count() // 2)
        )

        self.vector_store = Chroma(
            persist_directory=VECTOR_STORE_PATH,
            embedding_function=self.embeddings,
            collection_name="local_documents"
        )

        self.prompt = ChatPromptTemplate.from_template(
            """
You are a strict document-based assistant.
RULES:
1. Answer ONLY from the context.
2. If answer is missing, say: "I cannot find the answer in the document."

Context:
{context}

Question:
{question}

Answer:
"""
        )
        print("✅ RAG Ready")

    def ingest_file(self, file_path: str) -> int:
        if file_path.endswith(".pdf"):
            loader = PyPDFLoader(file_path)
        elif file_path.endswith(".txt"):
            loader = TextLoader(file_path)
        else:
            raise ValueError("Unsupported file type")

        raw_docs = loader.load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=600, chunk_overlap=100)
        docs = splitter.split_documents(raw_docs)

        self.vector_store.add_documents(docs)
        print(f"📄 Ingested {len(docs)} chunks")
        return len(docs)

    def query(self, question: str) -> str:
        results = self.vector_store.similarity_search_with_score(question, k=TOP_K)
        
        filtered_docs = [doc for doc, score in results if score < SIMILARITY_THRESHOLD]
        
        if not filtered_docs:
            return "I cannot find the answer in the document."

        context = "\n\n".join(doc.page_content for doc in filtered_docs)
        
        chain = self.prompt | self.llm | StrOutputParser()
        return chain.invoke({"context": context, "question": question})

# ================= API =================

app = FastAPI(title="Fast Local Ollama RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Allow all for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

rag_engine = LocalRAGService()

class ChatRequest(BaseModel):
    query: Optional[str] = None
    message: Optional[str] = None

class ChatResponse(BaseModel):
    answer: str

@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    chunks = rag_engine.ingest_file(file_path)
    return {"status": "success", "chunks_added": chunks}

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    question = request.query or request.message
    if not question:
        raise HTTPException(status_code=400, detail="No question provided")
    
    answer = rag_engine.query(question)
    return ChatResponse(answer=answer)