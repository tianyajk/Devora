from app.schemas.activity import Detail
from app.schemas.analysis import IssueAnalysisOutput
from app.services.agents.base import BaseAgent
from app.services.llm.prompts import ISSUE_ANALYSIS_PROMPT


class IssueAgent(BaseAgent):
    prompt = ISSUE_ANALYSIS_PROMPT
    output = IssueAnalysisOutput

    async def context(self, item: Detail, owner: str, repo: str) -> dict:
        return {"labels": self.clip(", ".join(item.meta.get("labels", [])), 800)}
