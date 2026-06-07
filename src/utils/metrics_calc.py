"""三指标计算函数 — 纯数学，无副作用，无 LLM 调用。"""
import numpy as np
from src.models.market_data import MacroTrendPoint, MicroCompetitionRecord, QualitativeInsight


def compute_saturation(
    macro_trends: list[MacroTrendPoint],
    micro_records: list[MicroCompetitionRecord],
    country_code: str,
) -> float:
    """
    需求饱和度原始值。

    公式：saturation = log1p(商品数) / log1p(搜索热度均值 × 100)
    用 log 压缩极端比值，避免商品数远大于趋势值时产生过大的原始值差异。
    比值越大 → 商品供给远超搜索需求 → 市场已饱和 → 潜力低。
    后续归一化后会取反，使"得分越高越不饱和"。
    """
    trend_values = [p.interest_value for p in macro_trends if p.country_code == country_code]
    product_count = sum(1 for r in micro_records if r.country_code == country_code)

    if not trend_values or product_count == 0:
        return 0.0

    trend_avg = np.mean(trend_values)
    if trend_avg <= 0:
        return 0.0

    return np.log1p(product_count) / np.log1p(trend_avg * 10)


def compute_competition(
    micro_records: list[MicroCompetitionRecord],
    country_code: str,
) -> float:
    """
    竞争程度原始值。

    公式：CR10 评论集中度 × 0.6 + 价格离散度 × 0.4
    - CR10 集中度 = 前 10% 商品的评论数 / 总评论数
    - 价格离散度 = 价格标准差 / 均价
    得分越高 → 竞争越激烈。
    """
    records = [r for r in micro_records if r.country_code == country_code]
    if not records:
        return 0.0

    reviews = np.array([r.review_count for r in records], dtype=float)
    prices = np.array([r.price for r in records], dtype=float)

    total_reviews = reviews.sum()
    if total_reviews == 0:
        cr10 = 0.0
    else:
        top_n = max(1, int(len(records) * 0.1))
        top_reviews = np.sort(reviews)[-top_n:].sum()
        cr10 = top_reviews / total_reviews

    mean_price = prices.mean()
    if mean_price == 0:
        price_dispersion = 0.0
    else:
        price_dispersion = prices.std() / mean_price

    return cr10 * 0.6 + price_dispersion * 0.4


# 复购信号词（中英文）
REPURCHASE_SIGNALS = [
    "repurchase", "subscribe", "repeat buy", "restock", "refill",
    "subscription", "recurring", "reorder", "loyalty",
    "复购", "订阅", "回购", "再次购买", "回头客", "复购率",
    "囤货", "常备", "刚需", "消耗品",
]

BASE_LTV_SCORE = {
    "fMCG": 80.0,
    "durable": 30.0,
    "general": 55.0,
}


def compute_ltv(
    qualitative_insights: list[QualitativeInsight],
    category_type: str,
    country_code: str,
    macro_trends: list = None,
) -> float:
    """
    客户生命周期价值原始值。

    公式：品类基础分 + 复购信号分 + 趋势增长率调制
    - fMCG 基础 80，durable 基础 30，general 基础 55
    - 每个复购信号词命中 +5 分
    - 趋势增长率调制：热度上升 +5~15，下降 -5~0
    """
    base = BASE_LTV_SCORE.get(category_type, 55.0)

    # 匹配该国专属 + 全局定性洞察
    insights = [i for i in qualitative_insights
                if i.country_code in (country_code, "")]
    all_text = " ".join(i.content.lower() for i in insights)

    signal_hits = 0
    for signal in REPURCHASE_SIGNALS:
        if signal.lower() in all_text:
            signal_hits += 1
    signal_bonus = min(signal_hits * 5.0, 20.0)

    # 趋势增长率调制（基于宏观搜索热度斜率）
    growth_bonus = 0.0
    trend_intensity = 0.0
    if macro_trends:
        points = [p for p in macro_trends if p.country_code == country_code]
        if len(points) >= 3:
            points.sort(key=lambda p: p.date)
            xs = np.arange(len(points))
            ys = np.array([p.interest_value for p in points], dtype=float)
            # 线性回归斜率 → 增长率
            slope = np.polyfit(xs, ys, 1)[0]
            if slope > 0.5:
                growth_bonus = min(15.0, slope * 3)
            elif slope > 0.1:
                growth_bonus = 5.0
            elif slope < -0.3:
                growth_bonus = -5.0
            # 绝对热度 → 市场活跃度调制（0~10 分）
            avg_interest = np.mean(ys)
            trend_intensity = min(10.0, avg_interest / 10) if avg_interest > 0 else 0.0

    # 当定性数据全空时，趋势热度作为 LTV 的主要区分信号
    if signal_bonus == 0:
        trend_intensity = trend_intensity * 2  # 权重翻倍

    return min(100.0, max(5.0, base + signal_bonus + growth_bonus + trend_intensity))
