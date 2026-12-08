import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("ENABLE_API_DOCS", "false")

from fastapi.testclient import TestClient
from web.server import app, consume_oauth_state


class SecurityResponseTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint_has_security_headers(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_api_docs_are_not_exposed_by_default(self):
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/openapi.json").status_code, 404)

    def test_oauth_state_is_consumed_with_one_atomic_rpc(self):
        db = Mock()
        db.rpc.return_value.execute.return_value.data = [{
            "state_hash": "hashed-state",
            "provider": "instagram",
            "user_id": "00000000-0000-0000-0000-000000000001",
            "expires_at": "2099-01-01T00:00:00+00:00",
        }]
        row = consume_oauth_state(db, "a-valid-state-value", "instagram")
        self.assertEqual(row["provider"], "instagram")
        db.rpc.assert_called_once_with("reelspilot_consume_oauth_state", {
            "p_state_hash": __import__("hashlib").sha256(b"a-valid-state-value").hexdigest(),
            "p_provider": "instagram",
        })
        db.table.assert_not_called()

    def test_oauth_state_rejects_oversized_input_before_database_call(self):
        db = Mock()
        with self.assertRaises(Exception):
            consume_oauth_state(db, "x" * 257, "instagram")
        db.rpc.assert_not_called()


    @patch("web.server.current_user", return_value={"id": "00000000-0000-0000-0000-000000000001", "email": ""})
    @patch("web.server.db_client")
    def test_generation_uses_transactional_admission_rpc(self, db_client, current_user):
        db = db_client.return_value
        db.rpc.return_value.execute.return_value.data = {
            "status": "queued",
            "content_id": "00000000-0000-0000-0000-000000000002",
            "job_id": "00000000-0000-0000-0000-000000000003",
        }
        response = self.client.post("/api/generate", json={
            "prompt": "Explain a useful psychology concept.",
            "category": "psychology",
            "style": "cinematic",
            "language": "English",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "queued")
        self.assertEqual(db.rpc.call_args.args[0], "reelspilot_create_generation_job")

    @patch("web.server.current_user", return_value={"id": "00000000-0000-0000-0000-000000000001", "email": ""})
    @patch("web.server.db_client")
    def test_generation_limit_is_returned_as_rate_limit(self, db_client, current_user):
        db_client.return_value.rpc.return_value.execute.return_value.data = {
            "status": "active_limit"
        }
        response = self.client.post("/api/generate", json={
            "prompt": "Explain a useful psychology concept."
        })
        self.assertEqual(response.status_code, 429)

    @patch("web.server.current_user", return_value={"id": "00000000-0000-0000-0000-000000000001", "email": ""})
    @patch("web.server.db_client")
    def test_retry_uses_transactional_admission_rpc(self, db_client, current_user):
        db = db_client.return_value
        db.rpc.return_value.execute.return_value.data = {"status": "queued"}
        response = self.client.post(
            "/api/content/00000000-0000-0000-0000-000000000002/retry"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "queued")
        self.assertEqual(db.rpc.call_args.args[0], "reelspilot_retry_generation_job")

    @patch("web.server.current_user", return_value={"id": "00000000-0000-0000-0000-000000000001", "email": ""})
    @patch("web.server.db_client")
    def test_retry_rejects_cross_workspace_or_missing_content(self, db_client, current_user):
        db_client.return_value.rpc.return_value.execute.return_value.data = {
            "status": "not_found"
        }
        response = self.client.post(
            "/api/content/00000000-0000-0000-0000-000000000002/retry"
        )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
