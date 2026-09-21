"""Self-Learner vs. Course / Tutorial Follower Evaluation Engine.

Provides a deterministic, mathematically grounded 0-100 score (S_self)
that separates genuine autodidacts / independent builders from
passive tutorial and coursework followers.
"""
import re
from urllib.parse import urlparse

TUTORIAL_CLONE_PATTERNS = [
    r"\btodo\b|to-do|todo-?app|todo-?list",
    r"\bcalculator\b|calc-?app",
    r"\bweather\b|weather-?app|weather-?forecast",
    r"\btic-?tac-?toe\b",
    r"\bquiz-?app\b",
    r"\bcurrency-?converter\b",
    r"\bexpense-?tracker\b",
    r"\bnotes-?app\b|note-?taking",
    r"\bclock-?app\b|stopwatch|digital-?clock",
    r"\brandom-?quote|quote-?generator",
    r"\bpassword-?generator\b",
    r"\bbmi-?calculator\b",
    r"\bportfolio-?template\b",
    r"\bnetflix-?clone\b",
    r"\bspotify-?clone\b",
    r"\byoutube-?clone\b",
    r"\binstagram-?clone\b|insta-?clone",
    r"\bamazon-?clone\b",
    r"\btwitter-?clone\b|x-?clone",
    r"\bairbnb-?clone\b",
    r"\bwhatsapp-?clone\b",
    r"\buber-?clone\b",
    r"\btinder-?clone\b",
    r"\bfacebook-?clone\b",
    r"\btrello-?clone\b",
    r"\bslack-?clone\b",
    r"\bzoom-?clone\b",
]

TUTORIAL_CLONE_RE = re.compile("|".join(TUTORIAL_CLONE_PATTERNS), re.I)

TUTORIAL_EXCLUSIONS_RE = re.compile(
    r"telemetry|satellite|radar|enterprise|pipeline|distributed|microservice|sensor|iot|engine",
    re.I
)

COURSEWORK_PATTERNS = [
    r"\bassignment(?:s|\b|-|_|\d)",
    r"\blab(?:s|\b|-|_|\d)",
    r"\bhomework\b",
    r"\bcw\d+\b",
    r"\bcs\d{3,4}\b",
    r"\bcourse(?:work)?\b",
    r"\bclasswork\b",
    r"\blecture(?:s|\b|-|_|\d)",
    r"\bsemester(?:s|\b|-|_|\d)",
    r"\bpractice-?repo\b",
    r"\bhello-?world\b",
    r"\btest-?repo\b",
    r"\bmy-?first-?(?:repo|project|app)\b",
]

COURSEWORK_RE = re.compile("|".join(COURSEWORK_PATTERNS), re.I)

CERTIFICATE_PLATFORMS = [
    "coursera", "udemy", "edx", "udacity", "datacamp", "simplilearn",
    "freecodecamp", "codecademy", "pluralsight", "linkedin learning",
    "great learning", "upgrad", "alison", "futurelearn", "skillshare",
    "bootcamp", "certificate of completion", "verified certificate",
    "certified associate", "course certificate"
]

ADVANCED_TECH_DOMAINS = {
    "vector_search_rag": [
        "faiss", "faiss-cpu", "faiss-gpu", "chromadb", "chroma", "pinecone", "weaviate", "qdrant", "milvus",
        "langchain", "llamaindex", "rag", "sentence-transformers", "embedding", "vector search"
    ],
    "agentic_modern_ai": [
        "mcp", "model context protocol", "crewai", "autogen", "langgraph",
        "vllm", "ollama", "huggingface", "transformers", "lora", "fine-tuning",
        "prompt engineering", "openai", "gemini", "google-genai", "anthropic"
    ],
    "distributed_async_infra": [
        "celery", "redis", "rabbitmq", "kafka", "temporal", "bullmq",
        "grpc", "graphql", "fastapi"
    ],
    "modern_devops_containers": [
        "docker", "docker-compose", "kubernetes", "k8s", "terraform",
        "helm", "github actions", "ansible"
    ],
    "modern_frontend_frameworks": [
        "next.js", "nextjs", "trpc", "tailwind", "tailwindcss",
        "zustand", "tanstack query", "shadcn", "svelte", "sveltekit", "prisma"
    ]
}

