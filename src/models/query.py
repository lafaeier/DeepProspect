"""阶段一输出：结构化查询参数。"""
from pydantic import BaseModel, Field


class SearchTerm(BaseModel):
    """单条多语言搜索词，供阶段二各数据流使用。"""
    language: str               # e.g. "en", "de", "ja"
    term: str                   # e.g. "kids toys", "spielzeug"
    country_code: str           # e.g. "US", "DE", "JP"


class StructuredQuery(BaseModel):
    """阶段一解析用户输入后输出的结构化查询。"""
    category: str = Field(description="品类名称，如 '儿童玩具'")
    category_en: str = Field(description="品类英文翻译，如 'kids toys'")
    regions: list[str] = Field(description="目标区域列表，如 ['北美', '西欧']")
    country_codes: list[str] = Field(description="ISO 国家代码，如 ['US','DE','JP']")
    search_terms: list[SearchTerm] = Field(description="多语言搜索词列表")
    category_type: str = Field(
        default="general",
        description="品类属性 — fMCG: 快消品 | durable: 耐用品 | general: 通用"
    )
    raw_input: str = Field(description="用户原始输入文本")
