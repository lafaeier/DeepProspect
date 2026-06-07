"""多源 CSV 加载器：处理不同 Schema 的电商数据集，统一映射为 MicroCompetitionRecord。"""
import logging
from pathlib import Path
import pandas as pd
import config

logger = logging.getLogger(__name__)

ARCHIVE_DIRS = [
    config.STATIC_DIR / "archive-0",
    config.STATIC_DIR / "archive-1",
    config.STATIC_DIR / "archive-2",
]

MAX_TOTAL_RECORDS = 200_000   # 全局上限，避免 140 万行拖慢计算
MAX_PER_FILE = 100_000        # 单文件上限


def load_all_archives() -> list[dict]:
    """扫描所有 archive 目录，读取 CSV 并统一为中间 dict 格式。"""
    all_rows: list[dict] = []
    for archive_dir in ARCHIVE_DIRS:
        if not archive_dir.exists():
            continue
        for csv_path in archive_dir.glob("*.csv"):
            if len(all_rows) >= MAX_TOTAL_RECORDS:
                logger.info("Reached global record limit (%d), stopping", MAX_TOTAL_RECORDS)
                return all_rows
            try:
                rows = _load_single_csv(csv_path)
                logger.info("Loaded %d records from %s", len(rows), csv_path.name)
                all_rows.extend(rows)
            except Exception as e:
                logger.warning("Failed to load %s: %s", csv_path.name, e)
    return all_rows


def _load_single_csv(path: Path) -> list[dict]:
    """加载单个 CSV，自动检测 Schema 并映射。"""
    df = pd.read_csv(path, encoding="utf-8", on_bad_lines="skip", nrows=MAX_PER_FILE)
    if df.empty:
        logger.info("Skipping %s: empty file", path.name)
        return []

    df.columns = [c.strip().lower() for c in df.columns]
    cols = set(df.columns)

    rows = []
    for _, row in df.iterrows():
        rec = _map_row(row, cols, path.name)
        if rec:
            rows.append(rec)
    return rows


def _map_row(row, cols: set, source: str) -> dict | None:
    """将单行数据映射为统一 dict。不要求必须含 title，只要有 asin 或能生成 asin 即保留。"""
    title = ""
    if "title" in cols:
        title = str(row.get("title", ""))
    elif "product" in cols:
        title = str(row.get("product", ""))
    elif "name" in cols:
        title = str(row.get("name", ""))
    elif "product_name" in cols:
        title = str(row.get("product_name", ""))
    elif "description" in cols:
        title = str(row.get("description", ""))

    # 无 title 也没有 asin → 跳过
    has_asin = "asin" in cols or "product_id" in cols
    if not title and not has_asin:
        return None

    record = {
        "asin": "",
        "title": title or source.replace(".csv", ""),
        "price": _safe_float(row.get("price", row.get("listprice", 0))),
        "review_count": _safe_int(row.get("reviews", row.get("review_count", row.get("rating_count", 0)))),
        "rating": _safe_float(row.get("rating", row.get("stars", 0))),
        "seller_id": str(row.get("seller_id", row.get("seller", ""))),
        "category_path": str(row.get("category_path", row.get("category", row.get("category_id", "")))),
        "country_code": "US",
    }

    if "asin" in cols:
        record["asin"] = str(row["asin"])
    elif "product_id" in cols:
        record["asin"] = str(row["product_id"])
    else:
        record["asin"] = f"ARCHIVE_{hash(title) & 0x7FFFFFFF:08x}"

    return record


def _safe_float(val) -> float:
    try:
        return float(str(val).replace(",", ""))
    except (ValueError, TypeError):
        return 0.0


def _safe_int(val) -> int:
    try:
        return int(float(str(val).replace(",", "")))
    except (ValueError, TypeError):
        return 0
