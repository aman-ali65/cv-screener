"""Tests for the Self-Learner vs. Course / Tutorial Follower Evaluation Engine."""
import unittest
from self_learner import calculate_self_learner_score, _is_tutorial_clone, _is_valid_live_url


class TestSelfLearnerEvaluation(unittest.TestCase):
    """Verifies edge cases EC-01 through EC-10 for the Self-Learner Engine."""

    def test_ec01_no_github_profile_fallback(self):
        """EC-01: No GitHub profile or not found should cap score at max 35 without crashing."""
        res = calculate_self_learner_score(
            ex={"text": "Software developer with experience in Python and Flask."},
            gh=None,
            heur={},
            cv_repo_links=[],
        )
        self.assertLessEqual(res["total"], 35)
        self.assertIn("pillars", res)
        self.assertIn("verdict_label", res)

    def test_ec02_certificate_collector_zero_code(self):
        """EC-02: 10 certificates with zero original code triggers Penalty D3 (-15 pts)."""
        cv_text = "Certificates: Coursera Machine Learning, Udemy Python Bootcamp, edX CS50, DataCamp Data Science."
        res = calculate_self_learner_score(
            ex={"text": cv_text},
            gh={"found": True, "repos": []},
            heur={},
        )
        self.assertLessEqual(res["total"], 29)
        self.assertEqual(res["badge_tone"], "stop")
        self.assertIn("Passive Certificate Collector", res["verdict_label"])
        self.assertEqual(res["pillars"]["overreliance_penalty"]["breakdown"]["certificate_hoarding"], 15)

    def test_ec03_single_day_academic_dump(self):
        """EC-03: Commits on 1 day with assignment dumps receives low craftsmanship and dump penalty."""
        gh = {
            "found": True,
            "repos": [
                {"name": "assignment-1", "description": "CS101 Homework", "size_kb": 20, "fork": False},
                {"name": "lab-2", "description": "Database lab submission", "size_kb": 15, "fork": False},
            ],
            "deep_audit": {
                "overall_authorship_percent": 100.0,
                "total_candidate_commits": 2,
                "audited_repos": [
                    {"name": "assignment-1", "commit_span_days": 0, "total_commits": 1, "candidate_commits": 1},
                    {"name": "lab-2", "commit_span_days": 0, "total_commits": 1, "candidate_commits": 1},
                ]
            }
        }
        res = calculate_self_learner_score(
            ex={"text": "Computer science student."},
            gh=gh,
            heur={},
        )
        self.assertLessEqual(res["total"], 30)
        self.assertGreater(res["pillars"]["overreliance_penalty"]["breakdown"]["assignment_dumps"], 0)

    def test_ec04_tutorial_clone_arsenal(self):
        """EC-04: Todo + Weather + Calculator + Netflix-clone incurs D1 penalty (-15 pts)."""
        gh = {
            "found": True,
            "repos": [
                {"name": "todo-app", "description": "React todo list", "size_kb": 30, "fork": False},
                {"name": "weather-forecast", "description": "Weather app with API", "size_kb": 25, "fork": False},
                {"name": "simple-calculator", "description": "Calculator", "size_kb": 10, "fork": False},
                {"name": "netflix-clone", "description": "Netflix clone with TMDB", "size_kb": 40, "fork": False},
            ],
            "deep_audit": {
                "overall_authorship_percent": 100.0,
                "total_candidate_commits": 8,
                "audited_repos": [
                    {"name": "todo-app", "commit_span_days": 2, "total_commits": 2, "candidate_commits": 2},
                ]
            }
        }
        res = calculate_self_learner_score(
            ex={"text": "Frontend developer portfolio."},
            gh=gh,
            heur={},
        )
        self.assertEqual(res["pillars"]["overreliance_penalty"]["breakdown"]["tutorial_clones"], 15)
        self.assertEqual(res["badge_tone"], "stop")

    def test_ec05_fork_hoarder_zero_authorship(self):
        """EC-05: 100% forked repos yields 0 for initiative and craftsmanship."""
        gh = {
            "found": True,
            "repos": [
                {"name": "fastapi", "description": "Forked from tiangolo", "size_kb": 5000, "fork": True},
                {"name": "react", "description": "Forked from facebook", "size_kb": 12000, "fork": True},
            ],
            "deep_audit": {
                "overall_authorship_percent": 0.0,
                "total_candidate_commits": 0,
                "audited_repos": []
            }
        }
        res = calculate_self_learner_score(
            ex={"text": "Experienced open source contributor."},
            gh=gh,
            heur={},
        )
        self.assertEqual(res["pillars"]["initiative"]["score"], 0)
        self.assertEqual(res["pillars"]["craftsmanship"]["score"], 0)
        self.assertLessEqual(res["total"], 25)

    def test_ec06_sole_fyp_across_4_year_degree(self):
        """EC-06: 4-year senior tenure with only 1 project triggers D4 penalty (-10 pts)."""
        gh = {
            "found": True,
            "repos": [
                {"name": "gradify-fyp", "description": "Final year project", "size_kb": 2500, "fork": False},
            ],
            "deep_audit": {
                "overall_authorship_percent": 100.0,
                "total_candidate_commits": 20,
                "audited_repos": [
                    {"name": "gradify-fyp", "commit_span_days": 35, "total_commits": 20, "candidate_commits": 20},
                ]
            }
        }
        res = calculate_self_learner_score(
            ex={"text": "Final Year Student at FAST 2022-2026. Only completed FYP."},
            gh=gh,
            heur={"anomalies": {"senior_sparse_projects": True}},
            education_tenure={"tenure_years": 4, "is_current_student": True},
        )
        self.assertEqual(res["pillars"]["overreliance_penalty"]["breakdown"]["sole_fyp"], 10)

    def test_ec07_high_output_autodidact(self):
        """EC-07: Authentic independent projects with modern stack and live demos scores 85+."""
        gh = {
            "found": True,
            "metrics": {"active_days_90d": 12},
            "repos": [
                {"name": "legalbot-pk", "description": "RAG law assistant with FAISS", "size_kb": 800, "fork": False, "homepage": "https://legalbot.streamlit.app"},
                {"name": "diabetes-ml", "description": "Scikit-learn model with Streamlit", "size_kb": 1200, "fork": False, "homepage": "https://diabetes-model.streamlit.app"},
                {"name": "property-scraper", "description": "Web automation scraper with Selenium", "size_kb": 300, "fork": False},
                {"name": "mcp-agent-cli", "description": "Model Context Protocol CLI tool", "size_kb": 450, "fork": False},
            ],
            "deep_audit": {
                "overall_authorship_percent": 100.0,
                "total_candidate_commits": 42,
                "verified_manifest_skills": ["faiss-cpu", "scikit-learn", "streamlit", "google-genai"],
                "audited_repos": [
                    {
                        "name": "legalbot-pk",
                        "commit_span_days": 45,
                        "total_commits": 20,
                        "candidate_commits": 20,
                        "dependencies": ["faiss-cpu", "google-genai"],
                    },
                    {
                        "name": "diabetes-ml",
                        "commit_span_days": 30,
                        "total_commits": 16,
                        "candidate_commits": 16,
                        "dependencies": ["scikit-learn", "streamlit"],
                    }
                ]
            }
        }
        res = calculate_self_learner_score(
            ex={"text": "Built LegalBot PK using FAISS and Streamlit."},
            gh=gh,
            heur={},
        )
        self.assertGreaterEqual(res["total"], 85)
        self.assertEqual(res["badge_tone"], "go")
        self.assertIn("Pure Autodidact", res["verdict_label"])

    def test_ec08_exclusion_modifiers_avoid_false_positive(self):
        """EC-08: weather-satellite-telemetry-engine is NOT treated as a tutorial clone."""
        self.assertFalse(_is_tutorial_clone("weather-satellite-telemetry-engine", "NASA telemetry scraper"))
        self.assertTrue(_is_tutorial_clone("weather-app", "Simple weather forecast"))

    def test_ec09_manifest_verified_vs_text_only(self):
        """EC-09: Manifest-verified packages award higher Pillar B score than text alone."""
        gh_manifest = {
            "found": True,
            "repos": [{"name": "ai-tool", "description": "tool", "size_kb": 100, "fork": False}],
            "deep_audit": {
                "verified_manifest_skills": ["faiss-cpu", "chromadb", "langchain"],
                "audited_repos": [{"name": "ai-tool", "dependencies": ["faiss-cpu", "chromadb", "langchain"]}],
            }
        }
        res_manifest = calculate_self_learner_score(ex={"text": "ai engineer"}, gh=gh_manifest, heur={})

        gh_text_only = {
            "found": True,
            "repos": [{"name": "ai-tool", "description": "tool", "size_kb": 100, "fork": False}],
            "deep_audit": {"verified_manifest_skills": [], "audited_repos": []}
        }
        res_text_only = calculate_self_learner_score(ex={"text": "I know faiss, chromadb, and langchain."}, gh=gh_text_only, heur={})

        self.assertGreater(
            res_manifest["pillars"]["tech_exploration"]["breakdown"]["manifest_verified"],
            res_text_only["pillars"]["tech_exploration"]["breakdown"]["manifest_verified"]
        )

    def test_ec10_live_url_extraction_validation(self):
        """EC-10: Validates real deployment domains while rejecting localhost and dummy links."""
        self.assertTrue(_is_valid_live_url("https://my-app.vercel.app"))
        self.assertTrue(_is_valid_live_url("https://diabetes-model.streamlit.app"))
        self.assertTrue(_is_valid_live_url("https://portfolio.dev"))
        self.assertFalse(_is_valid_live_url("http://localhost:3000"))
        self.assertFalse(_is_valid_live_url("http://127.0.0.1:8000"))
        self.assertFalse(_is_valid_live_url("https://example.com"))


if __name__ == "__main__":
    unittest.main()
