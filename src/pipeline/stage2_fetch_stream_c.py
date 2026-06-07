"""流C：定性洞察数据 — Reddit + NewsAPI + RAG 三源并行汇聚。"""
import asyncio
import logging
import config
from src.models.market_data import QualitativeInsight
from src.models.query import StructuredQuery
from src.rag.retriever import retrieve_insights

logger = logging.getLogger(__name__)


async def fetch_qualitative_insights(
    query: StructuredQuery,
) -> tuple[list[QualitativeInsight], str, list[str]]:
    """
    三源并行获取定性洞察，结果全部合并。
    返回: (洞察列表, 来源标签, 活跃来源列表)
    """
    keywords = list({t.term for t in query.search_terms})
    if not keywords:
        keywords = [query.category_en]
    search_text = " ".join(keywords)

    results = await asyncio.gather(
        _try_fetch_reddit(keywords),
        _try_fetch_newsapi(keywords),
        _try_fetch_rag(search_text, query.country_codes),
        return_exceptions=True,
    )

    all_items: list[QualitativeInsight] = []
    active_sources: list[str] = []

    for result, source_name in zip(results, ["Reddit", "NewsAPI", "RAG"]):
        if isinstance(result, Exception):
            logger.warning("Stream C: %s failed — %s: %s", source_name, type(result).__name__, result)
        elif result:
            all_items.extend(result)
            active_sources.append(source_name)
            logger.info("Stream C: %s returned %d items", source_name, len(result))
        else:
            logger.info("Stream C: %s returned 0 items (no data or disabled)", source_name)

    # 来源标签
    if len(active_sources) >= 2:
        label = "primary"
    elif active_sources:
        label = "fallback"
    else:
        label = "offline"

    logger.info("Stream C: %d items from [%s]", len(all_items), ", ".join(active_sources) if active_sources else "none")
    return all_items, label, active_sources


async def _try_fetch_reddit(keywords: list[str]) -> list[QualitativeInsight]:
    """尝试通过 PRAW 获取 Reddit 讨论。"""
    if not config.REDDIT_CLIENT_ID or not config.REDDIT_CLIENT_SECRET:
        raise ValueError("Reddit API credentials not configured")

    import praw
    reddit = praw.Reddit(
        client_id=config.REDDIT_CLIENT_ID,
        client_secret=config.REDDIT_CLIENT_SECRET,
        user_agent=config.REDDIT_USER_AGENT,
    )

    results: list[QualitativeInsight] = []
    subreddits = ["ecommerce", "AmazonSeller", "FulfillmentByAmazon",
                  "dropship", "smallbusiness", "Entrepreneur", "marketing"]

    def _sync_search():
        for kw in keywords[:2]:
            for sub_name in subreddits[:4]:
                try:
                    sub = reddit.subreddit(sub_name)
                    for post in sub.search(kw, limit=5, time_filter="year"):
                        text = f"{post.title} | {post.selftext[:300]}"
                        signals = _extract_signals(text)
                        sentiment = "positive" if post.score > 10 else (
                            "negative" if post.score < 0 else "neutral"
                        )
                        results.append(QualitativeInsight(
                            country_code="", source="reddit",
                            content=text[:500], signals=signals,
                            sentiment=sentiment,
                            relevance_score=min(1.0, post.score / 50),
                        ))
                except Exception:
                    continue

    await asyncio.to_thread(_sync_search)
    return results


async def _try_fetch_newsapi(keywords: list[str]) -> list[QualitativeInsight]:
    """尝试通过 NewsAPI 获取行业新闻。"""
    import aiohttp
    if not config.NEWSAPI_KEY:
        raise ValueError("No NewsAPI key configured")

    results: list[QualitativeInsight] = []
    kw_query = " OR ".join(keywords[:2])

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(
                "https://newsapi.org/v2/everything",
                params={
                    "q": kw_query, "language": "en",
                    "pageSize": 10, "sortBy": "relevance",
                    "apiKey": config.NEWSAPI_KEY,
                },
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    raise ValueError(f"NewsAPI returned {resp.status}")
                data = await resp.json()
                for article in data.get("articles", []):
                    title = article.get("title", "")
                    desc = article.get("description", "") or ""
                    text = f"{title} | {desc}"
                    signals = _extract_signals(text)
                    results.append(QualitativeInsight(
                        country_code="", source="news",
                        content=text[:500], signals=signals,
                        sentiment="neutral", relevance_score=0.6,
                    ))
        except Exception as e:
            logger.debug("NewsAPI error: %s", e)
    return results


def _try_fetch_rag(search_text: str, country_codes: list[str]) -> list[QualitativeInsight]:
    """从本地 ChromaDB 白皮书 RAG 检索。"""
    from src.utils.country_mapping import get_country_name
    results: list[QualitativeInsight] = []
    for cc in country_codes[:5]:
        try:
            cname = get_country_name(cc)
            docs = retrieve_insights(search_text, cc, cname, top_k=3)
            for doc in docs:
                signals = _extract_signals(doc)
                results.append(QualitativeInsight(
                    country_code=cc, source="rag",
                    content=doc[:500], signals=signals,
                    sentiment="neutral", relevance_score=0.5,
                ))
        except Exception as e:
            logger.debug("RAG error for %s: %s", cc, e)
    return results


def _extract_signals(text: str) -> list[str]:
    signal_patterns = [
        "subscription", "subscribe", "repurchase", "repeat buy", "restock",
        "refill", "recurring", "reorder", "loyalty", "trending", "trend",
        "growing", "declining", "saturated", "emerging", "niche",
        "barrier", "regulation", "patent", "monopoly", "dominated",
        "复购", "订阅", "回购", "趋势", "增长", "饱和", "壁垒",
    ]
    found = []
    text_lower = text.lower()
    for p in signal_patterns:
        if p.lower() in text_lower:
            found.append(p)
    return found
