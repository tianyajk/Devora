import json
import os
import random
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

import httpx
from pydantic import SecretStr
from sqlalchemy import delete, update

from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models import Issue, PullRequest, Repository, WorkflowRun
from app.schemas.analysis import IssueAnalysisOutput
from app.services.agents.base import scrub
from app.services.agents.ci_debug_agent import error_excerpt
from app.services.github.actions import _parse_job
from app.services.github.client import GitHubClient
from app.services.llm.client import LLMClient
from app.services.llm.structured_outputs import AnalysisError

ISSUE = {
    "summary": "登录过期",
    "action_items": ["复现登录"],
    "category": "bug",
    "priority": "P1",
    "complexity": "medium",
    "possible_causes": ["时钟误差"],
    "suggested_area": "认证",
}
PR = {
    "summary": "调整校验",
    "action_items": ["增加测试"],
    "risk": "low",
    "potential_bugs": ["空值"],
    "performance": [],
    "code_quality": [],
    "test_suggestions": ["空值测试"],
    "review_draft": "请添加空值测试",
}
CI = {
    "summary": "构建出错",
    "action_items": ["查看构建命令"],
    "failed_step": "build",
    "evidence": ["error: missing"],
    "possible_causes": ["依赖未安装"],
    "fix_suggestions": ["安装依赖"],
}


def response(result, tokens=123):
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(result)}}],
            "usage": {"total_tokens": tokens},
        },
    )


def client():
    return LLMClient(
        settings.model_copy(
            update={
                "llm_base_url": "https://model.test/v1/",
                "llm_model": "sample-model",
                "llm_api_key": SecretStr("sample-key"),
            }
        )
    )


