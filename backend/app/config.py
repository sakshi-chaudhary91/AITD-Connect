import os
from pathlib import Path
from dotenv import load_dotenv

# Project root = AITD Connect/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

# Security
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# Database
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'aitd_connect.db'}")

# Chatbot
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
LLM_MODEL = "openai/gpt-oss-20b"
LLM_REASONING_EFFORT = "low"  # "low", "medium" or "high" for gpt-oss models; None keeps the model default
STT_MODEL = "whisper-large-v3-turbo"  # voice input ke liye (baad me use hoga)
EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"  # Hindi/Hinglish ke liye

# Folders
UPLOAD_DIR = BASE_DIR / "backend" / "data" / "uploads"
CHROMA_DIR = BASE_DIR / "backend" / "data" / "chroma"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_DIR.mkdir(parents=True, exist_ok=True)