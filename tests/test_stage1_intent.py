"""阶段一单元测试：意图解析、区域映射、降级逻辑。"""
import pytest
from unittest.mock import AsyncMock, patch
from src.pipeline.stage1_intent import (
    parse_intent, _extract_via_regex, _make_fallback_terms,
)
from src.utils.country_mapping import resolve_regions, get_country_name, get_language_for_country


class TestRegionMapping:
    def test_global_resolves_to_all_regions(self):
        codes = resolve_regions(["全球"])
        assert "US" in codes
        assert "DE" in codes
        assert "JP" in codes
        assert "BR" in codes
        assert len(codes) >= 15

    def test_southeast_asia_resolves_correctly(self):
        codes = resolve_regions(["东南亚"])
        assert codes == ["ID", "MY", "PH", "SG", "TH", "VN"]

    def test_multiple_regions_deduplicate(self):
        codes = resolve_regions(["北美", "北美", "西欧"])
        assert "US" in codes
        assert "DE" in codes
        # 不应有重复
        assert len(codes) == len(set(codes))

    def test_unknown_region_as_country_code(self):
        codes = resolve_regions(["XYZ"])
        assert codes == ["XYZ"]

    def test_get_country_name(self):
        assert get_country_name("US") == "美国"
        assert get_country_name("JP") == "日本"
        assert get_country_name("XX") == "XX"

    def test_get_language_for_country(self):
        assert get_language_for_country("US") == "en"
        assert get_language_for_country("DE") == "de"
        assert get_language_for_country("JP") == "ja"
        assert get_language_for_country("CN") == "zh"


class TestRegexFallback:
    def test_extracts_global_default(self):
        result = _extract_via_regex("分析玩具的市场")
        assert "全球" in result["regions"]
        assert result["category_type"] == "general"

    def test_extracts_known_region(self):
        result = _extract_via_regex("分析手机壳在东南亚的情况")
        assert "东南亚" in result["regions"]

    def test_extracts_category_roughly(self):
        result = _extract_via_regex("分析儿童玩具在北美市场")
        assert len(result["category"]) > 0


class TestFallbackTerms:
    def test_makes_english_fallback(self):
        terms = _make_fallback_terms("kids toys", ["US", "DE", "JP"])
        assert len(terms) == 3
        assert all(t.language == "en" for t in terms)
        assert all(t.term == "kids toys" for t in terms)


class TestParseIntent:
    @pytest.mark.asyncio
    async def test_parse_with_mock_llm(self):
        """模拟 LLM 返回正确结果。"""
        mock_llm_response = {
            "category": "儿童玩具",
            "category_en": "kids toys",
            "regions": ["东南亚"],
            "category_type": "general",
        }
        with patch("src.pipeline.stage1_intent.get_llm_client") as mock_client:
            mock_client.return_value.chat_json = AsyncMock(
                side_effect=[
                    mock_llm_response,
                    {"translations": [
                        {"language": "en", "term": "kids toys", "country_code": "ID"},
                        {"language": "th", "term": "ของเล่นเด็ก", "country_code": "TH"},
                        {"language": "vi", "term": "đồ chơi trẻ em", "country_code": "VN"},
                        {"language": "en", "term": "kids toys", "country_code": "PH"},
                        {"language": "en", "term": "kids toys", "country_code": "MY"},
                        {"language": "en", "term": "kids toys", "country_code": "SG"},
                    ]},
                ]
            )
            result = await parse_intent("分析儿童玩具在东南亚的市场")

            assert result.category == "儿童玩具"
            assert result.category_en == "kids toys"
            assert "东南亚" in result.regions
            assert len(result.country_codes) >= 5
            assert len(result.search_terms) >= 5
            assert result.category_type == "general"
            assert result.raw_input == "分析儿童玩具在东南亚的市场"

    @pytest.mark.asyncio
    async def test_parse_falls_back_on_llm_error(self):
        """LLM 失败时回到正则提取。"""
        with patch("src.pipeline.stage1_intent.get_llm_client") as mock_client:
            mock_client.return_value.chat_json = AsyncMock(
                side_effect=RuntimeError("API unavailable")
            )
            result = await parse_intent("分析儿童玩具在东南亚的市场")

            assert result.category_type == "general"
            assert len(result.country_codes) >= 5  # 东南亚有6国
