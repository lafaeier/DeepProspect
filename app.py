"""市场潜力分析智能体 — Streamlit 入口。"""
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from src.pipeline.stage1_intent import parse_intent
from src.pipeline.stage2_fetch import fetch_all_data
from src.pipeline.stage3_metrics import compute_metrics
from src.pipeline.stage4_analysis import generate_analysis
from src.pipeline.stage5_export import export_report
from src.models.market_data import MicroCompetitionRecord

# ---- 日志 ----
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
log_file = LOG_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("app")

st.set_page_config(page_title="市场潜力分析智能体", page_icon="📊", layout="wide")

# ---- 步骤定义 ----
STEPS = [
    ("stage1", "意图解析",      "调用 LLM 分析输入，识别品类与目标区域"),
    ("stage2", "多源数据获取",    "宏观需求 · 微观竞争 · 定性洞察 三流并行"),
    ("stage3", "指标计算",      "需求饱和度 / 竞争程度 / 客户生命周期"),
    ("stage4", "AI 交叉分析",    "结合多维数据生成竞争格局与趋势洞察"),
    ("stage5", "报告生成",      "Pyecharts 图表 + Word 文档 + PDF 报告"),
]


# ==================== session_state ====================

def init_session():
    defaults = {
        "messages": [],
        "pipeline_phase": 0,       # 0=idle, 1-5=stage, 6=done, -1=error
        "pipeline_input": "",
        "pipeline_error": "",
        "pipeline_data": {},
        "stage_ops": {key: [] for key, _, _ in STEPS},  # 每步操作日志
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ==================== API keys ====================

def _apply_keys():
    import config
    from src.llm.client import reset_llm_client
    m = {
        "deepseek_key": "LLM_API_KEY", "serper_key": "SERPER_API_KEY",
        "comtrade_key": "COMTRADE_API_KEY", "reddit_client_id": "REDDIT_CLIENT_ID",
        "reddit_client_secret": "REDDIT_CLIENT_SECRET", "newsapi_key": "NEWSAPI_KEY",
    }
    for sk, ck in m.items():
        v = st.session_state.get(sk, "")
        if v:
            setattr(config, ck, v)
    reset_llm_client()


def _load_csv() -> list[MicroCompetitionRecord] | None:
    up = st.session_state.get("_uploaded_csv")
    if up is None:
        return None
    try:
        df = pd.read_csv(up)
        df.columns = [c.strip().lower() for c in df.columns]
        cmap = {"asin": "asin", "title": "title", "price": "price",
                "reviews": "review_count", "rating": "rating",
                "category": "category_path", "seller": "seller_id", "country": "country_code"}
        recs = []
        for _, r in df.iterrows():
            d = {}
            for s, t in cmap.items():
                if s in df.columns:
                    d[t] = r[s]
            if "asin" in d and "title" in d:
                for f, dv in [("price", 0.0), ("review_count", 0), ("rating", 0.0),
                              ("seller_id", "unknown"), ("category_path", ""), ("country_code", "US")]:
                    d.setdefault(f, dv)
                recs.append(MicroCompetitionRecord(**d))
        return recs or None
    except Exception as e:
        st.warning(f"CSV 解析失败：{e}")
        return None


# ==================== 数据来源徽章 ====================

SOURCE_BADGE = {
    "primary": ("🟢 主选源", "#28a745"),
    "primary_pytrends": ("🟡 Google Trends", "#ffc107"),
    "primary_comtrade": ("🟡 UN贸易数据", "#ffc107"),
    "fallback": ("🟠 备选源", "#fd7e14"),
    "offline": ("🔴 离线数据", "#dc3545"),
    "user_upload": ("🟣 用户上传", "#6f42c1"),
}
STREAM_STYLES = {
    "stream_a": ("📈", "宏观需求", ["Google Trends", "UN Comtrade", "Serper 搜索量"]),
    "stream_b": ("🏪", "微观竞争", ["速卖通API", "Serper商品搜索", "本地数据集"]),
    "stream_c": ("💬", "定性洞察", ["Reddit讨论", "NewsAPI新闻", "本地RAG白皮书"]),
}


def _render_source_badge(label: str, size: str = "normal") -> str:
    """渲染数据来源彩色徽章。尺寸: small / normal。"""
    badge_info = SOURCE_BADGE.get(label, ("⚪ " + label, "#6c757d"))
    badge_text, color = badge_info
    font_size = "12px" if size == "small" else "14px"
    return (
        f'<span style="display:inline-block;padding:2px 8px;border-radius:10px;'
        f'background:{color}22;border:1px solid {color};color:{color};'
        f'font-size:{font_size};font-weight:500;margin:0 4px 4px 0;">'
        f'{badge_text}</span>'
    )


# ==================== 步骤列表渲染 ====================

def render_step_list():
    """渲染五步进度列表 — 增强版：展示加载细节、数据来源、内部记录数。"""
    phase = st.session_state.pipeline_phase
    ops = st.session_state.stage_ops
    data = st.session_state.pipeline_data

    st.markdown("---")

    for i, (key, title, desc) in enumerate(STEPS, 1):
        if i < phase:
            # ── 已完成步骤 ──
            summary = data.get(f"sum_{key}", "")
            details = data.get(f"detail_{key}", {})

            st.markdown(f"✅ **{title}** ", help=desc)

            # 摘要行：数据量统计
            if details:
                _render_stage_detail_row(key, details)

            if summary:
                st.markdown(f"<small style='color:#666;'>{summary}</small>", unsafe_allow_html=True)

            # 折叠操作日志
            if ops.get(key):
                with st.expander(f"📋 操作详情（{len(ops[key])} 步）", expanded=False):
                    for op in ops[key]:
                        st.caption(op)

        elif i == phase:
            # ── 当前执行步骤 ──
            st.markdown(f"🔄 **{title}**  *— {desc}*")

            # 实时操作日志
            if ops.get(key):
                for op in ops[key]:
                    st.markdown(f"<small style='color:#5470C6;'>&nbsp;&nbsp;▸ {op}</small>",
                               unsafe_allow_html=True)

            # 为阶段二显示三条数据流的状态
            if key == "stage2":
                _render_stream_status(ops.get(key, []))

            # 动态加载指示器
            st.progress(0, text="")

        else:
            # ── 待执行步骤 ──
            st.markdown(f"<span style='color:#999;'>⬜ **{title}**</span>  *{desc}*",
                       unsafe_allow_html=True)

    st.markdown("---")


def _render_stage_detail_row(key: str, details: dict):
    """渲染已完成阶段的详情徽章行。"""
    badges = []
    if key == "stage1" and details.get("country_count"):
        cnt = details["country_count"]
        badges.append(f"🌍 {cnt} 国")
        if details.get("category"):
            badges.append(f"📦 {details['category']}")
    elif key == "stage2":
        if details.get("stream_a"):
            a = details["stream_a"]
            badges.append(_render_source_badge(a.get("source", "—"), "small"))
            badges.append(f"📈 趋势 {a.get('count',0)} 点")
        if details.get("stream_b"):
            b = details["stream_b"]
            badges.append(_render_source_badge(b.get("source", "—"), "small"))
            badges.append(f"🏪 竞品 {b.get('count',0):,} 条")
        if details.get("stream_c"):
            c = details["stream_c"]
            badges.append(_render_source_badge(c.get("source", "—"), "small"))
            badges.append(f"💬 洞察 {c.get('count',0)} 条")
    elif key == "stage3":
        if details.get("country_count"):
            badges.append(f"✅ {details['country_count']} 国评分完成")
        if details.get("top_country"):
            badges.append(f"🏆 首选 {details['top_country']}")
    elif key == "stage4":
        if details.get("picks"):
            badges.append(f"🎯 推荐 {', '.join(details['picks'])}")
    elif key == "stage5":
        format_items = []
        if details.get("has_docx"):
            format_items.append("Word")
        if details.get("has_pdf"):
            format_items.append("PDF")
        badges.append(f"📄 {' + '.join(format_items)}")

    badge_html = " ".join(f'<span style="display:inline-block;padding:2px 8px;'
                          f'border-radius:8px;background:#f0f3ff;'
                          f'border:1px solid #d0d7ff;font-size:13px;'
                          f'margin:2px 6px 2px 0;">{b}</span>'
                          for b in badges)
    if badge_html:
        st.markdown(badge_html, unsafe_allow_html=True)


def _render_stream_status(ops: list[str]):
    """在阶段二中实时显示三条数据流的状态。"""
    stream_status: dict[str, dict] = {
        "A": {"icon": "⏳", "label": "宏观需求", "detail": "等待中…", "color": "#999"},
        "B": {"icon": "⏳", "label": "微观竞争", "detail": "等待中…", "color": "#999"},
        "C": {"icon": "⏳", "label": "定性洞察", "detail": "等待中…", "color": "#999"},
    }

    for op in ops:
        if "流A" in op:
            stream_status["A"]["icon"] = _extract_status_icon(op)
            stream_status["A"]["detail"] = op.replace("  📈 流A·宏观需求：", "").replace("  📈 流A 完成：", "✅ 完成 - ")
            stream_status["A"]["color"] = "#28a745" if "完成" in op else "#fd7e14"
        elif "流B" in op:
            stream_status["B"]["icon"] = _extract_status_icon(op)
            stream_status["B"]["detail"] = op.replace("  🏪 流B·微观竞争：", "").replace("  🏪 流B 完成：", "✅ 完成 - ")
            stream_status["B"]["color"] = "#28a745" if "完成" in op else "#fd7e14"
        elif "流C" in op:
            stream_status["C"]["icon"] = _extract_status_icon(op)
            stream_status["C"]["detail"] = op.replace("  💬 流C·定性洞察：", "").replace("  💬 流C 完成：", "✅ 完成 - ")
            stream_status["C"]["color"] = "#28a745" if "完成" in op else "#fd7e14"

    cols = st.columns(3)
    for idx, (stream_id, info) in enumerate(stream_status.items()):
        with cols[idx]:
            border = info["color"]
            st.markdown(
                f'<div style="padding:8px 10px;border-radius:6px;border-left:3px solid {border};'
                f'background:{border}11;margin:4px 0;font-size:13px;">'
                f'<strong>{info["label"]}</strong> {info["icon"]}<br>'
                f'<small style="color:{border};">{info["detail"][:80]}</small></div>',
                unsafe_allow_html=True,
            )


def _extract_status_icon(op: str) -> str:
    """从操作日志文本提取状态图标。"""
    if "完成" in op:
        return "✅"
    elif "失败" in op or "❌" in op:
        return "❌"
    elif "→" in op or "启动" in op:
        return "🔄"
    return "⏳"


# ==================== 操作日志 ====================

def _log_op(step_key: str, msg: str):
    """记录操作到 session_state 并输出日志。"""
    st.session_state.stage_ops[step_key].append(msg)
    logger.info("[%s] %s", step_key, msg)


# ==================== 单阶段执行 ====================

def run_current_stage():
    phase = st.session_state.pipeline_phase
    data = st.session_state.pipeline_data
    user_input = st.session_state.pipeline_input
    _apply_keys()

    # ---- 阶段一：意图解析 ----
    if phase == 1:
        _log_op("stage1", "→ 发送 Function Calling 请求至 DeepSeek…")
        try:
            query = asyncio.run(parse_intent(user_input))
            _log_op("stage1", f"→ 已提取品类：「{query.category}」")
            _log_op("stage1", f"→ 品类属性：{query.category_type}（{'快消品' if query.category_type == 'fMCG' else '耐用品' if query.category_type == 'durable' else '通用品类'}」）")
            _log_op("stage1", f"→ 已映射 {len(query.country_codes)} 个目标市场：{', '.join(query.country_codes)}")
            if query.search_terms:
                lang_summary = {}
                for st_item in query.search_terms:
                    lang_summary.setdefault(st_item.language, set()).add(st_item.term)
                for lang, terms in lang_summary.items():
                    _log_op("stage1", f"  🌐 {lang} 搜索词：{', '.join(terms)}")
            data["query"] = query
            data["sum_stage1"] = f"品类「{query.category}」· {len(query.country_codes)} 国"
            data["detail_stage1"] = {
                "category": query.category,
                "category_type": query.category_type,
                "country_count": len(query.country_codes),
                "countries": query.country_codes,
            }
        except Exception as e:
            logger.exception("Stage1 failed")
            _log_op("stage1", f"❌ 失败：{e}（已降级为规则匹配）")
            st.session_state.pipeline_error = str(e)
            st.session_state.pipeline_phase = -1
            return

    # ---- 阶段二：多源数据获取（三流并行） ----
    elif phase == 2:
        query = data["query"]
        _log_op("stage2", "→ 启动三条数据流并行采集…")
        _log_op("stage2", "  📈 流A·宏观需求：Google Trends 搜索热度 + UN Comtrade 贸易进口额")
        _log_op("stage2", "  🏪 流B·微观竞争：速卖通商品数据 → Serper 商品搜索 → 本地电商数据集")
        _log_op("stage2", "  💬 流C·定性洞察：Reddit 用户讨论 + NewsAPI 行业新闻 + 本地白皮书 RAG")

        try:
            bundle = asyncio.run(fetch_all_data(query))
            ucsv = _load_csv()
            if ucsv:
                bundle.micro_competition.extend(ucsv)
                _log_op("stage2", "  🏪 流B：已合并用户上传 CSV 数据")

            a_src = bundle.fetch_metadata.get("stream_a", "—")
            b_cnt = len(bundle.micro_competition)
            c_cnt = len(bundle.qualitative_insights)

            source_label = {"primary": "多源汇聚", "primary_pytrends": "Google Trends",
                           "primary_comtrade": "UN Comtrade", "fallback": "单源",
                           "offline": "本地数据"}
            _log_op("stage2", f"  📈 流A 完成：{source_label.get(a_src, a_src)}，共 {len(bundle.macro_trends)} 个趋势点")
            _log_op("stage2", f"  🏪 流B 完成：{b_cnt:,} 条竞品记录")
            # 流C 活跃来源
            c_src_detail = bundle.fetch_metadata.get("stream_c_sources", [])
            c_src_str = " + ".join(c_src_detail) if c_src_detail else bundle.fetch_metadata.get("stream_c", "—")
            _log_op("stage2", f"  💬 流C 完成：{c_cnt} 条定性洞察（来源：{c_src_str}）")

            data["bundle"] = bundle
            data["sum_stage2"] = f"宏观·{source_label.get(a_src, a_src)} | 微观 {b_cnt:,} 条 | 定性 {c_cnt} 条"
            b_src = bundle.fetch_metadata.get("stream_b", "—")
            data["detail_stage2"] = {
                "stream_a": {"source": a_src, "count": len(bundle.macro_trends)},
                "stream_b": {"source": b_src, "count": b_cnt},
                "stream_c": {"source": bundle.fetch_metadata.get("stream_c", "—"), "count": c_cnt},
                "sources_detail": {
                    "a_label": source_label.get(a_src, a_src),
                    "b_label": source_label.get(b_src, b_src),
                    "c_src": c_src_str,
                },
            }
        except Exception as e:
            logger.exception("Stage2 failed")
            _log_op("stage2", f"❌ 失败：{e}")
            st.session_state.pipeline_error = str(e)
            st.session_state.pipeline_phase = -1
            return

    # ---- 阶段三：指标计算 ----
    elif phase == 3:
        bundle = data["bundle"]
        country_count = len(bundle.query.country_codes)
        _log_op("stage3", f"→ 清洗 {len(bundle.micro_competition):,} 条竞品数据（箱线图法过滤异常值 + 关键词去杂）…")
        _log_op("stage3", f"→ 逐国计算三维指标（共 {country_count} 国）…")
        if bundle.macro_trends:
            _log_op("stage3", f"→ 宏观趋势数据覆盖 {len({p.country_code for p in bundle.macro_trends})} 国")
        _log_op("stage3", "→ 公式：饱和=log(商品数)/log(搜索热度×10)，竞争=CR10×0.6+价格离散×0.4，LTV=品类分+复购+趋势")

        try:
            metrics = compute_metrics(bundle)
            top = metrics.countries[0] if metrics.countries else None
            if top:
                _log_op("stage3", f"→ 首选市场：{top.country_name}（综合 {top.composite_score:.0f}）")
                _log_op("stage3", f"→ 排名前 5：{', '.join(c.country_name for c in metrics.countries[:5])}")
                for c in metrics.countries[:3]:
                    _log_op("stage3",
                           f"  • {c.country_name}：饱和度{c.saturation_score:.0f} | 竞争度{c.competition_score:.0f} | LTV{c.ltv_score:.0f} | 综合{c.composite_score:.0f}")
                # 按数据质量分组统计
                full = sum(1 for c in metrics.countries if c.data_quality == "full")
                partial = sum(1 for c in metrics.countries if c.data_quality == "partial")
                estimated = sum(1 for c in metrics.countries if c.data_quality == "estimated")
                _log_op("stage3", f"→ 数据质量：{full} 国完整 · {partial} 国部分 · {estimated} 国估算")
            data["metrics"] = metrics
            summary = f"{len(metrics.countries)} 国 · 首选「{top.country_name}」{top.composite_score:.0f} 分" if top else "无数据"
            data["sum_stage3"] = summary
            data["detail_stage3"] = {
                "country_count": len(metrics.countries),
                "top_country": top.country_name if top else "",
                "top_score": top.composite_score if top else 0,
                "quality": {c.country_code: c.data_quality for c in metrics.countries},
            }
        except Exception as e:
            logger.exception("Stage3 failed")
            _log_op("stage3", f"❌ 失败：{e}")
            st.session_state.pipeline_error = str(e)
            st.session_state.pipeline_phase = -1
            return

    # ---- 阶段四：AI 交叉分析 ----
    elif phase == 4:
        metrics = data["metrics"]
        bundle = data["bundle"]
        _log_op("stage4", f"→ 逐国发送分析请求至 DeepSeek（共 {len(metrics.countries)} 国）…")
        for c in metrics.countries[:5]:
            _log_op("stage4", f"  ▸ 分析「{c.country_name}」：饱和度{c.saturation_score:.0f} 竞争度{c.competition_score:.0f} LTV{c.ltv_score:.0f}")

        try:
            report = asyncio.run(generate_analysis(metrics, bundle))
            picks = report.top_picks[:3] if report.top_picks else []
            if picks:
                _log_op("stage4", f"→ 推荐优先进入：{', '.join(picks)}")
                for a in report.country_analyses[:3]:
                    m = a.metrics
                    _log_op("stage4", f"  • {a.country_name}：综合{m.composite_score:.0f} | {a.llm_analysis[:80]}…")
            data["report"] = report
            data["sum_stage4"] = f"推荐：{', '.join(picks)}" if picks else "分析完成"
            data["detail_stage4"] = {
                "picks": picks,
                "analyzed_count": len(report.country_analyses),
                "summary_length": len(report.summary),
            }
        except Exception as e:
            logger.exception("Stage4 failed")
            _log_op("stage4", f"❌ 失败：{e}（已降级为模板填充）")
            st.session_state.pipeline_error = str(e)
            st.session_state.pipeline_phase = -1
            return

    # ---- 阶段五：报告生成 ----
    elif phase == 5:
        report = data["report"]
        metrics = data["metrics"]
        _log_op("stage5", f"→ 生成 {len(report.country_analyses)} 国三维雷达图…")
        for a in report.country_analyses[:5]:
            _log_op("stage5", f"  ▸ 雷达图：{a.country_name}")
        _log_op("stage5", "→ 生成全球潜力排名条形图…")
        _log_op("stage5", "→ 构建 Word 文档（封面 → 摘要 → 排名表 → 各国详情 → 附录）…")
        _log_op("stage5", "→ 转换 PDF（需 LibreOffice）…")

        try:
            paths = export_report(report, metrics)
            has_pdf = bool(paths.get("pdf"))
            _log_op("stage5", f"→ Word 文档已保存：{paths.get('docx', '—')}")
            if has_pdf:
                _log_op("stage5", f"→ PDF 报告已保存：{paths['pdf']}")
            else:
                _log_op("stage5", "⚠ PDF 转换失败（可能需安装 LibreOffice），仅提供 Word 下载")
            data["paths"] = paths
            data["sum_stage5"] = "Word + PDF" if has_pdf else "Word"
            data["detail_stage5"] = {
                "has_docx": bool(paths.get("docx")),
                "has_pdf": has_pdf,
                "chart_count": len(report.country_analyses),
            }
        except Exception as e:
            logger.exception("Stage5 failed")
            _log_op("stage5", f"❌ 失败：{e}")
            data["paths"] = {}

    st.session_state.pipeline_phase += 1
    st.rerun()


# ==================== 结果渲染 ====================

def render_results(result: dict):
    metrics = result["metrics"]
    report = result["report"]
    bundle = result.get("bundle")
    paths = result.get("paths", {})

    if not metrics.countries:
        st.warning("未生成有效的市场数据")
        return

    st.markdown("## 报告预览")

    # 指标卡片
    cols = st.columns(4)
    cols[0].metric("分析市场", f"{len(metrics.countries)} 个")
    cols[1].metric("首选市场", report.top_picks[0] if report.top_picks else "—")
    top_score = metrics.countries[0].composite_score
    cols[2].metric("最高潜力分", f"{top_score:.0f}")
    avg = sum(c.composite_score for c in metrics.countries) / max(1, len(metrics.countries))
    cols[3].metric("平均潜力分", f"{avg:.0f}")

    # 数据来源标签
    if bundle:
        _render_source_summary(bundle)

    st.divider()

    # Tab 切换: 执行摘要 | 综合排名 | 各国详情 | 原始数据
    tab_summary, tab_ranking, tab_countries, tab_raw = st.tabs([
        "📝 执行摘要", "📊 综合排名", "📋 各国详情", "🔍 原始数据明细",
    ])

    with tab_summary:
        st.markdown(report.summary)
        st.caption(f"生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M')}")

        # 权重说明
        with st.expander("📐 评分方法说明"):
            calc_meta = metrics.calculation_metadata.get("weights", {})
            st.markdown(f"""
            **综合潜力** = 需求饱和度 × {calc_meta.get('saturation', 0.45)} +
            竞争友好度 × {calc_meta.get('competition', 0.35)} +
            客户LTV × {calc_meta.get('ltv', 0.20)}

            - **需求饱和度** = `log(商品数) / log(搜索热度×10)`，归一化取反（越高越不饱和）
            - **竞争程度** = `CR10评论集中度 × 0.6 + 价格离散度 × 0.4`（越高越激烈）
            - **客户LTV** = 品类基础分 + 复购信号 + 趋势增长率

            数据质量标记：**full** 三流覆盖 | **partial** 部分估算 | **estimated** 多数基于离线数据
            """)

    with tab_ranking:
        _render_ranking_table(metrics)
        if report.ranking_chart_path and Path(report.ranking_chart_path).exists():
            st.image(report.ranking_chart_path)

    with tab_countries:
        for a in report.country_analyses:
            m = a.metrics
            with st.expander(f"{a.country_name} — 综合潜力 {m.composite_score:.0f}/100"):
                c1, c2, c3 = st.columns(3)
                c1.metric("需求饱和度", f"{m.saturation_score:.0f}", help="越高越不饱和，市场空白大")
                c2.metric("竞争程度", f"{m.competition_score:.0f}", help="越高竞争越激烈")
                c3.metric("客户LTV", f"{m.ltv_score:.0f}", help="越高复购价值越大")
                # 数据质量徽章
                qual_colors = {"full": "#28a745", "partial": "#fd7e14", "estimated": "#dc3545"}
                qc = qual_colors.get(m.data_quality, "#6c757d")
                st.markdown(
                    f'<span style="display:inline-block;padding:2px 10px;border-radius:10px;'
                    f'background:{qc}22;border:1px solid {qc};color:{qc};font-size:12px;">'
                    f'数据质量：{m.data_quality}</span>',
                    unsafe_allow_html=True,
                )
                st.markdown(a.llm_analysis)
                if a.recommendations:
                    st.caption("**建议**")
                    for r in a.recommendations:
                        st.markdown(f"• {r}")
                if a.radar_chart_path and Path(a.radar_chart_path).exists():
                    st.image(a.radar_chart_path, width=400)

    with tab_raw:
        if bundle:
            _render_data_details(metrics, bundle, report)
        else:
            st.info("原始数据不可用")

    # 下载
    if paths:
        st.divider()
        st.subheader("📥 报告导出")
        c1, c2 = st.columns(2)
        for ci, (label, key) in enumerate([("下载 Word 报告 (.docx)", "docx"), ("下载 PDF 报告 (.pdf)", "pdf")]):
            p = paths.get(key, "")
            with (c1 if ci == 0 else c2):
                if p and Path(p).exists():
                    sz = Path(p).stat().st_size / 1024
                    with open(p, "rb") as f:
                        st.download_button(f"{label} ({sz:.0f} KB)", f, file_name=Path(p).name,
                                          use_container_width=True, type="primary" if ci == 0 else "secondary")
                else:
                    st.button(label, disabled=True, use_container_width=True)


# ==================== 内部帮助函数 ====================

def _render_source_summary(bundle):
    """渲染数据来源摘要条。"""
    meta = bundle.fetch_metadata
    a_src = meta.get("stream_a", "—")
    b_src = meta.get("stream_b", "—")
    c_src = meta.get("stream_c", "—")
    c_detail = meta.get("stream_c_sources", [])

    badges = []
    badges.append(_render_source_badge(a_src, "small"))
    if b_src not in ("primary", "fallback", "offline", "user_upload"):
        b_src = "offline"
    badges.append(_render_source_badge(b_src, "small"))
    badges.append(_render_source_badge(c_src, "small"))

    st.markdown(
        '<div style="margin:8px 0;font-size:13px;">'
        '<strong>数据来源：</strong> ' + " ".join(badges) +
        (f' <span style="color:#666;">定性源: {", ".join(c_detail)}</span>' if c_detail else "") +
        '</div>',
        unsafe_allow_html=True,
    )


def _render_ranking_table(metrics):
    """渲染综合排名表（增强版：含数据质量色条）。"""
    rows = []
    for rank, c in enumerate(metrics.countries, 1):
        rows.append({
            "#": rank,
            "市场": f"{c.country_name} ({c.country_code})",
            "需求饱和度": c.saturation_score,
            "竞争程度": c.competition_score,
            "客户LTV": c.ltv_score,
            "综合潜力": c.composite_score,
            "数据质量": {"full": "完整", "partial": "部分", "estimated": "估算"}.get(c.data_quality, c.data_quality),
        })
    df = pd.DataFrame(rows)
    st.dataframe(
        df, use_container_width=True, hide_index=True,
        column_config={
            "综合潜力": st.column_config.ProgressColumn("综合潜力", format="%.1f", min_value=0, max_value=100),
            "需求饱和度": st.column_config.NumberColumn(format="%.1f"),
            "竞争程度": st.column_config.NumberColumn(format="%.1f"),
            "客户LTV": st.column_config.NumberColumn(format="%.1f"),
        },
        height=min(400, 35 * len(rows) + 38),
    )


def _render_data_details(metrics, bundle, report):
    """渲染原始数据明细 — 宏观趋势、微观竞品、定性洞察的内部列表。"""
    st.markdown("### 原始数据明细")
    if not metrics.countries:
        return

    country_options = ["全部国家"] + [f"{c.country_name} ({c.country_code})" for c in metrics.countries]
    selected = st.selectbox("筛选国家", country_options, key="raw_country_filter")
    filter_cc = ""
    if selected != "全部国家":
        filter_cc = selected.split("(")[-1].rstrip(")")

    detail_tab1, detail_tab2, detail_tab3 = st.tabs([
        "📈 宏观趋势数据", "🏪 微观竞品记录", "💬 定性洞察详情",
    ])

    # ──── Tab 1: 宏观趋势 ────
    with detail_tab1:
        trends = bundle.macro_trends
        if not trends:
            st.info("无宏观趋势数据")
        else:
            st.caption(f"共 {len(trends)} 个趋势数据点")

            # 按国家分组统计
            trend_by_country: dict[str, list] = {}
            for t in trends:
                trend_by_country.setdefault(t.country_code, []).append(t)

            if filter_cc:
                _render_trend_country_detail(filter_cc, trend_by_country)
            else:
                # 全局概览：各国趋势点数 + 平均热度
                overview_rows = []
                for cc, pts in sorted(trend_by_country.items(), key=lambda x: -len(x[1])):
                    cname = _cc_to_name(cc, metrics)
                    vals = [p.interest_value for p in pts]
                    overview_rows.append({
                        "国家": cname,
                        "数据点数": len(pts),
                        "平均热度": f"{sum(vals)/len(vals):.1f}",
                        "最高热度": max(vals),
                        "最低热度": min(vals),
                        "关键词": ", ".join(sorted({p.keyword for p in pts})),
                    })
                st.dataframe(pd.DataFrame(overview_rows), use_container_width=True, hide_index=True)

                with st.expander("查看详细趋势数据（按月）"):
                    for cc, pts in sorted(trend_by_country.items()):
                        cname = _cc_to_name(cc, metrics)
                        st.markdown(f"**{cname} ({cc})** — {len(pts)} 点")
                        trend_table = pd.DataFrame([
                            {"日期": p.date.strftime("%Y-%m"), "关键词": p.keyword,
                             "热度": p.interest_value} for p in sorted(pts, key=lambda x: x.date, reverse=True)
                        ])
                        st.dataframe(trend_table.head(20), use_container_width=True, hide_index=True,
                                    height=min(400, 35 * min(20, len(trend_table)) + 38))

    # ──── Tab 2: 微观竞品记录 ────
    with detail_tab2:
        recs = bundle.micro_competition
        if not recs:
            st.info("无微观竞品数据")
        else:
            st.caption(f"共 {len(recs):,} 条竞品记录")

            # 按国家统计
            recs_by_country: dict[str, list] = {}
            for r in recs:
                recs_by_country.setdefault(r.country_code, []).append(r)

            if filter_cc:
                _render_competition_country_detail(filter_cc, recs_by_country)
            else:
                # 全局概览
                overview_rows = []
                for cc, items in sorted(recs_by_country.items(), key=lambda x: -len(x[1])):
                    cname = _cc_to_name(cc, metrics)
                    prices = [r.price for r in items if r.price > 0]
                    reviews_list = [r.review_count for r in items]
                    ratings_list = [r.rating for r in items if r.rating > 0]
                    overview_rows.append({
                        "国家": cname,
                        "商品数": len(items),
                        "均价": f"${sum(prices)/len(prices):.2f}" if prices else "—",
                        "评论中位数": int(pd.Series(reviews_list).median()) if reviews_list else 0,
                        "评分均值": f"{sum(ratings_list)/len(ratings_list):.1f}" if ratings_list else "—",
                        "卖家数": len({r.seller_id for r in items}),
                    })
                st.dataframe(pd.DataFrame(overview_rows), use_container_width=True, hide_index=True)

                # CR10 集中度预览
                with st.expander("📐 CR10 评论集中度预览"):
                    cr10_rows = []
                    for cc, items in sorted(recs_by_country.items(), key=lambda x: -len(x[1])):
                        cname = _cc_to_name(cc, metrics)
                        sorted_by_reviews = sorted(items, key=lambda r: r.review_count, reverse=True)
                        top10_reviews = sum(r.review_count for r in sorted_by_reviews[:10])
                        total_reviews = sum(r.review_count for r in items)
                        cr10 = (top10_reviews / total_reviews * 100) if total_reviews > 0 else 0
                        cr10_rows.append({
                            "国家": cname, "Top10评论数": f"{top10_reviews:,}",
                            "总评论数": f"{total_reviews:,}",
                            "CR10集中度": f"{cr10:.1f}%",
                            "头部卖家": ", ".join(sorted({r.seller_id for r in sorted_by_reviews[:3]})),
                        })
                    st.dataframe(pd.DataFrame(cr10_rows), use_container_width=True, hide_index=True)

    # ──── Tab 3: 定性洞察详情 ────
    with detail_tab3:
        insights = bundle.qualitative_insights
        if not insights:
            st.info("无定性洞察数据")
        else:
            st.caption(f"共 {len(insights)} 条定性洞察")

            # 按来源统计
            by_source: dict[str, list] = {}
            for ins in insights:
                by_source.setdefault(ins.source, []).append(ins)

            source_cols = st.columns(len(by_source))
            for idx, (src, items) in enumerate(sorted(by_source.items())):
                pos_count = sum(1 for i in items if i.sentiment == "positive")
                neg_count = sum(1 for i in items if i.sentiment == "negative")
                with source_cols[idx]:
                    st.metric(
                        src.upper(), f"{len(items)} 条",
                        delta=f"积极{pos_count} · 消极{neg_count}",
                    )

            if filter_cc:
                filtered = [i for i in insights if i.country_code == filter_cc or i.country_code == ""]
            else:
                filtered = insights

            # 信号聚合
            all_signals: list[str] = []
            for ins in filtered:
                all_signals.extend(ins.signals)
            signal_counts = pd.Series(all_signals).value_counts().head(20)
            if len(signal_counts) > 0:
                with st.expander(f"🔑 信号关键词分布（共 {len(all_signals)} 个信号）"):
                    signal_df = pd.DataFrame({
                        "信号词": signal_counts.index,
                        "出现次数": signal_counts.values,
                    })
                    st.bar_chart(signal_df.set_index("信号词"), use_container_width=True)

            # 洞察条目明细
            st.markdown(f"**洞察条目明细**（{len(filtered)} 条）")
            for ins in filtered[:30]:
                sentiment_emoji = {"positive": "😊", "negative": "😟", "neutral": "😐"}
                sent = sentiment_emoji.get(ins.sentiment, "⚪")
                cc_label = f"[{ins.country_code}] " if ins.country_code else ""
                signal_tags = " ".join(
                    f'<code style="font-size:10px;background:#f0f3ff;padding:1px 4px;border-radius:3px;">{s}</code>'
                    for s in ins.signals[:8]
                ) if ins.signals else ""
                st.markdown(
                    f'<div style="border-left:2px solid #d0d7ff;padding:4px 10px;margin:4px 0;font-size:13px;">'
                    f'{sent} <strong>{ins.source}</strong> {cc_label}'
                    f'<span style="color:#888;">相关性 {ins.relevance_score:.1f}</span><br>'
                    f'{ins.content[:200]}{"..." if len(ins.content) > 200 else ""}<br>'
                    f'{signal_tags}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            if len(filtered) > 30:
                st.caption(f"... 还有 {len(filtered) - 30} 条（仅展示前30条）")


def _cc_to_name(cc: str, metrics) -> str:
    """国家代码 → 名称。"""
    for c in metrics.countries:
        if c.country_code == cc:
            return c.country_name
    return cc


def _render_trend_country_detail(cc: str, trend_by_country: dict):
    """渲染单个国家的宏观趋势详情。"""
    pts = trend_by_country.get(cc, [])
    if not pts:
        st.info(f"{cc} 无趋势数据")
        return
    cname = cc
    st.markdown(f"**{cname}** — {len(pts)} 个趋势数据点")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 按关键词分组的时间序列
    keywords = sorted({p.keyword for p in pts})
    for kw in keywords[:3]:
        kw_points = sorted([p for p in pts if p.keyword == kw], key=lambda p: p.date)
        if len(kw_points) > 1:
            df = pd.DataFrame([
                {"日期": p.date, "热度": p.interest_value} for p in kw_points
            ])
            st.markdown(f"**搜索词**: `{kw}`")
            st.line_chart(df.set_index("日期"), use_container_width=True)
        else:
            kw_df = pd.DataFrame([
                {"日期": p.date.strftime("%Y-%m"), "关键词": p.keyword, "热度": p.interest_value}
                for p in kw_points
            ])
            st.dataframe(kw_df, use_container_width=True, hide_index=True)


def _render_competition_country_detail(cc: str, recs_by_country: dict):
    """渲染单个国家的竞品记录详情。"""
    items = recs_by_country.get(cc, [])
    if not items:
        st.info(f"{cc} 无竞品数据")
        return

    st.markdown(f"**{cc}** — {len(items):,} 条商品记录")

    # 价格分布
    prices = [r.price for r in items if r.price > 0]
    if prices:
        price_col1, price_col2 = st.columns(2)
        with price_col1:
            st.metric("价格范围", f"${min(prices):.2f} ~ ${max(prices):.2f}")
            st.metric("价格中位数", f"${pd.Series(prices).median():.2f}")
        with price_col2:
            st.metric("评论中位数", f"{int(pd.Series([r.review_count for r in items]).median()):,}")
            ratings = [r.rating for r in items if r.rating > 0]
            st.metric("评分均值", f"{sum(ratings)/len(ratings):.1f}" if ratings else "—")

    # 商品明细表（分页预览）
    rec_df = pd.DataFrame([
        {"标题": r.title[:60], "价格": r.price, "评论数": r.review_count,
         "评分": r.rating, "卖家": r.seller_id[:20]}
        for r in sorted(items, key=lambda r: r.review_count, reverse=True)
    ])
    st.dataframe(rec_df.head(50), use_container_width=True, hide_index=True,
                height=min(500, 35 * min(50, len(rec_df)) + 38))
    if len(rec_df) > 50:
        st.caption(f"... 还有 {len(rec_df) - 50} 条（仅展示前50条）")


# ==================== 主入口 ====================

def main():
    init_session()

    # 侧边栏
    with st.sidebar:
        st.markdown("### ⚙️ 配置")
        with st.expander("API Keys", expanded=False):
            for label, key, ph in [
                ("DeepSeek Key", "deepseek_key", "必填"),
                ("Serper Key", "serper_key", "可选"),
                ("UN Comtrade Key", "comtrade_key", "可选"),
                ("Reddit Client ID", "reddit_client_id", "可选"),
                ("Reddit Client Secret", "reddit_client_secret", "可选"),
                ("NewsAPI Key", "newsapi_key", "可选"),
            ]:
                st.text_input(label, type="password", key=key, placeholder=ph)
        with st.expander("数据上传", expanded=False):
            st.file_uploader("上传竞品 CSV", type=["csv"], key="_uploaded_csv",
                           help="卖家精灵/鸥鹭导出格式")

    # 标题
    st.title("市场潜力分析智能体")
    st.caption("输入查询 → AI 自动采集多源数据 → 逐国计算三维指标 → 交叉分析 → 导出报告")

    # 对话历史
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "user":
                st.markdown(msg["content"])
            elif msg.get("result"):
                render_results(msg["result"])
            else:
                st.markdown(msg.get("content", ""))

    # 输入
    if prompt := st.chat_input("例如：分析儿童玩具在东南亚的市场潜力",
                               disabled=st.session_state.pipeline_phase not in (0, 6, -1)):
        # 重置状态
        st.session_state.pipeline_phase = 1
        st.session_state.pipeline_input = prompt
        st.session_state.pipeline_data = {}
        st.session_state.pipeline_error = ""
        st.session_state.stage_ops = {key: [] for key, _, _ in STEPS}
        st.session_state.messages.append({"role": "user", "content": prompt, "result": None})
        st.rerun()

    # 流水线执行中
    phase = st.session_state.pipeline_phase
    if 1 <= phase <= 5:
        with st.chat_message("assistant"):
            render_step_list()
            run_current_stage()

    # 完成
    elif phase >= 6:
        data = st.session_state.pipeline_data
        result = {
            "query": data.get("query"), "bundle": data.get("bundle"),
            "metrics": data.get("metrics"), "report": data.get("report"),
            "paths": data.get("paths", {}),
        }
        last = st.session_state.messages[-1] if st.session_state.messages else None
        if last and last["role"] == "user" and last.get("result") is None:
            st.session_state.messages.append({"role": "assistant", "content": "", "result": result})
        st.session_state.pipeline_phase = 0
        st.rerun()

    # 错误
    elif phase == -1:
        err = st.session_state.pipeline_error or "未知错误"
        st.session_state.messages.append({"role": "assistant", "content": f"分析失败：{err}", "result": None})
        st.session_state.pipeline_phase = 0
        st.rerun()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("FATAL")
        import traceback
        traceback.print_exc()
        raise
