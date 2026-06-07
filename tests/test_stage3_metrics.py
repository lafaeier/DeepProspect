"""阶段三单元测试：数据清洗、指标计算、归一化、排名。"""
import pytest
import numpy as np
from datetime import datetime
from src.models.query import StructuredQuery, SearchTerm
from src.models.market_data import (
    MarketDataBundle, MacroTrendPoint, MicroCompetitionRecord, QualitativeInsight,
)
from src.pipeline.stage3_metrics import compute_metrics, _clean_records
from src.utils.normalization import min_max_normalize, invert_score
from src.utils.outlier import clean_price_outliers, iqr_outlier_mask
from src.utils.metrics_calc import compute_saturation, compute_competition, compute_ltv


# ============ 归一化 ============

class TestNormalization:
    def test_basic_normalize(self):
        result = min_max_normalize([10.0, 20.0, 30.0, 40.0, 50.0])
        assert result == [0.0, 25.0, 50.0, 75.0, 100.0]

    def test_all_same_values(self):
        result = min_max_normalize([30.0, 30.0, 30.0])
        assert result == [50.0, 50.0, 50.0]

    def test_single_value(self):
        result = min_max_normalize([42.0])
        assert result == [50.0]

    def test_empty_list(self):
        result = min_max_normalize([])
        assert result == []

    def test_invert_score(self):
        assert invert_score(0.0) == 100.0
        assert invert_score(100.0) == 0.0
        assert invert_score(60.0) == 40.0


# ============ 异常值处理 ============

class TestOutlier:
    def test_iqr_mask_keeps_normal(self):
        data = np.array([10.0, 11.0, 12.0, 13.0, 14.0])
        mask = iqr_outlier_mask(data)
        assert mask.all()

    def test_iqr_mask_flags_extreme(self):
        data = np.array([1.0, 10.0, 11.0, 12.0, 100.0])
        mask = iqr_outlier_mask(data)
        assert not mask[0]
        assert not mask[4]
        assert mask[1:4].all()

    def test_clean_price_outliers_clips(self):
        prices = np.array([1.0, 10.0, 11.0, 12.0, 1000.0])
        cleaned = clean_price_outliers(prices)
        assert cleaned[4] < 1000.0
        assert cleaned[0] >= 1.0


# ============ 指标计算函数 ============

class TestMetricsCalc:
    def test_saturation_basic(self):
        macro = [
            MacroTrendPoint(country_code="US", keyword="test", date=datetime(2024, 1, 1), interest_value=50),
            MacroTrendPoint(country_code="US", keyword="test", date=datetime(2024, 2, 1), interest_value=60),
        ]
        micro = [
            MicroCompetitionRecord(country_code="US", asin="A1", title="T", price=10.0, review_count=10, rating=4.0, seller_id="S", category_path="X"),
            MicroCompetitionRecord(country_code="US", asin="A2", title="T", price=20.0, review_count=20, rating=4.5, seller_id="S", category_path="X"),
            MicroCompetitionRecord(country_code="US", asin="A3", title="T", price=30.0, review_count=30, rating=5.0, seller_id="S", category_path="X"),
        ]
        score = compute_saturation(macro, micro, "US")
        # 3 products / 55 avg interest ≈ 0.0545
        assert score > 0

    def test_saturation_no_data(self):
        score = compute_saturation([], [], "US")
        assert score == 0.0

    def test_competition_basic(self):
        micro = [
            MicroCompetitionRecord(country_code="US", asin="A1", title="T", price=10.0, review_count=1000, rating=4.5, seller_id="S1", category_path="X"),
            MicroCompetitionRecord(country_code="US", asin="A2", title="T", price=12.0, review_count=500, rating=4.0, seller_id="S2", category_path="X"),
            MicroCompetitionRecord(country_code="US", asin="A3", title="T", price=15.0, review_count=200, rating=3.5, seller_id="S3", category_path="X"),
        ]
        score = compute_competition(micro, "US")
        # CR10 = 1000/1700 ≈ 0.588, price_dispersion = std/mean = ~2.06/12.33 ≈ 0.167
        # score = 0.588*0.6 + 0.167*0.4 ≈ 0.353 + 0.067 ≈ 0.42
        assert 0.3 < score < 0.6

    def test_competition_empty(self):
        assert compute_competition([], "US") == 0.0

    def test_ltv_fmcg_base(self):
        score = compute_ltv([], "fMCG", "US")
        assert score == 80.0

    def test_ltv_durable_base(self):
        score = compute_ltv([], "durable", "US")
        assert score == 30.0

    def test_ltv_general_base(self):
        score = compute_ltv([], "general", "US")
        assert score == 55.0

    def test_ltv_with_repurchase_signals(self):
        insights = [
            QualitativeInsight(country_code="US", source="reddit", content="Customers repurchase and subscribe monthly", signals=["repurchase", "subscribe"], sentiment="positive", relevance_score=0.9),
        ]
        score = compute_ltv(insights, "general", "US")
        # base 55 + 2 signals * 5 = 65
        assert score == 65.0

    def test_ltv_capped_at_100(self):
        insights = [
            QualitativeInsight(country_code="US", source="reddit",
                content="repurchase subscribe repeat buy restock refill recurring reorder loyalty 复购 订阅 回购 再次购买 回头客 复购率 囤货 常备 刚需 消耗品",
                signals=["repurchase"] * 20, sentiment="positive", relevance_score=0.9),
        ]
        score = compute_ltv(insights, "fMCG", "US")
        assert score == 100.0


