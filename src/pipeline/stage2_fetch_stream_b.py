"""流B：微观竞争数据 — 速卖通API → Serper购物 → Kaggle/用户CSV 三级降级。"""
import asyncio
import logging
from pathlib import Path
import config
from src.models.market_data import MicroCompetitionRecord
from src.models.query import StructuredQuery
from src.utils.csv_loader import load_all_archives

logger = logging.getLogger(__name__)


async def fetch_micro_competition(
    query: StructuredQuery,
) -> tuple[list[MicroCompetitionRecord], str]:
    """
    三级降级获取微观竞争数据。
    返回: (数据列表, 数据来源标签)
    """
    keywords = list({t.term for t in query.search_terms})
    if not keywords:
        keywords = [query.category_en]

    # ---- 第1级：速卖通 API ----
    try:
        data = await _fetch_via_aliexpress(keywords, query.country_codes)
        if data:
            logger.info("Stream B: AliExpress success (%d records)", len(data))
            return data, "primary"
    except Exception as e:
        logger.warning("Stream B: AliExpress failed — %s", e)

    # ---- 第2级：Serper 商品搜索 ----
    try:
        data = await _fetch_via_serper_shopping(keywords, query.country_codes)
        if data:
            logger.info("Stream B: Serper shopping success (%d records)", len(data))
            return data, "fallback"
    except Exception as e:
        logger.warning("Stream B: Serper shopping failed — %s", e)

    # ---- 第3级：本地 archive 数据集 ----
    try:
        data = _load_archive_datasets()
        if data:
            logger.info("Stream B: offline archive used (%d records)", len(data))
            return data, "offline"
    except Exception as e:
        logger.warning("Stream B: archive loading failed — %s", e)

    logger.warning("Stream B: all sources failed, returning empty")
    return [], "offline"


async def _fetch_via_aliexpress(keywords: list[str],
                                 country_codes: list[str]) -> list[MicroCompetitionRecord]:
    """
    通过速卖通开放平台 API 获取商品数据。
    使用 aiohttp 异步请求，参数模拟速卖通公开接口。
    """
    import aiohttp
    results: list[MicroCompetitionRecord] = []

    async with aiohttp.ClientSession() as session:
        for kw in keywords[:3]:
            for cc in country_codes[:5]:  # 限制请求量
                try:
                    params = {
                        "keyword": kw,
                        "pageSize": 20,
                        "pageIndex": 1,
                        "country": cc,
                    }
                    async with session.get(
                        "https://api.aliexpress.com/v2/product/search",
                        params=params,
                        timeout=aiohttp.ClientTimeout(total=20),
                        headers={"User-Agent": "DeepProspect/1.0"},
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            items = data.get("result", {}).get("products", [])
                            for item in items:
                                results.append(MicroCompetitionRecord(
                                    country_code=cc,
                                    asin=str(item.get("productId", "")),
                                    title=str(item.get("subject", "")),
                                    price=float(item.get("price", 0)),
                                    review_count=int(item.get("evaluation_count", 0)),
                                    rating=float(item.get("feedback", 0)),
                                    seller_id=str(item.get("sellerId", "")),
                                    category_path=str(item.get("categoryName", "")),
                                ))
                except Exception as e:
                    logger.debug("AliExpress failed for %s/%s: %s", cc, kw, e)
    return results


async def _fetch_via_serper_shopping(keywords: list[str],
                                      country_codes: list[str]) -> list[MicroCompetitionRecord]:
    """通过 Serper Shopping API 获取商品列表。"""
    import aiohttp
    if not config.SERPER_API_KEY:
        raise ValueError("No Serper API key configured")

    results: list[MicroCompetitionRecord] = []

    async with aiohttp.ClientSession() as session:
        for kw in keywords[:3]:
            for cc in country_codes[:5]:
                try:
                    async with session.post(
                        "https://google.serper.dev/shopping",
                        json={"q": kw, "gl": cc.lower(), "num": 20},
                        headers={"X-API-KEY": config.SERPER_API_KEY},
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            for item in data.get("shopping", []):
                                results.append(MicroCompetitionRecord(
                                    country_code=cc,
                                    asin=str(item.get("productId", item.get("source", ""))),
                                    title=str(item.get("title", "")),
                                    price=float(item.get("price", 0)),
                                    review_count=int(item.get("reviews", 0)),
                                    rating=float(item.get("rating", 0)),
                                    seller_id=str(item.get("source", "")),
                                    category_path=str(item.get("category", "")),
                                ))
                except Exception as e:
                    logger.debug("Serper shopping failed for %s/%s: %s", cc, kw, e)
    return results


def _load_archive_datasets() -> list[MicroCompetitionRecord]:
    """从 data/static/archive-{0,1,2}/ 加载多源 CSV 电商数据集。"""
    rows = load_all_archives()
    if not rows:
        raise FileNotFoundError("No CSV data found in archive directories")
    return [MicroCompetitionRecord(**r) for r in rows]
