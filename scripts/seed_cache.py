#!/usr/bin/env python
"""
种子脚本：预采集 Google Trends 数据，生成本地缓存 CSV。

用法：
    python scripts/seed_cache.py               # 采集全部国家
    python scripts/seed_cache.py --countries US,DE,JP  # 仅采集指定国家

依赖 pytrends（需科学上网环境）。
"""
import argparse
import sys
from pathlib import Path

# 将项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from src.utils.country_mapping import COUNTRY_NAMES, get_language_for_country


# 预定义的常用搜索品类关键词（英文，Google Trends 关键词）
DEFAULT_KEYWORDS = [
    "kids toys", "phone case", "yoga wear", "home appliances",
    "pet supplies", "beauty products", "sports equipment",
    "baby products", "kitchen gadgets", "office supplies",
]

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "data" / "static" / "macro_trends_cache.csv"


def fetch_country(pytrends, country_code: str, keywords: list[str]) -> list[dict]:
    """采集单个国家的趋势数据。"""
    from pytrends.request import TrendReq
    rows = []
    for kw in keywords[:5]:  # pytrends 限制最多 5 个关键词
        try:
            pytrends.build_payload(
                kw_list=[kw],
                timeframe="today 5-y",
                geo=country_code,
            )
            df = pytrends.interest_over_time()
            if df is None or df.empty:
                continue
            for idx, row in df.iterrows():
                val = row.get(kw, 0)
                if val and val > 0:
                    rows.append({
                        "country_code": country_code,
                        "keyword": kw,
                        "date": idx.strftime("%Y-%m-%d"),
                        "interest_value": int(val),
                    })
        except Exception as e:
            print(f"  [WARN] {country_code}/{kw}: {e}")
    return rows


def main():
    parser = argparse.ArgumentParser(description="预采集 Google Trends 数据")
    parser.add_argument("--countries", type=str, default="",
                        help="逗号分隔的国家代码，如 US,DE,JP。默认采集全部")
    parser.add_argument("--keywords", type=str, default="",
                        help="逗号分隔的关键词。默认使用预置列表")
    args = parser.parse_args()

    from pytrends.request import TrendReq

    if args.countries:
        country_codes = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    else:
        # 限制到有明确语言且较主要的市场
        country_codes = [
            "US", "DE", "GB", "JP", "CN", "IN", "BR", "ID",
            "FR", "IT", "ES", "CA", "AU", "KR", "MX",
        ]

    keywords = args.keywords.split(",") if args.keywords else DEFAULT_KEYWORDS
    keywords = [k.strip() for k in keywords if k.strip()]

    print(f"Target: {len(country_codes)} countries, {len(keywords)} keywords")
    print("Countries:", ", ".join(country_codes))
    print("Keywords:", ", ".join(keywords))
    print("Initializing pytrends...")

    pytrends = TrendReq(hl="en-US", tz=360, timeout=(10, 30))

    all_rows = []
    for i, cc in enumerate(country_codes, 1):
        country_name = COUNTRY_NAMES.get(cc, cc)
        print(f"[{i}/{len(country_codes)}] Fetching {cc} ({country_name})...")
        rows = fetch_country(pytrends, cc, keywords)
        all_rows.extend(rows)
        print(f"  -> {len(rows)} data points")
        if i < len(country_codes):
            # 避免触发 Google 限流
            import time
            time.sleep(2)

    if all_rows:
        df = pd.DataFrame(all_rows)
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(OUTPUT_PATH, index=False)
        print(f"\nDone! {len(all_rows)} points saved to {OUTPUT_PATH}")
    else:
        print("\nWarning: No data collected. Check your network/proxy settings.")


if __name__ == "__main__":
    main()
