"""阶段一 LLM Function Calling 的 JSON Schema 定义。"""

EXTRACT_QUERY_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {
            "type": "string",
            "description": "品类中文名称，如 '儿童玩具'、'手机壳'、'瑜伽服'"
        },
        "category_en": {
            "type": "string",
            "description": "品类英文翻译，简洁准确，如 'kids toys'、'phone case'、'yoga wear'"
        },
        "regions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "目标区域列表，从以下选项中选择：全球、北美、西欧、东亚、东南亚、中东、南美、南亚、大洋洲、非洲"
        },
        "category_type": {
            "type": "string",
            "enum": ["fMCG", "durable", "general"],
            "description": "品类属性分类 — fMCG: 快消品（高频消耗，复购<3月）| durable: 耐用品（低频，使用>1年）| general: 通用品类"
        }
    },
    "required": ["category", "category_en", "regions", "category_type"]
}

TRANSLATE_TERMS_SCHEMA = {
    "type": "object",
    "properties": {
        "translations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "language": {"type": "string", "description": "ISO 语言代码，如 en, de, ja"},
                    "term": {"type": "string", "description": "翻译后的电商搜索词"},
                    "country_code": {"type": "string", "description": "目标国家代码"}
                },
                "required": ["language", "term", "country_code"]
            }
        }
    },
    "required": ["translations"]
}

COUNTRY_ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "analysis": {
            "type": "string",
            "description": "200-400 字的交叉分析段落"
        },
        "recommendations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "1-3 条具体可操作建议"
        },
        "data_confidence": {
            "type": "string",
            "enum": ["high", "medium", "low"],
            "description": "基于数据质量的分析置信度"
        }
    },
    "required": ["analysis", "recommendations", "data_confidence"]
}
