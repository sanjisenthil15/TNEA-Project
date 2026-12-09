"""
=============================================================
Production Readiness, Security, Health, Storage & DB Tests
=============================================================
"""

import io
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as app_module
from app import app
from models.database import (
    init_auth_db,
    get_connection,
    create_user,
    set_user_premium_status,
    verify_and_activate_premium,
    _translate_qmarks_to_percent_s,
)


class TestProductionReadiness(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        init_auth_db()
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM users WHERE email = 'prod_test_user@test.com'")
        conn.commit()
        conn.close()

        cls.user_id = create_user("Prod Test User", "prod_test_user@test.com", "hash_prod")
        set_user_premium_status(cls.user_id, True)
        cls.client = app.test_client()

    def test_01_health_endpoint_returns_200_without_login(self):
        unauth = app.test_client()
        resp = unauth.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["reference_db"], "ok")
        self.assertEqual(data["user_db"], "ok")

    def test_02_security_headers_present(self):
        resp = self.client.get("/login")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(resp.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_03_csrf_blocks_missing_token_when_session_csrf_active(self):
        c = app.test_client()
        # Hit login page to initialize _csrf_token in session
        page = c.get("/login")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'name="csrf_token"', page.data)

        # Browser-origin POST without csrf_token must be rejected (403)
        bad_post = c.post(
            "/login",
            data={"email": "a@b.com", "password": "secret"},
            headers={"Origin": "http://localhost"},
        )
        self.assertEqual(bad_post.status_code, 403)

    def test_04_payment_enforces_server_side_price_and_valid_order(self):
        c = app.test_client()
        with c.session_transaction() as sess:
            sess["user_id"] = self.user_id
            sess["is_premium"] = 1

        # Tampered client amount is ignored; server enforces 200.0 INR
        r_order = c.post("/api/payment/create-order", json={"amount": 1.0, "currency": "USD"})
        self.assertEqual(r_order.status_code, 200)
        self.assertEqual(r_order.get_json()["amount"], 200.0)
        self.assertEqual(r_order.get_json()["currency"], "INR")

        # Forged unknown order_id is rejected
        r_bad_verify = c.post("/api/payment/verify", json={"order_id": "order_FORGED_999"})
        self.assertEqual(r_bad_verify.status_code, 400)
        self.assertFalse(verify_and_activate_premium(self.user_id, "order_DOES_NOT_EXIST"))

    def test_05_unauthenticated_api_returns_401_json(self):
        unauth = app.test_client()
        resp = unauth.get("/api/choice-list")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.get_json()["status"], "unauthenticated")

    def test_06_404_error_handler_hides_internals(self):
        c = app.test_client()
        with c.session_transaction() as sess:
            sess["user_id"] = self.user_id
            sess["is_premium"] = 1
        resp = c.get("/nonexistent-route-xyz")
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn(b"Traceback", resp.data)

        resp_api = c.get("/api/nonexistent-endpoint")
        self.assertEqual(resp_api.status_code, 404)
        self.assertEqual(resp_api.get_json()["status"], "error")

    def test_07_ai_chat_mocked_llm_works_and_rate_limit_enforced(self):
        c = app.test_client()
        with c.session_transaction() as sess:
            sess["user_id"] = self.user_id
            sess["user_name"] = "Prod Test User"
            sess["is_premium"] = 1

        with patch("app.get_career_assistant_response", return_value=("Mocked TNEA guidance reply.", ["Follow up 1"])):
            r1 = c.post("/career-guidance/assistant/chat", json={"message": "Explain CSE vs IT"})
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.get_json()["response"], "Mocked TNEA guidance reply.")

        # Test rate limiter blocks excessive bursts
        with patch.dict(os.environ, {"AI_RATE_LIMIT_PER_MIN": "1"}):
            with patch("app.get_career_assistant_response", return_value=("Reply", [])):
                # Force clear bucket for clean test
                with app_module._RATE_LOCK:
                    app_module._RATE_BUCKETS.pop(f"ai_min:{self.user_id}", None)
                ok_res = c.post("/career-guidance/assistant/chat", json={"message": "First"})
                self.assertEqual(ok_res.status_code, 200)
                blocked_res = c.post("/career-guidance/assistant/chat", json={"message": "Second"})
                self.assertEqual(blocked_res.status_code, 429)

    def test_08_postgres_placeholder_translator(self):
        sql = "SELECT * FROM users WHERE email = '?' AND name = ? AND id = ?"
        translated = _translate_qmarks_to_percent_s(sql)
        self.assertEqual(translated, "SELECT * FROM users WHERE email = '?' AND name = %s AND id = %s")


if __name__ == "__main__":
    unittest.main(verbosity=2)
