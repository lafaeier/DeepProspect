"""区域 → 国家代码映射表，以及国家代码 → 中文名称映射。"""

# 区域名 → ISO 国家代码列表
REGION_TO_COUNTRIES: dict[str, list[str]] = {
    "全球": [
        "US", "DE", "GB", "JP", "CN", "IN", "BR", "ID",
        "FR", "IT", "ES", "CA", "AU", "KR", "MX", "TR", "SA", "AE"
    ],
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

# ISO 国家代码 → 中文名称
COUNTRY_NAMES: dict[str, str] = {
    "US": "美国", "CA": "加拿大", "MX": "墨西哥",
    "DE": "德国", "GB": "英国", "FR": "法国", "IT": "意大利",
    "ES": "西班牙", "NL": "荷兰", "BE": "比利时", "SE": "瑞典",
    "JP": "日本", "KR": "韩国", "CN": "中国",
    "ID": "印尼", "TH": "泰国", "VN": "越南", "PH": "菲律宾",
    "MY": "马来西亚", "SG": "新加坡",
    "IN": "印度", "PK": "巴基斯坦", "BD": "孟加拉国",
    "BR": "巴西", "AR": "阿根廷", "CL": "智利", "CO": "哥伦比亚", "PE": "秘鲁",
    "AU": "澳大利亚", "NZ": "新西兰",
    "SA": "沙特", "AE": "阿联酋", "QA": "卡塔尔", "KW": "科威特", "OM": "阿曼",
    "ZA": "南非", "NG": "尼日利亚", "KE": "肯尼亚", "EG": "埃及",
    "TR": "土耳其",
}

# ISO 国家代码 → 主要语言代码（用于搜索词翻译）
COUNTRY_TO_LANGUAGE: dict[str, str] = {
    "US": "en", "CA": "en", "GB": "en", "AU": "en", "NZ": "en",
    "DE": "de", "AT": "de", "CH": "de",
    "FR": "fr", "BE": "fr",
    "IT": "it",
    "ES": "es", "MX": "es", "AR": "es", "CL": "es", "CO": "es", "PE": "es",
    "NL": "nl",
    "SE": "sv",
    "JP": "ja",
    "KR": "ko",
    "CN": "zh",
    "ID": "id",
    "TH": "th",
    "VN": "vi",
    "PH": "en",
    "MY": "ms",
    "SG": "en",
    "IN": "en",
    "PK": "en",
    "BD": "en",
    "BR": "pt",
    "SA": "ar", "AE": "ar", "QA": "ar", "KW": "ar", "OM": "ar",
    "ZA": "en",
    "NG": "en",
    "KE": "en",
    "EG": "ar",
    "TR": "tr",
}

# 英文区域名 → 中文区域名/国家代码（用于用户输入模糊匹配）
REGION_ALIASES: dict[str, str] = {
    "north america": "北美",
    "europe": "西欧",
    "east asia": "东亚",
    "southeast asia": "东南亚",
    "middle east": "中东",
    "south america": "南美",
    "south asia": "南亚",
    "oceania": "大洋洲",
    "africa": "非洲",
    "global": "全球",
    "worldwide": "全球",
}


def resolve_regions(region_names: list[str]) -> list[str]:
    """将区域名列表解析为国家代码列表（去重）。"""
    codes: set[str] = set()
    for name in region_names:
        # 先尝试精确匹配映射表
        if name in REGION_TO_COUNTRIES:
            codes.update(REGION_TO_COUNTRIES[name])
            continue
        # 尝试英文别名匹配
        alias = REGION_ALIASES.get(name.lower().strip(), "")
        if alias in REGION_TO_COUNTRIES:
            codes.update(REGION_TO_COUNTRIES[alias])
            continue
        # 尝试直接当作国家代码
        if name.upper() in COUNTRY_NAMES:
            codes.add(name.upper())
    return sorted(codes)


def get_country_name(code: str) -> str:
    """ISO 代码 → 中文名称，未知代码返回自身。"""
    return COUNTRY_NAMES.get(code.upper(), code)


def get_language_for_country(code: str) -> str:
    """ISO 国家代码 → 主要语言代码。"""
    return COUNTRY_TO_LANGUAGE.get(code.upper(), "en")
