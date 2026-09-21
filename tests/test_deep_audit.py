import json
import unittest
from unittest.mock import MagicMock, patch

import app
import analyzer
from analyzer import is_generic_project_title, match_project_to_repo, verify_skills_against_manifests
import github_client
from github_client import (
    RateLimited,
    _is_candidate_commit,
    audit_repository,
    fetch,
    parse_package_json,
    parse_manifest,
    sanitize_requirements_txt,
)


class TestDeepAuditEdgeCases(unittest.TestCase):
    # ----------------------------------------------------------------
    # EC-01: Candidate has 0 original repos (only forks)
    # ----------------------------------------------------------------
    @patch("github_client._session")
    def test_ec01_zero_original_repos_only_forks(self, mock_session_fn):
        """EC-01: When candidate has 0 original repos (only forks), handle gracefully without crash."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {"login": "fork_master", "name": "Fork Master"}

        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = [
            {"name": "forked-repo-1", "fork": True, "size": 100, "pushed_at": "2024-01-01T00:00:00Z"},
            {"name": "forked-repo-2", "fork": True, "size": 200, "pushed_at": "2024-01-02T00:00:00Z"},
        ]

        def mock_get(url, **kw):
            r = MagicMock()
            r.headers = {}
            if "/users/fork_master/repos" in url:
                return repos_resp
            elif "/users/fork_master" in url:
                return user_resp
            r.status_code = 404
            return r

        session.get.side_effect = mock_get

        data = fetch("fork_master")
        self.assertTrue(data["found"])
        self.assertEqual(data["metrics"]["original_repos"], 0)
        self.assertEqual(data["metrics"]["forked_repos"], 2)
        da = data["deep_audit"]
        self.assertEqual(da["audited_repos"], [])
        self.assertEqual(da["overall_authorship_percent"], 0.0)
        self.assertEqual(da["iteration_level"], "none")

    # ----------------------------------------------------------------
    # EC-02: Commit author matching handles login, profile name, CV name, CV email
    # ----------------------------------------------------------------
    def test_ec02_commit_author_matching(self):
        """EC-02: Matches commits to candidate via login, profile name, CV name, and CV email."""
        # 1. Author login matches
        c1 = {"author": {"login": "janedoe"}, "commit": {}}
        self.assertTrue(_is_candidate_commit(c1, candidate_login="janedoe"))
        self.assertFalse(_is_candidate_commit(c1, candidate_login="otherdev"))

        # 2. Commit git author name matches CV name
        c2 = {"commit": {"author": {"name": "Jane Doe", "email": "unknown@domain.com"}}}
        self.assertTrue(_is_candidate_commit(c2, candidate_login="jdoe", cv_name="Jane Doe"))

        # 3. Commit git author email matches CV email
        c3 = {"commit": {"author": {"name": "Random Alias", "email": "jane@tech.org"}}}
        self.assertTrue(_is_candidate_commit(c3, candidate_login="jdoe", cv_email="jane@tech.org"))

        # 4. Committer git name matches GitHub profile name
        c4 = {"commit": {"committer": {"name": "Jane Doe", "email": "diff@domain.com"}}}
        self.assertTrue(_is_candidate_commit(c4, candidate_login="jdoe", gh_name="Jane Doe"))

        # 5. Non-matching author/committer returns False
        c5 = {"commit": {"author": {"name": "Bob Smith", "email": "bob@domain.com"}}}
        self.assertFalse(_is_candidate_commit(c5, candidate_login="janedoe", cv_name="Jane Doe", cv_email="jane@domain.com"))

    # ----------------------------------------------------------------
    # EC-03: Empty repo with 0 commits (409/404)
    # ----------------------------------------------------------------
    def test_ec03_empty_repo_409_conflict(self):
        """EC-03: Empty repo returning 409 Conflict is handled cleanly as zero_commits."""
        session = MagicMock()
        resp_409 = MagicMock(status_code=409)
        resp_409.headers = {}
        session.get.return_value = resp_409

        res = audit_repository(session, "testuser", "empty-repo", "testuser")
        self.assertEqual(res["total_commits"], 0)
        self.assertEqual(res["candidate_commits"], 0)
        self.assertEqual(res["candidate_authorship_pct"], 0.0)
        self.assertEqual(res["heuristic_status"], "zero_commits")

    # ----------------------------------------------------------------
    # EC-04: Enormous repos (>10k commits) bounded by per_page=100
    # ----------------------------------------------------------------
    def test_ec04_enormous_repos_bounded_per_page_100(self):
        """EC-04: Commits query is strictly bounded by per_page=100 on page 1."""
        session = MagicMock()
        calls = []

        def mock_get(url, **kw):
            calls.append((url, kw))
            r = MagicMock(status_code=200)
            r.headers = {}
            if "/commits" in url:
                r.json.return_value = [
                    {"author": {"login": "testuser"}, "commit": {"author": {"date": "2024-01-01T00:00:00Z"}}}
                    for _ in range(100)
                ]
            else:
                r.json.return_value = []
            return r

        session.get.side_effect = mock_get
        res = audit_repository(session, "testuser", "huge-repo", "testuser")

        commit_calls = [c for c in calls if "/commits" in c[0]]
        self.assertEqual(len(commit_calls), 1)
        self.assertEqual(commit_calls[0][1].get("params"), {"per_page": 100})
        self.assertEqual(res["total_commits"], 100)

    # ----------------------------------------------------------------
    # EC-05: Rate limit reached -> raises RateLimited immediately
    # ----------------------------------------------------------------
    def test_ec05_rate_limit_reached_raises_immediately(self):
        """EC-05: 429 or rate limit status raises RateLimited immediately."""
        session = MagicMock()
        r = MagicMock(status_code=429)
        r.headers = {"Retry-After": "45"}
        r.text = "Too Many Requests"
        session.get.return_value = r

        with self.assertRaises(RateLimited) as ctx:
            audit_repository(session, "testuser", "my-repo", "testuser")
        self.assertEqual(ctx.exception.retry_after, 45)

    # ----------------------------------------------------------------
    # EC-06: Malformed manifest JSON -> gracefully caught with fallback
    # ----------------------------------------------------------------
    def test_ec06_malformed_manifest_json(self):
        """EC-06: Malformed package.json returns empty list fallback without crashing."""
        malformed = '{"name": "app", "dependencies": {invalid json'
        self.assertEqual(parse_package_json(malformed), [])
        self.assertEqual(parse_package_json(""), [])
        self.assertEqual(parse_package_json(None), [])
        self.assertEqual(parse_package_json("123"), [])

        valid = '{"dependencies": {"react": "^18.2.0", "axios": "^1.0.0"}}'
        self.assertEqual(parse_package_json(valid), ["axios", "react"])

    # ----------------------------------------------------------------
    # EC-07: Sanitizer for requirements.txt
    # ----------------------------------------------------------------
    def test_ec07_sanitize_requirements_txt(self):
        """EC-07: Sanitizes versions, comments, pip flags, and bracket extras."""
        raw_reqs = """
        # Core requirements
        fastapi==0.104.1
        uvicorn[standard]>=0.24.0
        scikit-learn~=1.3.2
        torch!=2.0.0
        faiss-cpu; sys_platform == 'win32'
        -r base.txt
        -i https://pypi.org/simple
        --extra-index-url https://custom.pypi.org
        requests<=2.31.0
        """
        cleaned = sanitize_requirements_txt(raw_reqs)
        expected = ["faiss-cpu", "fastapi", "requests", "scikit-learn", "torch", "uvicorn"]
        self.assertEqual(cleaned, expected)

    # ----------------------------------------------------------------
    # EC-08: Generic CV titles rejected by fuzzy matcher
    # ----------------------------------------------------------------
    def test_ec08_generic_cv_titles_rejected(self):
        """EC-08: Generic titles like 'Project 1' or 'FYP' are rejected from matching."""
        generics = ["Project 1", "Project 2", "FYP", "Final Year Project", "Assignment 1", "Capstone", "Portfolio", "Test"]
        for g in generics:
            self.assertTrue(is_generic_project_title(g), f"Expected '{g}' to be recognized as generic")
            self.assertFalse(match_project_to_repo(g, "ecommerce-backend-v2"))
            self.assertFalse(match_project_to_repo(g, "fyp-final-submission"))

    # ----------------------------------------------------------------
    # EC-09: Fuzzy match "E-Commerce App" to "ecommerce-backend-v2"
    # ----------------------------------------------------------------
    def test_ec09_fuzzy_match_project_to_repo(self):
        """EC-09: Fuzzy matches legitimate project titles to repo names."""
        self.assertTrue(match_project_to_repo("E-Commerce App", "ecommerce-backend-v2"))
        self.assertTrue(match_project_to_repo("Chat Application", "chat-app-react"))
        self.assertTrue(match_project_to_repo("Neural Network Classifier", "neural-network-classifier"))
        self.assertTrue(match_project_to_repo("Smart Traffic System", "smart-traffic-iot"))

    # ----------------------------------------------------------------
    # EC-10: Private / deleted repo -> status="not_found", gracefully logged
    # ----------------------------------------------------------------
    def test_ec10_private_or_deleted_repo_not_found(self):
        """EC-10: 404 on repo check sets status='not_found' without crash."""
        session = MagicMock()
        resp_404 = MagicMock(status_code=404)
        resp_404.headers = {}
        session.get.return_value = resp_404

        res = audit_repository(session, "testuser", "deleted-or-private", "testuser")
        self.assertEqual(res["heuristic_status"], "not_found")
        self.assertEqual(res["total_commits"], 0)

    # ----------------------------------------------------------------
    # EC-11: Candidate has no GitHub link -> clean empty structure
    # ----------------------------------------------------------------
    def test_ec11_candidate_no_github_link(self):
        """EC-11: Candidate with no GitHub username produces clean empty audit structure."""
        data = fetch(None)
        self.assertFalse(data["found"])
        self.assertIn("deep_audit", data)
        self.assertEqual(data["deep_audit"]["audited_repos"], [])
        self.assertEqual(data["deep_audit"]["overall_authorship_percent"], 0.0)

        chk = analyzer.cross_check(cv_info={"text": "Software Engineer with Python skills", "projects": []}, username=None)
        self.assertIn("deep_audit", chk)
        self.assertEqual(chk["deep_audit"]["audited_repos"], [])

    # ----------------------------------------------------------------
    # EC-12: DB caching backwards-compatibility
    # ----------------------------------------------------------------
    def test_ec12_db_caching_backwards_compatibility(self):
        """EC-12: Legacy candidate row in DB without deep_audit fields produces clean defaults without KeyError."""
        legacy_candidate = {
            "id": 999,
            "filename": "candidate.pdf",
            "stored_name": "candidate.pdf",
            "name": "Alex Legacy",
            "email": "alex@legacy.com",
            "phone": None,
            "notes": None,
            "proc_state": "done",
            "proc_error": None,
            "status": "new",
            "passion_score": 7,
            "match_score": 8,
            "match_verdict": "strong_match",
            "summary": "Sample summary",
            "linkedin_url": None,
            "linkedin_checked": 0,
            "github_username": "alexlegacy",
            "github_manual": 0,
            "cv_text": "Sample resume text",
            "github_json": json.dumps({"found": True, "username": "alexlegacy", "metrics": {"languages": ["Python"]}, "repos": []}),
            "heuristics_json": json.dumps({"claimed_languages": ["Python"], "verified_languages": ["Python"]}),
            "analysis_json": json.dumps({"name": "Alex Legacy", "passion_score": 7}),
            "links_json": json.dumps([]),
            "cv_repo_links_json": json.dumps([]),
        }

        detail = app._detail(legacy_candidate)
        self.assertIn("deep_audit", detail)
        da = detail["deep_audit"]
        self.assertEqual(da["audited_repos"], [])
        self.assertEqual(da["overall_authorship_percent"], 0.0)
        self.assertEqual(da["total_commits_analyzed"], 0)
        self.assertEqual(da["iteration_level"], "none")

    # ----------------------------------------------------------------
    # Additional Verification: Heuristics & Manifest Verification
    # ----------------------------------------------------------------
    def test_manifest_skill_verification(self):
        """Skills claimed in CV text/list are verified against manifest dependencies."""
        cv_text = "Experienced in FastAPI, React, and Scikit-Learn with PyTorch"
        manifest_deps = ["fastapi", "react", "react-dom", "scikit-learn", "torch", "uvicorn"]
        verified = verify_skills_against_manifests(cv_text, manifest_deps)
        skills = {v["skill"] for v in verified}
        self.assertIn("Fastapi", skills)
        self.assertIn("React", skills)
        self.assertIn("Scikit-learn", skills)
        self.assertIn("Pytorch", skills)

    def test_code_dump_and_zero_authorship_flags_in_cross_check(self):
        """Single-commit code dumps and zero-authorship repos generate deterministic red flags."""
        gh_data = {
            "found": True,
            "metrics": {"languages": ["Python"]},
            "repos": [{"name": "repo-dump"}, {"name": "repo-zero"}],
            "deep_audit": {
                "audited_repos": [
                    {
                        "name": "repo-dump",
                        "total_commits": 1,
                        "candidate_commits": 1,
                        "heuristic_status": "single_commit_dump",
                    },
                    {
                        "name": "repo-zero",
                        "total_commits": 25,
                        "candidate_commits": 0,
                        "heuristic_status": "zero_candidate_commits",
                    },
                ],
                "overall_authorship_percent": 3.8,
                "iteration_level": "single_burst",
            }
        }
        res = analyzer.cross_check(cv_info={"text": "Dev resume", "projects": []}, gh=gh_data, username="testuser")
        red_flags_str = " ".join(res["red_flags"])
        self.assertIn("Code Dump Detected: Repository 'repo-dump'", red_flags_str)
        self.assertIn("Zero Authorship Anomaly: Candidate authored 0 of 25 commits in repository 'repo-zero'", red_flags_str)


if __name__ == "__main__":
    unittest.main()
