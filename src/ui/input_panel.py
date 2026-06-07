"""输入面板：自然语言查询 + 快捷示例 + 启动按钮。"""
import streamlit as st

EXAMPLES = [
    "分析儿童玩具在全球的市场潜力",
    "分析手机壳在东南亚的市场潜力",
    "分析瑜伽服在北美的市场",
    "分析小家电在西欧的市场",
    "分析宠物用品在日本的竞争情况",
]


def render_input_panel() -> tuple[str, bool]:
    """渲染输入面板。返回 (用户输入文本, 是否点击开始按钮)。"""
    # 主输入区
    user_input = st.text_area(
        label="描述你想分析的市场",
        placeholder="例如：分析儿童玩具在东南亚的市场潜力",
        height=68,
        key="user_input",
        label_visibility="collapsed",
    )

    # 按钮行
    col_btn, col_examples = st.columns([1.2, 5])

    with col_btn:
        started = st.button(
            "开始分析",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.get("analysis_state") == "running",
        )

    with col_examples:
        # 示例以 pills 形式水平排列
        st.caption("快捷示例（点击填入）：")
        cols = st.columns(len(EXAMPLES))
        for i, example in enumerate(EXAMPLES):
            with cols[i]:
                if st.button(
                    example.split("在")[0][2:] if len(example) > 6 else example[:6],
                    key=f"ex_{i}",
                    help=example,
                    use_container_width=True,
                ):
                    st.session_state.user_input = example
                    st.rerun()

    return user_input, started
