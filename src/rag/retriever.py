"""RAG 检索接口：从 ChromaDB 检索相关文档片段。"""
import logging
from .chroma_store import get_white_papers_collection, get_market_insights_collection
from .embedder import embed_query

logger = logging.getLogger(__name__)


def retrieve_insights(
    query: str,
    country_code: str = "",
    country_name: str = "",
    top_k: int = 5,
) -> list[str]:
    """
    从白皮书 + 市场洞察两个 Collection 中检索与查询相关的内容。

    Args:
        query: 查询文本（品类描述 + 关键词）
        country_code: ISO 代码，用于构造语义查询（非硬过滤）
        country_name: 中文国名，同上
        top_k: 每个 Collection 返回的最大条数

    Returns:
        相关文档片段列表
    """
    # 将国家信息融入查询文本，通过语义匹配实现国家相关性（不依赖元数据过滤）
    enriched_query = query
    if country_name:
        enriched_query = f"{query} {country_name} {country_code}"

    query_embedding = embed_query(enriched_query)
    results: list[str] = []

    try:
        wp_coll = get_white_papers_collection()
        wp_result = wp_coll.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )
        if wp_result.get("documents") and wp_result["documents"][0]:
            results.extend(doc for doc in wp_result["documents"][0] if doc)
    except Exception as e:
        logger.warning("Failed to query white_papers collection: %s", e)

    try:
        mi_coll = get_market_insights_collection()
        mi_result = mi_coll.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )
        if mi_result.get("documents") and mi_result["documents"][0]:
            results.extend(doc for doc in mi_result["documents"][0] if doc)
    except Exception as e:
        logger.warning("Failed to query market_insights collection: %s", e)

    return results[:top_k * 2]
