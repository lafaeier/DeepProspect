# 06 — 实施路线图与打包交付

---

## 1. 逐日实施计划

### 第1天：项目骨架 + 配置 + 数据模型

- [ ] 创建项目目录结构（按主规划文档 §5 的树形结构）
- [ ] 搭建虚拟环境 + `pip install -r requirements.txt`
- [ ] 实现 `config.py`（环境变量加载）
- [ ] 实现 `.env.example`
- [ ] 实现 `src/models/` 全部 4 个数据模型文件
- [ ] 实现 `src/utils/country_mapping.py`（区域→国家映射表）
- [ ] 实现 `src/llm/client.py`（DeepSeek 基础调用）
- [ ] 实现 `app.py` 最小 Streamlit 骨架（st.title + 空白布局）
- [ ] **验证**：`streamlit run app.py` 能启动，显示空白页面
- [ ] 准备离线数据文件框架

### 第2天：阶段一 + 阶段三（首尾并进，不依赖外部）

- [ ] 实现 `stage1_intent.py`（LLM Function Calling + 映射表查表）
- [ ] 实现 `src/llm/prompts.py`（意图解析 Prompt）
- [ ] 实现 `src/llm/function_calling.py`（Schema 定义）
- [ ] 实现 `stage3_metrics.py`（纯计算，不依赖任何外部 API）
- [ ] 实现 `src/utils/normalization.py`（Min-Max 归一化）
- [ ] 实现 `src/utils/outlier.py`（箱线图法清洗）
- [ ] 单元测试：`test_stage1_intent.py`、`test_stage3_metrics.py`
- [ ] **验证**：输入文本 → 打印 StructuredQuery → 用 fixture 数据打印 MetricsResult

### 第3天：阶段二（最复杂的部分）

- [ ] 实现流A：`stage2_fetch_stream_a.py`（pytrends + Serper + 离线降级）
- [ ] 实现流B：`stage2_fetch_stream_b.py`（速卖通 + Serper + CSV，无 Keepa）
- [ ] 实现流C：`stage2_fetch_stream_c.py`（Reddit + NewsAPI + ChromaDB）
- [ ] 实现 `stage2_fetch.py` 编排（asyncio.TaskGroup）
- [ ] 实现 RAG 模块：`loader.py`、`embedder.py`、`chroma_store.py`、`retriever.py`
- [ ] 实现 `src/utils/retry.py`（tenacity 重试封装）
- [ ] 单元测试：各流降级逻辑
- [ ] **验证**：手动触发，观察三流的数据来源标签是否正确

### 第4天：阶段四 + 阶段五 + UI 完善

- [ ] 实现 `stage4_analysis.py`（单国分析 + 汇总 LLM 调用）
- [ ] 实现 `stage5_export.py`（Pyecharts 图表 + python-docx + docx2pdf）
- [ ] 完善 `app.py`（五阶段进度 + 结果展示 + 下载）
- [ ] 实现 `src/ui/` 全部 5 个组件
- [ ] 集成测试：端到端流水线（使用离线数据）
- [ ] **验证**：完整输入 → 完整输出 + 下载 docx

### 第5天：打磨 + 打包 + 测试

- [ ] UI 美化与交互优化
- [ ] 错误处理检查（所有 try-except 路径审查）
- [ ] 编写 `Dockerfile`
- [ ] 编写 `docker-compose.yml`
- [ ] Docker 环境端到端测试
- [ ] 准备离线数据集（预采集 pytrends + 下载 Kaggle 数据）
- [ ] 编写用户 README（如何配置 .env、如何启动）
- [ ] 准备项目演示视频/截图

---

## 2. Docker 打包（推荐）

### Dockerfile

```dockerfile
FROM python:3.11-slim

# LibreOffice 用于 docx → PDF 转换
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 预下载 sentence-transformers 模型
RUN python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

### docker-compose.yml

```yaml
services:
  app:
    build: .
    ports:
      - "8501:8501"
    env_file:
      - .env
    volumes:
      - ./data:/app/data
```

### 构建与运行

```bash
docker compose build
docker compose up -d
# 访问 http://localhost:8501
```

---

## 3. 关键依赖说明

| 依赖 | 用途 | 备注 |
|------|------|------|
| `pandas`, `numpy`, `scipy` | 数据处理与统计计算 | 纯 Python，无外部依赖 |
| `openai` | LLM 调用（DeepSeek 兼容接口） | 不需要额外的 DeepSeek SDK |
| `pytrends` | Google Trends 数据 | 需科学上网环境 |
| `aiohttp` | 异步 HTTP 请求 | 速卖通、NewsAPI |
| `praw` | Reddit API | 需要注册 Reddit App |
| `chromadb` | 向量库 | 本地运行，无需服务 |
| `sentence-transformers` | 文本嵌入 | 首次运行会下载模型 |
| `pyecharts` | 图表生成 | 纯 Python，生成 HTML/PNG |
| `python-docx` | Word 文档生成 | 纯 Python |
| `docx2pdf` | Word→PDF 转换 | 依赖 LibreOffice |
| `streamlit` | Web UI | 自带开发服务器 |
| `pydantic` | 数据模型验证 | v2，类型安全 |
| `tenacity` | 重试机制 | 指数退避 |
| `python-dotenv` | 环境变量加载 | .env 文件解析 |
