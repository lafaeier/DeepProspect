"""数据清洗：异常值检测与过滤。"""
import numpy as np


def iqr_outlier_mask(values: np.ndarray, factor: float = 1.5) -> np.ndarray:
    """箱线图法 (IQR) 标记异常值。返回布尔掩码，True=正常值。"""
    # 去除 NaN 和 Inf
    finite = np.isfinite(values)
    if not finite.any():
        return np.ones(len(values), dtype=bool)
    clean = values[finite]
    q1 = np.percentile(clean, 25)
    q3 = np.percentile(clean, 75)
    iqr = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return (values >= lower) & (values <= upper) & finite


def clean_price_outliers(prices: np.ndarray) -> np.ndarray:
    """
    对价格序列执行异常值清洗：先 IQR 标记，再填充为上下界。
    处理空数组 / 全NaN / 全零等边界情况。
    """
    if len(prices) == 0:
        return prices

    # 去除 NaN/Inf 后再计算
    finite_mask = np.isfinite(prices)
    if not finite_mask.any():
        return np.zeros_like(prices)

    mask = iqr_outlier_mask(prices, factor=2.0)

    # 全部正常或 IQR 无法区分 → 直接返回
    if mask.all():
        return prices

    # 过滤后至少要有数据才能计算上下界
    clean = prices[mask & finite_mask]
    if len(clean) == 0:
        # 所有值都被判为异常，用整体分布代替
        clean = prices[finite_mask]

    q1 = np.percentile(clean, 25)
    q3 = np.percentile(clean, 75)
    iqr = q3 - q1
    lower = max(0.0, q1 - 2.0 * iqr)
    upper = q3 + 2.0 * iqr

    cleaned = prices.copy()
    cleaned[~finite_mask] = 0.0  # NaN/Inf 填 0
    cleaned[~mask] = np.clip(cleaned[~mask], lower, upper)
    return cleaned
