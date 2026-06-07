"""UN Comtrade API 客户端 — 获取国际贸易数据作为市场需求佐证。

注册与密钥获取：
    1. 访问 https://comtradedeveloper.un.org/profile
    2. 注册账号（免费）
    3. 在 Profile 页面获取 Subscription Key
    4. 将密钥写入 .env：COMTRADE_API_KEY=xxxxxxxx

API 参考：
    https://uncomtrade.org/docs/un-comtrade-api/

免费额度：每 IP 每分钟约 100 次请求，具体以注册时显示为准。
"""
import logging
import aiohttp
from typing import Optional

logger = logging.getLogger(__name__)

BASE_URL = "https://comtradeapi.un.org/data/v1/get"

# 品类 → HS 编码映射（取代表性编码）
# 完整 HS 编码参见 https://unstats.un.org/unsd/classifications
CATEGORY_HS_MAP: dict[str, list[str]] = {
    "儿童玩具": ["9503"],          # Toys, puzzles, scale models
    "手机壳": ["4202", "392690"],  # Cases/bags + plastic articles
    "瑜伽服": ["6110", "6211"],    # Knitted/crocheted + woven garments
    "小家电": ["8516", "8509"],    # Electro-thermic + electro-mechanic appliances
    "宠物用品": ["4201", "2309"],  # Saddlery + pet food
    "美妆": ["3304", "3305"],      # Beauty/makeup + hair products
    "运动器材": ["9506"],          # Sports equipment
    "母婴": ["9619", "6111"],      # Diapers + babies' garments
    "厨房用具": ["7323", "3924"],  # Iron/steel + plastic table/kitchenware
    "办公用品": ["8472", "4820"],  # Office machines + paper products
}

# HS 编码搜索关键词表（当品类无精确映射时用关键词搜索）
HS_SEARCH_MAP: dict[str, str] = {
    "玩具": "toys",
    "手机壳": "phone case cover",
    "服装": "garments apparel",
    "家电": "appliances household electrical",
    "宠物": "pet animal",
    "美妆": "cosmetics beauty",
    "运动": "sports exercise",
    "母婴": "baby infant children",
    "厨房": "kitchen cookware",
    "办公": "office stationery",
    "家具": "furniture",
    "珠宝": "jewelry",
    "工具": "tools hardware",
}


def get_hs_codes(category: str) -> list[str]:
    """根据品类名查找 HS 编码。精确匹配优先，回退关键词搜索。"""
    # 精确匹配
    for key, codes in CATEGORY_HS_MAP.items():
        if key in category or category in key:
            return codes

    # 关键词搜索
    matched: list[str] = []
    for kw, search_term in HS_SEARCH_MAP.items():
        if kw in category:
            matched = list(CATEGORY_HS_MAP.values())[
                list(HS_SEARCH_MAP.keys()).index(kw)
            ] if kw in CATEGORY_HS_MAP else []
    return matched or ["9999"]  # 9999 = 未归类商品兜底


async def fetch_trade_data(
    country_code: str,
    hs_codes: list[str],
    year: int = 2023,
    flow: str = "1",  # 1=import, 2=export, "all"=both
) -> list[dict]:
    """
    获取指定国家在指定年份的进出口贸易数据。

    Args:
        country_code: ISO 国家代码，如 US, DE, JP
        hs_codes: HS 编码列表
        year: 数据年份
        flow: 贸易方向 — 1=进口(反映国内需求), 2=出口, -1=全部

    Returns:
        [{"country": "US", "hs_code": "9503", "year": 2023,
          "trade_value_usd": 1234567890, "flow": "import", ...}, ...]
    """
    import config
    if not config.COMTRADE_API_KEY:
        raise ValueError("COMTRADE_API_KEY not configured")

    results: list[dict] = []
    flow_param = "X" if flow == "all" else ("M" if flow == "1" else "X")

    async with aiohttp.ClientSession() as session:
        for hs in hs_codes[:3]:  # 限制 HS 编码数量
            try:
                # UN Comtrade API v2 endpoint
                url = (
                    f"{BASE_URL}/C/A/HS"
                    f"?reporterCode={country_code}"
                    f"&partnerCode=0"          # 0 = World (all partners)
                    f"&cmdCode={hs}"
                    f"&flowCode={flow_param}"
                    f"&period={year}"
                )
                headers = {
                    "Ocp-Apim-Subscription-Key": config.COMTRADE_API_KEY,
                    "Accept": "application/json",
                }
                async with session.get(
                    url, headers=headers,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        for record in data.get("data", []):
                            results.append({
                                "country_code": country_code,
                                "hs_code": hs,
                                "year": year,
                                "trade_value_usd": record.get("tradeValue", 0),
                                "flow": "import" if flow == "1" else "export",
                                "cmd_desc": record.get("cmdDesc", ""),
                            })
                    elif resp.status == 429:
                        logger.warning("Comtrade API rate limit hit for %s", country_code)
                        break
                    else:
                        logger.debug("Comtrade %d for %s/%s", resp.status, country_code, hs)
            except Exception as e:
                logger.debug("Comtrade error for %s/%s: %s", country_code, hs, e)

    return results


async def get_market_demand_indicator(
    country_code: str,
    category: str,
    year: int = 2023,
) -> dict:
    """
    高层接口：获取某国某品类的进口需求指标。

    返回:
        {
            "import_value_usd": 贸易总额（美元）,
            "flow_count": 命中的贸易流数量,
            "is_high_demand": 进口额是否超过 1 亿美元
        }
    """
    hs_codes = get_hs_codes(category)
    records = await fetch_trade_data(country_code, hs_codes, year)

    total_value = sum(r["trade_value_usd"] for r in records)
    return {
        "country_code": country_code,
        "category": category,
        "year": year,
        "import_value_usd": total_value,
        "data_points": len(records),
        "is_high_demand": total_value > 100_000_000,  # > 1亿美元
    }
