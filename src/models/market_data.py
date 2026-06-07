"""阶段二输出：市场数据记录。"""
from datetime import datetime
from pydantic import BaseModel


class MacroTrendPoint(BaseModel):
    """单个宏观趋势数据点（流A：pytrends / Serper）。"""
    country_code: str
    keyword: str
    date: datetime
    interest_value: int


class MicroCompetitionRecord(BaseModel):
    """单条微观竞争数据（流B：速卖通 / Serper / 离线CSV）。"""
    country_code: str
    asin: str
    title: str
    price: float
    review_count: int
    rating: float
    seller_id: str
    category_path: str


class QualitativeInsight(BaseModel):
    """单条定性洞察（流C：Reddit / RAG / NewsAPI）。"""
    country_code: str
    source: str
    content: str
    signals: list[str]
    sentiment: str
    relevance_score: float


class MarketDataBundle(BaseModel):
    """阶段二聚合输出：三条并行流的结果汇总。"""
    query: 'StructuredQuery'
    macro_trends: list[MacroTrendPoint]
    micro_competition: list[MicroCompetitionRecord]
    qualitative_insights: list[QualitativeInsight]
    fetch_metadata: dict = {}


from src.models.query import StructuredQuery  # noqa: E402  — 在 MarketDataBundle 定义之后导入以解析前向引用
MarketDataBundle.model_rebuild()

