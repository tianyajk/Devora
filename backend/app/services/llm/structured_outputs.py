import json

from app.schemas.analysis import AnalysisOutput


class AnalysisError(Exception):
    """仅传递可直接展示的错误，不包含上游响应或密钥。"""

    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def system_message(prompt: str, schema: type[AnalysisOutput]) -> str:
    return prompt + "\nJSON Schema:\n" + json.dumps(schema.model_json_schema(), ensure_ascii=False)


def validate_output(content: str, schema: type[AnalysisOutput]) -> AnalysisOutput:
    try:
        result = schema.model_validate_json(content)
        # PostgreSQL JSONB 不接受 NUL。
        if "\x00" in content or "\\u0000" in result.model_dump_json():
            raise ValueError
        return result
    except ValueError as exc:
        raise AnalysisError(502, "模型返回格式不符合分析要求，请重试") from exc
