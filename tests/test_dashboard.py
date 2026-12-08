import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard.py"


class DashboardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings = patch.dict(os.environ, {"PRICING_REVIEW_DB": str(Path(directory.name) / "reviews.sqlite3")})
        settings.start()
        self.addCleanup(settings.stop)
        self.app = AppTest.from_file(str(DASHBOARD), default_timeout=15).run()
        self.assertFalse(self.app.exception)

    def metric(self, label):
        return next(metric.value for metric in self.app.metric if metric.label == label)

    def test_uk_demo_and_review(self):
        self.assertEqual(self.metric("Recommended price"), "£13.20")
        self.assertEqual(self.metric("Weekly contribution"), "£520.07")
        self.assertEqual(self.metric("Profitable cases"), "3 / 4")
        self.app.button[0].click().run()
        self.assertIn("Saved for £13.20", self.app.success[0].value)
        self.app.number_input(key="uk_units").set_value(80.0).run()
        self.assertFalse(self.app.success)

    def test_oidc_requires_sign_in_and_gives_viewers_read_only_access(self):
        settings = {
            "PRICING_ACCESS_MODE": "oidc",
            "PRICING_OIDC_ISSUER": "https://issuer.example",
            "PRICING_OIDC_ROLES": '{"viewer-01":"viewer"}',
        }
        with patch.dict(os.environ, settings), patch("streamlit.user", SimpleNamespace(is_logged_in=False)):
            self.app.run()
            self.assertIn("Sign in", [button.label for button in self.app.button])
            self.assertFalse(self.app.tabs)
        signed_in = SimpleNamespace(is_logged_in=True, to_dict=lambda: {
            "iss": settings["PRICING_OIDC_ISSUER"], "sub": "viewer-01", "exp": time.time() + 300,
        })
        with patch.dict(os.environ, settings), patch("streamlit.user", signed_in):
            self.app.run()
            self.assertFalse(self.app.exception)
            self.assertEqual(self.metric("Recommended price"), "£13.20")
            self.assertNotIn("Save review", [button.label for button in self.app.button])
            self.assertNotIn("Save batch decision", [button.label for button in self.app.button])
            self.assertNotIn("Recent audit history", [entry.label for entry in self.app.expander])

    def test_oidc_reviewer_uses_authenticated_identity(self):
        issuer = "https://issuer.example"
        signed_in = SimpleNamespace(is_logged_in=True, to_dict=lambda: {
            "iss": issuer, "sub": "reviewer-01", "exp": time.time() + 300,
        })
        with patch.dict(os.environ, {
            "PRICING_ACCESS_MODE": "oidc", "PRICING_OIDC_ISSUER": issuer,
            "PRICING_OIDC_ROLES": '{"reviewer-01":"reviewer"}',
        }), patch("streamlit.user", signed_in):
            self.app.run()
            self.assertFalse(self.app.exception)
            self.assertNotIn("Reviewer", [field.label for field in self.app.text_input])
            next(button for button in self.app.button if button.label == "Save batch decision").click().run()
            self.assertTrue(any("Batch decision recorded." == entry.value for entry in self.app.success))
            from pricing.reviews import ReviewStore
            reviews = ReviewStore(Path(os.environ["PRICING_REVIEW_DB"])).recent()
            self.assertRegex(reviews[0]["reviewer"], r"^oidc:[0-9a-f]{64}$")

    def test_bundled_demos_render_in_each_business_tab(self):
        self.assertFalse(self.app.error)
        metrics = {tab.label: {metric.value for metric in tab.metric} for tab in self.app.tabs}
        self.assertIn("£13.20", metrics["Price simulator"])
        self.assertIn("GBP 1,754.82", metrics["Portfolio"])
        self.assertIn("GBP +77.19", metrics["Controlled pilot"])
        self.assertIn("GBP 2,777.50", metrics["Monitoring"])

    def test_missing_cost_withholds_profit_recommendation(self):
        self.app.checkbox(key="uk_cost_known").uncheck().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.metric("Current price"), "£12.00")
        self.assertEqual(self.metric("Weekly contribution"), "Unavailable")
        self.assertNotIn("Save review", [button.label for button in self.app.button])

    def test_invalid_price_is_reported_and_can_be_corrected(self):
        self.app.text_input(key="uk_candidates").set_value("bad price").run()
        self.assertFalse(self.app.exception)
        self.assertIn("Enter valid prices", self.app.error[0].value)
        self.app.text_input(key="uk_candidates").set_value("12.00, 13.20").run()
        self.assertFalse(self.app.error)
        self.assertEqual(self.metric("Recommended price"), "£13.20")


if __name__ == "__main__":
    unittest.main()
