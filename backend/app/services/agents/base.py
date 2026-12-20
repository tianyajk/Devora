import re
from abc import ABC, abstractmethod

from app.schemas.activity import Detail
from app.schemas.analysis import AnalysisOutput
from app.services.github.client import GitHubClient
from app.services.llm.client import Completion, LLMClient

# 丢弃凭据所在的整行，避免只遮住 Bearer 等前缀而泄露值。
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)", re.DOTALL
)
_SECRET = re.compile(
    r"authorization|set-cookie|\bcookie:|(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)"
    r"""["'\s]*[:=]|\bbearer\s+|gh[pousr]_[a-z0-9]+|github_pat_|sk-[a-z0-9_-]{10,}"""
    r"|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
    r"|AKIA[A-Z0-9]{16}|://[^/\s]+:[^/\s]+@|[?&](?:sig|signature|x-amz-signature)=",
    re.IGNORECASE,
)


def scrub(text: str) -> str:
    text = _PRIVATE_KEY.sub("[已脱敏]", text)
    return "\n".join("[已脱敏]" if _SECRET.search(line) else line for line in text.splitlines())


class BaseAgent(ABC):
    prompt: str
    output: type[AnalysisOutput]

    def __init__(self, llm: LLMClient, github: GitHubClient):
        self.llm = llm
        self.github = github
        self.warnings: list[str] = []

    def clip(self, text: str | None, limit: int) -> str:
        cleaned = scrub(text or "")
        if len(cleaned) > limit and "部分输入已截断" not in self.warnings:
            self.warnings.append("部分输入已截断")
        return cleaned[:limit]

    @abstractmethod
    async def context(self, item: Detail, owner: str, repo: str) -> dict:
        """按业务选择有限的证据，避免把整张表或整份日志发给模型。"""

    async def run(self, item: Detail, owner: str, repo: str) -> Completion:
        self.llm.check_config()
        data = {
            "title": self.clip(item.title, 300),
            "body": self.clip(item.body, 5000),
            "state": self.clip(item.state, 64),
        }
        if item.extra and item.extra.get("truncated"):
            self.warnings.append("GitHub 扩展数据已截断")
        data.update(await self.context(item, owner, repo))
        data["limitations"] = self.warnings
        return await self.llm.chat_json(self.prompt, data, self.output)