LIVE_HOST_DOMAINS = (
    "vercel.app", "netlify.app", "render.com", "onrender.com", "fly.dev",
    "railway.app", "huggingface.co", "streamlit.app", "herokuapp.com",
    "pages.dev", "awsapprunner.com", "run.app", "firebaseapp.com",
    "supabase.co", "glitch.me", "azurewebsites.net"
)

IGNORED_EXTENSIONS = (
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp",
    ".pdf", ".zip", ".tar", ".gz", ".txt", ".md", ".json", ".csv", ".xml"
)

NON_HOST_DOMAINS = (
    "localhost", "127.0.0.1", "0.0.0.0", "example.com",
    "linkedin.com", "github.com", "githubusercontent.com", "gitlab.com", "bitbucket.org",
    "fast.edu", ".edu", "edu.pk",
    "wikipedia.org", "w3schools.com", "medium.com", "stackoverflow.com",
    "facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com",
    "google.com", "gmail.com", "outlook.com", "yahoo.com",
    "shields.io", "badgen.net", "badge",
    "unsplash.com", "imgur.com", "cloudinary.com", "gravatar.com",
    "toscrape.com", "reqres.in", "jsonplaceholder.typicode.com", "dummyjson.com",
    "readme-typing-svg", "w3.org", "apache.org", "mit-license", "license",
    "pypi.org", "npmjs.com", "npmjs.org", "crates.io", "packagist.org", "nuget.org",
    "readthedocs.io", "gitbook.io"
)


def _is_valid_live_url(url: str, is_homepage: bool = True) -> bool:
    if not url or not isinstance(url, str):
        return False
    url_clean = url.strip().rstrip(".,;:)'\"`>").lower()
    if any(h in url_clean for h in NON_HOST_DOMAINS):
        return False
    if any(url_clean.split("?")[0].endswith(ext) for ext in IGNORED_EXTENSIONS):
        return False
    try:
        parsed = urlparse(url_clean if url_clean.startswith("http") else f"https://{url_clean}")
        netloc = parsed.netloc or ""
        if any(netloc.endswith(d) for d in LIVE_HOST_DOMAINS):
            return True
        if is_homepage and re.search(r"\.[a-z]{2,}$", netloc) and not netloc.endswith("github.com") and not any(nd in netloc for nd in NON_HOST_DOMAINS):
            return True
    except Exception:
        pass
    return False


def _is_tutorial_clone(name: str, desc: str = "") -> bool:
    blob = f"{name} {desc}"
    if TUTORIAL_EXCLUSIONS_RE.search(blob):
        return False
    return bool(TUTORIAL_CLONE_RE.search(name) or TUTORIAL_CLONE_RE.search(desc))


def _is_coursework_repo(name: str, desc: str = "") -> bool:
    return bool(COURSEWORK_RE.search(name) or COURSEWORK_RE.search(desc))


