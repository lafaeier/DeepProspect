"""阶段三输出：各国家/区域的三维指标计算结果。"""
from pydantic import BaseModel, Field


class CountryMetrics(BaseModel):
    """单个国家/区域的三维得分。"""
    country_code: str
    country_name: str
    saturation_score: float = Field(
        ge=0, le=100,
        description="需求饱和度得分 — 越高越不饱和，潜力越大"
    )
    competition_score: float = Field(
        ge=0, le=100,
        description="竞争程度得分 — 越高竞争越激烈，潜力越低"
    )
    ltv_score: float = Field(
        ge=0, le=100,
        description="客户生命周期得分 — 越高复购价值越高"
    )
    composite_score: float = Field(
        ge=0, le=100,
        description="综合潜力得分 = saturation*0.45 + (100-competition)*0.35 + ltv*0.20"
    )
    data_quality: str = Field(
        default="full",
        description="数据质量标记 — full: 全量数据 | partial: 部分降级 | estimated: 估算值"
    )


class MetricsResult(BaseModel):
    """阶段三输出：所有国家三维得分，按综合分降序排列。"""
    query_category: str
    countries: list[CountryMetrics]
    calculation_metadata: dict = {}
