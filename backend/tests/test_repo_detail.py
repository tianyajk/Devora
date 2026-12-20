import os
import random
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.main import app
from app.models.repository import Repository


def _mock_session_factory(session: MagicMock) -> MagicMock:
    cm = MagicMock()
    cm.__enter__.return_value = session
    cm.__exit__.return_value = None
    return MagicMock(return_value=cm)


class RepoDetailTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()

    async def test_invalid_repo_id_returns_422(self) -> None:
        with patch("app.services.repos.SessionLocal") as mock_session:
            for bad_id in ("abc", 0, -1, 2**63):
                with self.subTest(repo_id=bad_id):
                    response = await self.client.get(f"/api/repos/{bad_id}")
                    self.assertEqual(response.status_code, 422)
            mock_session.assert_not_called()

    async def test_missing_repo_returns_404(self) -> None:
        session = MagicMock()
        session.get.return_value = None
        with patch("app.services.repos.SessionLocal", _mock_session_factory(session)):
            response = await self.client.get("/api/repos/123")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "仓库不存在或已移除"})
        session.get.assert_called_once_with(Repository, 123)

    async def test_sql_error_returns_503_without_leaking_details(self) -> None:
        session = MagicMock()
        session.get.side_effect = SQLAlchemyError("internal-db-secret")
        with patch("app.services.repos.SessionLocal", _mock_session_factory(session)):
            response = await self.client.get("/api/repos/123")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "读取仓库详情失败，请稍后重试"})
        self.assertNotIn("internal-db-secret", response.text)

    @unittest.skipUnless(
        os.getenv("RUN_DB_TESTS") == "1",
        "set RUN_DB_TESTS=1 to run DB integration tests",
    )
    async def test_db_repo_detail_and_404_after_delete(self) -> None:
        github_id = random.randint(10**12, 2**63 - 1)
        repo_id: int | None = None
        try:
            with SessionLocal() as db:
                repo = Repository(
                    github_id=github_id,
                    owner="test-owner",
                    name=f"repo-{github_id}",
                    description="detail test repo",
                    language="Python",
                    default_branch="main",
                )
                db.add(repo)
                db.commit()
                db.refresh(repo)
                repo_id = repo.id
                created_at = repo.created_at
                updated_at = repo.updated_at

            response = await self.client.get(f"/api/repos/{repo_id}")
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(
                set(body.keys()),
                {
                    "id",
                    "github_id",
                    "owner",
                    "name",
                    "description",
                    "language",
                    "default_branch",
                    "created_at",
                    "updated_at",
                },
            )
            self.assertEqual(body["id"], repo_id)
            self.assertEqual(body["github_id"], github_id)
            self.assertNotEqual(body["id"], body["github_id"])
            self.assertEqual(body["owner"], "test-owner")
            self.assertEqual(body["name"], f"repo-{github_id}")
            self.assertEqual(body["description"], "detail test repo")
            self.assertEqual(body["language"], "Python")
            self.assertEqual(body["default_branch"], "main")
            self.assertEqual(
                datetime.fromisoformat(body["created_at"].replace("Z", "+00:00")),
                created_at,
            )
            self.assertEqual(
                datetime.fromisoformat(body["updated_at"].replace("Z", "+00:00")),
                updated_at,
            )

            by_github_id = await self.client.get(f"/api/repos/{github_id}")
            self.assertEqual(by_github_id.status_code, 404)

            with SessionLocal() as db:
                row = db.get(Repository, repo_id)
                if row is not None:
                    db.delete(row)
                    db.commit()

            after_delete = await self.client.get(f"/api/repos/{repo_id}")
            self.assertEqual(after_delete.status_code, 404)
            self.assertEqual(after_delete.json(), {"detail": "仓库不存在或已移除"})
        finally:
            if repo_id is not None:
                with SessionLocal() as db:
                    row = db.get(Repository, repo_id)
                    if row is not None:
                        db.delete(row)
                        db.commit()


if __name__ == "__main__":
    unittest.main()
