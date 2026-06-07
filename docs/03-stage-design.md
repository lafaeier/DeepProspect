# 03 — 各阶段模块详细设计

---

## 1. 阶段一：意图解析 (`src/pipeline/stage1_intent.py`)

### 入口函数

```python
async def parse_intent(user_input: str, llm_client: 'LLMClient') -> StructuredQuery:
    """
    步骤:
    1. 调用 LLM（带 Function Calling）提取品类和区域
    2. 将区域映射为国家代码列表（查表 + LLM 辅助）
    3. 将品类翻译为多语言搜索词
    4. 验证并封装为 StructuredQuery
    """
```

### LLM Function Calling Schema

```json
{
  "name": "extract_query_params",
  "description": "从用户输入中提取品类和区域信息",
  "parameters": {
    "type": "object",
    "properties": {
      "category": {"type": "string", "description": "品类中文名"},
      "category_en": {"type": "string", "description": "品类英文翻译"},
      "regions": {"type": "array", "items": {"type": "string"}, "description": "目标区域"},
      "category_type": {"type": "string", "enum": ["fMCG", "durable", "general"]}
    },
    "required": ["category", "category_en", "regions", "category_type"]
  }
}
```

### 降级策略

当 LLM 不可用时，用本地正则 + 关键词匹配做简单的品类和区域提取。

---

## 2. 阶段二：多源数据获取

### 编排函数 (`src/pipeline/stage2_fetch.py`)

```python
async def fetch_all_data(query: StructuredQuery) -> MarketDataBundle:
    """三流并行，各流内部带三级降级。"""
    async with asyncio.TaskGroup() as tg:
        task_a = tg.create_task(fetch_macro_trends(query))
        task_b = tg.create_task(fetch_micro_competition(query))
        task_c = tg.create_task(fetch_qualitative_insights(query))
    return MarketDataBundle(
        query=query,
        macro_trends=task_a.result() or [],
        micro_competition=task_b.result() or [],
        qualitative_insights=task_c.result() or [],
        fetch_metadata={...}
    )
```

TaskGroup 保证：任一子任务异常不会中断其他任务。

### 流A：宏观需求 (`stage2_fetch_stream_a.py`)

三级降级链：
1. `_fetch_via_pytrends(country_codes, keywords)` → 成功返回，异常进入备选
2. `_fetch_via_serper(country_codes, keywords)` → 成功返回，异常进入离线
3. `_load_from_local_cache()` → 读取 `data/static/macro_trends_cache.csv`

### 流B：微观竞争 (`stage2_fetch_stream_b.py`)

三级降级链：
1. `_fetch_via_aliexpress(keywords, country_codes)` → 速卖通开放平台 API（免费）
2. `_fetch_via_serper_shopping(keywords, country_codes)` → Serper 商品搜索
3. `_load_kaggle_dataset()` 或接收 UI 上传的 CSV → 读取 `data/static/kaggle_amazon_dataset.csv`

> **已移除 Keepa**（$19/月起，费用过高）。速卖通作为主选，免费且反爬较弱。

### 流C：定性洞察 (`stage2_fetch_stream_c.py`)

三级降级链：
1. `_fetch_via_reddit(keywords)` + `_retrieve_from_chroma(query)` → Reddit + 本地 RAG
2. `_fetch_via_newsapi(keywords)` + `_retrieve_from_chroma(query)` → NewsAPI + RAG
3. `_retrieve_from_chroma_only(query)` → 纯本地 RAG 检索

---

## 3. 阶段三：指标计算 (`src/pipeline/stage3_metrics.py`)

纯函数，无副作用，无 LLM 调用。

```python
def compute_metrics(bundle: MarketDataBundle) -> MetricsResult:
    """
    步骤:
    1. 数据清洗：clean_outliers() 剔除价格异常值（箱线图法，前后5%）
    2. 关键词过滤：剔除无关商品（如搜索"玩具"排除"宠物玩具"）
    3. 按国家计算三个指标
    4. Min-Max 归一化到 0-100
    5. 加权计算综合分
    6. 按综合分降序排列
    """
```

### 指标计算函数 (`src/utils/metrics_calc.py`)

```python
def compute_saturation(macro_trends, micro_records, country_code) -> float:
    """
    原始值 = 微观商品数 / 宏观搜索热度均值
    归一化后取反：得分越高 → 越不饱和 → 潜力越大
    数据不足时返回 50.0（中性值）
    """
    trend_avg = avg([p.interest_value for p in macro_trends
                     if p.country_code == country_code])
    product_count = len([r for r in micro_records
                         if r.country_code == country_code])
    if trend_avg == 0:
        return 50.0
    return product_count / trend_avg

def compute_competition(micro_records, country_code) -> float:
    """
    CR10 集中度 (0.6) + 价格离散度 (0.4)
    - 集中度 = 前10%商品的评论数 / 总评论数
    - 价格离散度 = 价格标准差 / 均价
    得分越高 → 竞争越激烈
    """
    ...

def compute_ltv(qualitative_insights, category_type, country_code) -> float:
    """
    基础分: fMCG=80, durable=30, general=55
    加分项: 从定性洞察中检测复购信号词
      ('repurchase', 'subscribe', 'repeat buy', 'restock', '订阅', ...)
    每个信号词 +5 分，上限 100
    """
    ...
```

