import email.utils
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import MagicMock, patch

import requests

import github_client
from github_client import RateLimited, GitHubError, fetch, _get, _dt, _days_ago, _parse_retry_after


class TestRateLimiting(unittest.TestCase):
    def test_secondary_rate_limit_403_with_abuse_message(self):
        """403 with non-zero remaining and secondary rate limit / abuse text raises RateLimited."""
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.headers = {"X-RateLimit-Remaining": "4950"}
        mock_resp.text = "You have exceeded a secondary rate limit. Please wait a few minutes before you try again."
        session = MagicMock()
        session.get.return_value = mock_resp

        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/users/testuser")

        err = ctx.exception
        self.assertIn("GitHub rate limit reached", str(err))
        self.assertIn("retry after 60s", str(err))
        self.assertEqual(err.retry_after, 60)
        self.assertEqual(err.retry_after_seconds, 60)

    def test_secondary_rate_limit_403_with_abuse_detection_text(self):
        """403 with abuse detection mechanism text raises RateLimited."""
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.headers = {"X-RateLimit-Remaining": "5000"}
        mock_resp.text = "You have triggered an abuse detection mechanism. Please wait a few minutes."
        session = MagicMock()
        session.get.return_value = mock_resp

        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/users/testuser")

        self.assertIn("retry after 60s", str(ctx.exception))

    def test_429_with_retry_after_header(self):
        """429 status code with Retry-After header raises RateLimited with exact duration."""
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.headers = {"Retry-After": "120"}
        mock_resp.text = "Too Many Requests"
        session = MagicMock()
        session.get.return_value = mock_resp

        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/users/testuser")

        err = ctx.exception
        self.assertIn("retry after 120s", str(err))
        self.assertEqual(err.retry_after, 120)

    def test_403_with_retry_after_http_date(self):
        """403 status code with Retry-After in HTTP-date format parses exact retry delta."""
        target_time = datetime.now(timezone.utc) + timedelta(seconds=75)
        http_date = email.utils.format_datetime(target_time)

        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.headers = {"Retry-After": http_date, "X-RateLimit-Remaining": "4900"}
        mock_resp.text = "rate limited"
        session = MagicMock()
        session.get.return_value = mock_resp

        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/users/testuser")

        err = ctx.exception
        self.assertTrue(70 <= err.retry_after <= 80)
        self.assertIn(f"retry after {err.retry_after}s", str(err))

    def test_primary_rate_limit_403_remaining_zero(self):
        """403 with X-RateLimit-Remaining: 0 uses X-RateLimit-Reset epoch."""
        future_epoch = int(datetime.now(timezone.utc).timestamp()) + 300
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.headers = {
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": str(future_epoch)
        }
        mock_resp.text = "API rate limit exceeded"
        session = MagicMock()
        session.get.return_value = mock_resp

        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/users/testuser")

        err = ctx.exception
        self.assertEqual(err.reset_epoch, future_epoch)
        self.assertTrue(295 <= err.retry_after <= 305)
        self.assertIn(f"retry after {err.retry_after}s", str(err))
        self.assertIn("resets around", str(err))

    def test_non_rate_limit_403(self):
        """403 for Bad Credentials or other non-rate-limit reasons does not raise RateLimited in _get."""
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.headers = {"X-RateLimit-Remaining": "5000"}
        mock_resp.text = '{"message": "Bad credentials"}'
        session = MagicMock()
        session.get.return_value = mock_resp

        # _get returns r without raising RateLimited
        r = _get(session, "https://api.github.com/users/testuser")
        self.assertEqual(r.status_code, 403)


class TestParallelReadmeFetching(unittest.TestCase):
    @patch("github_client._session")
    def test_parallel_readme_fetch_with_mixed_outcomes(self, mock_session_fn):
        """Top repos fetch concurrently; 200 excerpt saved, 404 and network errors handled without crash."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {"login": "octocat", "name": "The Octocat", "created_at": "2020-01-01T00:00:00Z"}

        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = [
            {"name": "repo-good", "fork": False, "pushed_at": "2024-01-01T00:00:00Z", "size": 10},
            {"name": "repo-missing-readme", "fork": False, "pushed_at": "2024-01-02T00:00:00Z", "size": 10},
            {"name": "repo-glitch", "fork": False, "pushed_at": "2024-01-03T00:00:00Z", "size": 10},
        ]

        events_resp = MagicMock(status_code=200)
        events_resp.json.return_value = []

        def mock_get(url, **kw):
            r = MagicMock()
            r.headers = {}
            if "/users/octocat/repos" in url:
                return repos_resp
            elif "/users/octocat/events" in url:
                return events_resp
            elif "/users/octocat" in url:
                return user_resp
            elif "/repos/octocat/repo-good/readme" in url:
                r.status_code = 200
                r.text = "# Awesome Project\nDetailed instructions."
                return r
            elif "/repos/octocat/repo-missing-readme/readme" in url:
                r.status_code = 404
                r.text = "Not Found"
                return r
            elif "/repos/octocat/repo-glitch/readme" in url:
                raise requests.RequestException("Connection timeout")
            r.status_code = 404
            return r

        session.get.side_effect = mock_get

        profile = fetch("octocat")
        self.assertTrue(profile["found"])
        repos = profile["repos"]
        self.assertEqual(len(repos), 3)

        good = next(r for r in repos if r["name"] == "repo-good")
        self.assertTrue(good["has_readme"])
        self.assertIn("Awesome Project", good["readme_excerpt"])

        missing = next(r for r in repos if r["name"] == "repo-missing-readme")
        self.assertFalse(missing["has_readme"])
        self.assertEqual(missing["readme_excerpt"], "")

        glitch = next(r for r in repos if r["name"] == "repo-glitch")
        self.assertFalse(glitch["has_readme"])
        self.assertEqual(glitch["readme_excerpt"], "")

    @patch("github_client._session")
    def test_parallel_readme_propagates_rate_limit(self, mock_session_fn):
        """When a thread encounters a rate limit while fetching READMEs, RateLimited is raised."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {"login": "octocat"}
        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = [
            {"name": "repo1", "fork": False, "pushed_at": "2024-01-01T00:00:00Z"},
            {"name": "repo2", "fork": False, "pushed_at": "2024-01-02T00:00:00Z"},
        ]

        def mock_get(url, **kw):
            r = MagicMock()
            r.headers = {}
            if "/users/octocat/repos" in url:
                return repos_resp
            elif "/users/octocat" in url:
                return user_resp
            elif "/readme" in url:
                r.status_code = 429
                r.headers = {"Retry-After": "60"}
                r.text = "rate limit"
                return r
            r.status_code = 200
            return r

        session.get.side_effect = mock_get

        with self.assertRaises(RateLimited):
            fetch("octocat")


