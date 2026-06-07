# 02 — 数据模型定义

所有模型使用 **Pydantic v2**，确保序列化/反序列化和类型安全。

---

## 1. 结构化查询 (`src/models/query.py`)

```python
from pydantic import BaseModel, Field

class SearchTerm(BaseModel):
    """多语言搜索词"""
    language: str           # e.g. "en", "de", "ja"
    term: str               # e.g. "kids toys", "spielzeug"
    country_code: str       # e.g. "US", "DE", "JP"

class StructuredQuery(BaseModel):
    """阶段一输出：结构化查询参数"""
    category: str = Field(description="品类名称，如 '儿童玩具'")
    category_en: str = Field(description="品类英文翻译")
    regions: list[str] = Field(description="目标区域列表，如 ['北美', '西欧']")
    country_codes: list[str] = Field(description="ISO 国家代码，如 ['US','DE','JP']")
    search_terms: list[SearchTerm] = Field(description="多语言搜索词列表")
    category_type: str = Field(
        default="general",
        description="品类属性: 'fMCG' | 'durable' | 'general'"
    )
    raw_input: str = Field(description="用户原始输入")
```

### 区域 → 国家代码映射表

`src/utils/country_mapping.py` 中维护：

```python
REGION_TO_COUNTRIES: dict[str, list[str]] = {
    "全球": ["US", "DE", "GB", "JP", "CN", "IN", "BR", "ID",
             "FR", "IT", "ES", "CA", "AU", "KR", "MX", "TR", "SA", "AE"],
    "北美": ["US", "CA", "MX"],
    "西欧": ["DE", "GB", "FR", "IT", "ES", "NL", "BE", "SE"],
    "东亚": ["JP", "KR", "CN"],
    "东南亚": ["ID", "TH", "VN", "PH", "MY", "SG"],
    "中东": ["SA", "AE", "QA", "KW", "OM"],
    "南美": ["BR", "AR", "CL", "CO", "PE"],
    "南亚": ["IN", "PK", "BD"],
    "大洋洲": ["AU", "NZ"],
    "非洲": ["ZA", "NG", "KE", "EG"],
}

COUNTRY_NAMES: dict[str, str] = {
    "US": "美国", "DE": "德国", "GB": "英国", "JP": "日本",
    "CN": "中国", "IN": "印度", "BR": "巴西", "ID": "印尼",
    # ... 其余各国
}
```

---

## 2. 市场数据记录 (`src/models/market_data.py`)

```python
from pydantic import BaseModel
from datetime import datetime

class MacroTrendPoint(BaseModel):
    """单个宏观趋势数据点（流A）"""
    country_code: str
    keyword: str
    date: datetime
    interest_value: int             # Google Trends 0-100

class MicroCompetitionRecord(BaseModel):
    """单条微观竞争数据（流B）"""
    country_code: str
    asin: str                       # 商品 ID（亚马逊 ASIN 或速卖通 productId）
    title: str
    price: float
    review_count: int
    rating: float                   # 0-5
    seller_id: str
    category_path: str

class QualitativeInsight(BaseModel):
    """单条定性洞察（流C）"""
    country_code: str
    source: str                     # 'reddit' | 'rag' | 'news'
    content: str                    # 原始文本摘要
    signals: list[str]              # 提取的关键信号词
    sentiment: str                  # 'positive' | 'neutral' | 'negative'
    relevance_score: float          # 与品类相关度 0-1

class MarketDataBundle(BaseModel):
    """阶段二聚合输出"""
    query: 'StructuredQuery'
    macro_trends: list[MacroTrendPoint]
    micro_competition: list[MicroCompetitionRecord]
    qualitative_insights: list[QualitativeInsight]
    fetch_metadata: dict            # {"stream_a": "primary", "stream_b": "fallback_csv", ...}
```

---

## 3. 计算指标 (`src/models/metrics.py`)

```python
from pydantic import BaseModel, Field

class CountryMetrics(BaseModel):
    """单个国家/区域的三维指标"""
    country_code: str
    country_name: str
    saturation_score: float = Field(ge=0, le=100, description="需求饱和度，越高越不饱和")
    competition_score: float = Field(ge=0, le=100, description="竞争程度，越高越激烈")
    ltv_score: float = Field(ge=0, le=100, description="客户生命周期，越高越长")
    composite_score: float = Field(ge=0, le=100, description="综合潜力")
    data_quality: str = Field(default="full", description="数据质量: full|partial|estimated")

class MetricsResult(BaseModel):
    """阶段三输出"""
    query_category: str
    countries: list[CountryMetrics]   # 按 composite_score 降序
    calculation_metadata: dict        # 归一化参数，供报告引用
```

### 综合潜力得分公式

```
composite_score = saturation_score × 0.45
                + (100 - competition_score) × 0.35
                + ltv_score × 0.20
```

权重说明：
- 饱和度权重最高（0.45）：供不应求的市场是首选
- 竞争度次之（0.35）：竞争低 = 潜力高，故取反
- LTV 权重较低（0.20）：辅助维度，修正最终排名

---

## 4. 报告结构 (`src/models/report.py`)

```python
from pydantic import BaseModel
from datetime import datetime

class CountryAnalysis(BaseModel):
    """各国详细分析"""
    country_code: str
    country_name: str
    metrics: 'CountryMetrics'
    llm_analysis: str               # LLM 生成的交叉分析段落
    radar_chart_path: str           # 雷达图 PNG 路径
    recommendations: list[str]      # LLM 给出的建议

class Report(BaseModel):
    """阶段四输出：完整报告"""
    title: str
    generated_at: datetime
    summary: str                    # LLM 总摘要
    country_analyses: list[CountryAnalysis]
    ranking_chart_path: str         # 排名条形图路径
    top_picks: list[str]            # 优先进入区域
```

---

## 5. 用户上传 CSV 格式规范

用户可在 UI 上传 CSV（卖家精灵/鸥鹭导出）。系统接受的标准列名（不区分大小写）：

```
ASIN | Title | Price | Reviews | Rating | Category | Seller | Country
```

上传后自动映射为 `MicroCompetitionRecord` 标准格式。
