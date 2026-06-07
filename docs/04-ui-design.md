# 04 — UI 界面设计规范

---

## 1. 页面布局 (Streamlit)

```
┌─────────────────────────────────────────────────────────────┐
│  市场潜力分析智能体                                           │
│  跨境市场数据驱动 · 多维指标分析 · 自动报告生成                  │
├──────────────┬──────────────────────────────────────────────┤
│  侧边栏       │  主内容区                                     │
│              │                                               │
│  [配置]      │  ┌─────────────────────────────────────────┐ │
│  API Key     │  │  输入框："分析儿童玩具在全球的市场"        │ │
│  输入区      │  │  [开始分析] 按钮                          │ │
│              │  └─────────────────────────────────────────┘ │
│  [状态]      │                                               │
│  ✅ 意图     │  ┌── 进度展示区 ────────────────────────────┐ │
│  ✅ 数据     │  │ 阶段一: 意图解析 ✅                       │ │
│  🔄 计算     │  │ 阶段二: 数据获取 🔄 (流A:主选 流B:降级)    │ │
│  ⏳ 分析     │  │ 阶段三: 指标计算 ⏳                       │ │
│  ⏳ 导出     │  │ 阶段四: 交叉分析 ⏳                       │ │
│              │  │ 阶段五: 报告渲染 ⏳                       │ │
│  [历史]      │  └─────────────────────────────────────────┘ │
│  最近分析     │                                               │
│  记录列表     │  ┌── 结果展示区（完成后出现）────────────────┐ │
│              │  │  📊 综合排名 | 📈 雷达图 | 📝 分析文本     │ │
│              │  │  [下载 Word] [下载 PDF]                    │ │
│              │  └─────────────────────────────────────────┘ │
└──────────────┴──────────────────────────────────────────────┘
```

---

## 2. 状态管理

Streamlit `session_state` 中的所有关键变量：

```python
# 分析状态机
st.session_state.analysis_state = "idle"     # idle | running | done | error

# 流水线数据
st.session_state.current_query: StructuredQuery | None = None
st.session_state.market_data: MarketDataBundle | None = None
st.session_state.metrics: MetricsResult | None = None
st.session_state.report: Report | None = None

# 阶段跟踪
st.session_state.stage_status: dict[str, str] = {
    "stage1": "pending",  # pending | running | done | failed
    "stage2": "pending",
    "stage3": "pending",
    "stage4": "pending",
    "stage5": "pending",
}

# 数据来源跟踪（展示给用户）
st.session_state.stream_sources: dict[str, str] = {
    "stream_a": "",   # "primary" | "fallback" | "offline"
    "stream_b": "",
    "stream_c": "",
}

# 错误收集
st.session_state.error_messages: list[str] = []

# 下载路径
st.session_state.download_paths: dict[str, str] = {}
```

---

## 3. 组件职责

### sidebar.py — 侧边栏

- API Key 输入区（密码框，不回显）
- DeepSeek API Key 输入
- 各数据源 Key 输入（Serper, Reddit, NewsAPI）
- 手动选择/覆盖品类类型
- 手动筛选目标国家

### input_panel.py — 输入面板

- 大号文本输入框，placeholder："例如：分析儿童玩具在东南亚的市场潜力"
- [开始分析] 主按钮（st.button, type="primary"）
- 示例查询快捷填入（点击示例文字填入输入框）
- 可选：用户上传 CSV 文件（st.file_uploader）

### progress_panel.py — 进度展示

- 五阶段进度条（st.progress + 阶段图标）
- 每个阶段的运行时长
- 各流数据来源标签：绿色=主选、黄色=备选、灰色=离线
- 实时日志（st.expander 折叠）

### result_panel.py — 结果展示

- st.tabs 切换三个视图：
  - **综合排名**：st.dataframe 展示排名表 + st.image 排名条形图
  - **雷达图**：selectbox 选择国家 → st.image 雷达图 + LLM分析文本
  - **详细分析**：全文阅读模式，所有国家的分析段落
- 数据置信度标签

### download_panel.py — 下载面板

- 双列布局：[下载 Word 报告] [下载 PDF 报告]
- 文件大小显示
- 若 PDF 转换失败，仅显示 Word 下载按钮

---

## 4. app.py 主结构

```python
import streamlit as st
import asyncio
from src.pipeline.stage1_intent import parse_intent
from src.pipeline.stage2_fetch import fetch_all_data
from src.pipeline.stage3_metrics import compute_metrics
from src.pipeline.stage4_analysis import generate_analysis
from src.pipeline.stage5_export import export_report
from src.llm.client import LLMClient

st.set_page_config(page_title="市场潜力分析智能体", layout="wide")

# 初始化 session_state
if "analysis_state" not in st.session_state:
    st.session_state.analysis_state = "idle"
# ... 其余初始化

# 渲染侧边栏
render_sidebar()

# 渲染输入面板
render_input_panel()

# 渲染进度
if st.session_state.analysis_state == "running":
    render_progress_panel()

# 渲染结果
if st.session_state.analysis_state == "done":
    render_result_panel()
    render_download_panel()

# 主流水线（由按钮触发）
if st.button("开始分析") and st.session_state.analysis_state != "running":
    st.session_state.analysis_state = "running"
    llm_client = LLMClient()
    try:
        query = asyncio.run(parse_intent(user_input, llm_client))
        st.session_state.current_query = query
        st.session_state.stage_status["stage1"] = "done"

        bundle = asyncio.run(fetch_all_data(query))
        st.session_state.market_data = bundle
        st.session_state.stage_status["stage2"] = "done"

        metrics = compute_metrics(bundle)
        st.session_state.metrics = metrics
        st.session_state.stage_status["stage3"] = "done"

        report = asyncio.run(generate_analysis(metrics, bundle, llm_client))
        st.session_state.report = report
        st.session_state.stage_status["stage4"] = "done"

        paths = asyncio.run(export_report(report, metrics))
        st.session_state.download_paths = paths
        st.session_state.stage_status["stage5"] = "done"
        st.session_state.analysis_state = "done"

    except Exception as e:
        st.session_state.error_messages.append(str(e))
        st.session_state.analysis_state = "error"
```

---

## 5. 交互流程

```
用户输入查询 → 点击[开始分析]
  → 按钮禁用，进度条出现
  → 阶段一完成 → 侧边栏 ✅
  → 阶段二完成 → 显示数据来源标签
  → 阶段三完成 → 侧边栏 ✅
  → 阶段四完成 → 侧边栏 ✅
  → 阶段五完成 → 侧边栏 ✅
  → 结果区显示，下载按钮激活
```
