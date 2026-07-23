@echo off
REM Smart Document AI - Windows Setup Script

echo ==============================================
echo   Smart Document AI - Automated Setup
echo ==============================================
echo.

REM Check Python
echo Checking Python installation...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Install Python 3.11 from python.org
    pause
    exit /b 1
)
echo [OK] Python found

REM Check Ollama
echo.
echo Checking Ollama installation...
where ollama >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARNING] Ollama not found
    echo Please install from: https://ollama.ai/download
    echo Press any key to continue after installing...
    pause
)
echo [OK] Ollama found

REM Pull models
echo.
echo Pulling AI models (this may take 10-15 minutes)...
echo Downloading qwen2.5:3b (4.7GB)...
ollama pull qwen2.5:3b
echo [OK] qwen2.5:3b downloaded

echo Downloading llava-phi3 (4.5GB)...
ollama pull llava-phi3
echo [OK] llava-phi3 downloaded

REM Navigate to backend
cd backend

REM Create virtual environment
echo.
echo Creating Python virtual environment...
if exist venv (
    echo [WARNING] Removing existing venv...
    rmdir /s /q venv
)

python -m venv venv
echo [OK] Virtual environment created

REM Activate and install
echo.
echo Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo Upgrading pip...
python -m pip install --upgrade pip

echo.
echo Installing Python packages (5-10 minutes)...
pip install -r requirements.txt
echo [OK] Packages installed

REM Download models
echo.
echo Downloading NLP models...
python -m spacy download en_core_web_sm
echo [OK] spaCy model downloaded

python -c "import nltk; nltk.download('punkt'); nltk.download('stopwords')"
echo [OK] NLTK data downloaded

REM Install Tesseract
echo.
echo [INFO] Please install Tesseract OCR manually:
echo   1. Download from: https://github.com/UB-Mannheim/tesseract/wiki
echo   2. Install to: C:\Program Files\Tesseract-OCR
echo   3. Add to PATH: C:\Program Files\Tesseract-OCR
echo.
pause

REM Create .env
echo.
echo Creating environment configuration...
if not exist .env (
    copy .env.example .env
    echo [OK] .env file created
) else (
    echo [WARNING] .env already exists
)

REM Create directories
echo.
echo Creating directory structure...
mkdir uploaded_documents 2>nul
mkdir processed_data 2>nul
mkdir vector_store 2>nul
mkdir database 2>nul
mkdir logs 2>nul
mkdir .cache 2>nul
echo [OK] Directories created

REM Initialize database
echo.
echo Initializing database...
python -c "from core.database import db; print('Database initialized!')"
echo [OK] Database initialized

REM Test imports
echo.
echo Testing imports...
python -c "from core.config import Config; from core.database import db; print('All imports successful!')"
if %errorlevel% equ 0 (
    echo [OK] All modules working
) else (
    echo [ERROR] Import test failed
    pause
    exit /b 1
)

echo.
echo ==============================================
echo   SETUP COMPLETE!
echo ==============================================
echo.
echo Next steps:
echo 1. Activate virtual environment:
echo    venv\Scripts\activate
echo.
echo 2. Start backend:
echo    python main.py
echo.
echo 3. Start frontend (new terminal):
echo    cd ..\frontend
echo    npm run dev
echo.
echo 4. Open browser:
echo    http://localhost:3000
echo.
echo ==============================================
echo   Backend: http://127.0.0.1:8000
echo   Frontend: http://localhost:3000
echo   API Docs: http://127.0.0.1:8000/docs
echo ==============================================
echo.
pause
