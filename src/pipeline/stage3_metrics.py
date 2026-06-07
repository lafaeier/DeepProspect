"""阶段三：指标计算 — 数据清洗 → 三指标 → 归一化 → 排名。"""
import numpy as np
import logging
from src.models.market_data import MarketDataBundle
from src.models.metrics import CountryMetrics, MetricsResult
from src.utils.normalization import soft_normalize, invert_score
from src.utils.outlier import clean_price_outliers
from src.utils.metrics_calc import compute_saturation, compute_competition, compute_ltv
from src.utils.country_mapping import get_country_name

logger = logging.getLogger(__name__)

# 综合得分权重
W_SATURATION = 0.45
W_COMPETITION = 0.35
W_LTV = 0.20

# 中性得分（数据缺失时）
NEUTRAL_SCORE = 50.0

# 关键词过滤：品类搜索词与可能混入的无关商品
IRRELEVANT_KEYWORD_MAP: dict[str, list[str]] = {
    "玩具": ["宠物玩具", "狗玩具", "猫玩具", "dog toy", "cat toy", "pet toy"],
    "衣服": ["宠物衣服", "狗衣服", "dog clothes"],
    "食品": ["宠物食品", "狗粮", "猫粮", "dog food", "cat food"],
}


def _clean_records(bundle: MarketDataBundle) -> list:
    """清洗微观竞争数据：价格异常值 + 关键词过滤。"""
    records = bundle.micro_competition.copy()
    if not records:
        return records

    # 价格异常值清洗
    prices = np.array([r.price for r in records], dtype=float)
    cleaned_prices = clean_price_outliers(prices)
    for r, cp in zip(records, cleaned_prices):
        r.price = float(cp)

    # 关键词过滤：剔除无关商品
    category = bundle.query.category
    exclude_keywords: list[str] = []
    for key, keywords in IRRELEVANT_KEYWORD_MAP.items():
        if key in category:
            exclude_keywords.extend(keywords)

    if exclude_keywords:
        records = [
            r for r in records
            if not any(kw.lower() in r.title.lower() for kw in exclude_keywords)
        ]

    return records


def _assess_data_quality(
    country_code: str,
    macro_trends: list,
    micro_records: list,
    qualitative_insights: list,
) -> str:
    """评估单个国家的数据覆盖质量。"""
    trend_count = sum(1 for p in macro_trends if p.country_code == country_code)
    micro_count = sum(1 for r in micro_records if r.country_code == country_code)
    qual_count = sum(1 for i in qualitative_insights if i.country_code == country_code)

    if trend_count >= 10 and micro_count >= 50 and qual_count >= 3:
        return "full"
    elif trend_count > 0 or micro_count > 0:
        return "partial"
    return "estimated"


def compute_metrics(bundle: MarketDataBundle) -> MetricsResult:
    """
    阶段三主函数：纯计算，无 I/O，无 LLM 调用。

    输入: MarketDataBundle
    输出: MetricsResult（按综合分降序排列）
    """
    import time as _time
    _t0 = _time.time()
    records = _clean_records(bundle)
    logger.info("Stage3: cleaned %d records (%.1fs)", len(records), _time.time() - _t0)
    country_codes = bundle.query.country_codes

    # 逐国家计算三维原始值（单国失败不影响其余）
    raw_saturation: dict[str, float] = {}
    raw_competition: dict[str, float] = {}
    raw_ltv: dict[str, float] = {}
    failed_countries: list[str] = []

    for cc in country_codes:
        try:
            raw_saturation[cc] = compute_saturation(bundle.macro_trends, records, cc)
            raw_competition[cc] = compute_competition(records, cc)
            raw_ltv[cc] = compute_ltv(bundle.qualitative_insights, bundle.query.category_type, cc, bundle.macro_trends)
        except Exception as e:
            logger.error("Stage3 failed for %s: %s", cc, e)
            failed_countries.append(cc)
            raw_saturation[cc] = 0.0
            raw_competition[cc] = 0.0
            raw_ltv[cc] = 50.0  # 中性值

    # Min-Max 归一化到 0-100
    sat_values = list(raw_saturation.values())
    comp_values = list(raw_competition.values())
    ltv_values = list(raw_ltv.values())

    norm_sat = dict(zip(country_codes, soft_normalize(sat_values)))
    norm_comp = dict(zip(country_codes, soft_normalize(comp_values)))
    norm_ltv = dict(zip(country_codes, soft_normalize(ltv_values)))

    # 饱和度取反（原始越高=越饱和=越差）
    # 竞争度保持不变（越高越差，综合分中会取反）
    inverted_sat = {k: invert_score(v) for k, v in norm_sat.items()}

    # 计算综合得分
    countries: list[CountryMetrics] = []
    for cc in country_codes:
        composite = (
            inverted_sat[cc] * W_SATURATION
            + invert_score(norm_comp[cc]) * W_COMPETITION
            + norm_ltv[cc] * W_LTV
        )
        quality = _assess_data_quality(
            cc, bundle.macro_trends, records, bundle.qualitative_insights
        )
        countries.append(CountryMetrics(
            country_code=cc,
            country_name=get_country_name(cc),
            saturation_score=round(inverted_sat[cc], 1),
            competition_score=round(norm_comp[cc], 1),
            ltv_score=round(norm_ltv[cc], 1),
            composite_score=round(composite, 1),
            data_quality=quality,
        ))

    _t1 = _time.time()
    countries.sort(key=lambda c: c.composite_score, reverse=True)
    logger.info("Stage3: metrics computed for %d countries (total %.1fs)", len(countries), _t1 - _t0)
    return MetricsResult(
        query_category=bundle.query.category,
        countries=countries,
        calculation_metadata={
            "weights": {"saturation": W_SATURATION, "competition": W_COMPETITION, "ltv": W_LTV},
            "norm_ranges": {
                "saturation_raw": [min(sat_values), max(sat_values)],
                "competition_raw": [min(comp_values), max(comp_values)],
                "ltv_raw": [min(ltv_values), max(ltv_values)],
            },
        },
    )
