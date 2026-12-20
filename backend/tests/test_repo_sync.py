from contextlib import AsyncExitStack
import json
import os
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import delete, func, select

from app.services.github.client import GitHubClient
from app.db.session import SessionLocal
from app.main import app
from app.models.repository import Repository


def _repo_payload(
    github_id: int, owner: str, name: str,
    description: str | None = "desc", language: str | None = "Python",
    default_branch: str = "main",
) -> bytes:
    return json.dumps({
        "id": github_id, "name": name, "full_name": f"{owner}/{name}",
        "description": description, "language": language,
        "stargazers_count": 99, "default_branch": default_branch,
    }).encode()


def _snapshot(row: Repository) -> tuple[object, ...]:
    return (row.owner, row.name, row.description, row.language, row.default_branch, row.created_at, row.updated_at)


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "需要设置 RUN_DB_TESTS=1")
class RepoSyncDBTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.github_ids: list[int] = []
        self.stack = AsyncExitStack()
        await self.stack.enter_async_context(app.router.lifespan_context(app))
        self.client = await self.stack.enter_async_context(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
        )

    async def asyncTearDown(self) -> None:
        try:
            if self.github_ids:
                with SessionLocal.begin() as db:
                    db.execute(delete(Repository).where(Repository.github_id.in_(self.github_ids)))
        finally:
            await self.stack.aclose()

    def _seed_repo(self, owner: str = "old-org", name: str = "old-repo") -> Repository:
        github_id = uuid4().int >> 65
        self.github_ids.append(github_id)
        repo = Repository(
            github_id=github_id, owner=owner, name=name,
            description="old desc", language="Python", default_branch="master",
        )
        with SessionLocal.begin() as db:
            db.add(repo)
            db.flush()
            db.refresh(repo)
            db.expunge(repo)
        return repo

    def _get_repo(self, repo_id: int) -> Repository:
        with SessionLocal() as db:
            row = db.get(Repository, repo_id)
            assert row is not None
            db.expunge(row)
            return row

    async def test_list_repos_desc_without_stargazers_count(self) -> None:
        first, second = self._seed_repo(name="first"), self._seed_repo(name="second")
        resp = await self.client.get("/api/repos")
        self.assertEqual(resp.status_code, 200)
        items = resp.json()
        ids = [item["id"] for item in items]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertLess(ids.index(second.id), ids.index(first.id))
        self.assertTrue(all("stargazers_count" not in item for item in items))

    async def test_sync_updates_rename_and_metadata_without_duplicate(self) -> None:
        repo = self._seed_repo()
        expected = ("new-org", "new-repo", "new desc", "Rust", "main")
        payload = _repo_payload(repo.github_id, *expected)
        with patch.object(GitHubClient, "get_repo_by_id", new=AsyncMock(return_value=payload)) as mock_get:
            resp = await self.client.post(f"/api/repos/{repo.id}/sync")
        self.assertEqual(resp.status_code, 200)
        mock_get.assert_awaited_once_with(repo.github_id)
        body = resp.json()
        self.assertEqual((body["id"], body["github_id"]), (repo.id, repo.github_id))
        self.assertEqual((body["owner"], body["name"], body["description"], body["language"], body["default_branch"]), expected)
        self.assertNotIn("stargazers_count", body)
        with SessionLocal() as db:
            count = db.scalar(select(func.count()).select_from(Repository).where(Repository.github_id == repo.github_id))
        saved = self._get_repo(repo.id)
        self.assertEqual(count, 1)
        self.assertEqual((saved.owner, saved.name, saved.description, saved.language, saved.default_branch), expected)
        self.assertEqual(saved.created_at, repo.created_at)
        self.assertGreater(saved.updated_at, repo.updated_at)

    async def test_sync_errors_do_not_pollute_record(self) -> None:
        repo = self._seed_repo()
        wrong_id = _repo_payload(repo.github_id ^ 1, "bad-org", "bad-repo", "bad", "C", "dev")
        cases = [
            ("wrong_github_id", AsyncMock(return_value=wrong_id), 502),
            ("timeout", AsyncMock(side_effect=httpx.ReadTimeout("timeout")), 504),
        ]
        for label, mock_fn, expected_status in cases:
            with self.subTest(case=label):
                with patch.object(GitHubClient, "get_repo_by_id", new=mock_fn):
                    resp = await self.client.post(f"/api/repos/{repo.id}/sync")
                self.assertEqual(resp.status_code, expected_status)
                mock_fn.assert_awaited_once_with(repo.github_id)
                self.assertEqual(_snapshot(self._get_repo(repo.id)), _snapshot(repo))

    async def test_sync_missing_local_repo_returns_404_without_upstream(self) -> None:
        with patch.object(GitHubClient, "get_repo_by_id", new=AsyncMock()) as mock_get:
            resp = await self.client.post(f"/api/repos/{2**63 - 1}/sync")
        self.assertEqual(resp.status_code, 404)
        mock_get.assert_not_called()
