"""侧边栏：API Key 配置 + 高级选项。"""
import streamlit as st


@st.cache_resource
def get_api_keys_from_session() -> dict[str, str]:
    """从 session_state 收集所有 API Key。"""
    return {
        "deepseek": st.session_state.get("deepseek_key", ""),
        "serper": st.session_state.get("serper_key", ""),
        "comtrade": st.session_state.get("comtrade_key", ""),
        "reddit_client_id": st.session_state.get("reddit_client_id", ""),
        "reddit_client_secret": st.session_state.get("reddit_client_secret", ""),
        "newsapi": st.session_state.get("newsapi_key", ""),
    }


def render_sidebar() -> dict:
    """渲染侧边栏，返回用户覆盖的配置。"""
    with st.sidebar:
        st.header("配置")

        with st.expander("API Keys", expanded=False):
            st.text_input(
                "DeepSeek API Key",
                type="password",
                key="deepseek_key",
                placeholder="sk-...",
            )
            st.text_input(
                "Serper API Key",
                type="password",
                key="serper_key",
                placeholder="可选",
            )
            st.text_input(
                "Reddit Client ID",
                type="password",
                key="reddit_client_id",
                placeholder="可选",
            )
            st.text_input(
                "Reddit Client Secret",
                type="password",
                key="reddit_client_secret",
                placeholder="可选",
            )
            st.text_input(
                "NewsAPI Key",
                type="password",
                key="newsapi_key",
                placeholder="可选",
            )
            st.text_input(
                "UN Comtrade Key",
                type="password",
                key="comtrade_key",
                placeholder="可选（国际贸易数据）",
            )

        with st.expander("高级选项", expanded=False):
            st.selectbox(
                "品类类型",
                options=["auto", "fMCG", "durable", "general"],
                index=0,
                key="category_type_override",
                help="auto = 由 AI 自动判断",
            )
            st.slider(
                "最大分析国家数",
                min_value=3, max_value=20, value=10, step=1,
                key="max_countries",
            )

        st.divider()

        # 分析状态指示
        if st.session_state.get("analysis_state") == "running":
            st.info("分析进行中...")
        elif st.session_state.get("analysis_state") == "done":
            st.success("分析完成")
        elif st.session_state.get("analysis_state") == "error":
            st.error("分析出错")

    return get_api_keys_from_session()
