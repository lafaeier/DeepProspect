"""全局配置中心。"""
import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

# ---------- LLM (DeepSeek) ----------
LLM_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")

# ---------- API Keys ----------
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "DeepProspect/1.0")
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "")
COMTRADE_API_KEY = os.getenv("COMTRADE_API_KEY", "")

# ---------- 应用参数 ----------
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "30"))
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "10"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# ---------- 路径 ----------
DATA_DIR = PROJECT_ROOT / "data"
STATIC_DIR = DATA_DIR / "static"
CHROMA_PERSIST_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", str(DATA_DIR / "chroma_db")))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", str(DATA_DIR / "output")))
DOCUMENTS_DIR = DATA_DIR / "documents"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
