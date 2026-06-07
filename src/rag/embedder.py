"""文本嵌入模型封装 — 使用 fastembed（ONNX 运行时，无需 torch）。"""
from __future__ import annotations

# fastembed 的轻量嵌入模型，质量和 all-MiniLM-L6-v2 同级别
MODEL_NAME = "BAAI/bge-small-en-v1.5"

_embedder = None


def get_embedder():
    """获取嵌入模型单例。首次调用自动下载模型（~130MB）。"""
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding
        _embedder = TextEmbedding(model_name=MODEL_NAME)
    return _embedder


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量文本嵌入，返回浮点数向量列表。"""
    model = get_embedder()
    embeddings = list(model.embed(texts))
    return [e.tolist() for e in embeddings]


def embed_query(query: str) -> list[float]:
    """单条查询嵌入。"""
    return embed_texts([query])[0]