class TestClient(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.llm = client()
        self.addAsyncCleanup(self.llm.aclose)

    async def call(self):
        return await self.llm.chat_json("测试", {}, IssueAnalysisOutput)

    async def test_retry_and_usage(self):
        with patch.object(
            httpx.AsyncHTTPTransport,
            "handle_async_request",
            side_effect=[httpx.Response(503), response(ISSUE, None)],
        ) as send:
            output = await self.call()
            self.assertEqual(send.await_count, 2)
            self.assertEqual(output.result.priority, "P1")
            self.assertIsNone(output.total_tokens)
            req = send.await_args.args[0]
            self.assertEqual(str(req.url), "https://model.test/v1/chat/completions")
            self.assertEqual(req.headers["authorization"], "Bearer sample-key")
            self.assertIn("IssueAnalysisOutput", req.content.decode())

    async def test_invalid_responses_not_retried(self):
        for value, status in [
            (httpx.Response(429, text="private"), 429),
            (httpx.Response(401, text="private"), 502),
            (httpx.Response(200, text="private"), 502),
            (httpx.Response(200, json={"choices": []}), 502),
            (response({**ISSUE, "priority": "unknown"}), 502),
            (response({**ISSUE, "summary": "\x00"}), 502),
            (response({**ISSUE, "surprise": "private"}), 502),
            (response({**ISSUE, "action_items": []}), 502),
            (httpx.ReadTimeout("private"), 504),
        ]:
            with (
                self.subTest(status=status),
                patch.object(
                    httpx.AsyncHTTPTransport, "handle_async_request", side_effect=[value]
                ) as send,
            ):
                with self.assertRaises(AnalysisError) as error:
                    await self.call()
                self.assertEqual(error.exception.status, status)
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(send.await_count, 1)

    async def test_config(self):
        for base in ["", "http://model.test/v1", "https://a:b@model.test/v1"]:
            self.llm._base = base
            with self.assertRaises(AnalysisError):
                self.llm.check_config()
        self.llm._base = "http://127.0.0.1:11434/v1"
        self.llm._key = None
        self.llm.check_config()

    async def test_log_redirect_without_credentials(self):
        github = GitHubClient(SecretStr("private"))
        self.addAsyncCleanup(github.aclose)
        with patch.object(
            httpx.AsyncHTTPTransport,
            "handle_async_request",
            side_effect=[
                httpx.Response(
                    302, headers={"Location": "https://logs.blob.core.windows.net/x?sig=test"}
                ),
                httpx.Response(200, text="error: missing"),
            ],
        ) as send:
            self.assertEqual(await github.get_log_excerpt("/logs"), "error: missing")
            self.assertIn("authorization", send.await_args_list[0].args[0].headers)
            self.assertNotIn("authorization", send.await_args_list[1].args[0].headers)

    async def test_untrusted_log_redirect(self):
        github = GitHubClient()
        self.addAsyncCleanup(github.aclose)
        with patch.object(
            httpx.AsyncHTTPTransport,
            "handle_async_request",
            side_effect=[
                httpx.Response(302, headers={"Location": "https://not-actions.example.org/x"}),
            ],
        ) as send:
            with self.assertRaises(ValueError):
                await github.get_log_excerpt("/logs")
            self.assertEqual(send.await_count, 1)

    async def test_large_log_skipped(self):
        github = GitHubClient()
        self.addAsyncCleanup(github.aclose)
        with (
            patch.object(
                httpx.AsyncHTTPTransport,
                "handle_async_request",
                side_effect=[
                    httpx.Response(200, content=b"x" * (4 * 1024 * 1024 + 1)),
                ],
            ),
            self.assertRaises(ValueError),
        ):
            await github.get_log_excerpt("/logs")

    def test_scrub(self):
        raw = "error: api_key=private\nAuthorization: Bearer private\nerror: missing\nnormal"
        self.assertNotIn("private", scrub(raw))
        self.assertNotIn("private", scrub("error: eyJtest.private.signature"))
        self.assertEqual(error_excerpt("normal log content"), "")
        self.assertEqual(error_excerpt(raw), "error: missing")
        self.assertNotIn("private", scrub("-----BEGIN RSA PRIVATE KEY-----\nprivate"))
        self.assertLessEqual(len(error_excerpt("error:" + "a" * 10000)), 3000)


def seed():
    ids = []
    with SessionLocal.begin() as db:
        for _ in range(2):
            gh = random.randint(10**12, 9 * 10**12)
            repo = Repository(github_id=gh, owner="acme", name=f"demo-{gh}", default_branch="main")
            db.add(repo)
            db.flush()
            ids.append(repo.id)
            common = {
                "repo_id": repo.id,
                "github_id": gh,
                "number": 42,
                "author": "test",
                "created_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
                "url": "https://github.com/acme/demo",
                "body": "描述\napi_key=private",
            }
            db.add(Issue(**common, title="登录后偶发过期", meta={"labels": ["bug"]}, state="open"))
            db.add(
                PullRequest(
                    **common,
                    title="调整输入校验",
                    state="open",
                    meta={"sha": "abc"},
                    extra={
                        "files": [
                            {
                                "filename": "app.py",
                                "patch": "+ assert x",
                                "additions": 1,
                                "deletions": 0,
                                "status": "modified",
                            }
                        ],
                        "comments": [{"path": "app.py", "body": "空值处理"}],
                    },
                )
            )
            job, _ = _parse_job(
                {
                    "id": 77,
                    "name": "pytest",
                    "status": "completed",
                    "conclusion": "failure",
                    "steps": [{"name": "build", "status": "completed", "conclusion": "failure"}],
                }
            )
            db.add(WorkflowRun(**common, title="Build", state="failure", meta={}, extra={"jobs": [job]}))
    return ids


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "仅使用隔离测试库")
class TestAnalysis(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ids = seed()
        self.addCleanup(self.cleanup_data)
        self.a, self.b = self.ids
        self.path = f"/api/repos/{self.a}/issues/42"
        life = app.router.lifespan_context(app)
        await life.__aenter__()
        self.addAsyncCleanup(life.__aexit__, None, None, None)
        await app.state.llm.aclose()
        app.state.llm = client()
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.api.aclose)
        self.answer = ISSUE
        self.payloads = []
        self.logs = 0
        self.mutate = False
        self.missing = False
        mock = patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=self.remote)
        mock.start()
        self.addCleanup(mock.stop)

    def cleanup_data(self):
        with SessionLocal.begin() as db:
            db.execute(delete(Repository).where(Repository.id.in_(self.ids)))

    def change(self, model, **fields):
        with SessionLocal.begin() as db:
            db.execute(update(model).where(model.repo_id == self.a).values(**fields))

    async def remote(self, req):
        if req.url.host == "api.github.com":
            self.assertTrue(req.url.path.endswith("/actions/jobs/77/logs"))
            self.logs += 1
            return httpx.Response(
                404 if self.missing else 200, text="error: missing\nerror: password=private"
            )
        self.assertEqual(req.url.host, "model.test")
        data = json.loads(req.content)["messages"][1]["content"]
        self.assertNotIn("private", data)
        self.payloads.append(json.loads(data))
        if self.mutate:
            self.change(Issue, title="updated while running")
        return response(self.answer)

    async def history(self, path=None):
        r = await self.api.get((path or self.path) + "/analyses")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["items"]

    async def test_issue_replay_isolation_and_pagination(self):
        for _ in range(11):
            res = await self.api.post(self.path + "/analyze")
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["result"], ISSUE)
            self.assertEqual(res.json()["total_tokens"], 123)
        rows = await self.history()
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0], res.json())
        old = await self.api.get(self.path + "/analyses?before=" + str(rows[-1]["id"]))
        self.assertEqual(len(old.json()["items"]), 1)
        self.assertFalse(old.json()["has_more"])
        self.assertEqual(await self.history(f"/api/repos/{self.b}/issues/42"), [])
        self.assertEqual(await self.history(f"/api/repos/{self.a}/ci/42"), [])
        self.change(Issue, meta={"labels": ["feature"]})
        self.assertTrue(all(r["stale"] for r in await self.history()))
        self.assertEqual(len(self.payloads), 11)

    async def test_pr_changes(self):
        path = f"/api/repos/{self.a}/pull-requests/42"
        self.answer = PR
        res = await self.api.post(path + "/analyze")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.payloads[0]["files"][0]["patch"], "+ assert x")
        self.assertEqual(self.payloads[0]["comments"][0]["body"], "空值处理")
        self.change(PullRequest, extra=None)
        self.assertTrue((await self.history(path))[0]["stale"])
        self.assertEqual((await self.api.post(path + "/analyze")).status_code, 409)
        self.assertEqual(len(self.payloads), 1)

    async def test_ci_logs_and_fallback(self):
        self.answer = CI
        path = f"/api/repos/{self.a}/ci/42"
        r = await self.api.post(path + "/analyze")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.payloads[0]["failed_jobs"][0]["error_excerpt"], "error: missing")
        self.assertFalse(r.json()["warnings"])
        self.missing = True
        self.assertTrue((await self.api.post(path + "/analyze")).json()["warnings"])
        self.change(WorkflowRun, state="success")
        self.assertEqual((await self.api.post(path + "/analyze")).status_code, 409)
        self.assertEqual(self.logs, 2)

    async def test_invalidated_during_analysis(self):
        self.mutate = True
        self.assertEqual((await self.api.post(self.path + "/analyze")).status_code, 409)
        self.assertEqual(await self.history(), [])

    async def test_error_preserves_history(self):
        self.assertEqual((await self.api.post(self.path + "/analyze")).status_code, 200)
        self.answer = {"invalid": "private"}
        res = await self.api.post(self.path + "/analyze")
        self.assertEqual(res.status_code, 502)
        self.assertNotIn("private", res.text)
        self.assertEqual(len(await self.history()), 1)

    async def test_missing_data_and_configuration(self):
        r = await self.api.post(self.path + "/analyze", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)
        r = await self.api.post(self.path.replace("/42", "/43") + "/analyze")
        self.assertEqual(r.status_code, 404)
        app.state.llm.model = ""
        self.assertEqual((await self.api.post(self.path + "/analyze")).status_code, 503)
        self.assertEqual((await self.api.get(self.path)).status_code, 200)
        self.assertEqual(await self.history(), [])
        self.assertEqual(self.payloads, [])


@unittest.skipUnless(os.getenv("RUN_LIVE_LLM") == "1", "手动启用真实模型测试")
class TestLive(unittest.IsolatedAsyncioTestCase):
    async def test_live_issue(self):
        from app.services.llm.prompts import ISSUE_ANALYSIS_PROMPT

        llm = LLMClient(settings)
        self.addAsyncCleanup(llm.aclose)
        record = await llm.chat_json(
            ISSUE_ANALYSIS_PROMPT,
            {"title": "保存表单时偶发重复提交", "body": "慢速网络下双击提交会产生两条订单。"},
            IssueAnalysisOutput,
        )
        self.assertTrue(record.result.action_items)
