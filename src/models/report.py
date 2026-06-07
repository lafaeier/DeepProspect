"""阶段四/五输出：报告结构。"""
from datetime import datetime
from pydantic import BaseModel


class CountryAnalysis(BaseModel):
    """单个国家的 LLM 分析段落与可视化路径。"""
    country_code: str
    country_name: str
    metrics: 'CountryMetrics'
    llm_analysis: str
    radar_chart_path: str
    recommendations: list[str]


class Report(BaseModel):
    """阶段四输出的完整分析报告。"""
    title: str
    generated_at: datetime
    summary: str
    country_analyses: list[CountryAnalysis]
    ranking_chart_path: str
    top_picks: list[str]


from src.models.metrics import CountryMetrics  # noqa: E402
CountryAnalysis.model_rebuild()
