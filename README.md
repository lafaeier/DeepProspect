# DeepProspect — 市场潜力分析智能体

基于 LLM 的跨境电商市场潜力分析工具，自动抓取多源公开数据，评估全球区域市场潜力，生成销售区域布局优先级分析报告。

## 核心功能

- **意图解析** — 自然语言输入品类与目标区域，LLM 自动提取实体、映射国家代码、翻译多语言搜索词
- **多源数据获取** — 三流并行抓取：宏观需求（Google Trends/Serper）、微观竞争（速卖通/Serper 商品搜索）、定性洞察（Reddit + RAG 本地知识库）
- **指标计算** — 需求饱和度、竞争程度、客户生命周期价值，纯 Python 计算，LLM 不参与数学
- **AI 交叉分析** — 结构化评分结合 LLM 推理，生成竞争格局与趋势洞察（禁止编造数据）
- **报告导出** — Pyecharts 图表 + Word 文档 + PDF 报告，一键下载

## 技术栈

| 分类 | 选型 |
|------|------|
| 前端 UI | Streamlit |
| 大模型 | DeepSeek (deepseek-chat) |
| 数据处理 | Pandas, NumPy, SciPy |
| 数据获取 | pytrends, aiohttp, PRAW, Serper API, NewsAPI |
| 向量库 (RAG) | ChromaDB + fastembed |
| 图表 | Pyecharts + Matplotlib |
| 文档生成 | python-docx + docx2pdf |
| 部署 | Docker / Docker Compose |

## 流水线架构

```
用户输入 → [阶段一] 意图解析 → [阶段二] 多源数据获取 → [阶段三] 指标计算 → [阶段四] LLM交叉分析 → [阶段五] 报告导出
```

每一阶段具备三级降级容错：主选 API → 备选 API → 本地离线数据。

## 快速开始

### 环境要求

- Python 3.11+
- Docker（可选）

### 本地运行

```bash
# 1. 克隆仓库
git clone https://github.com/lafaeier/DeepProspect.git
cd DeepProspect

# 2. 创建虚拟环境
python -m venv .venv
source .venv/bin/activate   # Linux / macOS
# .venv\Scripts\activate    # Windows

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 API Key（DeepSeek 必填，其余可选，未配置时自动降级到本地离线数据）

# 5. （可选）构建离线知识库
python scripts/index_documents.py

# 6. 启动应用
streamlit run app.py
```

浏览器打开 http://localhost:8501，输入品类与目标区域即可开始分析。

### Docker 部署

```bash
cp .env.example .env   # 编辑填入 API Key
docker compose up -d   # 访问 http://localhost:8501
```

## 项目结构

```
DeepProspect/
├── app.py                     # Streamlit 入口
├── config.py                  # 全局配置
├── requirements.txt
├── Dockerfile / docker-compose.yml
│
├── src/
│   ├── pipeline/              # 五大流水线阶段
│   │   ├── stage1_intent.py
│   │   ├── stage2_fetch.py / stage2_fetch_stream_*.py
│   │   ├── stage3_metrics.py
│   │   ├── stage4_analysis.py
│   │   └── stage5_export.py
│   ├── models/                # Pydantic 数据模型
│   ├── llm/                   # LLM 调用封装 (DeepSeek)
│   ├── utils/                 # 工具函数 (国家映射、归一化、异常检测)
│   ├── rag/                   # RAG 知识库 (ChromaDB)
│   └── ui/                    # Streamlit UI 组件
│
├── data/
│   ├── static/                # 预置离线兜底数据
│   ├── documents/             # 白皮书 PDF (RAG 索引用)
│   └── output/                # 报告输出目录
│
├── scripts/                   # 辅助脚本 (构建索引、播种缓存)
├── tests/                     # 测试
└── docs/                      # 详细设计文档
```

## 配置说明

| 环境变量 | 必填 | 说明 |
|----------|------|------|
| `DEEPSEEK_API_KEY` | 是 | DeepSeek API Key |
| `LLM_MODEL` | 否 | 模型名称，默认 `deepseek-chat` |
| `LLM_BASE_URL` | 否 | API 地址，默认 DeepSeek 官方 |
| `SERPER_API_KEY` | 否 | Google 搜索 API，未配置自动降级 |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | 否 | Reddit API，未配置自动降级 |
| `NEWSAPI_KEY` | 否 | NewsAPI，未配置自动降级 |
| `COMTRADE_API_KEY` | 否 | UN Comtrade 贸易数据 |

未配置的 API 会自动降级到本地离线数据，保证流水线始终可运行。

## License

MIT
