import os
import random
import unittest
from unittest.mock import patch

import httpx
from app.db.session import SessionLocal
from app.main import app
from app.models.repository import Repository
from sqlalchemy import delete

TS1 = "2026-01-01T10:00:00Z"
TS2 = "2026-01-02T12:00:00Z"
TS3 = "2026-01-03T12:00:00Z"


def _issue(
    owner: str, name: str, gid: int, num: int, title: str, state: str, author: str, is_pr: bool = False
) -> dict:
    item = {
        "id": gid,
        "number": num,
        "title": title,
        "state": state,
        "body": f"描述 {num}",
        "user": {"login": author},
        "html_url": f"https://github.com/{owner}/{name}/issues/{num}",
        "created_at": TS1,
        "updated_at": TS2,
        "labels": [{"name": "bug"}],
        "assignees": [{"login": "bob"}],
        "comments": 2,
    }
    if is_pr:
        item["pull_request"] = {"url": f"https://api.github.com/repos/{owner}/{name}/pulls/{num}"}
    return item


def _pr(
    owner: str,
    name: str,
    gid: int,
    num: int,
    title: str,
    state: str,
    author: str,
    head: str,
    sha: str,
    draft: bool = False,
    merged_at: str | None = None,
) -> dict:
    return {
        "id": gid,
        "number": num,
        "title": title,
        "state": state,
        "body": f"PR 描述 {num}",
        "user": {"login": author},
        "html_url": f"https://github.com/{owner}/{name}/pull/{num}",
        "created_at": TS1,
        "updated_at": TS2,
        "draft": draft,
        "merged_at": merged_at,
        "head": {"ref": head, "sha": sha},
        "base": {"ref": "main"},
    }


