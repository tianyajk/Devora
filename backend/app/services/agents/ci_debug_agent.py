import asyncio
import re
from collections import deque

import httpx

from app.schemas.activity import Detail
from app.schemas.analysis import CIDebugOutput
from app.services.agents.base import BaseAgent, scrub
from app.services.github.actions import fetch_job_log
from app.services.llm.prompts import CI_DEBUG_PROMPT
from app.services.llm.structured_outputs import AnalysisError

FAILURES = {"failure", "failed", "error", "timed_out", "startup_failure", "action_required", "cancelled"}
_ERROR_LINE = re.compile(r"error|fatal|fail|exception|traceback|exit code|panic|assert", re.IGNORECASE)


def error_excerpt(log: str) -> str:
    clean = scrub(re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", log))
    hits = deque((line[:500] for line in clean.splitlines() if _ERROR_LINE.search(line)), maxlen=16)
    return "\n".join(hits)[-3000:]


class CIDebugAgent(BaseAgent):
    prompt = CI_DEBUG_PROMPT
    output = CIDebugOutput

    async def context(self, item: Detail, owner: str, repo: str) -> dict:
        if item.state not in FAILURES:
            raise AnalysisError(409, "仅支持诊断失败或中断的 CI")
        if not item.extra:
            raise AnalysisError(409, "请先同步 CI 任务，再进行诊断")
        failed = [j for j in item.extra.get("jobs", []) if j.get("conclusion") in FAILURES]
        if not failed:
            raise AnalysisError(409, "没有找到失败任务，请刷新 CI 记录并同步任务")
        if len(failed) > 3:
            self.warnings.append("仅分析前 3 个失败任务")
        jobs = []
        for job in failed[:3]:
            excerpt = ""
            if job.get("id"):
                try:
                    async with asyncio.timeout(6):
                        log = await fetch_job_log(self.github, owner, repo, job["id"])
                    excerpt = await asyncio.to_thread(error_excerpt, log)
                except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, ValueError):
                    pass
            if not excerpt and not any("日志不可用" in w for w in self.warnings):
                self.warnings.append("部分任务日志不可用，仅依据已有证据分析；旧数据可重新同步任务")
            steps = [s["name"] for s in job.get("steps", []) if s.get("conclusion") in FAILURES]
            jobs.append(
                {
                    "job": self.clip(job["name"], 200),
                    "conclusion": job["conclusion"],
                    "failed_steps": self.clip(", ".join(steps), 500),
                    "error_excerpt": excerpt,
                }
            )
        return {"failed_jobs": jobs}
