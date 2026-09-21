import unittest
import analyzer
import app
import db


class TestArchetypesAndPortfolio(unittest.TestCase):
    """Unit test suite covering Whole-Portfolio Repository Intelligence and Developer Archetype Classification.
    Tests all Edge Cases EC-01 through EC-10.
    """

    def test_ec01_no_github_link(self):
        """EC-01: Candidate has no GitHub link -> graceful empty portfolio stats, no crash."""
        breakdown = analyzer.calculate_portfolio_breakdown(None)
        self.assertEqual(breakdown["total_repos"], 0)
        self.assertEqual(breakdown["original_repos"], 0)
        self.assertEqual(breakdown["forked_repos"], 0)
        self.assertEqual(breakdown["empty_repos"], 0)
        self.assertEqual(breakdown["originality_pct"], 0.0)
        self.assertEqual(breakdown["quality_score"], 0)
        self.assertEqual(len(breakdown["languages"]), 0)
        self.assertEqual(breakdown["tier_counts"]["t1"], 0)

        # Cross check without github link
        out = analyzer.cross_check(cv_info={"text": "Software engineer proficient in Python"}, gh=None, username="")
        self.assertIn("portfolio_breakdown", out)
        self.assertIn("archetypes", out)
        self.assertEqual(out["portfolio_breakdown"]["total_repos"], 0)
        self.assertEqual(out["portfolio_breakdown"]["quality_score"], 0)

    def test_ec02_100_percent_forked_portfolio(self):
        """EC-02: 100% forked portfolio -> originality 0%, quality score <= 10, positive builder tags blocked."""
        gh = {
            "found": True,
            "username": "forkmaster",
            "repos": [
                {"name": f"fork-{i}", "fork": True, "size_kb": 200, "stars": 50, "language": "Python"}
                for i in range(5)
            ],
            "metrics": {"stars_total": 250},
        }
        deep_audit = {
            "audited_repos": [
                {"name": "fork-0", "is_fork": True, "candidate_commits": 30, "commit_span_days": 20}
            ],
            "total_candidate_commits": 30,
            "overall_authorship_percent": 80.0,
        }
        breakdown = analyzer.calculate_portfolio_breakdown(gh, deep_audit)
        self.assertEqual(breakdown["total_repos"], 5)
        self.assertEqual(breakdown["original_repos"], 0)
        self.assertEqual(breakdown["originality_pct"], 0.0)
        self.assertLessEqual(breakdown["quality_score"], 10)
        self.assertEqual(breakdown["tier_counts"]["t4"], 5)

        archetypes = analyzer.classify_developer_archetypes(gh, deep_audit=deep_audit)
        arch_ids = [a["id"] for a in archetypes]
        # Positive builder tags must be blocked
        self.assertNotIn("product_mindset", arch_ids)
        self.assertNotIn("hardworking_builder", arch_ids)
        self.assertNotIn("smart_worker", arch_ids)
        self.assertNotIn("polyglot_engineer", arch_ids)

    def test_ec03_single_massive_commit_dump(self):
        """EC-03: Single massive commit dump -> Tier 3/4, excluded from Hardworking Builder."""
        gh = {
            "found": True,
            "username": "dumper",
            "repos": [
                {"name": "big-dump", "fork": False, "size_kb": 500, "stars": 0, "language": "Python", "has_readme": True}
            ],
            "metrics": {"stars_total": 0, "active_days_90d": 1},
        }
        deep_audit = {
            "audited_repos": [
                {
                    "name": "big-dump",
                    "heuristic_status": "single_commit_dump",
                    "candidate_commits": 35,
                    "total_commits": 35,
                    "commit_span_days": 0,
                    "active_commit_days": 1,
                }
            ],
            "total_candidate_commits": 35,
            "overall_authorship_percent": 100.0,
        }
        breakdown = analyzer.calculate_portfolio_breakdown(gh, deep_audit)
        # Single commit dump must be placed in T3
        self.assertEqual(breakdown["tier_counts"]["t1"], 0)
        self.assertEqual(breakdown["tier_counts"]["t2"], 0)
        self.assertEqual(breakdown["tier_counts"]["t3"], 1)

        archetypes = analyzer.classify_developer_archetypes(gh, deep_audit=deep_audit)
        arch_ids = [a["id"] for a in archetypes]
        self.assertNotIn("hardworking_builder", arch_ids)

    def test_ec04_js_ts_overlap_same_family(self):
        """EC-04: JS + TS overlap -> grouped into same Web family, does not double-count for Polyglot."""
        self.assertEqual(analyzer.get_language_family("JavaScript"), "Web")
        self.assertEqual(analyzer.get_language_family("TypeScript"), "Web")

        # Candidate with only JS and TS
        gh_web_only = {
            "found": True,
            "username": "webdev",
            "repos": [
                {"name": "react-app", "fork": False, "size_kb": 50, "language": "JavaScript"},
                {"name": "ts-lib", "fork": False, "size_kb": 40, "language": "TypeScript"},
            ],
        }
        archs_web = analyzer.classify_developer_archetypes(gh_web_only)
        self.assertNotIn("polyglot_engineer", [a["id"] for a in archs_web])

        # Candidate with JS + Python (Dynamic/Data) + Go (Systems) -> 3 distinct families
        gh_poly = {
            "found": True,
            "username": "polyglot",
            "repos": [
                {"name": "react-app", "fork": False, "size_kb": 50, "language": "TypeScript"},
                {"name": "api-service", "fork": False, "size_kb": 60, "language": "Go"},
                {"name": "data-pipeline", "fork": False, "size_kb": 40, "language": "Python"},
            ],
        }
        archs_poly = analyzer.classify_developer_archetypes(gh_poly)
        self.assertIn("polyglot_engineer", [a["id"] for a in archs_poly])

    def test_ec05_ai_claims_without_code_blocked(self):
        """EC-05: AI claims without code -> blocked from AI Paglu, flagged as unbacked."""
        gh_empty = {
            "found": True,
            "username": "claimant",
            "repos": [{"name": "portfolio", "fork": False, "size_kb": 10, "language": "HTML"}],
        }
        heuristics_unbacked = {
            "anomalies": {"unbacked_ai_claims": True, "claims_ai": True},
        }
        archs = analyzer.classify_developer_archetypes(gh_empty, heuristics=heuristics_unbacked)
        self.assertNotIn("ai_paglu", [a["id"] for a in archs])

        # Now test authentic AI candidate with manifest dependencies
        deep_audit_ai = {
            "verified_manifest_skills": ["torch", "transformers"],
            "audited_repos": [{"name": "llm-agent", "dependencies": ["torch", "transformers"]}],
        }
        heuristics_backed = {
            "anomalies": {"unbacked_ai_claims": False, "claims_ai": True},
        }
        gh_ai = {
            "found": True,
            "username": "airesearcher",
            "repos": [{"name": "llm-agent", "fork": False, "size_kb": 120, "language": "Python"}],
        }
        archs_ai = analyzer.classify_developer_archetypes(gh_ai, deep_audit=deep_audit_ai, heuristics=heuristics_backed)
        self.assertIn("ai_paglu", [a["id"] for a in archs_ai])

    def test_ec06_localhost_fake_demo_urls_filtered(self):
        """EC-06: Localhost / fake demo URLs -> filtered out; only real live URLs count for Product Mindset."""
        gh_local = {
            "found": True,
            "username": "localdev",
            "repos": [
                {
                    "name": "fake-demo",
                    "fork": False,
                    "size_kb": 30,
                    "has_readme": True,
                    "homepage": "http://localhost:3000",
                    "language": "JavaScript",
                },
                {
                    "name": "ip-demo",
                    "fork": False,
                    "size_kb": 30,
                    "has_readme": True,
                    "homepage": "http://127.0.0.1:8000/app",
                    "language": "TypeScript",
                },
            ],
        }
        archs_local = analyzer.classify_developer_archetypes(gh_local)
        self.assertNotIn("product_mindset", [a["id"] for a in archs_local])

        # Valid production URL
        gh_live = {
            "found": True,
            "username": "realdev",
            "repos": [
                {
                    "name": "saas-app",
                    "fork": False,
                    "size_kb": 40,
                    "has_readme": True,
                    "homepage": "https://mysaas.vercel.app",
                    "language": "TypeScript",
                }
            ],
        }
        archs_live = analyzer.classify_developer_archetypes(gh_live)
        self.assertIn("product_mindset", [a["id"] for a in archs_live])

    def test_ec07_senior_with_high_star_fork(self):
        """EC-07: Senior with 1 high-star fork -> stars attributed to upstream, awards Coursework Bound."""
        gh = {
            "found": True,
            "username": "seniorfork",
            "repos": [
                {"name": "famous-repo", "fork": True, "size_kb": 8000, "stars": 4500, "language": "Python"}
            ],
            "metrics": {"stars_total": 4500},
        }
        heuristics = {
            "anomalies": {"senior_sparse_projects": True},
        }
        cv_info = {"education_tenure": {"tenure_years": 4}, "projects": []}

        breakdown = analyzer.calculate_portfolio_breakdown(gh)
        self.assertEqual(breakdown["original_repos"], 0)
        self.assertEqual(breakdown["tier_counts"]["t4"], 1)

        archs = analyzer.classify_developer_archetypes(
            gh,
            heuristics=heuristics,
            education_tenure={"tenure_years": 4},
            cv_info=cv_info,
        )
        arch_ids = [a["id"] for a in archs]
        self.assertIn("coursework_bound", arch_ids)

    def test_ec08_all_empty_repos_score_zero(self):
        """EC-08: All empty / 0 KB repos -> Tier 4, quality score 0."""
        gh = {
            "found": True,
            "username": "emptyuser",
            "repos": [
                {"name": "stub-1", "fork": False, "size_kb": 0, "stars": 0},
                {"name": "stub-2", "fork": False, "size_kb": 0, "stars": 0},
                {"name": "stub-3", "fork": False, "size_kb": 0, "stars": 0},
            ],
        }
        breakdown = analyzer.calculate_portfolio_breakdown(gh)
        self.assertEqual(breakdown["tier_counts"]["t4"], 3)
        self.assertEqual(breakdown["quality_score"], 0)

    def test_ec09_multi_archetype_coexistence(self):
        """EC-09: Multi-archetype coexistence -> cleanly renders multiple badges."""
        gh = {
            "found": True,
            "username": "starbuilder",
            "repos": [
                {
                    "name": "ai-saas",
                    "fork": False,
                    "size_kb": 120,
                    "has_readme": True,
                    "homepage": "https://ai-saas.com",
                    "language": "TypeScript",
                    "stars": 12,
                },
                {
                    "name": "fastapi-core",
                    "fork": False,
                    "size_kb": 80,
                    "has_readme": True,
                    "language": "Python",
                    "stars": 5,
                },
                {
                    "name": "rust-engine",
                    "fork": False,
                    "size_kb": 95,
                    "has_readme": True,
                    "language": "Rust",
                    "stars": 8,
                },
            ],
            "metrics": {"active_days_90d": 20, "stars_total": 25},
        }
        deep_audit = {
            "audited_repos": [
                {
                    "name": "ai-saas",
                    "heuristic_status": "authentic_original",
                    "candidate_commits": 30,
                    "total_commits": 35,
                    "commit_span_days": 25,
                    "active_commit_days": 8,
                    "dependencies": ["next", "tailwindcss", "prisma", "openai"],
                },
                {
                    "name": "fastapi-core",
                    "heuristic_status": "authentic_original",
                    "candidate_commits": 20,
                    "total_commits": 22,
                    "commit_span_days": 18,
                    "active_commit_days": 5,
                    "dependencies": ["fastapi", "torch"],
                },
            ],
            "total_candidate_commits": 50,
            "total_commits_analyzed": 57,
            "overall_authorship_percent": 87.7,
            "verified_manifest_skills": ["next", "tailwindcss", "prisma", "openai", "fastapi", "torch"],
        }
        heuristics = {"anomalies": {"unbacked_ai_claims": False}}

        archs = analyzer.classify_developer_archetypes(gh, deep_audit=deep_audit, heuristics=heuristics)
        arch_ids = {a["id"] for a in archs}

        self.assertIn("product_mindset", arch_ids)
        self.assertIn("hardworking_builder", arch_ids)
        self.assertIn("smart_worker", arch_ids)
        self.assertIn("ai_paglu", arch_ids)
        self.assertIn("polyglot_engineer", arch_ids)

    def test_ec10_cached_fallback_safe_get(self):
        """EC-10: Rate limit / cached data fallback -> safe dict .get() calls without 500 error."""
        # Malformed / empty inputs
        b1 = analyzer.calculate_portfolio_breakdown({})
        self.assertEqual(b1["quality_score"], 0)
        b2 = analyzer.calculate_portfolio_breakdown({"found": False})
        self.assertEqual(b2["quality_score"], 0)

        a1 = analyzer.classify_developer_archetypes(None, deep_audit=None, heuristics=None)
        self.assertEqual(a1, [])
        a2 = analyzer.classify_developer_archetypes({}, deep_audit={}, heuristics={"anomalies": None})
        self.assertEqual(a2, [])

        # App helper _light check with partial candidate dict
        c_partial = {
            "id": 999,
            "name": "Test Candidate",
            "filename": "test.pdf",
            "email": "test@example.com",
            "github_username": "octocat",
            "linkedin_url": None,
            "linkedin_checked": 0,
            "summary": "Summary",
            "passion_score": 7,
            "match_score": 8,
            "match_verdict": "strong_match",
            "status": "new",
            "proc_state": "done",
            "proc_error": None,
            "notes": None,
            "github_json": None,
            "heuristics_json": None,
            "analysis_json": None,
            "stored_name": "test.pdf",
            "github_manual": 0,
        }
        light_res = app._light(c_partial)
        self.assertIn("archetypes", light_res)
        self.assertIn("portfolio_breakdown", light_res)
        self.assertEqual(light_res["archetypes"], [])
        self.assertEqual(light_res["portfolio_breakdown"], {})


if __name__ == "__main__":
    unittest.main()