# ============ 阶段三集成 ============

def _make_test_bundle() -> MarketDataBundle:
    """构造一个最小 MarketDataBundle 供集成测试。"""
    query = StructuredQuery(
        category="儿童玩具", category_en="kids toys",
        regions=["东南亚"], country_codes=["ID", "TH", "VN"],
        search_terms=[], category_type="general",
        raw_input="test",
    )
    macro = [
        MacroTrendPoint(country_code="ID", keyword="kids toys", date=datetime(2024, 1, 1), interest_value=80),
        MacroTrendPoint(country_code="ID", keyword="kids toys", date=datetime(2024, 2, 1), interest_value=85),
        MacroTrendPoint(country_code="TH", keyword="kids toys", date=datetime(2024, 1, 1), interest_value=50),
        MacroTrendPoint(country_code="TH", keyword="kids toys", date=datetime(2024, 2, 1), interest_value=45),
        MacroTrendPoint(country_code="VN", keyword="kids toys", date=datetime(2024, 1, 1), interest_value=70),
    ]
    micro = [
        MicroCompetitionRecord(country_code="ID", asin=f"A{i}", title=f"Kids Toy {i}",
            price=10.0 + i * 5, review_count=1000 - i * 100, rating=4.0, seller_id="S1", category_path="Toys")
        for i in range(1, 21)
    ] + [
        MicroCompetitionRecord(country_code="TH", asin=f"B{i}", title=f"Toy {i}",
            price=8.0 + i * 3, review_count=300, rating=3.5, seller_id="S2", category_path="Toys")
        for i in range(1, 11)
    ] + [
        MicroCompetitionRecord(country_code="VN", asin=f"C{i}", title=f"Do choi {i}",
            price=7.0 + i * 2, review_count=500, rating=4.2, seller_id="S3", category_path="Toys")
        for i in range(1, 16)
    ]
    qual = [
        QualitativeInsight(country_code="ID", source="reddit", content="Indonesian parents repurchase educational toys", signals=["repurchase"], sentiment="positive", relevance_score=0.9),
        QualitativeInsight(country_code="TH", source="rag", content="Thailand toy market maturing", signals=[], sentiment="neutral", relevance_score=0.5),
    ]
    return MarketDataBundle(query=query, macro_trends=macro, micro_competition=micro, qualitative_insights=qual, fetch_metadata={})


class TestStage3Integration:
    def test_compute_metrics_returns_correct_structure(self):
        bundle = _make_test_bundle()
        result = compute_metrics(bundle)

        assert result.query_category == "儿童玩具"
        assert len(result.countries) == 3

        # 验证分数在 [0, 100]
        for c in result.countries:
            assert 0 <= c.saturation_score <= 100
            assert 0 <= c.competition_score <= 100
            assert 0 <= c.ltv_score <= 100
            assert 0 <= c.composite_score <= 100

        # 验证降序排列
        scores = [c.composite_score for c in result.countries]
        assert scores == sorted(scores, reverse=True)

        # ID 应该排第一（搜索热度高、复购信号强、商品最多 → 数据充分）
        assert result.countries[0].country_code == "ID"

    def test_metrics_on_empty_data(self):
        """空数据不崩溃。"""
        query = StructuredQuery(
            category="test", category_en="test", regions=["全球"],
            country_codes=["US"], search_terms=[], category_type="general",
            raw_input="test",
        )
        bundle = MarketDataBundle(query=query, macro_trends=[], micro_competition=[], qualitative_insights=[], fetch_metadata={})
        result = compute_metrics(bundle)
        assert len(result.countries) == 1
        # 空数据应得到中性分数
        c = result.countries[0]
        assert 40 <= c.composite_score <= 60

    def test_keyword_filter_excludes_pet_toys(self):
        """搜索'玩具'时，'宠物玩具'应被过滤。"""
        query = StructuredQuery(
            category="玩具", category_en="toys", regions=["全球"],
            country_codes=["US"], search_terms=[], category_type="general",
            raw_input="test",
        )
        micro = [
            MicroCompetitionRecord(country_code="US", asin="A1", title="Kids Building Blocks", price=10.0, review_count=100, rating=4.0, seller_id="S", category_path="Toys"),
            MicroCompetitionRecord(country_code="US", asin="A2", title="Dog Toy Ball for Pets", price=5.0, review_count=50, rating=3.5, seller_id="S", category_path="Pet"),
            MicroCompetitionRecord(country_code="US", asin="A3", title="Cat Toy Mouse", price=3.0, review_count=30, rating=4.0, seller_id="S", category_path="Pet"),
        ]
        bundle = MarketDataBundle(query=query, macro_trends=[], micro_competition=micro, qualitative_insights=[], fetch_metadata={})
        cleaned = _clean_records(bundle)
        # 宠物玩具应被过滤
        titles = [r.title for r in cleaned]
        assert "Dog Toy Ball for Pets" not in titles
        assert "Cat Toy Mouse" not in titles
        assert "Kids Building Blocks" in titles