def calculate_self_learner_score(ex, gh, heur, cv_repo_links=None, education_tenure=None, cv_project_count=None, **kwargs) -> dict:
    cv_text = ""
    if isinstance(ex, dict):
        cv_text = ex.get("text") or ex.get("cv_text") or ""
        education_tenure = education_tenure or ex.get("education_tenure")
        cv_repo_links = cv_repo_links or ex.get("cv_repo_links") or []
    elif isinstance(ex, str):
        cv_text = ex

    cv_text_lower = cv_text.lower()
    gh = gh if isinstance(gh, dict) else {}
    heur = heur if isinstance(heur, dict) else {}
    deep_audit = gh.get("deep_audit") or {}
    audited_repos = deep_audit.get("audited_repos") or []
    raw_repos = gh.get("repos") or []

    all_originals = [r for r in raw_repos if not r.get("fork")]
    original_problem_solving = []
    live_deployments = []
    functional_domains = set()

    for r in all_originals:
        r_name = (r.get("name") or "").lower()
        r_desc = (r.get("description") or "").lower()
        is_clone = _is_tutorial_clone(r_name, r_desc)
        is_cw = _is_coursework_repo(r_name, r_desc)

        ar = next((a for a in audited_repos if (a.get("name") or "").lower() == r_name), None)
        is_dump = ar and ar.get("heuristic_status") in ("single_commit_dump", "zero_commits", "zero_candidate_commits", "boilerplate_template")

        if not is_clone and not is_cw and not is_dump and (r.get("size_kb") or 0) > 0:
            original_problem_solving.append(r.get("name"))
            blob = f"{r_name} {r_desc}"
            if any(k in blob for k in ("scraper", "scrape", "crawler", "automation", "selenium", "beautifulsoup")):
                functional_domains.add("web_automation_scraping")
            elif any(k in blob for k in ("api", "backend", "service", "microservice", "server")):
                functional_domains.add("backend_api")
            elif any(k in blob for k in ("rag", "bot", "llm", "chat", "ai", "agent", "prediction", "model")):
                functional_domains.add("ai_ml_nlp")
            elif any(k in blob for k in ("app", "dashboard", "portal", "web", "frontend", "ui")):
                functional_domains.add("interactive_app")
            elif any(k in blob for k in ("cli", "tool", "extension", "plugin", "util")):
                functional_domains.add("developer_tools")

        hp = r.get("homepage") or ""
        if _is_valid_live_url(hp, is_homepage=True):
            live_deployments.append({"repo": r.get("name"), "url": hp, "source": "homepage"})

        rd = r.get("readme_excerpt") or ""
        for m in re.finditer(r"https?://[^\s)\]\"'>]+", rd):
            found_url = m.group(0).rstrip(".,;:)'\"`>")
            if _is_valid_live_url(found_url, is_homepage=False) and not any(d["url"] == found_url for d in live_deployments):
                live_deployments.append({"repo": r.get("name"), "url": found_url, "source": "readme"})

    for m in re.finditer(r"https?://[^\s)\]\"'>]+", cv_text):
        found_url = m.group(0).rstrip(".,;:)'\"`>")
        if _is_valid_live_url(found_url, is_homepage=True) and not any(d["url"] == found_url for d in live_deployments):
            live_deployments.append({"repo": "CV Link", "url": found_url, "source": "cv_text"})

    n_orig_projects = len(original_problem_solving)
    score_a1 = 15 if n_orig_projects >= 3 else (10 if n_orig_projects == 2 else (5 if n_orig_projects == 1 else 0))
    n_live = len(live_deployments)
    score_a2 = 10 if n_live >= 2 else (6 if n_live == 1 else 0)
    n_domains = len(functional_domains)
    score_a3 = 10 if n_domains >= 3 else (6 if n_domains == 2 else (3 if n_domains == 1 else 0))
    score_p_a = min(35, score_a1 + score_a2 + score_a3)

    detected_advanced_tools = set()
    manifest_verified_tools = set()
    integrated_categories = set()

    manifest_deps = set()
    for ar in audited_repos:
        for dep in ar.get("dependencies", []):
            manifest_deps.add(dep.lower())
    for dep in deep_audit.get("verified_manifest_skills", []):
        manifest_deps.add(dep.lower())

    for domain_name, tools in ADVANCED_TECH_DOMAINS.items():
        domain_matched = False
        for tool in tools:
            if tool in manifest_deps or any(tool in md for md in manifest_deps):
                manifest_verified_tools.add(tool)
                detected_advanced_tools.add(tool)
                domain_matched = True
            elif re.search(r"\b" + re.escape(tool) + r"\b", cv_text_lower):
                detected_advanced_tools.add(tool)
                domain_matched = True
        if domain_matched:
            integrated_categories.add(domain_name)

    n_adv_tools = len(detected_advanced_tools)
    score_b1 = 15 if n_adv_tools >= 4 else (10 if n_adv_tools >= 2 else (5 if n_adv_tools >= 1 else 0))
    n_man_tools = len(manifest_verified_tools)
    score_b2 = 8 if n_man_tools >= 2 else (5 if n_man_tools == 1 else (2 if n_adv_tools > 0 else 0))
    n_categories = len(integrated_categories)
    score_b3 = 7 if n_categories >= 2 else (4 if n_categories == 1 else 0)
    score_p_b = min(30, score_b1 + score_b2 + score_b3)

    max_commit_span = 0
    for ar in audited_repos:
        span = ar.get("commit_span_days") or 0
        if span > max_commit_span:
            max_commit_span = span

    score_c1 = 15 if max_commit_span >= 30 else (10 if max_commit_span >= 14 else (6 if max_commit_span >= 7 else (3 if max_commit_span >= 2 else 0)))

    authorship_pct = deep_audit.get("overall_authorship_percent")
    if authorship_pct is None and all_originals:
        authorship_pct = 100.0
    elif authorship_pct is None:
        authorship_pct = 0.0

    score_c2 = 10 if (authorship_pct >= 80.0 and len(all_originals) > 0) else (6 if authorship_pct >= 50.0 else (3 if authorship_pct >= 25.0 else 0))

    metrics = gh.get("metrics") or {}
    active_days_90d = metrics.get("active_days_90d") or 0
    total_candidate_commits = deep_audit.get("total_candidate_commits") or sum(ar.get("candidate_commits", 0) for ar in audited_repos)

    score_c3 = 10 if (active_days_90d >= 8 or total_candidate_commits >= 25) else (6 if (active_days_90d >= 3 or total_candidate_commits >= 10) else (3 if (active_days_90d >= 1 or total_candidate_commits >= 3) else 0))
    score_p_c = min(35, score_c1 + score_c2 + score_c3)

    tutorial_clones = []
    assignment_dumps = []

    for r in all_originals:
        r_name = r.get("name") or ""
        r_desc = r.get("description") or ""
        if _is_tutorial_clone(r_name, r_desc):
            tutorial_clones.append(r_name)
        if _is_coursework_repo(r_name, r_desc):
            ar = next((a for a in audited_repos if a.get("name", "").lower() == r_name.lower()), None)
            commits = ar.get("total_commits", 1) if ar else 1
            if commits <= 2:
                assignment_dumps.append(r_name)

    n_clones = len(tutorial_clones)
    pen_d1 = 15 if n_clones >= 3 else (10 if n_clones == 2 else (5 if n_clones == 1 else 0))
    n_dumps = len(assignment_dumps)
    pen_d2 = 12 if n_dumps >= 2 else (6 if n_dumps == 1 else 0)

    detected_certificates = []
    for cert in CERTIFICATE_PLATFORMS:
        if cert in cv_text_lower:
            detected_certificates.append(cert)

    n_certs = len(detected_certificates)
    if len(original_problem_solving) >= 2 and total_candidate_commits >= 10:
        pen_d3 = 0
    elif n_certs >= 3 and len(all_originals) == 0:
        pen_d3 = 15
    elif n_certs >= 2 and total_candidate_commits < 5:
        pen_d3 = 8
    else:
        pen_d3 = 0

    pen_d4 = 0
    tenure_years = None
    if isinstance(education_tenure, dict):
        tenure_years = education_tenure.get("tenure_years")
    elif isinstance(education_tenure, (int, float)):
        tenure_years = int(education_tenure)

    anomalies = heur.get("anomalies") or {}
    senior_sparse = anomalies.get("senior_sparse_projects")
    unbacked_ai = anomalies.get("unbacked_ai_claims")
    if senior_sparse or (tenure_years and tenure_years >= 3 and len(original_problem_solving) <= 1):
        pen_d4 = 10
    if unbacked_ai:
        pen_d4 = min(15, pen_d4 + 5)

    score_pen_d = min(40, pen_d1 + pen_d2 + pen_d3 + pen_d4)

    raw_total = score_p_a + score_p_b + score_p_c - score_pen_d
    final_score = min(100, max(0, round(raw_total)))

    if not gh or not gh.get("found"):
        final_score = min(35, final_score)

    if final_score >= 85:
        verdict_label = "Pure Autodidact / Independent Builder"
        badge_tone = "go"
        summary_headline = "Outstanding self-directed engineer who builds original software solving real problems with modern tools."
    elif final_score >= 70:
        verdict_label = "Strong Self-Learner"
        badge_tone = "go"
        summary_headline = "High-initiative builder with verified independent projects and proactive tech exploration beyond curriculum."
    elif final_score >= 50:
        verdict_label = "Guided Learner / Course-Assisted"
        badge_tone = "hold"
        summary_headline = "Combines structured tutorials and courses with emerging personal problem-solving initiative."
    elif final_score >= 30:
        verdict_label = "Tutorial / Coursework Dependent"
        badge_tone = "stop"
        summary_headline = "High reliance on step-by-step tutorial clones and academic coursework with minimal original code."
    else:
        verdict_label = "Passive Certificate Collector / No Independent Output"
        badge_tone = "stop"
        summary_headline = "Credentials and coursework without evidence of self-driven implementation or runnable personal software."

    strengths = []
    red_flags = []

    if score_a1 >= 10:
        strengths.append(f"Strong independent output: {n_orig_projects} original problem-solving projects.")
    if score_a2 >= 6:
        strengths.append(f"Shipped live software: {n_live} verified deployment endpoints.")
    if score_b2 >= 5:
        strengths.append(f"Manifest-proven modern stack: {', '.join(sorted(manifest_verified_tools)[:4])}.")
    if score_c1 >= 10:
        strengths.append(f"Iterative craftsmanship: sustained commit history spanning {max_commit_span} days.")

    if pen_d1 > 0:
        red_flags.append(f"Tutorial clones detected: {', '.join(tutorial_clones[:3])} (-{pen_d1} pts).")
    if pen_d2 > 0:
        red_flags.append(f"Single-commit coursework dumps detected: {', '.join(assignment_dumps[:3])} (-{pen_d2} pts).")
    if pen_d3 > 0:
        red_flags.append(f"Certificate-heavy with minimal original code: {len(detected_certificates)} course certificates (-{pen_d3} pts).")
    if pen_d4 > 0:
        red_flags.append("4-year senior tenure with only 1 project (mandatory FYP capstone) (-10 pts).")

    return {
        "total": final_score,
        "verdict_label": verdict_label,
        "badge_tone": badge_tone,
        "summary_headline": summary_headline,
        "pillars": {
            "initiative": {
                "score": score_p_a,
                "max": 35,
                "percentage": round((score_p_a / 35) * 100, 1),
                "breakdown": {"projects": score_a1, "deployments": score_a2, "domain_diversity": score_a3},
            },
            "tech_exploration": {
                "score": score_p_b,
                "max": 30,
                "percentage": round((score_p_b / 30) * 100, 1),
                "breakdown": {"breadth": score_b1, "manifest_verified": score_b2, "multi_tier": score_b3},
            },
            "craftsmanship": {
                "score": score_p_c,
                "max": 35,
                "percentage": round((score_p_c / 35) * 100, 1),
                "breakdown": {"commit_span": score_c1, "authorship": score_c2, "cadence": score_c3},
            },
            "overreliance_penalty": {
                "score": score_pen_d,
                "deduction": score_pen_d,
                "max": 40,
                "breakdown": {"tutorial_clones": pen_d1, "assignment_dumps": pen_d2, "certificate_hoarding": pen_d3, "sole_fyp": pen_d4},
            }
        },
        "detected_signals": {
            "original_projects": original_problem_solving,
            "live_deployments": [d["url"] if isinstance(d, dict) else str(d) for d in live_deployments],
            "advanced_modern_stack": sorted(list(detected_advanced_tools)),
            "manifest_verified_tools": sorted(list(manifest_verified_tools)),
            "tutorial_clones": tutorial_clones,
            "coursework_indicators": assignment_dumps,
            "certificates_in_cv": detected_certificates,
        },
        "signals": {
            "original_projects_count": n_orig_projects,
            "live_deployments_count": n_live,
            "live_deployments": live_deployments,
            "functional_domains": sorted(list(functional_domains)),
            "modern_tools_detected": sorted(list(detected_advanced_tools)),
            "manifest_verified_tools": sorted(list(manifest_verified_tools)),
            "max_commit_span_days": max_commit_span,
            "authorship_pct": authorship_pct,
            "tutorial_clones": tutorial_clones,
            "assignment_dumps": assignment_dumps,
            "certificates_detected": detected_certificates,
        },
        "strengths": strengths,
        "red_flags": red_flags,
    }
