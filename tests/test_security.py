import unittest
from unittest.mock import MagicMock, patch

import requests

from app import FORMULA_PREFIXES, app, normalize_text, safe_csv, sanitize_download_name
from github_client import GitHubError, RateLimited, _get


class TestSecurity(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    # ----------------------------------------------------------------
    # 1. CSV Formula Injection Escaping
    # ----------------------------------------------------------------
    def test_csv_formula_injection_escaping_prefixes(self):
        """Values starting with =, +, -, @, \\t, or \\r must be prefixed with a single quote."""
        dangerous_inputs = [
            "=SUM(A1:B10)",
            "+cmd|' /C calc'!A0",
            "-2+3*cmd|' /C calc'!A0",
            "@SUM(1,2)",
            "\t=1+1",
            "\r=1+1",
        ]
        for val in dangerous_inputs:
            with self.subTest(val=val):
                escaped = safe_csv(val)
                self.assertTrue(
                    escaped.startswith("'"),
                    f"Formula injection '{val}' was not escaped with leading single quote: '{escaped}'",
                )
                self.assertEqual(escaped, f"'{val}")

    def test_csv_formula_injection_leading_whitespace(self):
        """Values starting with leading spaces followed by a formula trigger must also be escaped."""
        inputs = [
            "   =1+1",
            "  +2+2",
            "   -3-3",
            "    @SUM",
        ]
        for val in inputs:
            with self.subTest(val=val):
                escaped = safe_csv(val)
                self.assertTrue(
                    escaped.startswith("'"),
                    f"Leading whitespace formula '{val}' was not escaped: '{escaped}'",
                )

    def test_csv_safe_values_unmodified(self):
        """Safe strings, numbers, and None should be properly formatted without unnecessary prefixes."""
        self.assertEqual(safe_csv("John Doe"), "John Doe")
        self.assertEqual(safe_csv("john.doe@example.com"), "john.doe@example.com")
        self.assertEqual(safe_csv("Python, Go, TypeScript"), "Python, Go, TypeScript")
        self.assertEqual(safe_csv(123), "123")
        self.assertEqual(safe_csv(None), "")

    def test_csv_normalize_text(self):
        """Newlines and carriage returns should be replaced with spaces."""
        self.assertEqual(normalize_text("Line 1\r\nLine 2\rLine 3\nLine 4"), "Line 1 Line 2 Line 3 Line 4")
        self.assertEqual(normalize_text(None), "")

    def test_export_csv_invalid_status_aborts_400(self):
        """Requesting export.csv with an invalid status filter should return 400 Bad Request."""
        res = self.client.get("/export.csv?status=invalid_status_inject")
        self.assertEqual(res.status_code, 400)

    def test_export_csv_sanitization(self):
        """Exported CSV must sanitize name, email, phone, notes, summary, skills, and red_flags."""
        import json
        import db
        cid = db.add_candidate("resume.pdf", "resume_stored.pdf", "hash_export_test")
        db.update(
            cid,
            name="=cmd|' /C calc'!A0",
            email="+attacker@evil.com",
            phone="-123456789",
            summary="@SUM(A1:A5)",
            notes="=HYPERLINK('http://evil.com')\r\nFirst line\rSecond line",
            analysis_json=json.dumps({
                "skills": ["=Python", "+Flask", "@AWS"],
                "red_flags": ["-Job Hopper", "\tGap in resume"],
            }),
        )
        try:
            resp = self.client.get("/export.csv")
            self.assertEqual(resp.status_code, 200)
            data = resp.data.decode("utf-8")
            self.assertIn("'=cmd|' /C calc'!A0", data)
            self.assertIn("'+attacker@evil.com", data)
            self.assertIn("'-123456789", data)
            self.assertIn("'@SUM(A1:A5)", data)
            self.assertIn("'=Python; '+Flask; '@AWS", data)
            self.assertIn("'-Job Hopper; '\tGap in resume", data)
            self.assertIn("'=HYPERLINK('http://evil.com') First line Second line", data)

            import csv
            import io
            rows = list(csv.reader(io.StringIO(data)))
            cand_row = next((r for r in rows if r and r[0] == str(cid)), None)
            self.assertIsNotNone(cand_row)
            # notes is column index 13 (last column)
            notes_val = cand_row[13]
            self.assertNotIn("\r", notes_val)
            self.assertNotIn("\n", notes_val)
            self.assertEqual(notes_val, "'=HYPERLINK('http://evil.com') First line Second line")
        finally:
            db.delete(cid)

    # ----------------------------------------------------------------
    # 2. Download Filename Sanitization
    # ----------------------------------------------------------------
    def test_cv_file_sanitized_download_name(self):
        """cv_file endpoint should sanitize filename in Content-Disposition against path traversal and CRLF."""
        import os
        import db
        test_stored = "test_download.txt"
        file_path = os.path.join(db.CV_DIR, test_stored)
        with open(file_path, "wb") as f:
            f.write(b"CV Content")
        cid = db.add_candidate("../../../malicious\r\nHeader.txt", test_stored, "hash_cv_dl_test")
        try:
            resp = self.client.get(f"/cv/{cid}")
            self.assertEqual(resp.status_code, 200)
            disp = resp.headers.get("Content-Disposition", "")
            self.assertIn("maliciousHeader.txt", disp)
            self.assertNotIn("\r", disp)
            self.assertNotIn("\n", disp)
            self.assertNotIn("..", disp)
        finally:
            db.delete(cid)
            try:
                os.remove(file_path)
            except OSError:
                pass

    def test_sanitize_download_name_path_traversal(self):
        """Path traversal sequences (../ and ..\\) should be stripped from download filenames."""
        traversal_samples = [
            ("../../etc/passwd", "passwd"),
            ("..\\..\\windows\\system32\\calc.exe", "calc.exe"),
            ("/var/log/cv.pdf", "cv.pdf"),
            ("C:\\Users\\Secret\\resume.pdf", "resume.pdf"),
        ]
        for raw, expected in traversal_samples:
            with self.subTest(raw=raw):
                cleaned = sanitize_download_name(raw)
                self.assertEqual(cleaned, expected)

    def test_sanitize_download_name_control_characters(self):
        """ASCII control characters (0-31, 127), null bytes, and CRLF must be removed."""
        bad_chars = "my\x00cv\r\nwith\x08control\x1bchars.pdf"
        cleaned = sanitize_download_name(bad_chars)
        self.assertEqual(cleaned, "mycvwithcontrolchars.pdf")

    def test_sanitize_download_name_quotes_and_slashes(self):
        """Double quotes, forward slashes, and backslashes must not be present in the filename."""
        raw = 'resume"file"/name.pdf'
        cleaned = sanitize_download_name(raw)
        self.assertNotIn('"', cleaned)
        self.assertNotIn('/', cleaned)
        self.assertNotIn('\\', cleaned)

    def test_sanitize_download_name_fallback_on_empty(self):
        """Empty, None, or dot-only filenames should fallback to 'download'."""
        fallbacks = ["", None, "...", "   ", "///", "\\\\\\", "\x00\x01\x02"]
        for raw in fallbacks:
            with self.subTest(raw=raw):
                cleaned = sanitize_download_name(raw)
                self.assertEqual(cleaned, "download")

    def test_cv_download_invalid_cid_aborts_400(self):
        """cv_file endpoint should reject non-integer or non-positive cid."""
        res = self.client.get("/cv/-1")
        self.assertEqual(res.status_code, 400)
        res = self.client.get("/cv/abc")
        self.assertEqual(res.status_code, 400)

    # ----------------------------------------------------------------
    # 3. Rate Limit Error Classification
    # ----------------------------------------------------------------
    def _mock_response(self, status_code, headers=None, text=""):
        resp = MagicMock(spec=requests.Response)
        resp.status_code = status_code
        resp.headers = headers or {}
        resp.text = text
        return resp

    def test_rate_limit_http_429(self):
        """HTTP 429 Too Many Requests must always raise RateLimited."""
        session = MagicMock()
        session.get.return_value = self._mock_response(429)
        with self.assertRaises(RateLimited):
            _get(session, "https://api.github.com/test")

    def test_rate_limit_http_403_zero_remaining(self):
        """HTTP 403 with X-RateLimit-Remaining: 0 must raise RateLimited."""
        session = MagicMock()
        session.get.return_value = self._mock_response(
            403,
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1735689600"},
        )
        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/test")
        self.assertIn("resets around", str(ctx.exception))

    def test_rate_limit_http_403_retry_after(self):
        """HTTP 403 with Retry-After header must raise RateLimited."""
        session = MagicMock()
        session.get.return_value = self._mock_response(
            403,
            headers={"Retry-After": "120"},
        )
        with self.assertRaises(RateLimited) as ctx:
            _get(session, "https://api.github.com/test")
        self.assertIn("retry after 120s", str(ctx.exception))

    def test_rate_limit_http_403_body_text_heuristics(self):
        """HTTP 403 containing 'secondary rate limit' or 'abuse' in body text must raise RateLimited."""
        for text in [
            "You have triggered an abuse detection mechanism.",
            "Please wait a few minutes before submitting more requests. (secondary rate limit)",
            "API rate limit exceeded for user.",
        ]:
            with self.subTest(text=text):
                session = MagicMock()
                session.get.return_value = self._mock_response(403, text=text)
                with self.assertRaises(RateLimited):
                    _get(session, "https://api.github.com/test")

    def test_non_rate_limit_http_403_returns_response(self):
        """HTTP 403 without rate limit indicators (e.g. basic Forbidden) should not raise RateLimited."""
        session = MagicMock()
        session.get.return_value = self._mock_response(
            403,
            headers={"X-RateLimit-Remaining": "50"},
            text="Resource forbidden for credentials",
        )
        resp = _get(session, "https://api.github.com/test")
        self.assertEqual(resp.status_code, 403)

    def test_network_failure_raises_github_error(self):
        """Network exceptions from requests should raise GitHubError, not RateLimited."""
        session = MagicMock()
        session.get.side_effect = requests.ConnectionError("Connection refused")
        with self.assertRaises(GitHubError) as ctx:
            _get(session, "https://api.github.com/test")
        self.assertNotIsInstance(ctx.exception, RateLimited)


    def test_api_bulk_status_error_boundaries(self):
        """Verify /api/bulk_status guards against malformed inputs and non-integer IDs."""
        import db
        cid1 = db.add_candidate("c1.pdf", "c1.pdf", "hash1_bulk_test")
        cid2 = db.add_candidate("c2.pdf", "c2.pdf", "hash2_bulk_test")
        try:
            # 1. Non-dict payloads
            self.assertEqual(self.client.post("/api/bulk_status", data="not json", content_type="application/json").status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json=[1, 2, 3]).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json="malformed string").status_code, 400)

            # 2. Invalid or missing status
            self.assertEqual(self.client.post("/api/bulk_status", json={"ids": [cid1]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"ids": [cid1], "status": "invalid"}).status_code, 400)

            # 3. Non-list ids
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": "1,2"}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": 123}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist"}).status_code, 400)

            # 4. Non-integer or malformed IDs in list
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, "two"]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, None]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, True]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, -5]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, 0]}).status_code, 400)
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, 1.5]}).status_code, 400)

            # 5. DoS prevention (list > 1000 items)
            large_list = list(range(1, 1002))
            self.assertEqual(self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": large_list}).status_code, 400)

            # 6. Valid bulk status update
            res = self.client.post("/api/bulk_status", json={"status": "shortlist", "ids": [cid1, cid2]})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json, {"ok": True})
            self.assertEqual(db.get(cid1)["status"], "shortlist")
            self.assertEqual(db.get(cid2)["status"], "shortlist")
        finally:
            db.delete(cid1)
            db.delete(cid2)

    def test_api_candidate_links_error_boundaries(self):
        """Verify /api/candidate/<cid>/links guards against malformed inputs and non-integer IDs."""
        import db
        cid = db.add_candidate("c.pdf", "c.pdf", "hash_links_test")
        try:
            with patch("app.enqueue"):
                # 1. Non-integer candidate ID in URL
                self.assertEqual(self.client.post("/api/candidate/abc/links", json={"github_username": "octocat"}).status_code, 400)
                self.assertEqual(self.client.post("/api/candidate/-1/links", json={"github_username": "octocat"}).status_code, 400)
                self.assertEqual(self.client.post("/api/candidate/0/links", json={"github_username": "octocat"}).status_code, 400)

                # 2. Non-existent candidate
                self.assertEqual(self.client.post("/api/candidate/999999/links", json={"github_username": "octocat"}).status_code, 404)

                # 3. Non-dict JSON payload
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json="invalid string").status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json=[1, 2, 3]).status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", data="not json", content_type="application/json").status_code, 400)

                # 4. Malformed / non-string fields
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"github_username": 12345}).status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"github_username": ["evil"]}).status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"linkedin_url": 98765}).status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"linkedin_url": {"url": "bad"}}).status_code, 400)

                # 5. DoS oversized inputs
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"github_username": "a" * 300}).status_code, 400)
                self.assertEqual(self.client.post(f"/api/candidate/{cid}/links", json={"linkedin_url": "https://" + "a" * 2500}).status_code, 400)

                # 6. Valid links update
                res = self.client.post(f"/api/candidate/{cid}/links", json={
                    "github_username": "https://github.com/torvalds",
                    "linkedin_url": "https://linkedin.com/in/linustorvalds",
                })
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json, {"ok": True})
                c = db.get(cid)
                self.assertEqual(c["github_username"], "torvalds")
                self.assertEqual(c["linkedin_url"], "https://linkedin.com/in/linustorvalds")
                self.assertEqual(c["github_manual"], 1)
        finally:
            db.delete(cid)


if __name__ == "__main__":
    unittest.main()
