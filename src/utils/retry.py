"""API 请求重试与超时控制。"""
import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


# 各外部 API 的默认超时 (秒)
TIMEOUTS: dict[str, float] = {
    "pytrends": 30.0,
    "serper": 15.0,
    "aliexpress": 20.0,
    "reddit": 20.0,
    "newsapi": 15.0,
    "deepseek": 60.0,
    "default": 15.0,
}


def get_timeout(service: str) -> float:
    """获取指定服务的超时值。"""
    return TIMEOUTS.get(service, TIMEOUTS["default"])


def create_retry_decorator(max_retries: int = 3):
    """
    创建 tenacity 重试装饰器。
    指数退避：2s → 4s → 8s，最多重试 max_retries 次。
    """
    return retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((asyncio.TimeoutError, ConnectionError)),
        reraise=True,
    )
