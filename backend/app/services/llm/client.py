"""OpenAI 兼容 Chat Completions，复用独立连接池，不与 GitHub 共用认证。"""

import asyncio
import json
from dataclasses import dataclass
from time import perf_counter

import httpx

from app.core.config import Settings
from app.schemas.analysis import AnalysisOutput
from app.services.llm.structured_outputs import AnalysisError, system_message, validate_output


@dataclass(frozen=True)
class Completion:
    result: AnalysisOutput
    model: str
    total_tokens: int | None
    elapsed_ms: int


class LLMClient:
    def __init__(self, config: Settings):
        self.model = config.llm_model.strip()
        self._base = config.llm_base_url.strip().rstrip("/")
        self._key = config.llm_api_key
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(40, connect=5), follow_redirects=False)

    def check_config(self) -> None:
        try:
            url = httpx.URL(self._base)
        except httpx.InvalidURL:
            raise AnalysisError(503, "请检查后端 LLM_BASE_URL") from None
        local = url.host in {"localhost", "127.0.0.1", "::1"}
        if (
            not self.model
            or not url.host
            or url.userinfo
            or url.query
            or url.fragment
            or not (url.scheme == "https" or (local and url.scheme == "http"))
        ):
            raise AnalysisError(503, "请先配置后端 LLM_BASE_URL 和 LLM_MODEL")
        key = self._key.get_secret_value().strip() if self._key else ""
        if (not local and not key) or (key and not all(32 < ord(c) < 127 for c in key)):
            raise AnalysisError(503, "请检查后端 LLM_API_KEY")

    async def _post(self, payload: dict) -> httpx.Response:
        headers = {}
        key = self._key.get_secret_value().strip() if self._key else ""
        if key:
            headers["Authorization"] = f"Bearer {key}"
        # 只重试连接失败和瞬时服务错误；读取超时不重复提交可能已计费的请求。
        for attempt in range(2):
            try:
                response = await self._http.post(
                    self._base + "/chat/completions", headers=headers, json=payload
                )
            except (httpx.ConnectTimeout, httpx.ConnectError):
                if attempt:
                    raise
            else:
                if (
                    attempt
                    or response.status_code not in (500, 502, 503, 504)
                    or "retry-after" in response.headers
                ):
                    return response
            await asyncio.sleep(0.3)
        raise AssertionError("unreachable")

    async def chat_json(self, prompt: str, data: dict, schema: type[AnalysisOutput]) -> Completion:
        self.check_config()
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_message(prompt, schema)},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 2048,
        }
        started = perf_counter()
        try:
            async with asyncio.timeout(55):
                response = await self._post(payload)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise AnalysisError(504, "模型请求超时，请稍后重试") from exc
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise AnalysisError(502, "连接模型服务失败") from exc
        if response.status_code == 429:
            raise AnalysisError(429, "模型服务限流，请稍后重试")
        if response.status_code in (401, 403):
            raise AnalysisError(502, "模型认证失败，请检查后端配置")
        if not response.is_success:
            raise AnalysisError(502, "模型请求失败，请检查模型名和接口配置")
        try:
            body = response.json()
            choice = body["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str) or choice.get("finish_reason") not in (None, "stop"):
                raise ValueError
            usage = body.get("usage") or {}
            tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
            if type(tokens) is not int or not 0 <= tokens < 2**31:
                tokens = None
        except (IndexError, KeyError, TypeError, ValueError, RecursionError) as exc:
            raise AnalysisError(502, "模型响应为空、被截断或格式错误") from exc
        result = validate_output(content, schema)
        return Completion(result, self.model, tokens, round((perf_counter() - started) * 1000))

    async def aclose(self) -> None:
        await self._http.aclose()
