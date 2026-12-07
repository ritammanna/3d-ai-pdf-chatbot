import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

class Config:
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
    
    # Fast low-latency Gemini Flash models (ordered for instant failover)
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest")
    GEMINI_FALLBACK_MODELS = [
        "gemini-flash-lite-latest",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-flash-latest",
    ]
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/text-embedding-004")
    
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 1000))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", 200))
    TOP_K_RESULTS = int(os.getenv("TOP_K_RESULTS", 4))
    
    UPLOAD_DIR = BASE_DIR / "uploads"
    STATIC_DIR = BASE_DIR / "app" / "static"

os.makedirs(Config.UPLOAD_DIR, exist_ok=True)

def resolve_model_name(preferred=None) -> str:
    return preferred or Config.GEMINI_MODEL or "gemini-flash-lite-latest"


def get_model_candidates() -> list[str]:
    """Ordered model list prioritizing fast, high-quota Flash-Lite models."""
    ordered = ["gemini-flash-lite-latest", "gemini-3.5-flash-lite"]
    configured = Config.GEMINI_MODEL
    if configured and configured not in ordered:
        ordered.append(configured)
    for m in Config.GEMINI_FALLBACK_MODELS:
        if m not in ordered:
            ordered.append(m)
    return ordered

def resolve_embedding_model(preferred=None) -> str:
    return Config.EMBEDDING_MODEL or preferred or "models/text-embedding-004"
