"""pytest 全局配置和共享 fixtures。"""
import json
import pytest
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_json(filename: str) -> dict:
    with open(FIXTURES_DIR / filename, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def sample_query_dict() -> dict:
    """阶段一输出样本：StructuredQuery 的 JSON 表示。"""
    return _load_json("sample_query.json")


@pytest.fixture
def sample_market_data_dict() -> dict:
    """阶段二输出样本：MarketDataBundle 的 JSON 表示。"""
    return _load_json("sample_market_data.json")


@pytest.fixture
def sample_metrics_dict() -> dict:
    """阶段三输出样本：MetricsResult 的 JSON 表示。"""
    return _load_json("sample_metrics.json")


@pytest.fixture
def sample_llm_response_dict() -> dict:
    """模拟 LLM 分析输出的 JSON。"""
    return _load_json("sample_llm_response.json")


@pytest.fixture
def sample_report_dict() -> dict:
    """阶段四输出样本：Report 的 JSON 表示。"""
    return _load_json("sample_report.json")
