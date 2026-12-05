import unittest

from scripts.token_monitor import evaluate_token_expiry


class InstagramTokenExpiryTests(unittest.TestCase):
    def test_valid_token_with_more_than_fourteen_days_has_no_warning(self):
        result = evaluate_token_expiry(
            {"is_valid": True, "expires_at": 1000 + 30 * 86400},
            now=1000,
        )
        self.assertEqual(result["expires_in_days"], 30)
        self.assertEqual(result["warnings"], [])

    def test_token_within_fourteen_days_warns(self):
        result = evaluate_token_expiry(
            {
                "is_valid": True,
                "expires_at": 1000 + 10 * 86400,
                "data_access_expires_at": 1000 + 8 * 86400,
            },
            now=1000,
        )
        self.assertEqual(result["expires_in_days"], 10)
        self.assertEqual(result["data_access_expires_in_days"], 8)
        self.assertEqual(len(result["warnings"]), 2)

    def test_expired_token_fails(self):
        with self.assertRaisesRegex(RuntimeError, "has expired"):
            evaluate_token_expiry(
                {"is_valid": True, "expires_at": 999},
                now=1000,
            )

    def test_invalid_token_fails(self):
        with self.assertRaisesRegex(RuntimeError, "invalid"):
            evaluate_token_expiry({"is_valid": False}, now=1000)

    def test_missing_expiry_timestamp_is_reported_as_unknown(self):
        result = evaluate_token_expiry({"is_valid": True}, now=1000)
        self.assertIsNone(result["expires_in_days"])
        self.assertEqual(result["warnings"], [])


if __name__ == "__main__":
    unittest.main()
