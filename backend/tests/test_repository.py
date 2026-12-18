"""RUN_DB_TESTS=1 启用 PostgreSQL 集成测试。测试数据在事务结束时回滚。"""

import os
import unittest
from uuid import uuid4

from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.db.connection import engine
from app.db.session import SessionLocal
from app.models.repository import Repository


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "需启用 PostgreSQL 集成测试")
class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.addCleanup(self.db.close)
        self.github_id = uuid4().int >> 65

    def new_repo(self):
        return Repository(
            github_id=self.github_id,
            owner="example",
            name="demo",
            default_branch="main",
        )

    def test_table_contains_only_the_nine_planned_columns(self):
        columns = inspect(engine).get_columns("repositories", schema="devflow")
        expected = {
            "id", "github_id", "owner", "name", "description", "language",
            "default_branch", "created_at", "updated_at",
        }
        self.assertEqual({column["name"] for column in columns}, expected)

    def test_create_read_update_delete(self):
        repo = self.new_repo()
        self.db.add(repo)
        self.db.flush()
        self.assertIsInstance(repo.id, int)
        self.db.expunge_all()

        query = select(Repository).where(Repository.github_id == self.github_id)
        saved = self.db.scalars(query).one()
        self.assertEqual(saved.name, "demo")
        self.assertIsNone(saved.description)
        self.assertIsNone(saved.language)
        self.assertIsNotNone(saved.created_at.tzinfo)
        before = saved.updated_at

        saved.language = "Python"
        self.db.flush()
        self.db.refresh(saved)
        self.assertEqual(saved.language, "Python")
        self.assertGreater(saved.updated_at, before)

        self.db.delete(saved)
        self.db.flush()
        self.assertIsNone(self.db.scalar(query))

    def test_duplicate_github_id_is_rejected_even_after_rename(self):
        original = self.new_repo()
        renamed = self.new_repo()
        renamed.name = "renamed"
        self.db.add_all([original, renamed])
        with self.assertRaises(IntegrityError) as error:
            self.db.flush()
        self.assertEqual(error.exception.orig.diag.constraint_name, "uq_repositories_github_id")
