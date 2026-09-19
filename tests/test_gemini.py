import json
import os
import unittest
from unittest.mock import MagicMock, patch

from analyzer import (
    CV_CHARS,
    EVALUATION_SCHEMA,
    GH_CHARS,
    TOOL,
    AnalysisError,
    ConfigError,
    _clamp,
    _escape_xml,
    _github_for_prompt,
    analyze,
)


class TestGeminiAnalyzer(unittest.TestCase):
    # ----------------------------------------------------------------
    # 1. Analyzer Schema Definition
    # ----------------------------------------------------------------
    def test_evaluation_schema_structure(self):
        """EVALUATION_SCHEMA must define a valid Gemini structured JSON object schema."""
        self.assertEqual(EVALUATION_SCHEMA["type"].upper(), "OBJECT")
        self.assertIn("properties", EVALUATION_SCHEMA)
        self.assertIn("required", EVALUATION_SCHEMA)
        self.assertIs(TOOL, EVALUATION_SCHEMA)

        required_fields = {
            "name",
            "summary",
            "education",
            "experience",
            "skills",
            "top_projects",
            "passion_score",
            "passion_confidence",
            "passion_evidence",
            "cv_github_match",
            "red_flags",
            "green_flags",
            "interview_questions",
            "suggested_status",
            "suggested_reason",
        }
        self.assertTrue(
            required_fields.issubset(set(EVALUATION_SCHEMA["required"])),
            f"Missing required schema fields: {required_fields - set(EVALUATION_SCHEMA['required'])}",
        )

    def test_evaluation_schema_enums_and_types(self):
        """Schema properties must have correct types and allowed enum values."""
        props = EVALUATION_SCHEMA["properties"]

        # Enums
        self.assertEqual(props["passion_confidence"]["enum"], ["low", "medium", "high"])
        self.assertEqual(props["suggested_status"]["enum"], ["shortlist", "maybe", "reject"])

        # cv_github_match sub-schema
        match_schema = props["cv_github_match"]
        self.assertEqual(match_schema["type"].upper(), "OBJECT")
        self.assertEqual(
            match_schema["properties"]["verdict"]["enum"],
            ["strong_match", "partial_match", "mismatch", "insufficient_data"],
        )
        match_required = {"verdict", "score", "verified", "unverified", "contradictions", "notes"}
        self.assertEqual(set(match_schema["required"]), match_required)

        # top_projects item schema
        top_projects_items = props["top_projects"]["items"]
        self.assertEqual(set(top_projects_items["required"]), {"title", "what", "github_verified"})
        self.assertEqual(top_projects_items["properties"]["github_verified"]["enum"], ["yes", "no", "unknown"])

    # ----------------------------------------------------------------
    # 2. XML Escaping
    # ----------------------------------------------------------------
    def test_xml_escaping_special_characters(self):
        """Special XML characters (&, <, >) must be properly escaped."""
        self.assertEqual(_escape_xml("a & b"), "a &amp; b")
        self.assertEqual(_escape_xml("<tag>value</tag>"), "&lt;tag&gt;value&lt;/tag&gt;")
        self.assertEqual(_escape_xml("<script>&alert(1)</script>"), "&lt;script&gt;&amp;alert(1)&lt;/script&gt;")

    def test_xml_escaping_none_and_empty(self):
        """None or empty string should safely return an empty string."""
        self.assertEqual(_escape_xml(None), "")
        self.assertEqual(_escape_xml(""), "")

    def test_xml_escaping_clean_text_unchanged(self):
        """Text without XML characters should remain unchanged."""
        clean = "Normal resume content without XML markers."
        self.assertEqual(_escape_xml(clean), clean)

    # ----------------------------------------------------------------
    # 3. Prompt Construction & Truncation
    # ----------------------------------------------------------------
    def test_github_for_prompt_formatting(self):
        """_github_for_prompt should format repositories and cap descriptions/readmes."""
        long_desc = "A" * 300
        long_readme = "B" * 1000
        gh = {
            "profile": {"login": "testdev", "name": "Test Developer"},
            "metrics": {"original_repos": 1, "languages": ["Python"]},
            "repos": [
                {
                    "name": "sample-repo",
                    "fork": False,
                    "language": "Python",
                    "stars": 10,
                    "description": long_desc,
                    "homepage": "https://sample.com",
                    "size_kb": 120,
                    "pushed_at": "2026-01-15T10:00:00Z",
                    "created_at": "2025-01-15T10:00:00Z",
                    "has_readme": True,
                    "readme_excerpt": long_readme,
                }
            ],
        }
        res = _github_for_prompt(gh)
        data = json.loads(res)
        repo = data["repos"][0]

        # Truncation limits check
        self.assertEqual(len(repo["description"]), 160)
        self.assertEqual(len(repo["readme_excerpt"]), 500)
        self.assertEqual(repo["pushed_at"], "2026-01-15")
        self.assertTrue(len(res) <= GH_CHARS)

    def test_github_for_prompt_truncates_to_gh_chars(self):
        """Even with many repos, output should never exceed GH_CHARS."""
        repos = [
            {
                "name": f"repo-{i}",
                "fork": False,
                "language": "Go",
                "stars": i,
                "description": "Short desc",
                "homepage": None,
                "size_kb": 100,
                "pushed_at": "2026-01-01",
                "created_at": "2025-01-01",
                "has_readme": False,
                "readme_excerpt": "",
            }
            for i in range(30)
        ]
        gh = {"profile": {}, "metrics": {}, "repos": repos}
        res = _github_for_prompt(gh)
        self.assertLessEqual(len(res), GH_CHARS)

    # ----------------------------------------------------------------
    # 4. Response Parsing & Validation
    # ----------------------------------------------------------------
    def test_clamp_function(self):
        """_clamp should restrict values between lo and hi, returning None for invalid values."""
        self.assertEqual(_clamp(5), 5)
        self.assertEqual(_clamp(-2), 0)
        self.assertEqual(_clamp(15), 10)
        self.assertEqual(_clamp(0), 0)
        self.assertEqual(_clamp(10), 10)
        self.assertEqual(_clamp("7"), 7)
        self.assertIsNone(_clamp(None))
        self.assertIsNone(_clamp("invalid"))

    @patch.dict(os.environ, {}, clear=True)
    def test_analyze_missing_api_key_raises_config_error(self):
        """Missing GEMINI_API_KEY should immediately raise ConfigError."""
        with self.assertRaises(ConfigError):
            analyze("CV text", None, {}, None)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"})
    @patch("google.genai.Client")
    def test_analyze_gemini_response_parsing_and_defaults(self, mock_genai_client_class):
        """analyze should parse structured response from Gemini, clamp scores, and provide fallbacks."""
        mock_client = MagicMock()
        mock_genai_client_class.return_value = mock_client

        evaluation_data = {
            "name": "Jane Doe",
            "summary": "Experienced engineer.",
            "education": "BS CS",
            "experience": "Software Engineer at TechCorp",
            "skills": ["Python", "Docker"],
            "top_projects": [
                {"title": "App", "what": "Web app", "github_verified": "yes"}
            ],
            "passion_score": 12,  # Should be clamped to 10
            "passion_confidence": "high",
            "passion_evidence": "Steady commits over 2 years.",
            "cv_github_match": {
                "score": -1,  # Should be clamped to 0
                "verified": ["Python"],
                "unverified": [],
                "contradictions": [],
                # 'verdict' and 'notes' omitted to test defaults
            },
            "red_flags": None,  # Should default to []
            "green_flags": ["Great docs"],
            "interview_questions": ["Explain concurrency in Python"],
            "suggested_status": "shortlist",
            "suggested_reason": "Solid open source track record.",
        }

        mock_resp = MagicMock()
        mock_resp.text = json.dumps(evaluation_data)
        mock_client.models.generate_content.return_value = mock_resp

        result = analyze(
            cv_text="Jane Doe CV",
            gh={"found": True, "profile": {}, "metrics": {"languages": ["Python"]}, "repos": []},
            heuristics={"verified_languages": ["Python"]},
            username="janedoe",
            role_focus="Backend Developer",
        )

        # Check clamped scores
        self.assertEqual(result["passion_score"], 10)
        self.assertEqual(result["cv_github_match"]["score"], 0)

        # Check default values
        self.assertEqual(result["cv_github_match"]["verdict"], "insufficient_data")
        self.assertEqual(result["cv_github_match"]["notes"], "")
        self.assertEqual(result["red_flags"], [])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"})
    @patch("google.genai.Client")
    def test_analyze_gemini_markdown_codeblock_stripping(self, mock_genai_client_class):
        """analyze should strip markdown code fences (```json ... ```) returned by Gemini."""
        mock_client = MagicMock()
        mock_genai_client_class.return_value = mock_client

        evaluation_data = {
            "name": "Bob Smith",
            "summary": "Full stack engineer.",
            "education": "BS SE",
            "experience": "Dev at Startup",
            "skills": ["TypeScript"],
            "top_projects": [],
            "passion_score": 8,
            "passion_confidence": "medium",
            "passion_evidence": "Active GitHub profile.",
            "cv_github_match": {"verdict": "partial_match", "score": 7, "verified": [], "unverified": [], "contradictions": [], "notes": ""},
            "red_flags": [],
            "green_flags": [],
            "interview_questions": [],
            "suggested_status": "maybe",
            "suggested_reason": "Promising projects.",
        }

        mock_resp = MagicMock()
        mock_resp.text = f"```json\n{json.dumps(evaluation_data)}\n```"
        mock_client.models.generate_content.return_value = mock_resp

        result = analyze(
            cv_text="Bob Smith CV",
            gh=None,
            heuristics={},
            username=None,
        )
        self.assertEqual(result["name"], "Bob Smith")
        self.assertEqual(result["passion_score"], 8)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"})
    @patch("google.genai.Client")
    def test_analyze_invalid_response_raises_analysis_error(self, mock_genai_client_class):
        """If Gemini fails to return valid JSON, raise AnalysisError."""
        mock_client = MagicMock()
        mock_genai_client_class.return_value = mock_client

        mock_resp = MagicMock()
        mock_resp.text = "NOT JSON CONTENT"
        mock_client.models.generate_content.return_value = mock_resp

        with self.assertRaises(AnalysisError):
            analyze("CV text", None, {}, None)


if __name__ == "__main__":
    unittest.main()
