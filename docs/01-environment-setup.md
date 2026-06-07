# 01 — 环境搭建与配置管理

---

## 1. Python 版本

要求 **Python 3.11+**（asyncio.TaskGroup 需要 3.11）。

```bash
python --version  # 应 >= 3.11
```

## 2. 虚拟环境

```bash
cd DeepProspect
python -m venv .venv
source .venv/bin/activate   # Linux/Mac
# .venv\Scripts\activate    # Windows
```

## 3. 依赖清单

### requirements.txt

```
# LLM (DeepSeek, OpenAI 兼容)
openai>=1.30.0
langchain>=0.2.0
langchain-community>=0.2.0

# 数据获取
pytrends>=4.9.2
google-search-results>=2.4.2
aiohttp>=3.9.0
praw>=7.7.0
newsapi-python>=0.2.7
tenacity>=8.2.0

# 数据处理
pandas>=2.2.0
numpy>=1.26.0
scipy>=1.12.0

# 向量库 / RAG
chromadb>=0.5.0
sentence-transformers>=2.7.0
pypdf>=4.0.0

# 图表
pyecharts>=2.0.4
snapshot-selenium>=0.0.4

# 文档生成
python-docx>=1.1.0
docx2pdf>=0.1.8

# UI
streamlit>=1.32.0

# 工具
python-dotenv>=1.0.0
pydantic>=2.6.0
```

### requirements-dev.txt

```
pytest>=8.0.0
pytest-asyncio>=0.23.0
pytest-mock>=3.12.0
black>=24.0.0
ruff>=0.3.0
```

安装：
```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt   # 开发时
```

---

## 4. 环境变量

### .env.example

```bash
# ========== LLM 配置 (DeepSeek) ==========
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com/v1

# ========== 数据源 API ==========
# Serper (Google 搜索)
SERPER_API_KEY=xxxxxxxxxxxxxxxx

# Reddit
REDDIT_CLIENT_ID=xxxxxxxxxxxxxxxx
REDDIT_CLIENT_SECRET=xxxxxxxxxxxxxxxx
REDDIT_USER_AGENT=DeepProspect/1.0

# NewsAPI
NEWSAPI_KEY=xxxxxxxxxxxxxxxx

# ========== 应用配置 ==========
REQUEST_TIMEOUT=30
MAX_CONCURRENT_REQUESTS=10
MAX_RETRIES=3
CHROMA_PERSIST_DIR=./data/chroma_db
OUTPUT_DIR=./data/output
```

复制并填写实际值：
```bash
cp .env.example .env
# 编辑 .env 填入真实的 API Key
```

---

## 5. 配置模块

### config.py

```python
"""全局配置中心。"""
import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

# ---------- LLM (DeepSeek) ----------
LLM_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")

# ---------- API Keys ----------
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "DeepProspect/1.0")
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "")

# ---------- 应用参数 ----------
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "30"))
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "10"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# ---------- 路径 ----------
DATA_DIR = PROJECT_ROOT / "data"
STATIC_DIR = DATA_DIR / "static"
CHROMA_PERSIST_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", str(DATA_DIR / "chroma_db")))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", str(DATA_DIR / "output")))
DOCUMENTS_DIR = DATA_DIR / "documents"

# 确保输出目录存在
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
```

---

## 6. API Key 获取指南

| API | 注册地址 | 免费额度 | 备注 |
|-----|---------|---------|------|
| **DeepSeek** | platform.deepseek.com | 注册赠送额度，极低价 | OpenAI 兼容，国内直接访问 |
| Serper | serper.dev | 2500次/月 | Google 搜索 |
| Reddit | reddit.com/prefs/apps | 免费（60次/分钟） | 创建 "script" 类型应用 |
| NewsAPI | newsapi.org | 100次/天 | 开发者免费版 |
| pytrends | 无需注册 | 免费但限频严格 | 需科学上网，建议预采集缓存 |
| 速卖通 | 开放平台注册 | 免费（有调用频次限制） | 流B主选，反爬较弱 |

> **注意**：已移除 Keepa（$19/月起，费用过高）。流B 微观竞争数据改用速卖通 + Serper + 离线数据集。

---

## 7. 验证安装

```bash
streamlit run app.py
```

应能看到空白的 Streamlit 页面（端口 8501）。
