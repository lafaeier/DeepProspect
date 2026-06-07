"""流A：宏观需求数据 — pytrends+Comtrade → Serper → 离线CSV 三级降级。"""
import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import config
from src.models.market_data import MacroTrendPoint
from src.models.query import StructuredQuery
from src.utils.comtrade import get_hs_codes, fetch_trade_data

logger = logging.getLogger(__name__)

LOCAL_CACHE_PATH = config.STATIC_DIR / "macro_trends_cache.csv"


async def fetch_macro_trends(query: StructuredQuery) -> tuple[list[MacroTrendPoint], str]:
    """
    三级降级获取宏观趋势数据。

    第1级: pytrends + UN Comtrade 并行，二者互补
    第2级: Serper 搜索量估算
    第3级: 本地离线 CSV 缓存

    返回: (数据列表, 数据来源标签)
    """
    keywords = list({t.term for t in query.search_terms})
    if not keywords:
        keywords = [query.category_en]

    # ---- 第1级：pytrends + Comtrade 并行 ----
    try:
        pytrends_task = _fetch_via_pytrends(keywords, query.country_codes)
        comtrade_task = _fetch_via_comtrade(query.category, query.country_codes)

        pytrends_data, comtrade_data = await asyncio.gather(
            pytrends_task, comtrade_task, return_exceptions=True,
        )

        if isinstance(pytrends_data, Exception):
            logger.warning("Stream A: pytrends failed — %s", pytrends_data)
            pytrends_data = []
        if isinstance(comtrade_data, Exception):
            logger.warning("Stream A: Comtrade failed — %s", comtrade_data)
            comtrade_data = []

        if pytrends_data and comtrade_data:
            merged = _merge_trend_sources(pytrends_data, comtrade_data)
            logger.info("Stream A: pytrends+Comtrade merged (%d points)", len(merged))
            return merged, "primary"
        elif pytrends_data:
            logger.info("Stream A: pytrends only (%d points)", len(pytrends_data))
            return pytrends_data, "primary_pytrends"
        elif comtrade_data:
            logger.info("Stream A: Comtrade only (%d points)", len(comtrade_data))
            return comtrade_data, "primary_comtrade"
    except Exception as e:
        logger.warning("Stream A: primary tier failed — %s", e)

    # ---- 第2级：Serper ----
    try:
        data = await _fetch_via_serper(keywords, query.country_codes)
        if data:
            logger.info("Stream A: Serper success (%d points)", len(data))
            return data, "fallback"
    except Exception as e:
        logger.warning("Stream A: Serper failed — %s", e)

    # ---- 第3级：本地缓存 ----
    try:
        data = _load_from_local_cache()
        if data:
            logger.info("Stream A: local cache used (%d points)", len(data))
            return data, "offline"
    except Exception as e:
        logger.warning("Stream A: local cache failed — %s", e)

    logger.warning("Stream A: all sources failed, returning empty")
    return [], "offline"


async def _fetch_via_pytrends(
    keywords: list[str], country_codes: list[str]
) -> list[MacroTrendPoint]:
    """通过 Google Trends API 获取5年搜索热度。在线程池中运行。"""
    def _sync_fetch():
        from pytrends.request import TrendReq
        pytrends = TrendReq(hl="en-US", tz=360, timeout=(10, 30))
        results: list[MacroTrendPoint] = []
        for cc in country_codes:
            try:
                pytrends.build_payload(
                    kw_list=keywords[:5],
                    timeframe="today 5-y",
                    geo=cc,
                )
                df = pytrends.interest_over_time()
                if df is None or df.empty:
                    continue
                for idx, row in df.iterrows():
                    for kw in keywords:
                        val = row.get(kw, 0)
                        if val and val > 0:
                            results.append(MacroTrendPoint(
                                country_code=cc, keyword=kw,
                                date=idx.to_pydatetime(),
                                interest_value=int(val),
                            ))
            except Exception as e:
                logger.debug("pytrends failed for %s: %s", cc, e)
        return results
    return await asyncio.to_thread(_sync_fetch)


