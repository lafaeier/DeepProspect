"""结果展示：总览 → 排名表 → 各国详情。"""
import streamlit as st
import pandas as pd


def render_result_panel():
    report = st.session_state.get("report")
    metrics = st.session_state.get("metrics")
    if not metrics or not report:
        return

    st.markdown("---")
    st.markdown("## 分析结果")

    # 总览卡片
    top3 = report.top_picks[:3] if report.top_picks else []
    cols = st.columns(3)
    with cols[0]:
        st.metric("分析市场数", len(metrics.countries))
    with cols[1]:
        st.metric("首选市场", top3[0] if top3 else "—")
    with cols[2]:
        avg_score = sum(c.composite_score for c in metrics.countries) / max(1, len(metrics.countries))
        st.metric("平均潜力分", f"{avg_score:.0f}")

    # 摘要
    with st.expander("📝 执行摘要", expanded=True):
        st.markdown(report.summary)
        st.caption(f"生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M')}")

    # 排名表格 + 条形图
    tab1, tab2 = st.tabs(["📊 综合排名", "📋 各国详情"])

    with tab1:
        _render_ranking(metrics, report)
        if report.ranking_chart_path:
            st.image(report.ranking_chart_path)

    with tab2:
        _render_country_details(report)


def _render_ranking(metrics, report):
    """渲染综合排名表。"""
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
        df,
        use_container_width=True,
        column_config={
            "综合潜力": st.column_config.ProgressColumn(
                "综合潜力", format="%.1f", min_value=0, max_value=100,
            ),
            "需求饱和度": st.column_config.NumberColumn(format="%.1f"),
            "竞争程度": st.column_config.NumberColumn(format="%.1f"),
            "客户LTV": st.column_config.NumberColumn(format="%.1f"),
        },
        hide_index=True,
        height=min(400, 35 * len(rows) + 38),
    )


def _render_country_details(report):
    """渲染各国详细分析列表。"""
    for analysis in report.country_analyses:
        m = analysis.metrics
        with st.expander(
            f"**{analysis.country_name}** — 综合潜力 {m.composite_score:.0f}/100  "
            f"(饱和度{m.saturation_score:.0f} | 竞争度{m.competition_score:.0f} | LTV{m.ltv_score:.0f})"
        ):
            col_text, col_chart = st.columns([3, 2])
            with col_text:
                st.markdown(analysis.llm_analysis)
                if analysis.recommendations:
                    st.markdown("**建议：**")
                    for rec in analysis.recommendations:
                        st.markdown(f"• {rec}")
            with col_chart:
                if analysis.radar_chart_path:
                    st.image(analysis.radar_chart_path)
            st.caption(f"数据质量：{m.data_quality}")