class TestEdgeCaseDefenses(unittest.TestCase):
    @patch("github_client._session")
    def test_user_with_zero_repos(self, mock_session_fn):
        """User with 0 repos parses safely without throwing errors."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {
            "login": "newuser",
            "name": "New User",
            "bio": None,
            "created_at": "2023-05-01T12:00:00Z",
        }
        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = []
        events_resp = MagicMock(status_code=200)
        events_resp.json.return_value = []

        session.get.side_effect = lambda url, **kw: (
            user_resp if "/repos" not in url and "/events" not in url else
            (repos_resp if "/repos" in url else events_resp)
        )

        res = fetch("newuser")
        self.assertTrue(res["found"])
        self.assertEqual(res["metrics"]["public_repos"], 0)
        self.assertEqual(res["metrics"]["original_repos"], 0)
        self.assertIsNone(res["metrics"]["last_push"])
        self.assertIsNone(res["metrics"]["days_since_last_push"])
        self.assertEqual(res["metrics"]["languages"], {})
        self.assertEqual(res["repos"], [])
        self.assertEqual(res["profile"]["bio"], "")

    @patch("github_client._session")
    def test_user_with_null_bio_and_profile_fields(self, mock_session_fn):
        """Null bio, company, blog, email, location, followers handled safely."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {
            "login": "nullguy",
            "name": None,
            "bio": None,
            "company": None,
            "blog": None,
            "email": None,
            "location": None,
            "followers": None,
            "created_at": None,
        }
        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = []
        events_resp = MagicMock(status_code=200)
        events_resp.json.return_value = []

        session.get.side_effect = lambda url, **kw: (
            user_resp if "/repos" not in url and "/events" not in url else
            (repos_resp if "/repos" in url else events_resp)
        )

        res = fetch("nullguy")
        p = res["profile"]
        self.assertEqual(p["name"], "")
        self.assertEqual(p["bio"], "")
        self.assertEqual(p["company"], "")
        self.assertEqual(p["blog"], "")
        self.assertEqual(p["email"], "")
        self.assertEqual(p["location"], "")
        self.assertEqual(p["followers"], 0)
        self.assertIsNone(res["metrics"]["account_age_days"])

    @patch("github_client._session")
    def test_null_pushed_at_on_all_repos(self, mock_session_fn):
        """Repos with null pushed_at do not crash last_push or days_since_last_push calculation."""
        session = MagicMock()
        mock_session_fn.return_value = session

        user_resp = MagicMock(status_code=200)
        user_resp.json.return_value = {"login": "nopush"}
        repos_resp = MagicMock(status_code=200)
        repos_resp.json.return_value = [
            {"name": "empty1", "fork": False, "pushed_at": None, "size": 0, "language": None},
            {"name": "empty2", "fork": False, "pushed_at": None, "size": 0, "language": None},
        ]
        events_resp = MagicMock(status_code=200)
        events_resp.json.return_value = []

        def mock_get(url, **kw):
            r = MagicMock()
            r.headers = {}
            if "/users/nopush/repos" in url:
                return repos_resp
            elif "/users/nopush/events" in url:
                return events_resp
            elif "/users/nopush" in url:
                return user_resp
            elif "/readme" in url:
                r.status_code = 404
                return r
            r.status_code = 404
            return r

        session.get.side_effect = mock_get

        res = fetch("nopush")
        self.assertIsNone(res["metrics"]["last_push"])
        self.assertIsNone(res["metrics"]["days_since_last_push"])
        self.assertEqual(res["metrics"]["original_repos"], 2)
        self.assertEqual(res["metrics"]["empty_repos"], 2)

    def test_dt_and_days_ago_robustness(self):
        """_dt and _days_ago handle invalid strings, non-strings, and timezone mismatches safely."""
        self.assertIsNone(_dt(None))
        self.assertIsNone(_dt(""))
        self.assertIsNone(_dt(12345))
        self.assertIsNone(_dt("not-a-valid-date"))
        self.assertIsNone(_days_ago(None))
        self.assertIsNone(_days_ago("corrupted-date"))

        # Valid ISO timestamp
        d = _dt("2024-01-01T00:00:00Z")
        self.assertIsNotNone(d)
        self.assertGreater(_days_ago("2024-01-01T00:00:00Z"), 0)


if __name__ == "__main__":
    unittest.main()
