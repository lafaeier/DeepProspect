"""LLM 调用封装 — 统一使用 DeepSeek API (OpenAI 兼容接口)。"""
import json
import logging
import re
from openai import AsyncOpenAI
import config

logger = logging.getLogger(__name__)

# 终端转义序列正则，用于清理环境变量中混入的控制字符
_ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')


def _clean_model_name(name: str) -> str:
    """清理模型名中的 ANSI 转义序列（如 [1m, [0m）和首尾空格。"""
    return _ANSI_RE.sub("", name).strip()


class LLMClient:
    """DeepSeek API 异步客户端封装。"""

    def __init__(self):
        base_url = config.LLM_BASE_URL
        # 自动修正常见的错误 URL 配置
        if "/anthropic" in base_url:
            logger.warning(
                "LLM_BASE_URL contains '/anthropic' — DeepSeek 使用 OpenAI 兼容接口，"
                "已自动修正为 https://api.deepseek.com/v1"
            )
            base_url = "https://api.deepseek.com/v1"
        if base_url and not base_url.rstrip("/").endswith("/v1"):
            logger.info(
                "LLM_BASE_URL=%s does not end with /v1. "
                "DeepSeek OpenAI-compatible endpoint should be https://api.deepseek.com/v1",
                base_url,
            )
        self.client = AsyncOpenAI(
            api_key=config.LLM_API_KEY,
            base_url=base_url,
            timeout=config.REQUEST_TIMEOUT,
        )
        self.model = _clean_model_name(config.LLM_MODEL)
        if self.model != config.LLM_MODEL:
            logger.info("Model name cleaned: %r → %r", config.LLM_MODEL, self.model)

    async def chat_json(
        self,
        system_prompt: str,
        user_message: str,
        json_schema: dict | None = None,
        temperature: float = 0.1,
    ) -> dict:
        """
        发送 chat 请求，返回解析后的 JSON。

        Args:
            system_prompt: 系统级指令
            user_message: 用户消息
            json_schema: 可选的 JSON Schema，用于约束输出格式
            temperature: 采样温度（默认 0.1 保证输出稳定）

        Returns:
            解析后的 JSON dict
        """
        system_content = system_prompt
        if json_schema:
            schema_str = json.dumps(json_schema, ensure_ascii=False)
            system_content += (
                "\n\n你必须返回严格符合以下 JSON Schema 的 JSON 对象，"
                f"不要包含任何额外的文本或解释：\n{schema_str}"
            )

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_message},
        ]

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        logger.debug("LLM raw response: %s", content[:200])
        return json.loads(content)

    async def chat_text(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.3,
    ) -> str:
        """
        发送 chat 请求，返回纯文本。
        用于不需要严格 JSON 的场景（如摘要生成）。
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
        )

        return response.choices[0].message.content or ""


# 全局单例
_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    """获取 LLMClient 全局单例。"""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


def reset_llm_client():
    """重置 LLMClient 单例（API Key 变更后调用）。"""
    global _llm_client
    _llm_client = None
