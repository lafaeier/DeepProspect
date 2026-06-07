"""阶段一：意图解析 — 用户自然语言 → StructuredQuery。"""
import json
import re
import logging
from src.llm.client import get_llm_client
from src.llm.prompts import INTENT_SYSTEM_PROMPT, INTENT_USER_TEMPLATE, TRANSLATION_SYSTEM_PROMPT
from src.llm.function_calling import EXTRACT_QUERY_SCHEMA, TRANSLATE_TERMS_SCHEMA
from src.models.query import StructuredQuery, SearchTerm
from src.utils.country_mapping import resolve_regions, get_language_for_country

logger = logging.getLogger(__name__)


async def parse_intent(user_input: str) -> StructuredQuery:
    """
    解析用户自然语言输入，返回结构化查询参数。

    步骤：
    1. LLM Function Calling 提取品类、区域、品类属性
    2. 查表将区域映射为国家代码列表
    3. LLM 翻译品类为多语言搜索词
    4. 封装 StructuredQuery
    """
    llm = get_llm_client()

    try:
        extracted = await _extract_via_llm(llm, user_input)
    except Exception as e:
        logger.warning("LLM intent extraction failed, falling back to regex: %s", e)
        extracted = _extract_via_regex(user_input)

    region_names = extracted.get("regions", ["全球"])
    country_codes = resolve_regions(region_names)
    if not country_codes:
        country_codes = ["US"]  # 兜底

    category_en = extracted.get("category_en", "")
    if category_en and country_codes:
        try:
            search_terms = await _translate_terms(llm, category_en, country_codes)
        except Exception as e:
            logger.warning("LLM translation failed, using English only: %s", e)
            search_terms = _make_fallback_terms(category_en, country_codes)
    else:
        search_terms = []

    return StructuredQuery(
        category=extracted.get("category", user_input),
        category_en=category_en or user_input,
        regions=region_names,
        country_codes=country_codes,
        search_terms=search_terms,
        category_type=extracted.get("category_type", "general"),
        raw_input=user_input,
    )


async def _extract_via_llm(llm, user_input: str) -> dict:
    """通过 LLM Function Calling 提取查询参数。"""
    message = INTENT_USER_TEMPLATE.format(user_input=user_input)
    result = await llm.chat_json(
        system_prompt=INTENT_SYSTEM_PROMPT,
        user_message=message,
        json_schema=EXTRACT_QUERY_SCHEMA,
    )
    return result


async def _translate_terms(llm, category_en: str, country_codes: list[str]) -> list[SearchTerm]:
    """将品类英文翻译为各目标国的本地语言搜索词。"""
    languages = {get_language_for_country(c) for c in country_codes}
    user_msg = (
        f"将品类关键词 '{category_en}' 翻译为以下语言的电商搜索词。\n"
        f"目标语言代码：{json.dumps(sorted(languages))}\n"
        "返回 JSON 对象。"
    )
    result = await llm.chat_json(
        system_prompt=TRANSLATION_SYSTEM_PROMPT,
        user_message=user_msg,
        json_schema=TRANSLATE_TERMS_SCHEMA,
    )

    translations = result.get("translations", [])
    terms: list[SearchTerm] = []
    for t in translations:
        lang = t.get("language", "en")
        term = t.get("term", category_en)
        # 找出目标语言对应的国家代码
        matched_countries = [
            c for c in country_codes
            if get_language_for_country(c) == lang
        ]
        for cc in matched_countries:
            terms.append(SearchTerm(language=lang, term=term, country_code=cc))
    return terms


def _make_fallback_terms(category_en: str, country_codes: list[str]) -> list[SearchTerm]:
    """LLM 不可用时，仅用英文搜索词覆盖所有国家。"""
    return [
        SearchTerm(language="en", term=category_en, country_code=c)
        for c in country_codes
    ]


def _extract_via_regex(user_input: str) -> dict:
    """
    LLM 不可用时的正则回退。
    支持常见的区域关键词匹配。
    """
    region_keywords = {
        "全球": ["全球", "全世界", "世界", "global", "worldwide"],
        "北美": ["北美", "美国", "加拿大", "north america"],
        "西欧": ["西欧", "欧洲", "europe", "德国", "英国", "法国", "意大利"],
        "东亚": ["东亚", "日本", "韩国", "east asia"],
        "东南亚": ["东南亚", "印尼", "泰国", "越南", "菲律宾", "southeast asia"],
        "南美": ["南美", "巴西", "阿根廷", "south america"],
        "中东": ["中东", "沙特", "阿联酋", "middle east"],
        "南亚": ["南亚", "印度", "south asia"],
        "大洋洲": ["大洋洲", "澳大利亚", "oceania"],
        "非洲": ["非洲", "africa"],
    }

    regions: list[str] = []
    for region, keywords in region_keywords.items():
        for kw in keywords:
            if kw.lower() in user_input.lower():
                regions.append(region)
                break

    if not regions:
        regions = ["全球"]

    # 简单品类提取：取"分析...在"之间的内容，或去掉区域词
    category = user_input
    for kw_list in region_keywords.values():
        for kw in kw_list:
            category = re.sub(kw, "", category, flags=re.IGNORECASE)
    category = re.sub(r"分析|的市场|市场|潜力|竞争|在|的", "", category).strip()

    return {
        "category": category or user_input,
        "category_en": category,
        "regions": regions,
        "category_type": "general",
    }
