# backend/Dockerfile
FROM python:3.11-slim

WORKDIR /app

# 1. Install System Dependencies
# Essential for pydub (audio), pyttsx3 (TTS), and Tesseract (OCR)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    espeak \
    espeak-data \
    libespeak-dev \
    tesseract-ocr \
    libtesseract-dev \
    poppler-utils \
    libgl1 \
    libglx-mesa0 \
    libglib2.0-0 \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# 2. Install Python Dependencies
# We copy requirements first to leverage Docker cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt --timeout 100

# 3. Copy Backend Source Code
COPY . .

# 4. Create Directory Structure
# Ensures all necessary folders exist for file storage
RUN mkdir -p \
    uploaded_documents \
    .cache/audio \
    .cache/music \
    database \
    vector_store \
    logs

# 5. Expose Port
EXPOSE 8000

# 6. Run FastAPI Server
CMD ["python", "main.py"]