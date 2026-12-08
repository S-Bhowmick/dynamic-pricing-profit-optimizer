import os
import unittest
from unittest.mock import patch

from pricing.access import access_settings, authorise, require_reviewer

OIDC = {
    "PRICING_ACCESS_MODE": "oidc",
    "PRICING_OIDC_ISSUER": "https://issuer.example",
    "PRICING_OIDC_ROLES": '{"viewer-01":"viewer","reviewer-01":"reviewer"}',
}
CLAIMS = {"iss": "https://issuer.example", "sub": "reviewer-01", "exp": 200}


class AccessTests(unittest.TestCase):
    def test_demo_keeps_local_reviews(self):
        self.assertEqual(authorise(access_settings({}), None, 100).role, "reviewer")

    def test_protected_mode_rejects_unsigned_unknown_expired_or_wrong_issuer(self):
        settings = access_settings(OIDC)
        for claims in (None, {**CLAIMS, "sub": "unknown"}, {**CLAIMS, "exp": 100},
                       {**CLAIMS, "iss": "https://another.example"}, {**CLAIMS, "exp": float("inf")}):
            with self.subTest(claims=claims), self.assertRaises(PermissionError):
                authorise(settings, claims, 100)

    def test_invalid_role_config_is_an_error(self):
        for raw in ('invalid', '{}', '{"user":"owner"}', '{"":"viewer"}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                access_settings({**OIDC, "PRICING_OIDC_ROLES": raw})

    def test_actions_recheck_current_role_and_expiry(self):
        initial = authorise(access_settings(OIDC), CLAIMS, 100)
        with patch.dict(os.environ, OIDC), patch("pricing.access.time.time", return_value=100):
            self.assertEqual(require_reviewer(initial).reviewer_id, initial.reviewer_id)
        updated = {**OIDC, "PRICING_OIDC_ROLES": '{"reviewer-01":"viewer"}'}
        with patch.dict(os.environ, updated), patch("pricing.access.time.time", return_value=100):
            with self.assertRaisesRegex(PermissionError, "Reviewer access"):
                require_reviewer(initial)
        with patch.dict(os.environ, OIDC), patch("pricing.access.time.time", return_value=200):
            with self.assertRaisesRegex(PermissionError, "expired"):
                require_reviewer(initial)


if __name__ == "__main__":
    unittest.main()
