#!/bin/bash

# Smart Document AI - Automated Setup Script
# For Linux/Mac systems

set -e  # Exit on error

echo "=============================================="
echo "  Smart Document AI - Automated Setup"
echo "=============================================="
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

# Check if running on supported OS
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    OS="linux"
    print_status "Detected Linux"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    OS="mac"
    print_status "Detected macOS"
else
    print_error "Unsupported OS: $OSTYPE"
    exit 1
fi

# Check Python version
echo ""
echo "Checking Python installation..."
if command -v python3.11 &> /dev/null; then
    PYTHON_CMD="python3.11"
    print_status "Python 3.11 found"
elif command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version | cut -d ' ' -f 2 | cut -d '.' -f 1,2)
    if [ "$PYTHON_VERSION" == "3.11" ]; then
        PYTHON_CMD="python3"
        print_status "Python 3.11 found"
    else
        print_error "Python 3.11 required, found $PYTHON_VERSION"
        exit 1
    fi
else
    print_error "Python 3.11 not found"
    echo "Install Python 3.11 first"
    exit 1
fi

# Check if Ollama is installed
echo ""
echo "Checking Ollama installation..."
if command -v ollama &> /dev/null; then
    print_status "Ollama is installed"
else
    print_warning "Ollama not found. Installing..."
    curl -fsSL https://ollama.ai/install.sh | sh
    print_status "Ollama installed"
fi

# Check if Ollama is running
if pgrep -x "ollama" > /dev/null; then
    print_status "Ollama is running"
else
    print_warning "Starting Ollama..."
    ollama serve &
    sleep 3
    print_status "Ollama started"
fi

# Pull required models
echo ""
echo "Pulling AI models (this may take 10-15 minutes)..."
echo "Downloading qwen2.5:3b (4.7GB)..."
ollama pull qwen2.5:3b
print_status "qwen2.5:3b downloaded"

echo "Downloading llava-phi3 (4.5GB)..."
ollama pull llava-phi3
print_status "llava-phi3 downloaded"

# Navigate to backend directory
cd backend || exit 1

# Create virtual environment
echo ""
echo "Setting up Python virtual environment..."
if [ -d "venv" ]; then
    print_warning "Virtual environment exists, removing..."
    rm -rf venv
fi

$PYTHON_CMD -m venv venv
print_status "Virtual environment created"

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
print_status "Upgrading pip..."
pip install --upgrade pip > /dev/null 2>&1

# Install requirements
echo ""
echo "Installing Python packages (this may take 5-10 minutes)..."
pip install -r requirements.txt
print_status "Python packages installed"

# Download spaCy model
echo ""
echo "Downloading NLP models..."
python -m spacy download en_core_web_sm > /dev/null 2>&1
print_status "spaCy model downloaded"

# Download NLTK data
python -c "import nltk; nltk.download('punkt', quiet=True); nltk.download('stopwords', quiet=True)"
print_status "NLTK data downloaded"

# Install Tesseract (for OCR)
echo ""
echo "Checking Tesseract OCR..."
if command -v tesseract &> /dev/null; then
    print_status "Tesseract is installed"
else
    print_warning "Installing Tesseract OCR..."
    if [ "$OS" == "linux" ]; then
        sudo apt-get update > /dev/null 2>&1
        sudo apt-get install -y tesseract-ocr tesseract-ocr-eng > /dev/null 2>&1
    elif [ "$OS" == "mac" ]; then
        brew install tesseract > /dev/null 2>&1
    fi
    print_status "Tesseract installed"
fi

# Create .env file
echo ""
echo "Creating environment configuration..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    print_status ".env file created"
else
    print_warning ".env file already exists, skipping"
fi

# Create necessary directories
echo ""
echo "Creating directory structure..."
mkdir -p uploaded_documents processed_data vector_store database logs .cache
print_status "Directories created"

# Initialize database
echo ""
echo "Initializing database..."
python -c "from core.database import db; print('Database initialized!')" 2>&1 | grep -q "initialized"
if [ $? -eq 0 ]; then
    print_status "Database initialized"
else
    print_error "Database initialization failed"
fi

# Test imports
echo ""
echo "Testing imports..."
python -c "
from core.config import Config
from core.database import db
from processors.pdf_processor import PDFProcessor
from services.embedding_service import EmbeddingService
print('All imports successful!')
" > /dev/null 2>&1

if [ $? -eq 0 ]; then
    print_status "All modules imported successfully"
else
    print_error "Import test failed"
    exit 1
fi

# Final status
echo ""
echo "=============================================="
echo "  ✅ SETUP COMPLETE!"
echo "=============================================="
echo ""
echo "Next steps:"
echo "1. Activate virtual environment:"
echo "   $ source venv/bin/activate"
echo ""
echo "2. Start the backend server:"
echo "   $ python main.py"
echo ""
echo "3. In another terminal, start frontend:"
echo "   $ cd ../frontend"
echo "   $ npm run dev"
echo ""
echo "4. Open browser:"
echo "   http://localhost:3000"
echo ""
echo "=============================================="
echo "  Backend: http://127.0.0.1:8000"
echo "  Frontend: http://localhost:3000"
echo "  API Docs: http://127.0.0.1:8000/docs"
echo "=============================================="
