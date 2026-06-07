"""进度展示：五阶段状态 + 数据来源详情。"""
import streamlit as st

STAGES = [
    ("stage1", "意图解析", "分析查询意图，提取品类与目标区域"),
    ("stage2", "数据获取", "从多源获取市场数据（三流并行）"),
    ("stage3", "指标计算", "清洗数据，计算需求/竞争/生命周期三维得分"),
    ("stage4", "交叉分析", "AI 对各市场进行交叉推理与建议"),
    ("stage5", "报告渲染", "生成图表与 Word/PDF 报告"),
]

STATUS_ICON = {"pending": "⬜", "running": "🔄", "done": "✅", "failed": "❌"}


def render_progress_panel():
    stage_status = st.session_state.get("stage_status", {})
    stream_sources = st.session_state.get("stream_sources", {})

    st.markdown("---")
    st.markdown("### 分析进度")

    done = sum(1 for s in stage_status.values() if s == "done")
    total = len(STAGES)
    st.progress(done / total, text=f"{done}/{total} 阶段完成")

    cols = st.columns(total)
    for i, (key, short, desc) in enumerate(STAGES):
        status = stage_status.get(key, "pending")
        with cols[i]:
            st.markdown(f"{STATUS_ICON[status]} **{short}**")
            st.caption(desc)

    # 阶段二数据来源详情
    if stage_status.get("stage2") == "done":
        _render_stream_sources(stream_sources)

    # 错误汇总
    errors = st.session_state.get("error_messages", [])
    if errors:
        with st.expander(f"⚠️ 警告与错误 ({len(errors)})", expanded=len(errors) <= 3):
            for msg in errors:
                st.warning(msg)


def _render_stream_sources(sources: dict):
    """渲染三条数据流的来源标签。"""
    labels = {
        "stream_a": ("宏观需求", "📈"),
        "stream_b": ("微观竞争", "🏪"),
        "stream_c": ("定性洞察", "💬"),
    }
    level_badge = {
        "primary": "🟢 主选源",
        "primary_pytrends": "🟡 仅Google Trends",
        "primary_comtrade": "🟡 仅UN贸易数据",
        "fallback": "🟠 备选源",
        "offline": "🔴 离线数据",
        "user_upload": "🟣 用户上传",
    }

    st.markdown("**数据来源：**")
    badges = []
    for key, (name, icon) in labels.items():
        level = sources.get(key, "")
        badge = level_badge.get(level, f"⚪ {level}")
        badges.append(f"{icon} {name}: {badge}")
    st.caption("  |  ".join(badges))
