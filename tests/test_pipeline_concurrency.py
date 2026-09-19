import json
import os
import unittest
from unittest.mock import MagicMock, patch

import analyzer
import db
import github_client
import pipeline


class TestPipelineConcurrency(unittest.TestCase):
    def setUp(self):
        db.init()
        # Create a sample candidate in DB
        self.cid = db.add_candidate("test_cv.pdf", "test_cv.pdf", "sample_hash_concurrency_123")
        if self.cid is None:
            # Hash might have existed, fetch or delete
            with db.connect() as c:
                row = c.execute("SELECT id FROM candidates WHERE file_hash='sample_hash_concurrency_123'").fetchone()
                if row:
                    self.cid = row["id"]

    def tearDown(self):
        if self.cid and db.get(self.cid):
            db.delete(self.cid)

    # ----------------------------------------------------------------
    # 1. In-Flight Deletion Guards
    # ----------------------------------------------------------------
    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_in_flight_deletion_before_step2_aborts(self, mock_analyze, mock_gh, mock_extract):
        """If candidate was deleted before Step 2, pipeline should abort immediately without calling GitHub API."""
        mock_extract.return_value = {
            "text": "Senior developer with extensive Python and Go experience. " * 5,
            "name": "Jane Doe",
            "email": "jane@example.com",
            "phone": "+1234567890",
            "linkedin_url": "https://linkedin.com/in/janedoe",
            "other_links": ["https://janedoe.dev"],
            "cv_repo_links": [],
            "github_username": "janedoe",
        }

        # Delete candidate right after extraction (simulating user deleting candidate in-flight)
        def delete_on_extract(*args, **kwargs):
            db.delete(self.cid)
            return mock_extract.return_value

        mock_extract.side_effect = delete_on_extract

        pipeline.run(self.cid)

        # GitHub API and Gemini/Claude API must not be called
        mock_gh.assert_not_called()
        mock_analyze.assert_not_called()
        self.assertIsNone(db.get(self.cid))

    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_in_flight_deletion_before_step4_aborts(self, mock_analyze, mock_gh, mock_extract):
        """If candidate was deleted before Step 4, pipeline should abort without calling Gemini / LLM API."""
        mock_extract.return_value = {
            "text": "Experienced Python Software Engineer. " * 5,
            "name": "Alice Smith",
            "email": "alice@example.com",
            "phone": "+1234567890",
            "linkedin_url": None,
            "other_links": [],
            "cv_repo_links": [],
            "github_username": "alicesmith",
        }
        mock_gh.return_value = {
            "found": True,
            "profile": {"login": "alicesmith", "name": "Alice"},
            "metrics": {
                "original_repos": 5, "days_since_last_push": 2, "active_days_90d": 20,
                "stars_total": 10, "languages": ["Python"]
            },
            "repos": [],
            "fetched_at": "2026-09-19T10:00:00+00:00"
        }

        # Delete candidate during Step 2 GitHub fetch
        def delete_during_gh(*args, **kwargs):
            db.delete(self.cid)
            return mock_gh.return_value

        mock_gh.side_effect = delete_during_gh

        pipeline.run(self.cid)

        # Gemini / LLM API must not be called
        mock_analyze.assert_not_called()
        self.assertIsNone(db.get(self.cid))

    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_in_flight_deletion_during_step4_aborts(self, mock_analyze, mock_gh, mock_extract):
        """If candidate was deleted while Gemini / LLM API call was in-flight, pipeline aborts cleanly."""
        mock_extract.return_value = {
            "text": "Backend Engineer with distributed systems expertise. " * 5,
            "name": "Bob Builder",
            "email": "bob@example.com",
            "phone": "+1234567890",
            "linkedin_url": None,
            "other_links": [],
            "cv_repo_links": [],
            "github_username": None,
        }

        # Delete candidate during analyze()
        def delete_during_analyze(*args, **kwargs):
            db.delete(self.cid)
            return {
                "passion_score": 8,
                "cv_github_match": {"verdict": "no_github", "score": None},
                "summary": "Solid engineer",
                "name": "Bob Builder",
            }

        mock_analyze.side_effect = delete_during_analyze

        pipeline.run(self.cid)

        # Database should remain None (not recreated or updated with orphaned record)
        self.assertIsNone(db.get(self.cid))

    # ----------------------------------------------------------------
    # 2. Manual GitHub Override State
    # ----------------------------------------------------------------
    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_manual_override_cleared_username_preserved(self, mock_analyze, mock_gh, mock_extract):
        """If github_manual is 1, an empty/None username is respected and not overwritten by CV extraction."""
        # Set manual override to True with empty username (user explicitly cleared it)
        db.update(self.cid, github_manual=1, github_username=None)

        mock_extract.return_value = {
            "text": "Developer CV text content. " * 5,
            "name": "Charlie Chaplin",
            "email": "charlie@example.com",
            "phone": "+1234567890",
            "linkedin_url": None,
            "other_links": [],
            "cv_repo_links": [],
            "github_username": "extracted_auto_handle",  # Auto-extraction found a handle in CV
        }
        mock_analyze.return_value = {
            "passion_score": 7,
            "cv_github_match": {"verdict": "no_github", "score": None},
            "summary": "Competent builder",
            "name": "Charlie Chaplin",
        }

        pipeline.run(self.cid)

        cand = db.get(self.cid)
        # Must NOT be 'extracted_auto_handle'
        self.assertIsNone(cand["github_username"])
        self.assertEqual(cand["github_manual"], 1)
        mock_gh.assert_not_called()

    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_manual_override_explicit_username_used(self, mock_analyze, mock_gh, mock_extract):
        """If github_manual is 1 with a custom username, it is used instead of CV extraction."""
        db.update(self.cid, github_manual=1, github_username="manual_custom_handle")

        mock_extract.return_value = {
            "text": "Developer CV text content. " * 5,
            "name": "Dave Developer",
            "email": "dave@example.com",
            "phone": "+1234567890",
            "linkedin_url": None,
            "other_links": [],
            "cv_repo_links": [],
            "github_username": "stray_cv_handle",
        }
        mock_gh.return_value = {
            "found": True,
            "profile": {"login": "manual_custom_handle"},
            "metrics": {
                "original_repos": 1, "days_since_last_push": 1, "active_days_90d": 1,
                "stars_total": 0, "languages": []
            },
            "repos": [],
            "fetched_at": "2026-09-19T10:00:00+00:00"
        }
        mock_analyze.return_value = {
            "passion_score": 6,
            "cv_github_match": {"verdict": "consistent", "score": 7},
            "summary": "Great",
            "name": "Dave Developer",
        }

        pipeline.run(self.cid)

        cand = db.get(self.cid)
        self.assertEqual(cand["github_username"], "manual_custom_handle")
        mock_gh.assert_called_once_with("manual_custom_handle")

    # ----------------------------------------------------------------
    # 3. Partial Failure Protection
    # ----------------------------------------------------------------
    @patch("extract.extract_cv")
    @patch("github_client.fetch")
    @patch("analyzer.analyze")
    def test_partial_failure_gemini_api_preserves_earlier_stages(self, mock_analyze, mock_gh, mock_extract):
        """If Gemini / LLM API fails, earlier stages (CV text, links, heuristics) remain persisted."""
        cv_text = "Software Engineer with 5 years experience in building high concurrency services. " * 5
        mock_extract.return_value = {
            "text": cv_text,
            "name": "Eve Engineer",
            "email": "eve@example.com",
            "phone": "+1987654321",
            "linkedin_url": "https://linkedin.com/in/eve",
            "other_links": ["https://eve.tech"],
            "cv_repo_links": [{"owner": "eve", "repo": "concurrency"}],
            "github_username": "eve-eng",
        }
        mock_gh.return_value = {
            "found": True,
            "profile": {"login": "eve-eng", "name": "Eve"},
            "metrics": {
                "original_repos": 3, "days_since_last_push": 5, "active_days_90d": 15,
                "stars_total": 45, "languages": ["Go", "Python"]
            },
            "repos": [],
            "fetched_at": "2026-09-19T10:00:00+00:00"
        }

        # Simulate Gemini / Claude API rate limit or key failure
        mock_analyze.side_effect = analyzer.AnalysisError("API quota exceeded. Please retry later.")

        pipeline.run(self.cid)

        cand = db.get(self.cid)
        # Proc state must be error
        self.assertEqual(cand["proc_state"], "error")
        self.assertIn("API quota exceeded", cand["proc_error"])

        # Earlier stages must remain persisted in DB:
        self.assertEqual(cand["cv_text"], cv_text)
        self.assertEqual(cand["name"], "Eve Engineer")
        self.assertEqual(cand["email"], "eve@example.com")
        self.assertEqual(cand["phone"], "+1987654321")
        self.assertEqual(cand["github_username"], "eve-eng")
        self.assertEqual(cand["linkedin_url"], "https://linkedin.com/in/eve")
        self.assertIn("https://eve.tech", cand["links_json"])
        self.assertIn("concurrency", cand["cv_repo_links_json"])

        # GitHub fetched data must remain persisted:
        self.assertIsNotNone(cand["github_json"])
        self.assertIn("eve-eng", cand["github_json"])

        # Plain-code heuristics must remain persisted:
        self.assertIsNotNone(cand["heuristics_json"])
        heur = json.loads(cand["heuristics_json"])
        self.assertIsInstance(heur, dict)


if __name__ == "__main__":
    unittest.main()
