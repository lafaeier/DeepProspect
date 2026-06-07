"""阶段四：LLM交叉分析 — 结构化评分 → 单国分析 + 全局摘要 → Report。"""
import asyncio
import logging
from datetime import datetime
from src.llm.client import get_llm_client
from src.llm.prompts import (
    COUNTRY_ANALYSIS_SYSTEM, COUNTRY_ANALYSIS_TEMPLATE,
    SUMMARY_SYSTEM_PROMPT, FALLBACK_ANALYSIS_TEMPLATE,
)
from src.llm.function_calling import COUNTRY_ANALYSIS_SCHEMA
from src.models.market_data import MarketDataBundle
from src.models.metrics import MetricsResult, CountryMetrics
from src.models.report import Report, CountryAnalysis

logger = logging.getLogger(__name__)


def _score_level(score: float) -> str:
    if score >= 70:
        return "高"
    elif score >= 40:
        return "中等"
    return "低"


def _trend_summary_for_country(bundle: MarketDataBundle, cc: str) -> str:
    """为某国生成宏观趋势摘要文本。"""
    points = [p for p in bundle.macro_trends if p.country_code == cc]
    if not points:
        return "无趋势数据"
    values = [p.interest_value for p in points]
    avg_v = sum(values) / len(values)
    recent = sorted(points, key=lambda p: p.date, reverse=True)[:3]
    keyword = bundle.query.category_en
    trend_parts = ", ".join(
        f"{p.date.strftime('%Y-%m')}={p.interest_value}" for p in recent
    )
    return (
        f"近5年\"{keyword}\"在{cc}的月均搜索热度约{avg_v:.0f}/100，"
        f"近期趋势：{trend_parts}"
    )


def _qualitative_summary_for_country(bundle: MarketDataBundle, cc: str) -> str:
    """为某国汇总定性洞察信号。"""
    items = [i for i in bundle.qualitative_insights
             if i.country_code == cc or i.country_code == ""]
    if not items:
        return "无定性洞察数据"
    all_signals = []
    for item in items[:5]:
        all_signals.extend(item.signals)
    unique = list(dict.fromkeys(all_signals))[:8]
    return f"来源数={len(items)}，关键信号：{', '.join(unique)}" if unique else "无明显信号"


def _build_country_user_message(m: CountryMetrics, bundle: MarketDataBundle) -> str:
    """构造单国分析的 user prompt。"""
    trend = _trend_summary_for_country(bundle, m.country_code)
    qual = _qualitative_summary_for_country(bundle, m.country_code)
    return COUNTRY_ANALYSIS_TEMPLATE.format(
        country_name=m.country_name,
        country_code=m.country_code,
        category=bundle.query.category,
        saturation_score=m.saturation_score,
        saturation_level=_score_level(m.saturation_score),
        competition_score=m.competition_score,
        competition_level=_score_level(m.competition_score),
        ltv_score=m.ltv_score,
        ltv_level=_score_level(m.ltv_score),
        composite_score=m.composite_score,
        trend_summary=trend,
        qualitative_signals=qual,
        data_quality=m.data_quality,
    )


def _make_fallback_analysis(m: CountryMetrics, bundle: MarketDataBundle) -> CountryAnalysis:
    """LLM 不可用时的模板填充分析。"""
    text = FALLBACK_ANALYSIS_TEMPLATE.format(
        country_name=m.country_name,
        saturation_score=m.saturation_score,
        competition_score=m.competition_score,
        ltv_score=m.ltv_score,
        composite_score=m.composite_score,
    )
    return CountryAnalysis(
        country_code=m.country_code,
        country_name=m.country_name,
        metrics=m,
        llm_analysis=text,
        radar_chart_path="",
        recommendations=["建议结合更多一手数据做深入研判"],
    )


async def generate_analysis(
    metrics: MetricsResult,
    bundle: MarketDataBundle,
) -> Report:
    """
    阶段四主函数：
    1. 并行对每个国家做 LLM 交叉分析
    2. 汇总生成全局摘要
    3. 封装 Report
    """
    llm = get_llm_client()
    analyses: list[CountryAnalysis] = []

    # 并行分析
    async def _analyze_one(m: CountryMetrics) -> CountryAnalysis:
        try:
            result = await llm.chat_json(
                system_prompt=COUNTRY_ANALYSIS_SYSTEM,
                user_message=_build_country_user_message(m, bundle),
                json_schema=COUNTRY_ANALYSIS_SCHEMA,
                temperature=0.3,
            )
            return CountryAnalysis(
                country_code=m.country_code,
                country_name=m.country_name,
                metrics=m,
                llm_analysis=result.get("analysis", ""),
                radar_chart_path="",
                recommendations=result.get("recommendations", []),
            )
        except Exception as e:
            logger.warning("LLM analysis failed for %s: %s", m.country_name, e)
            return _make_fallback_analysis(m, bundle)

    tasks = [_analyze_one(m) for m in metrics.countries]
    analyses = await asyncio.gather(*tasks)

    # 生成全局摘要
    summary = await _generate_summary(analyses, metrics, bundle)

    # 提取优先区域
    top_picks = [a.country_name for a in analyses[:5] if a.metrics.composite_score >= 45]

    return Report(
        title=f"{metrics.query_category} — 全球市场潜力分析报告",
        generated_at=datetime.now(),
        summary=summary,
        country_analyses=analyses,
        ranking_chart_path="",
        top_picks=top_picks,
    )


async def _generate_summary(
    analyses: list[CountryAnalysis],
    metrics: MetricsResult,
    bundle: MarketDataBundle,
) -> str:
    """调用 LLM 生成 300-500 字全局摘要。"""
    llm = get_llm_client()

    # 将各国简要信息拼接为输入
    country_briefs = []
    for a in analyses[:15]:
        m = a.metrics
        country_briefs.append(
            f"- {a.country_name}: 饱和度{m.saturation_score:.0f}, "
            f"竞争度{m.competition_score:.0f}, LTV{m.ltv_score:.0f}, "
            f"综合{m.composite_score:.0f}"
        )
    briefs_text = "\n".join(country_briefs)

    user_msg = (
        f"品类：{metrics.query_category}\n"
        f"分析国家数：{len(analyses)}\n\n"
        f"各国综合得分一览：\n{briefs_text}\n\n"
        f"请撰写全局市场摘要（300-500字）。"
    )

    try:
        text = await llm.chat_text(
            system_prompt=SUMMARY_SYSTEM_PROMPT,
            user_message=user_msg,
            temperature=0.3,
        )
        return text.strip()
    except Exception as e:
        logger.warning("LLM summary failed: %s", e)
        top3 = [a.country_name for a in analyses[:3]]
        return (
            f"本次分析覆盖{len(analyses)}个国家/区域，"
            f"综合潜力排名前三：{', '.join(top3)}。"
            f"（注：AI 摘要生成失败，此为自动填充文本）"
        )
