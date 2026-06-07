"""阶段二编排：asyncio.TaskGroup 并行执行三流数据获取。"""
import asyncio
import hashlib
import logging
import numpy as np
from src.models.query import StructuredQuery
from src.models.market_data import MarketDataBundle
from src.pipeline.stage2_fetch_stream_a import fetch_macro_trends
from src.pipeline.stage2_fetch_stream_b import fetch_micro_competition
from src.pipeline.stage2_fetch_stream_c import fetch_qualitative_insights

logger = logging.getLogger(__name__)


async def fetch_all_data(query: StructuredQuery) -> MarketDataBundle:
    results = await asyncio.gather(
        fetch_macro_trends(query),
        fetch_micro_competition(query),
        fetch_qualitative_insights(query),
        return_exceptions=True,
    )

    def _unwrap(result, label: str) -> tuple[list, str]:
        if isinstance(result, BaseException):
            logger.error("Stream %s crashed: %s", label, result)
            return [], "offline"
        return result

    macro_trends, source_a = _unwrap(results[0], "A")
    micro_competition, source_b = _unwrap(results[1], "B")

    # 流C 返回三元素 (data, label, active_sources)
    c_result = results[2]
    c_sources: list[str] = []
    if isinstance(c_result, BaseException):
        qualitative_insights, source_c = [], "offline"
    elif len(c_result) >= 3:
        qualitative_insights, source_c, c_sources = c_result
    else:
        qualitative_insights, source_c = c_result

    # ---- 离线数据国别加权分发 ----
    if source_b in ("offline",) and micro_competition and query.country_codes:
        micro_competition = _weighted_distribute(
            micro_competition, query.country_codes, macro_trends
        )

    c_detail = f"C: {source_c}" + (f" [{', '.join(c_sources)}]" if c_sources else "")
    logger.info(
        "Stage2 done — A: %s (%d pts), B: %s (%d recs), %s (%d items)",
        source_a, len(macro_trends), source_b, len(micro_competition),
        c_detail, len(qualitative_insights),
    )

    return MarketDataBundle(
        query=query,
        macro_trends=macro_trends,
        micro_competition=micro_competition,
        qualitative_insights=qualitative_insights,
        fetch_metadata={
            "stream_a": source_a, "stream_b": source_b, "stream_c": source_c,
            "stream_c_sources": c_sources,
        },
    )


def _weighted_distribute(records, country_codes, macro_trends):
    """
    趋势加权分发：高搜索热度国获得更多商品记录（反映更大市场规模）。
    使用 asin MD5 哈希做确定性分配，同品类同国别可复现。
    """
    existing = {r.country_code for r in records}
    if len(existing) > 1:
        return records  # 已有国别差异，无需分发

    # 计算各国趋势权重
    weights = {}
    for cc in country_codes:
        vals = [p.interest_value for p in macro_trends if p.country_code == cc]
        weights[cc] = max(1.0, np.mean(vals) if vals else 20.0)

    total_w = sum(weights.values())
    if total_w == 0:
        return records

    # 按权重分配记录数，确保每国至少 100 条
    ccs = list(weights.keys())
    quotas = {cc: max(100, int(len(records) * weights[cc] / total_w)) for cc in ccs}
    # 补充余量
    allocated = sum(quotas.values())
    if allocated < len(records):
        remainder = len(records) - allocated
        sorted_ccs = sorted(ccs, key=lambda c: weights[c], reverse=True)
        for i in range(remainder):
            quotas[sorted_ccs[i % len(sorted_ccs)]] += 1

    # 按 asin 哈希排序后按配额分配
    sorted_records = sorted(records, key=lambda r: hashlib.md5(r.asin.encode()).hexdigest())
    assigned = []
    offsets = {cc: 0 for cc in ccs}
    cum = 0
    for cc in ccs:
        offsets[cc] = cum
        cum += quotas[cc]

    for i, r in enumerate(sorted_records):
        # 找到该索引所属的国家
        for cc in ccs:
            if offsets[cc] <= i < offsets[cc] + quotas[cc]:
                r.country_code = cc
                assigned.append(r)
                break
        else:
            # 兜底：分配到第一个国家
            r.country_code = ccs[0]
            assigned.append(r)

    logger.info("Weighted distribute: %d records → %s", len(assigned),
                {cc: quotas[cc] for cc in ccs})
    return assigned