def _run(
    owner: str,
    name: str,
    run_id: int,
    run_number: int,
    title: str,
    status: str,
    conclusion: str | None,
    actor: str,
    branch: str | None = "main",
    event: str = "push",
) -> dict:
    return {
        "id": run_id,
        "run_number": run_number,
        "name": "CI",
        "display_title": title,
        "event": event,
        "head_branch": branch,
        "head_sha": f"sha{run_id}",
        "status": status,
        "conclusion": conclusion,
        "actor": {"login": actor},
        "html_url": f"https://github.com/{owner}/{name}/actions/runs/{run_id}",
        "created_at": TS1,
        "updated_at": TS2,
    }


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "需要 RUN_DB_TESTS=1 运行数据库测试")
class TestActivity(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.force_status: int | None = None
        self.issue_v2 = False
        self.repo_ids: list[int] = []

        # 随机正 int64 github_id，避免与其他测试数据冲突
        gid1 = random.randint(10**12, 9 * 10**12)
        gid2 = gid1 + 1
        with SessionLocal() as db:
            r1 = Repository(
                github_id=gid1,
                owner="acme",
                name=f"alpha-{gid1}",
                description="仓库 A",
                language="Python",
                default_branch="main",
            )
            r2 = Repository(
                github_id=gid2,
                owner="acme",
                name=f"beta-{gid2}",
                description="仓库 B",
                language="TypeScript",
                default_branch="main",
            )
            db.add_all([r1, r2])
            db.flush()
            self.ra = {"id": r1.id, "github_id": r1.github_id, "owner": r1.owner, "name": r1.name}
            self.rb = {"id": r2.id, "github_id": r2.github_id, "owner": r2.owner, "name": r2.name}
            self.repo_ids = [r1.id, r2.id]
            db.commit()
        self.addCleanup(self._cleanup_repos)

        patcher = patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=self._mock_github
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        self.addAsyncCleanup(lifespan.__aexit__, None, None, None)

        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    def _cleanup_repos(self) -> None:
        if self.repo_ids:
            with SessionLocal() as db:
                db.execute(delete(Repository).where(Repository.id.in_(self.repo_ids)))
                db.commit()

    async def _mock_github(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        page = req.url.params.get("page", "1")
        self.calls.append((req.method, path, page))
        if self.force_status is not None:
            return httpx.Response(self.force_status, json={"message": "rate limited"}, request=req)

        for repo in (self.ra, self.rb):
            if path == f"/repositories/{repo['github_id']}":
                return httpx.Response(
                    200,
                    json={
                        "id": repo["github_id"],
                        "name": repo["name"],
                        "full_name": f"{repo['owner']}/{repo['name']}",
                        "owner": {"login": repo["owner"]},
                        "description": "demo",
                        "language": "Python",
                        "stargazers_count": 0,
                        "default_branch": "main",
                    },
                    request=req,
                )

        oa, na = self.ra["owner"], self.ra["name"]
        ob, nb = self.rb["owner"], self.rb["name"]
        base_a = f"/repos/{oa}/{na}"
        if path == f"{base_a}/issues":
            # 第 1 页全是 PR，第 2 页和第 3 页才是真实 Issue
            if page == "1":
                hdr = {"Link": f'<https://api.github.com{base_a}/issues?state=all&page=2>; rel="next"'}
                data = [
                    _issue(oa, na, 70001, 1, "PR 1", "open", "bot", True),
                    _issue(oa, na, 70002, 2, "PR 2", "closed", "bot", True),
                ]
                return httpx.Response(200, json=data, headers=hdr, request=req)
            if page == "2":
                hdr = {"Link": f'<https://api.github.com{base_a}/issues?state=all&page=3>; rel="next"'}
                t10 = "登录超时 v2" if self.issue_v2 else "登录超时"
                s10 = "closed" if self.issue_v2 else "open"
                data = [
                    _issue(oa, na, 70010, 10, t10, s10, "alice"),
                    _issue(oa, na, 70011, 11, "文档错别字", "closed", "bob"),
                ]
                return httpx.Response(200, json=data, headers=hdr, request=req)
            return httpx.Response(
                200, json=[_issue(oa, na, 70012, 12, "优化查询", "open", "alice")], request=req
            )

        if path == f"/repos/{ob}/{nb}/issues":
            return httpx.Response(
                200, json=[_issue(ob, nb, 70099, 10, "仓库B问题", "open", "carol")], request=req
            )
        if path == f"{base_a}/pulls":
            return httpx.Response(
                200,
                json=[
                    _pr(
                        oa,
                        na,
                        80020,
                        20,
                        "实现登录",
                        "closed",
                        "alice",
                        "feat/login",
                        "aaaa1111",
                        False,
                        TS3,
                    ),
                    _pr(
                        oa, na, 80021, 21, "草稿文档", "open", "bob", "wip/docs", "bbbb2222", True, None
                    ),
                ],
                request=req,
            )
        if path == f"{base_a}/pulls/20/files":
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "app/main.py",
                        "status": "modified",
                        "additions": 3,
                        "deletions": 1,
                        "patch": "@@ -1 +1 @@\n+x",
                    },
                ],
                request=req,
            )
        if path == f"{base_a}/pulls/20/comments":
            return httpx.Response(
                200,
                json=[
                    {"user": {"login": "reviewer"}, "path": "app/main.py", "body": "命名清晰"},
                ],
                request=req,
            )
        if path == f"{base_a}/actions/runs":
            return httpx.Response(
                200,
                json={
                    "total_count": 2,
                    "workflow_runs": [
                        _run(oa, na, 900101, 1, "运行测试", "completed", "success", "ci-bot"),
                        _run(
                            oa,
                            na,
                            900102,
                            2,
                            "代码检查",
                            "in_progress",
                            None,
                            "alice",
                            "feat/ui",
                            "pull_request",
                        ),
                    ],
                },
                request=req,
            )
        if path == f"{base_a}/actions/runs/900101/jobs":
            return httpx.Response(
                200,
                json={
                    "total_count": 1,
                    "jobs": [
                        {
                            "name": "pytest",
                            "status": "completed",
                            "conclusion": "success",
                            "steps": [
                                {"name": "checkout", "status": "completed", "conclusion": "success"}
                            ],
                        }
                    ],
                },
                request=req,
            )
        return httpx.Response(404, json={"message": "Not Found"}, request=req)

    def _assert_read_only_github(self) -> None:
        self.assertTrue(self.calls)
        self.assertTrue(all(m == "GET" for m, _, _ in self.calls))

    async def test_issues_sync_filter_update_and_isolation(self) -> None:
        ra, rb = self.ra["id"], self.rb["id"]
        # limit=2 跳过第 1 页 PR，只入库第 2 页的 2 条真实 Issue
        r = await self.client.post(f"/api/repos/{ra}/issues/sync?limit=2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"synced": 2})

        before = len(self.calls)
        listed = (await self.client.get(f"/api/repos/{ra}/issues")).json()
        self.assertEqual({x["number"] for x in listed["items"]}, {10, 11})
        self.assertEqual(len(self.calls), before)

        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")).json(), {"synced": 3}
        )
        before = len(self.calls)
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/issues?q=登录")).json()["items"][0]["number"], 10
        )
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/issues?q=bob")).json()["items"][0]["number"], 11
        )
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/issues?q=%2312")).json()["items"][0]["number"], 12
        )
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/issues?state=open")).json()["total"], 2
        )
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/issues?state=")).json()["total"], 3)
        p1 = (await self.client.get(f"/api/repos/{ra}/issues?page=1&page_size=2")).json()
        p2 = (await self.client.get(f"/api/repos/{ra}/issues?page=2&page_size=2")).json()
        self.assertEqual((p1["total"], len(p1["items"]), len(p2["items"])), (3, 2, 1))
        self.assertEqual({x["number"] for x in p1["items"] + p2["items"]}, {10, 11, 12})
        self.assertEqual(len(self.calls), before)

        # 重复同步更新记录且不产生重复行
        self.issue_v2 = True
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")).json(), {"synced": 3}
        )
        d10 = (await self.client.get(f"/api/repos/{ra}/issues/10")).json()
        self.assertEqual(
            (d10["title"], d10["state"], d10["meta"]["labels"]), ("登录超时 v2", "closed", ["bug"])
        )
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/issues")).json()["total"], 3)

        # 同 number 在不同仓库互不干扰
        self.assertEqual(
            (await self.client.post(f"/api/repos/{rb}/issues/sync?limit=10")).json(), {"synced": 1}
        )
        b10 = (await self.client.get(f"/api/repos/{rb}/issues/10")).json()
        self.assertEqual((b10["repo_id"], b10["title"]), (rb, "仓库B问题"))
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/issues/10")).json()["title"], "登录超时 v2"
        )

        # 上游 429 透传并保留本地旧数据
        self.force_status = 429
        err = await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")
        self.assertEqual(err.status_code, 429)
        self.assertIsInstance(err.json()["detail"], str)
        self.force_status = None
        before = len(self.calls)
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/issues")).json()["total"], 3)
        self.assertEqual(len(self.calls), before)
        self._assert_read_only_github()

    async def test_pr_ci_extras_and_validation(self) -> None:
        ra = self.ra["id"]
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/pull-requests/sync?limit=10")).json(),
            {"synced": 2},
        )
        pr20 = (await self.client.get(f"/api/repos/{ra}/pull-requests/20")).json()
        self.assertEqual(pr20["state"], "merged")
        self.assertIsNotNone(pr20["meta"]["merged_at"])
        self.assertIsNone(pr20["extra"])
        self.assertEqual((pr20["meta"]["head"], pr20["meta"]["base"]), ("feat/login", "main"))

        pr_ex = (await self.client.post(f"/api/repos/{ra}/pull-requests/20/sync")).json()
        self.assertEqual(pr_ex["extra"]["files"][0]["filename"], "app/main.py")
        self.assertEqual(pr_ex["extra"]["comments"][0]["author"], "reviewer")
        self.assertFalse(pr_ex["extra"]["truncated"])
        before = len(self.calls)
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/pull-requests/20")).json()["extra"], pr_ex["extra"]
        )
        self.assertEqual(len(self.calls), before)

        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/ci/sync?limit=10")).json(), {"synced": 2}
        )
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/ci/1")).status_code, 404)
        ci1 = (await self.client.get(f"/api/repos/{ra}/ci/900101")).json()
        ci2 = (await self.client.get(f"/api/repos/{ra}/ci/900102")).json()
        self.assertEqual((ci1["state"], ci1["meta"]["run_number"], ci1["extra"]), ("success", 1, None))
        self.assertEqual((ci2["state"], ci2["meta"]["conclusion"]), ("in_progress", None))
        ci_ex = (await self.client.post(f"/api/repos/{ra}/ci/900101/sync")).json()
        self.assertEqual(ci_ex["extra"]["jobs"][0]["steps"][0]["name"], "checkout")
        self.assertFalse(ci_ex["extra"]["truncated"])
        before = len(self.calls)
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/ci/900101")).json()["extra"], ci_ex["extra"]
        )
        self.assertEqual(len(self.calls), before)

        # 429 不覆盖已有 PR extra；校验 404 / 422
        self.force_status = 429
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/pull-requests/20/sync")).status_code, 429
        )
        self.force_status = None
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/pull-requests/20")).json()["extra"], pr_ex["extra"]
        )
        self.assertEqual((await self.client.get("/api/repos/999999999999/issues")).status_code, 404)
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/issues/99999")).status_code, 404)
        for bad in (
            "/api/repos/0/issues",
            f"/api/repos/{ra}/issues?page_size=101",
            f"/api/repos/{ra}/issues?q={'a' * 101}",
        ):
            self.assertEqual((await self.client.get(bad)).status_code, 422)
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=0")).status_code, 422
        )
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=101")).status_code, 422
        )
        self._assert_read_only_github()

    @classmethod
    def tearDownClass(cls) -> None:
        from app.db.connection import engine

        engine.dispose()
        super().tearDownClass()

    async def test_issues_malformed_page_3_returns_502_and_preserves_data(self) -> None:
        ra = self.ra["id"]
        base_a = f"/repos/{self.ra['owner']}/{self.ra['name']}"
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")).json(), {"synced": 3}
        )
        before = (await self.client.get(f"/api/repos/{ra}/issues")).json()

        self.issue_v2 = True
        start = len(self.calls)

        async def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == f"{base_a}/issues" and req.url.params.get("page") == "3":
                self.calls.append((req.method, req.url.path, "3"))
                return httpx.Response(200, json={"bad": True}, request=req)
            return await self._mock_github(req)

        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler):
            err = await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")

        self.assertEqual(err.status_code, 502)
        self.assertIsInstance(err.json()["detail"], str)
        self.assertIn(("GET", f"{base_a}/issues", "2"), self.calls[start:])
        self.assertIn(("GET", f"{base_a}/issues", "3"), self.calls[start:])
        self.assertEqual((await self.client.get(f"/api/repos/{ra}/issues")).json(), before)
        d10 = (await self.client.get(f"/api/repos/{ra}/issues/10")).json()
        self.assertEqual((d10["title"], d10["state"]), ("登录超时", "open"))
        self._assert_read_only_github()

    async def test_pr_extra_preserved_on_same_sha_and_invalidated_on_new_sha(self) -> None:
        ra = self.ra["id"]
        oa, na = self.ra["owner"], self.ra["name"]
        base_a = f"/repos/{oa}/{na}"
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/pull-requests/sync?limit=10")).json(),
            {"synced": 2},
        )

        pr_ex = (await self.client.post(f"/api/repos/{ra}/pull-requests/20/sync")).json()
        self.assertIsNotNone(pr_ex["extra"])

        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/pull-requests/sync?limit=10")).json(),
            {"synced": 2},
        )
        same = (await self.client.get(f"/api/repos/{ra}/pull-requests/20")).json()
        self.assertEqual(same["extra"], pr_ex["extra"])

        async def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == f"{base_a}/pulls":
                self.calls.append((req.method, req.url.path, req.url.params.get("page", "1")))
                return httpx.Response(
                    200,
                    json=[
                        _pr(
                            oa,
                            na,
                            80020,
                            20,
                            "实现登录",
                            "closed",
                            "alice",
                            "feat/login",
                            "cccc3333",
                            False,
                            TS3,
                        ),
                        _pr(
                            oa,
                            na,
                            80021,
                            21,
                            "草稿文档",
                            "open",
                            "bob",
                            "wip/docs",
                            "bbbb2222",
                            True,
                            None,
                        ),
                    ],
                    request=req,
                )
            return await self._mock_github(req)

        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler):
            res = await self.client.post(f"/api/repos/{ra}/pull-requests/sync?limit=10")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"synced": 2})
        invalidated = (await self.client.get(f"/api/repos/{ra}/pull-requests/20")).json()
        self.assertIsNone(invalidated["extra"])
        self._assert_read_only_github()

    async def test_ci_jobs_sync_failure_keeps_old_extra(self) -> None:
        ra = self.ra["id"]
        base_a = f"/repos/{self.ra['owner']}/{self.ra['name']}"
        self.assertEqual(
            (await self.client.post(f"/api/repos/{ra}/ci/sync?limit=10")).json(), {"synced": 2}
        )

        ci_ex = (await self.client.post(f"/api/repos/{ra}/ci/900101/sync")).json()
        self.assertEqual(ci_ex["extra"]["jobs"][0]["steps"][0]["name"], "checkout")

        async def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == f"{base_a}/actions/runs/900101/jobs":
                self.calls.append((req.method, req.url.path, req.url.params.get("page", "1")))
                return httpx.Response(502, json={"message": "upstream failure"}, request=req)
            return await self._mock_github(req)

        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler):
            err = await self.client.post(f"/api/repos/{ra}/ci/900101/sync")

        self.assertEqual(err.status_code, 502)
        self.assertIsInstance(err.json()["detail"], str)
        self.assertEqual(
            (await self.client.get(f"/api/repos/{ra}/ci/900101")).json()["extra"], ci_ex["extra"]
        )
        self._assert_read_only_github()

    async def test_large_patch_truncated_and_percent_search_literal(self) -> None:
        ra = self.ra["id"]
        oa, na = self.ra["owner"], self.ra["name"]
        base_a = f"/repos/{oa}/{na}"
        long_patch = "@@ -1 +1 @@\n+" + ("x" * 4001)

        async def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == f"{base_a}/pulls/20/files":
                self.calls.append((req.method, req.url.path, req.url.params.get("page", "1")))
                return httpx.Response(
                    200,
                    json=[
                        {
                            "filename": "app/main.py",
                            "status": "modified",
                            "additions": 3,
                            "deletions": 1,
                            "patch": long_patch,
                        },
                    ],
                    request=req,
                )
            if req.url.path == f"{base_a}/issues" and req.url.params.get("page") == "3":
                self.calls.append((req.method, req.url.path, "3"))
                return httpx.Response(
                    200,
                    json=[
                        _issue(oa, na, 70012, 12, "完成 100% 覆盖", "open", "alice"),
                    ],
                    request=req,
                )
            return await self._mock_github(req)

        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler):
            self.assertEqual(
                (await self.client.post(f"/api/repos/{ra}/pull-requests/sync?limit=10")).json(),
                {"synced": 2},
            )
            pr_ex = (await self.client.post(f"/api/repos/{ra}/pull-requests/20/sync")).json()
            self.assertEqual(
                (await self.client.post(f"/api/repos/{ra}/issues/sync?limit=10")).json(), {"synced": 3}
            )

        self.assertTrue(pr_ex["extra"]["truncated"])
        before = len(self.calls)
        matched = (await self.client.get(f"/api/repos/{ra}/issues?q=%25")).json()
        self.assertEqual((matched["total"], [x["number"] for x in matched["items"]]), (1, [12]))
        self.assertEqual(len(self.calls), before)
        self._assert_read_only_github()
