from app.schemas.activity import Detail
from app.schemas.analysis import PRReviewOutput
from app.services.agents.base import BaseAgent
from app.services.llm.prompts import PR_REVIEW_PROMPT
from app.services.llm.structured_outputs import AnalysisError


class PRReviewAgent(BaseAgent):
    prompt = PR_REVIEW_PROMPT
    output = PRReviewOutput

    async def context(self, item: Detail, owner: str, repo: str) -> dict:
        if not item.extra:
            raise AnalysisError(409, "请先同步 PR 变更，再进行审查")
        files = item.extra.get("files", [])
        comments = item.extra.get("comments", [])
        if len(files) > 10 or len(comments) > 8:
            self.warnings.append("仅审查前 10 个文件和前 8 条评论")
        if not files or any(not f.get("patch") for f in files[:10]):
            self.warnings.append("部分或全部文件缺少 patch，审查范围有限")
        return {
            "files": [
                {"filename": self.clip(f["filename"], 200), "patch": self.clip(f.get("patch"), 1200)}
                for f in files[:10]
            ],
            "comments": [
                {"path": self.clip(c["path"], 200), "body": self.clip(c["body"], 400)}
                for c in comments[:8]
            ],
        }