async def _fetch_via_comtrade(
    category: str, country_codes: list[str]
) -> list[MacroTrendPoint]:
    """
    通过 UN Comtrade API 拉取5年进口数据，转为趋势点。
    进口额越大 → interest_value 越高（反映强市场需求）。
    """
    if not config.COMTRADE_API_KEY:
        raise ValueError("COMTRADE_API_KEY not configured")

    hs_codes = get_hs_codes(category)
    current_year = datetime.now().year
    years = list(range(current_year - 5, current_year))

    # 串行拉取，国家间间隔 1.5s 避免触发 API 限流（免费版 ~100次/分钟）
    all_records: dict[str, dict[int, float]] = {}
    sem = asyncio.Semaphore(1)  # 限制并发

    async def _fetch_one(cc: str, year: int):
        async with sem:
            try:
                records = await fetch_trade_data(cc, hs_codes, year, flow="1")
                if cc not in all_records:
                    all_records[cc] = {}
                total = sum(r["trade_value_usd"] for r in records)
                all_records[cc][year] = total
            except Exception as e:
                logger.debug("Comtrade %s/%s: %s", cc, year, e)
            await asyncio.sleep(1.5)  # 请求间隔

    tasks = []
    for year in years:
        for cc in country_codes[:10]:  # 最多10国，避免过多请求
            tasks.append(_fetch_one(cc, year))
    await asyncio.gather(*tasks)

    # 将年度进口额转换为月度 MacroTrendPoint
    return _comtrade_to_trend_points(all_records, category, years)


def _comtrade_to_trend_points(
    all_records: dict[str, dict[int, float]],
    category: str,
    years: list[int],
) -> list[MacroTrendPoint]:
    """将年度进口额转换为月度趋势点，归一化到 0-100。"""
    if not all_records:
        return []

    # 计算所有国家所有年份的全局最大值用于归一化
    all_values = [
        val for cc_data in all_records.values()
        for val in cc_data.values() if val > 0
    ]
    if not all_values:
        return []
    global_max = max(all_values)

    results: list[MacroTrendPoint] = []
    for cc, year_values in all_records.items():
        for year, total_value in year_values.items():
            if total_value <= 0:
                continue
            interest = min(100, int((total_value / global_max) * 100)) if global_max > 0 else 50
            # 将年度值展开为12个月份点（带轻微波动模拟季节性）
            rng = np.random.RandomState(hash(f"{cc}{year}{category}") & 0xFFFFFFFF)
            for month in range(1, 13):
                noise = rng.randint(-5, 6)
                results.append(MacroTrendPoint(
                    country_code=cc,
                    keyword=f"{category} (Comtrade import)",
                    date=datetime(year, month, 1),
                    interest_value=max(1, min(100, interest + noise)),
                ))
    return results


def _merge_trend_sources(
    pytrends_data: list[MacroTrendPoint],
    comtrade_data: list[MacroTrendPoint],
) -> list[MacroTrendPoint]:
    """
    合并 pytrends 和 Comtrade 数据。
    策略：以 pytrends 为主，Comtrade 数据作为补充（不覆盖已有数据点）。
    """
    # 已有数据点集合（按月+国家去重）
    existing = {(p.country_code, p.date.strftime("%Y-%m")) for p in pytrends_data}
    merged = list(pytrends_data)
    for c in comtrade_data:
        key = (c.country_code, c.date.strftime("%Y-%m"))
        if key not in existing:
            merged.append(c)
            existing.add(key)
    return merged


async def _fetch_via_serper(
    keywords: list[str], country_codes: list[str]
) -> list[MacroTrendPoint]:
    """通过 Serper API 按搜索量估算热度并转为趋势点。"""
    import aiohttp
    if not config.SERPER_API_KEY:
        raise ValueError("No Serper API key configured")

    results: list[MacroTrendPoint] = []
    now = datetime.now()
    async with aiohttp.ClientSession() as session:
        for cc in country_codes:
            for kw in keywords[:3]:
                try:
                    async with session.post(
                        "https://google.serper.dev/search",
                        json={"q": kw, "gl": cc.lower(), "num": 10},
                        headers={"X-API-KEY": config.SERPER_API_KEY},
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            total = int(data.get("searchInformation", {}).get(
                                "totalResults", "0").replace(",", ""))
                            interest_value = min(100, max(1, total // 1_000_000))
                            results.append(MacroTrendPoint(
                                country_code=cc, keyword=kw,
                                date=now, interest_value=interest_value,
                            ))
                except Exception as e:
                    logger.debug("Serper failed for %s/%s: %s", cc, kw, e)
    return results


def _load_from_local_cache() -> list[MacroTrendPoint]:
    """从本地预缓存的 CSV 文件加载宏观趋势数据。"""
    if not LOCAL_CACHE_PATH.exists():
        raise FileNotFoundError(f"Local cache not found: {LOCAL_CACHE_PATH}")

    df = pd.read_csv(LOCAL_CACHE_PATH)
    results: list[MacroTrendPoint] = []
    for _, row in df.iterrows():
        results.append(MacroTrendPoint(
            country_code=str(row["country_code"]),
            keyword=str(row["keyword"]),
            date=pd.Timestamp(row["date"]).to_pydatetime(),
            interest_value=int(row["interest_value"]),
        ))
    return results
