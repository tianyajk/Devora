import asyncio
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
from sqlalchemy import delete, event, select
from sqlalchemy.exc import SQLAlchemyError

from app.services.github.client import GitHubClient
from app.db.session import SessionLocal
from app.main import app
from app.models.repository import Repository

ENDPOINT = "/api/repos/connect"
URL = "https://github.com/example/demo"


class ConnectCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))
        self.fetch = self.enterContext(patch.object(GitHubClient, "get_repo"))

    async def connect(self, url=URL):
        return await self.client.post(ENDPOINT, json={"url": url})


class ConnectTests(ConnectCase):
    async def test_invalid_url_never_calls_github(self):
        for url in (
            "https://github.com.evil.test/org/repo", "https://github.com@evil.test/a/b",
            "http://github.com/org/repo", URL + "/issues", URL + "?x=1",
            "https://github.com/org/..", "https://github.com/org/%2F",
        ):
            with self.subTest(url=url):
                self.assertEqual((await self.connect(url)).status_code, 422)
        self.fetch.assert_not_awaited()

    async def test_upstream_errors_never_start_a_transaction(self):
        req = httpx.Request("GET", URL)
        missing = httpx.HTTPStatusError("missing", request=req, response=httpx.Response(404))
        self.fetch.side_effect = [missing, httpx.ReadTimeout("slow"), b"{}"]
        with patch.object(SessionLocal, "begin") as begin:
            for status in (404, 504, 502):
                self.assertEqual((await self.connect()).status_code, status)
            begin.assert_not_called()


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "需启用 PostgreSQL 集成测试")
class ConnectDatabaseTests(ConnectCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.github_id = uuid4().int >> 65
        self.fetch.return_value = json.dumps({
            "id": self.github_id, "name": "Demo", "full_name": "Example/Demo",
            "description": "demo", "language": None, "default_branch": "main",
            "stargazers_count": 100,
        }).encode()
        self.addCleanup(self.remove_test_row)

    def remove_test_row(self):
        with SessionLocal.begin() as session:
            session.execute(delete(Repository).where(Repository.github_id == self.github_id))

    def rows(self):
        with SessionLocal() as session:
            return session.scalars(
                select(Repository).where(Repository.github_id == self.github_id)
            ).all()

    async def test_connect_then_repeat(self):
        first = await self.connect(URL + ".git/")
        self.fetch.assert_awaited_once_with("example", "demo")
        second = await self.connect()
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        (row,) = self.rows()
        self.assertEqual(row.description, "demo")
        self.assertEqual(first.json(), {
            "id": row.id, "github_id": self.github_id, "owner": "Example",
            "name": "Demo", "language": None, "default_branch": "main", "created": True,
        })
        self.assertEqual(second.json(), {**first.json(), "created": False})

    async def test_inconsistent_github_data_is_not_saved(self):
        payload = json.loads(self.fetch.return_value)
        payload["full_name"] = "Example/OtherName"
        self.fetch.return_value = json.dumps(payload).encode()
        self.assertEqual((await self.connect()).status_code, 502)
        self.assertEqual(self.rows(), [])

    async def test_parallel_connect_creates_only_one_row(self):
        results = await asyncio.gather(*(self.connect() for _ in range(5)))
        self.assertEqual(sorted(r.status_code for r in results), [200, 200, 200, 200, 201])
        (row,) = self.rows()
        self.assertEqual({r.json()["id"] for r in results}, {row.id})
        self.assertEqual(sum(r.json()["created"] for r in results), 1)

    async def test_failed_commit_rolls_back_insert(self):
        def fail_before_commit(session):
            self.assertIsNotNone(session.scalar(
                select(Repository.id).where(Repository.github_id == self.github_id)
            ))
            raise SQLAlchemyError("simulated database error")

        event.listen(SessionLocal, "before_commit", fail_before_commit)
        try:
            result = await self.connect()
        finally:
            event.remove(SessionLocal, "before_commit", fail_before_commit)
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("simulated", result.text)
        self.assertEqual(self.rows(), [])