### 归一化

```python
def min_max_normalize(values: list[float]) -> list[float]:
    """Min-Max 归一化到 0-100。若所有值相同，返回全 50。"""
    v_min, v_max = min(values), max(values)
    if v_max == v_min:
        return [50.0] * len(values)
    return [(v - v_min) / (v_max - v_min) * 100 for v in values]
```

---

## 4. 阶段四：LLM交叉分析 (`src/pipeline/stage4_analysis.py`)

```python
async def generate_analysis(
    metrics: MetricsResult,
    bundle: MarketDataBundle,
    llm_client: 'LLMClient'
) -> Report:
    """
    第一步：并行分析每个国家 → List[CountryAnalysis]
    第二步：汇总摘要 → summary
    第三步：提取优先区域 → top_picks
    """
```

### 单国分析 Prompt 模板 (`src/llm/prompts.py`)

```python
COUNTRY_ANALYSIS_PROMPT = """你是一位资深跨境电商市场分析师。
请基于以下数据对{country_name}市场进行分析。

## 数据
- 品类: {category}
- 需求饱和度得分: {saturation_score}/100（越高越不饱和）
- 竞争程度得分: {competition_score}/100（越高竞争越激烈）
- 客户生命周期得分: {ltv_score}/100（越高客户价值越高）
- 宏观搜索热度趋势: {trend_summary}
- 定性洞察信号: {qualitative_signals}

## 要求
1. 交叉分析：不要只看单项分，说明三维得分的关联含义
2. 给出1-3条具体建议
3. 必须仅基于以上数据推理。若某数据缺失，请明确说明。

## 输出格式（严格JSON）
{
  "analysis": "交叉分析段落...",
  "recommendations": ["建议1", "建议2"],
  "data_confidence": "high|medium|low"
}
"""
```

### 汇总 Prompt

输入所有国家的分析结果，让 LLM 生成 300-500 字全局摘要，并推荐 Top 3-5 优先进入区域。

### 防幻觉机制

系统 Prompt 级别约束："你必须且只能基于以下工具返回的数值进行推理。严禁编造数据。若数据缺失，请明确指出。"

### 降级策略

LLM 不可用时，使用预制的分析模板填充数值生成简单文本：
"该国饱和度得分{score}，竞争程度{level}，综合潜力{level}。"

---

## 5. 阶段五：渲染导出 (`src/pipeline/stage5_export.py`)

```python
async def export_report(report: Report, metrics: MetricsResult) -> dict[str, str]:
    """
    返回: {"docx": "path/to/report.docx", "pdf": "path/to/report.pdf"}

    步骤:
    1. Pyecharts 生成各国雷达图 PNG → data/output/charts/{country}_radar.png
    2. Pyecharts 生成综合排名条形图 → data/output/charts/ranking.png
    3. python-docx 组装 Word 文档
    4. docx2pdf 转换为 PDF（需 LibreOffice，Docker 中预装）
    """
```

### 雷达图规格

- 三轴：饱和度、竞争友好度（100-竞争度）、LTV
- 配色：饱和度=#5470C6、竞争友好度=#91CC75、LTV=#FAC858
- 尺寸：600×400px，PNG

### Word 文档结构

1. **封面页**：标题 + 生成时间 + 品类
2. **摘要页**：LLM 总体分析（300-500字）
3. **综合排名表**：表格 + 排名条形图
4. **各国详情（循环）**：国家名 → 雷达图 → LLM分析段落 → 建议列表
5. **附录**：数据来源与置信度说明

---

## 6. LLM 调用封装 (`src/llm/client.py`)

```python
import json
from openai import AsyncOpenAI
import config

class LLMClient:
    """统一的 LLM 调用封装，使用 DeepSeek API（OpenAI 兼容接口）。"""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=config.LLM_API_KEY,
            base_url=config.LLM_BASE_URL,
            timeout=60.0
        )
        self.model = config.LLM_MODEL  # "deepseek-chat"

    async def chat_json(
        self,
        system_prompt: str,
        user_message: str,
        json_schema: dict | None = None
    ) -> dict:
        """发送 chat 请求，返回解析后的 JSON。"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.1,
        }
        if json_schema:
            # 在 system prompt 中追加 JSON 格式约束
            kwargs["messages"][0]["content"] += \
                f"\n\n你必须返回严格符合以下JSON Schema的JSON对象：\n{json.dumps(json_schema, ensure_ascii=False)}"
            kwargs["response_format"] = {"type": "json_object"}

        response = await self.client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content
        return json.loads(content)
```

---

## 7. RAG 知识库 (`src/rag/`)

### ChromaDB Collection

| Collection | 内容 | 嵌入模型 |
|-----------|------|---------|
| `white_papers` | 行业白皮书/研究报告切块 | `all-MiniLM-L6-v2` |
| `market_insights` | Reddit/News 历史摘要缓存 | 同上 |

### 文档摄入流程

```
PDF → pypdf 提取文本 → RecursiveCharacterTextSplitter(chunk_size=500, overlap=50)
    → sentence-transformers 嵌入 → ChromaDB 持久化
```

### 检索接口

```python
def retrieve_insights(query: str, country_code: str, top_k: int = 5) -> list[str]:
    """从 ChromaDB 检索相关文档片段，按 country_code 过滤元数据。"""
```
