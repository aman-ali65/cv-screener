import unittest
from app import app, db


class TestAnalytics(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_analytics_page_renders_cleanly(self):
        res = self.client.get("/analytics")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")
        self.assertIn("Candidate Analytics", html)
        self.assertIn("chart-pipeline", html)
        self.assertIn("chart-scores", html)
        self.assertIn("chart-skills", html)
        self.assertIn("chart-cohorts", html)
        self.assertIn("chart-anomalies", html)
        self.assertIn("cdn.jsdelivr.net/npm/chart.js", html)
        self.assertIn("analytics.js", html)

    def test_analytics_api_endpoint(self):
        res = self.client.get("/api/analytics")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("total_candidates", data)
        self.assertIn("decision_breakdown", data)
        self.assertIn("score_distribution", data)
        self.assertIn("top_skills", data)
        self.assertIn("anomalies", data)
        self.assertIn("graduation_cohort", data)

    def test_navigation_includes_analytics_link(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn('href="/analytics"', res.data.decode("utf-8"))

        res_analytics = self.client.get("/analytics")
        html = res_analytics.data.decode("utf-8")
        self.assertIn('class="on"', html)
        self.assertIn('href="/analytics"', html)


if __name__ == "__main__":
    unittest.main()
