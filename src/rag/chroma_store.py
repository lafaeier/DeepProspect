"""ChromaDB 连接与 Collection 管理。"""
from __future__ import annotations
import chromadb
import config

# Collection 名称常量
WHITE_PAPERS_COLLECTION = "white_papers"
MARKET_INSIGHTS_COLLECTION = "market_insights"

_client: chromadb.PersistentClient | None = None


def _make_settings() -> dict:
    """构建 ChromaDB 设置，兼容新旧版本。"""
    try:
        from chromadb.config import Settings
        return Settings(anonymized_telemetry=False)
    except ImportError:
        pass
    # chromadb 0.5+ 移除了 Settings 类，直接用 kwargs
    return {}


def get_client() -> chromadb.PersistentClient:
    """获取 ChromaDB 持久化客户端单例。"""
    global _client
    if _client is None:
        settings = _make_settings()
        if isinstance(settings, dict):
            _client = chromadb.PersistentClient(
                path=str(config.CHROMA_PERSIST_DIR),
            )
        else:
            _client = chromadb.PersistentClient(
                path=str(config.CHROMA_PERSIST_DIR),
                settings=settings,
            )
    return _client


def get_collection(name: str):
    """获取或创建指定名称的 Collection。"""
    return get_client().get_or_create_collection(name=name)


def get_white_papers_collection():
    """获取白皮书知识库 Collection。"""
    return get_collection(WHITE_PAPERS_COLLECTION)


def get_market_insights_collection():
    """获取市场洞察缓存 Collection。"""
    return get_collection(MARKET_INSIGHTS_COLLECTION)
