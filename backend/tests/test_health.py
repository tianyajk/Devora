import unittest
from unittest.mock import patch

from fastapi import Response
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.health import health


class HealthTests(unittest.TestCase):
    @patch("app.db.connection.engine.connect")
    def test_database_online(self, connect):
        connect.return_value.__enter__.return_value.scalar.return_value = 1
        response = Response()
        result = health(response)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(result.backend and result.database)
        self.assertIsNotNone(result.database_ms)

    @patch("app.db.connection.engine.connect", side_effect=SQLAlchemyError("failed"))
    def test_database_down(self, connect):
        response = Response()
        result = health(response)
        self.assertEqual(response.status_code, 503)
        self.assertTrue(result.backend)
        self.assertFalse(result.database)
        self.assertIsNone(result.database_ms)
