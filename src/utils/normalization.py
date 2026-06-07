"""归一化工具：Min-Max + 软归一化（防极端 0/100）。"""


def min_max_normalize(values: list[float], lower: float = 0.0, upper: float = 100.0) -> list[float]:
    """Min-Max 归一化到 [lower, upper]。所有值相同时返回全中间值。"""
    if not values:
        return []
    v_min, v_max = min(values), max(values)
    if v_max == v_min:
        mid = (lower + upper) / 2
        return [mid] * len(values)
    scale = (upper - lower) / (v_max - v_min)
    return [(v - v_min) * scale + lower for v in values]


def soft_normalize(values: list[float], lower: float = 0.0, upper: float = 100.0) -> list[float]:
    """
    软归一化：Min-Max 基础上对边界加 10% padding，避免极端 0/100。
    使得"最好"不是刚好 100，"最差"不是刚好 0，更真实反映相对差距。
    """
    if not values:
        return []
    v_min, v_max = min(values), max(values)
    if v_max == v_min:
        mid = (lower + upper) / 2
        return [mid] * len(values)
    padding = (v_max - v_min) * 0.15
    v_min -= padding
    v_max += padding
    scale = (upper - lower) / (v_max - v_min)
    return [max(lower, min(upper, (v - v_min) * scale + lower)) for v in values]


def invert_score(score: float) -> float:
    """反转得分：0→100, 100→0。"""
    return 100.0 - score
