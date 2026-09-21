"""ATS (Applicant Tracking System) Scoring Engine.

Deterministic, explainable, real-time evaluation of CV parseability,
structural integrity, quantitative impact, contact completeness,
and technical skills relevance.
"""
import json
import math
import re
from collections import Counter

# ---------------------------------------------------------------- Lexicons & Patterns

ACTION_VERBS = {
    "development": [
        "architected", "built", "constructed", "created", "designed", "developed",
        "engineered", "implemented", "modeled", "programmed", "prototyped",
        "refactored", "restructured", "scaled", "shipped", "deployed", "containerized",
        "automated", "migrated", "integrated", "configured", "maintained", "authored"
    ],
    "optimization": [
        "accelerated", "boosted", "consolidated", "curbed", "decreased", "doubled",
        "enhanced", "eliminated", "expedited", "maximized", "minimized", "optimized",
        "overhauled", "reduced", "revamped", "saved", "slashed", "streamlined",
        "strengthened", "surpassed", "transformed", "tripled", "upgraded", "yielded"
    ],
    "leadership": [
        "championed", "coached", "coordinated", "delegated", "directed", "empowered",
        "fostered", "guided", "headed", "instructed", "launched", "led", "managed",
        "mentored", "mobilized", "orchestrated", "organized", "oversaw", "pioneered",
        "spearheaded", "supervised", "trained"
    ],
    "quality_research": [
        "analyzed", "audited", "benchmarked", "calculated", "debugged", "detected",
        "diagnosed", "discovered", "evaluated", "examined", "forecasted", "identified",
        "inspected", "investigated", "measured", "monitored", "profiled", "quantified",
        "researched", "resolved", "solved", "standardized", "tested", "validated", "verified"
    ]
}

ALL_ACTION_VERBS = {verb.lower() for cat in ACTION_VERBS.values() for verb in cat}

METRIC_PATTERNS = [
    # 1. Percentages: 45%, +20%, -15.5%
    re.compile(r"(?:\+|-)?\b\d+(?:\.\d+)?%", re.I),
    # 2. Currency / Financial: $50K, $1.2M, €40,000, 10M USD
    re.compile(r"(?:[\$€£¥₹]|USD|EUR|GBP)\s?\d+(?:,\d{3})*(?:\.\d+)?\s?(?:k|m|b|million|billion|thousand)?\b", re.I),
    re.compile(r"\b\d+(?:\.\d+)?\s?(?:k|m|b|million|billion)\s?(?:dollars|revenue|budget|cost|savings)\b", re.I),
    # 3. Throughput, Scale & Volume: 100k users, 5M requests, 10,000 RPS, 500 DAU/MAU
    re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:k|m|b)?\+?\s*(?:users|active users|dau|mau|requests|req/s|rps|queries|qps|transactions|tps|records|rows|events|visitors|clients|customers|downloads|stars|commits)\b", re.I),
    # 4. Latency, Time & Speed: 250ms, 40 seconds, 3x faster, 50% speedup
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|milliseconds|seconds|secs|minutes|mins|hours|hrs|days|weeks|months)\s*(?:latency|reduction|saved|drop|decrease|speedup|improvement|turnaround)\b", re.I),
    re.compile(r"\b(?:\d+(?:\.\d+)?x|\d+-fold)\s*(?:faster|speedup|throughput|increase|growth)\b", re.I),
    # 5. Team Size & Scale: team of 8, led 5 engineers
    re.compile(r"\b(?:team\s+of|managed|mentored|led)\s+\d+\b", re.I),
    re.compile(r"\b\d+\s+(?:engineers|developers|direct reports|members|interns)\b", re.I),
]

SECTION_ALIASES = {
    "experience": [
        "experience", "work experience", "employment history", "professional experience",
        "work history", "career history", "relevant experience", "employment"
    ],
    "education": [
        "education", "academic background", "academic history", "qualifications",
        "academic qualifications", "degrees", "educational background"
    ],
    "skills": [
        "skills", "technical skills", "technologies", "core competencies",
        "competencies", "tools & technologies", "tech stack", "areas of expertise",
        "programming languages", "technical proficiencies"
    ],
    "projects": [
        "projects", "personal projects", "academic projects", "key projects",
        "selected projects", "open source projects", "portfolio projects"
    ],
    "summary": [
        "summary", "professional summary", "about", "about me", "executive summary",
        "profile", "personal profile", "objective", "career objective"
    ],
    "certifications": [
        "certifications", "certificates", "licenses", "courses", "professional development",
        "credentials"
    ]
}

SKILL_TAXONOMY = {
    "languages": [
        "python", "java", "javascript", "typescript", "c++", "c#", "c", "golang", "go",
        "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "sql", "html", "css",
        "bash", "shell", "dart", "perl", "elixir", "haskell"
    ],
    "frameworks": [
        "react", "angular", "vue", "next.js", "nextjs", "node.js", "nodejs", "express",
        "django", "flask", "fastapi", "spring", "spring boot", "asp.net", ".net", "rails",
        "pytorch", "tensorflow", "keras", "scikit-learn", "sklearn", "pandas", "numpy",
        "tailwind", "bootstrap", "graphql", "redux"
    ],
    "cloud_devops": [
        "aws", "azure", "gcp", "docker", "kubernetes", "k8s", "terraform", "ansible",
        "ci/cd", "ci-cd", "github actions", "jenkins", "linux", "nginx", "serverless",
        "helm", "prometheus", "grafana", "cloudformation"
    ],
    "databases": [
        "postgresql", "postgres", "mysql", "sqlite", "mongodb", "redis", "elasticsearch",
        "dynamodb", "cassandra", "oracle", "neo4j", "snowflake", "bigquery", "mariadb"
    ],
    "tools_platforms": [
        "git", "github", "gitlab", "jira", "rest", "restful", "grpc", "kafka",
        "rabbitmq", "celery", "websockets", "webpack", "vite", "postman"
    ]
}

# Pre-index taxonomy lookup
TAXONOMY_MAP = {}
for cat, skills in SKILL_TAXONOMY.items():
    for s in skills:
        TAXONOMY_MAP[s.lower()] = cat

# Location cues
LOCATION_PATTERNS = [
    re.compile(r"\b(remote|hybrid|relocate|relocation)\b", re.I),
    re.compile(r"\b(?:new york|san francisco|london|berlin|seattle|austin|boston|toronto|bangalore|bengaluru|singapore|tokyo|dublin|amsterdam|chicago|los angeles|sydney|paris|zurich|vancouver)\b", re.I),
    re.compile(r"\b[A-Z][a-zA-Z\s.-]+,\s*(?:[A-Z]{2}|USA|UK|Canada|Germany|India|Australia|France|Netherlands|Singapore|Japan)\b"),
    re.compile(r"\b(?:United States|United Kingdom|India|Germany|Canada|Australia|France|Netherlands)\b", re.I),
]

# Date range patterns (chronology)
DATE_RANGE_RE = re.compile(
    r"(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d{1,2}/\d{4}|\d{4})\s*[-–—/to\s]+\s*(?:present|current|now|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d{1,2}/\d{4}|\d{4}))",
    re.I
)

# Bullet markers normalization: standard, unicode bullet symbols, private use icons
BULLET_CHARS = {"•", "-", "*", "–", "—", "▪", "▸", "►", "✓", "✔", "⁃", "‣", "\u2022", "\uf0b7", "\u25aa", "\u2714", "\u25cf", "\u2043", "\u2219", "\u25cb", "\u25e6"}

BULLET_RE = re.compile(r"^\s*([•\-*–—▪▸►✓✔⁃‣\u2022\uf0b7\u25aa\u2714\u25cf\u2043\u2219\u25cb\u25e6]|\d+\.|\([0-9a-zA-Z]+\))\s+(.*)$")

RFC_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
RFC_PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{8,18}\d")
LI_PROFILE_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[A-Za-z0-9\-_%.]+/?", re.I)
GH_PROFILE_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/?", re.I)
PORTFOLIO_EXT_RE = re.compile(r"\bhttps?://[^\s)>\]\"']+(?:\.(?:dev|io|me|app|tech|design|site|org)|portfolio|personal)[^\s)>\]\"']*", re.I)

NAME_STOP_WORDS = {
    "resume", "curriculum vitae", "cv", "profile", "contact", "summary", "objective",
    "software engineer", "developer", "experience", "education", "skills", "projects"
}


# ---------------------------------------------------------------- Pillar Evaluators

def _evaluate_pillar_1_contact(cv_text, contact_info):
    """Pillar 1: Contact & Profile Completeness (20 pts max)."""
    items = {
        "name": {"score": 0, "max": 3, "status": "fail", "value": None},
        "email": {"score": 0, "max": 4, "status": "fail", "value": None},
        "phone": {"score": 0, "max": 3, "status": "fail", "value": None},
        "linkedin": {"score": 0, "max": 4, "status": "fail", "value": None},
        "github_or_portfolio": {"score": 0, "max": 4, "status": "fail", "value": None},
        "location": {"score": 0, "max": 2, "status": "fail", "value": None},
    }

    # 1. Candidate Full Name (3 pts)
    name = (contact_info.get("name") or "").strip()
    if name and len(name) >= 3 and name.lower() not in NAME_STOP_WORDS:
        tokens = [t for t in name.split() if len(t) > 1]
        cap_tokens = [t for t in tokens if t[0].isupper()]
        if len(cap_tokens) >= 2 or len(tokens) >= 2:
            items["name"]["score"] = 3
            items["name"]["status"] = "pass"
            items["name"]["value"] = name
        elif len(tokens) == 1:
            items["name"]["score"] = 1
            items["name"]["status"] = "warn"
            items["name"]["value"] = name

    # 2. Email Address (4 pts)
    email = (contact_info.get("email") or "").strip()
    if not email:
        m = RFC_EMAIL_RE.search(cv_text)
        if m:
            email = m.group(0)
    if email and RFC_EMAIL_RE.match(email):
        domain = email.split("@")[-1].lower()
        if domain not in ("example.com", "test.com", "placeholder.com"):
            items["email"]["score"] = 4
            items["email"]["status"] = "pass"
            items["email"]["value"] = email
        else:
            items["email"]["score"] = 0
            items["email"]["status"] = "fail"
            items["email"]["value"] = email

    # 3. Phone Number (3 pts)
    phone = (contact_info.get("phone") or "").strip()
    if not phone:
        m = RFC_PHONE_RE.search(cv_text[:1200])
        if m:
            phone = m.group(0)
    if phone:
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 9:
            items["phone"]["score"] = 3
            items["phone"]["status"] = "pass"
            items["phone"]["value"] = phone

    # 4. LinkedIn URL (4 pts)
    li = (contact_info.get("linkedin_url") or "").strip()
    if not li:
        m = LI_PROFILE_RE.search(cv_text)
        if m:
            li = m.group(0)
    if li and LI_PROFILE_RE.search(li):
        items["linkedin"]["score"] = 4
        items["linkedin"]["status"] = "pass"
        items["linkedin"]["value"] = li

    # 5. GitHub or Portfolio URL (4 pts)
    gh_user = (contact_info.get("github_username") or "").strip()
    other_links = contact_info.get("other_links") or []
    has_gh = bool(gh_user) or bool(GH_PROFILE_RE.search(cv_text))
    has_portfolio = False
    for link in other_links:
        if PORTFOLIO_EXT_RE.search(link) or "portfolio" in link.lower() or "github.io" in link.lower():
            has_portfolio = True
            break
    if not has_portfolio and PORTFOLIO_EXT_RE.search(cv_text[:2000]):
        has_portfolio = True

    if has_gh or has_portfolio:
        items["github_or_portfolio"]["score"] = 4
        items["github_or_portfolio"]["status"] = "pass"
        items["github_or_portfolio"]["value"] = f"github.com/{gh_user}" if gh_user else "Portfolio / GitHub"

    # 6. Location / Region (2 pts)
    head_text = cv_text[:1200]
    loc_found = None
    for pat in LOCATION_PATTERNS:
        m = pat.search(head_text)
        if m:
            loc_found = m.group(0).strip()
            break
    if loc_found:
        items["location"]["score"] = 2
        items["location"]["status"] = "pass"
        items["location"]["value"] = loc_found

    total_score = min(20, sum(item["score"] for item in items.values()))
    status = "pass" if total_score >= 16 else "warn" if total_score >= 10 else "fail"

    return {
        "score": total_score,
        "max": 20,
        "percentage": int(round((total_score / 20.0) * 100)),
        "status": status,
        "items": items,
    }


def _parse_sections_and_bullets(cv_text):
    """Segments text into sections, detects bullet points and chronological dates."""
    lines = [line.strip() for line in cv_text.splitlines() if line.strip()]
    sections_found = set()
    bullet_points = []
    plain_sentences = []

    for line in lines:
        # Check section header
        cleaned_header = re.sub(r"[:\-_#=*]+$", "", line).strip().lower()
        for sec, aliases in SECTION_ALIASES.items():
            if cleaned_header in aliases or any(line.lower().startswith(a + ":") for a in aliases):
                sections_found.add(sec)
                break

        # Check bullet marker
        m = BULLET_RE.match(line)
        if m:
            bullet_points.append(m.group(2).strip())
        elif any(line.startswith(b) for b in BULLET_CHARS):
            bullet_points.append(line.lstrip("".join(BULLET_CHARS)).strip())
        elif len(line) > 20 and not line.endswith(":"):
            plain_sentences.append(line)

    # Date ranges
    date_matches = DATE_RANGE_RE.findall(cv_text)
    unique_dates = list(set(date_matches))

    return {
        "sections": sections_found,
        "bullets": bullet_points,
        "sentences": plain_sentences,
        "dates": unique_dates,
        "lines": lines,
    }


def _evaluate_pillar_2_structure(cv_text, parsed):
    """Pillar 2: Structure, Layout & Parseability (25 pts max)."""
    words = re.findall(r"\b\w+\b", cv_text)
    word_count = len(words)

    # 1. Standard Section Headers (10 pts)
    # Experience (3 pts), Education (2 pts), Skills (3 pts), Projects (1 pt), Summary (1 pt)
    sec_scores = {
        "experience": 3,
        "skills": 3,
        "education": 2,
        "projects": 1,
        "summary": 1,
    }
    sec_pts = 0
    found_secs = []
    missing_secs = []
    for sec, pts in sec_scores.items():
        if sec in parsed["sections"]:
            sec_pts += pts
            found_secs.append(sec)
        else:
            missing_secs.append(sec)

    # 2. Text Density & Word Count (5 pts)
    if 400 <= word_count <= 1100:
        word_pts = 5
    elif (300 <= word_count < 400) or (1101 <= word_count <= 1600):
        word_pts = 3
    elif (150 <= word_count < 300) or (1601 <= word_count <= 2200):
        word_pts = 1
    else:
        word_pts = 0

    # 3. Chronology & Date Formatting (5 pts)
    date_count = len(parsed["dates"])
    if date_count >= 3:
        chrono_pts = 5
    elif date_count >= 1:
        chrono_pts = 3
    else:
        chrono_pts = 0

    # 4. Bullet Structure & Formatting (5 pts)
    bullet_count = len(parsed["bullets"])
    if bullet_count >= 6:
        bullet_pts = 5
    elif bullet_count >= 3:
        bullet_pts = 3
    else:
        bullet_pts = 0

    total_score = min(25, sec_pts + word_pts + chrono_pts + bullet_pts)
    status = "pass" if total_score >= 20 else "warn" if total_score >= 13 else "fail"

    return {
        "score": total_score,
        "max": 25,
        "percentage": int(round((total_score / 25.0) * 100)),
        "status": status,
        "sections_found": found_secs,
        "sections_missing": missing_secs,
        "word_count": word_count,
        "word_count_score": word_pts,
        "chronology_score": chrono_pts,
        "dates_found_count": date_count,
        "bullet_score": bullet_pts,
        "bullets_found_count": bullet_count,
    }


def _evaluate_pillar_3_impact(cv_text, parsed):
    """Pillar 3: Action Verbs & Quantifiable Impact (25 pts max)."""
    text_lower = cv_text.lower()
    words_in_text = set(re.findall(r"\b[a-z]+\b", text_lower))

    # 1. Power Action Verb Diversity (10 pts)
    matched_verbs = words_in_text & ALL_ACTION_VERBS
    verb_count = len(matched_verbs)
    if verb_count >= 8:
        verb_pts = 10
    elif verb_count >= 5:
        verb_pts = 7
    elif verb_count >= 3:
        verb_pts = 4
    elif verb_count >= 1:
        verb_pts = 2
    else:
        verb_pts = 0

    # 2. Quantifiable Metrics & KPIs (10 pts)
    found_metrics = []
    for pat in METRIC_PATTERNS:
        for m in pat.finditer(cv_text):
            found_metrics.append(m.group(0).strip())

    # Deduplicate while preserving order
    seen_metrics = set()
    sample_metrics = []
    for m in found_metrics:
        m_clean = m.strip(" ,;.")
        if m_clean.lower() not in seen_metrics:
            seen_metrics.add(m_clean.lower())
            sample_metrics.append(m_clean)

    metric_count = len(sample_metrics)
    if metric_count >= 5:
        metric_pts = 10
    elif metric_count >= 3:
        metric_pts = 7
    elif metric_count >= 1:
        metric_pts = 4
    else:
        metric_pts = 0

    # 3. Bullet Point Impact Quality (XYZ Composite) (5 pts)
    # Check composite bullets containing both an action verb and a quantifiable metric
    composite_bullets_count = 0
    all_units = parsed["bullets"] if parsed["bullets"] else parsed["sentences"]
    for unit in all_units:
        unit_lower = unit.lower()
        unit_words = set(re.findall(r"\b[a-z]+\b", unit_lower))
        has_verb = bool(unit_words & ALL_ACTION_VERBS)
        has_metric = any(pat.search(unit) for pat in METRIC_PATTERNS)
        if has_verb and has_metric:
            composite_bullets_count += 1

    if composite_bullets_count >= 3:
        composite_pts = 5
    elif composite_bullets_count >= 1:
        composite_pts = 3
    else:
        composite_pts = 0

    total_score = min(25, verb_pts + metric_pts + composite_pts)
    status = "pass" if total_score >= 20 else "warn" if total_score >= 13 else "fail"

    return {
        "score": total_score,
        "max": 25,
        "percentage": int(round((total_score / 25.0) * 100)),
        "status": status,
        "action_verbs_count": verb_count,
        "unique_action_verbs": sorted(list(matched_verbs))[:15],
        "metrics_found_count": metric_count,
        "sample_metrics": sample_metrics[:10],
        "composite_bullets_count": composite_bullets_count,
    }


def _evaluate_pillar_4_skills(cv_text, parsed, role_focus=""):
    """Pillar 4: Technical Skills & Role Relevance (30 pts max)."""
    text_lower = cv_text.lower()
    words_all = re.findall(r"\b\w+\b", text_lower)
    total_words = len(words_all)

    # Detect skills from taxonomy
    categorized = {
        "languages": [],
        "frameworks": [],
        "cloud_devops": [],
        "databases": [],
        "tools_platforms": []
    }
    skill_counts = Counter()

    for skill, cat in TAXONOMY_MAP.items():
        pattern = r"\b" + re.escape(skill) + r"\b"
        matches = len(re.findall(pattern, text_lower))
        if matches > 0:
            categorized[cat].append(skill)
            skill_counts[skill] = matches

    total_skills_detected = sum(len(skills) for skills in categorized.values())
    populated_categories = sum(1 for cat, skills in categorized.items() if len(skills) > 0)

    # 1. Skills Categorization (8 pts)
    if populated_categories >= 3:
        cat_pts = 8
    elif populated_categories == 2:
        cat_pts = 5
    elif populated_categories == 1:
        cat_pts = 3
    else:
        cat_pts = 0

    # 2. Skills Breadth & Depth (8 pts)
    if total_skills_detected >= 10:
        breadth_pts = 8
    elif total_skills_detected >= 6:
        breadth_pts = 6
    elif total_skills_detected >= 3:
        breadth_pts = 3
    else:
        breadth_pts = 0

    # 3. Contextual Skill Integration (10 pts)
    # Check if skills appear in experience / project sections
    exp_proj_text = ""
    lines = parsed["lines"]
    capture = False
    for line in lines:
        low = line.lower()
        if any(sec in low for sec in ["experience", "employment", "projects", "work history"]):
            capture = True
            continue
        elif any(sec in low for sec in ["education", "certifications", "interests"]):
            capture = False
        if capture:
            exp_proj_text += " " + line

    if not exp_proj_text:
        cutoff = int(len(cv_text) * 0.25)
        exp_proj_text = cv_text[cutoff:]

    exp_proj_lower = exp_proj_text.lower()
    in_exp_count = 0
    all_found_skills = [s for skills in categorized.values() for s in skills]
    for s in all_found_skills:
        if re.search(r"\b" + re.escape(s) + r"\b", exp_proj_lower):
            in_exp_count += 1

    if total_skills_detected > 0:
        context_ratio = in_exp_count / float(total_skills_detected)
        if context_ratio >= 0.60:
            context_pts = 10
        elif context_ratio >= 0.40:
            context_pts = 7
        elif context_ratio >= 0.20:
            context_pts = 4
        else:
            context_pts = 1
    else:
        context_pts = 0

    # 4. Keyword Stuffing Hygiene (4 pts)
    total_skill_occurrences = sum(skill_counts.values())
    max_single_repeat = max(skill_counts.values()) if skill_counts else 0
    stuffing_ratio = (total_skill_occurrences / float(total_words)) if total_words > 0 else 0

    keyword_stuffing_detected = False
    if max_single_repeat > 8 or stuffing_ratio > 0.20 or total_skills_detected > 35:
        keyword_stuffing_detected = True
        hygiene_pts = 0
    else:
        hygiene_pts = 4

    total_score = min(30, cat_pts + breadth_pts + context_pts + hygiene_pts)
    status = "pass" if total_score >= 24 else "warn" if total_score >= 16 else "fail"

    return {
        "score": total_score,
        "max": 30,
        "percentage": int(round((total_score / 30.0) * 100)),
        "status": status,
        "total_skills_detected": total_skills_detected,
        "skills_categorized": {k: v for k, v in categorized.items() if v},
        "skills_in_experience_count": in_exp_count,
        "keyword_stuffing_detected": keyword_stuffing_detected,
        "populated_categories_count": populated_categories,
    }


# ---------------------------------------------------------------- Core Engine API

def score_cv(cv_input, role_focus=""):
    """Evaluates a CV or candidate data dictionary against the 4-pillar rubric.

    Args:
        cv_input: Dictionary with extracted data (from extract.extract_cv or db row)
                  or a raw CV string.
        role_focus: Optional target role focus string.

    Returns:
        Dictionary adhering to the ATS JSON schema.
    """
    if isinstance(cv_input, dict):
        cv_text = cv_input.get("text") or cv_input.get("cv_text") or ""
        contact_info = {
            "name": cv_input.get("name"),
            "email": cv_input.get("email"),
            "phone": cv_input.get("phone"),
            "linkedin_url": cv_input.get("linkedin_url"),
            "github_username": cv_input.get("github_username"),
            "other_links": cv_input.get("other_links") or [],
        }
    else:
        cv_text = str(cv_input or "")
        contact_info = {
            "name": None,
            "email": None,
            "phone": None,
            "linkedin_url": None,
            "github_username": None,
            "other_links": [],
        }

    words = re.findall(r"\b\w+\b", cv_text)
    word_count = len(words)
    reading_time = round(max(0.1, word_count / 200.0), 1)

    # Edge Case 1: Corrupted or Scanned Image CV (< 80 characters)
    if len(cv_text.strip()) < 80:
        return {
            "total": 0,
            "grade": "F",
            "verdict_label": "Scanned image or unreadable document. No extractable text.",
            "word_count": word_count,
            "reading_time_minutes": 0.0,
            "pillars": {
                "contact": {"score": 0, "max": 20, "percentage": 0, "status": "fail", "items": {}},
                "structure": {"score": 0, "max": 25, "percentage": 0, "status": "fail", "sections_found": [], "sections_missing": ["experience", "education", "skills", "projects", "summary"]},
                "impact": {"score": 0, "max": 25, "percentage": 0, "status": "fail", "action_verbs_count": 0, "unique_action_verbs": [], "metrics_found_count": 0, "sample_metrics": []},
                "skills": {"score": 0, "max": 30, "percentage": 0, "status": "fail", "total_skills_detected": 0, "skills_categorized": {}, "skills_in_experience_count": 0, "keyword_stuffing_detected": False},
            },
            "strengths": [],
            "improvements": ["Convert scanned PDF to text-searchable format or upload digital document."],
            "checklist": [
                {"label": "Readable Text Extraction", "status": "fail", "hint": "Document appears empty or is a scanned image without OCR."},
                {"label": "Contact Header Completeness", "status": "fail", "hint": "Missing contact information."},
                {"label": "Semantic Section Structure", "status": "fail", "hint": "No standard sections recognized."},
                {"label": "Action-Oriented Impact", "status": "fail", "hint": "No action verbs or metrics found."},
                {"label": "Technical Skills Depth", "status": "fail", "hint": "No technical skills found."},
            ]
        }

    # Standard evaluation
    parsed = _parse_sections_and_bullets(cv_text)

    p1 = _evaluate_pillar_1_contact(cv_text, contact_info)
    p2 = _evaluate_pillar_2_structure(cv_text, parsed)
    p3 = _evaluate_pillar_3_impact(cv_text, parsed)
    p4 = _evaluate_pillar_4_skills(cv_text, parsed, role_focus=role_focus)

    total = p1["score"] + p2["score"] + p3["score"] + p4["score"]
    total = max(0, min(100, total))

    # Grade assignment
    if total >= 90:
        grade = "A"
        verdict = "ATS Exceptional"
    elif total >= 80:
        grade = "B"
        verdict = "ATS Strong"
    elif total >= 65:
        grade = "C"
        verdict = "ATS Moderate"
    elif total >= 50:
        grade = "D"
        verdict = "ATS Needs Work"
    else:
        grade = "F"
        verdict = "ATS High Risk"

    # Strengths & Improvements generation
    strengths = []
    improvements = []
    checklist = []

    # Pillar 1 Feedback
    c_items = p1["items"]
    missing_contacts = [k.capitalize() for k, v in c_items.items() if v["score"] == 0]
    if p1["score"] >= 16:
        strengths.append(f"Complete contact & digital profile header ({p1['score']}/20 pts).")
        checklist.append({"label": "Contact & Profile Header", "status": "pass", "hint": "Candidate name, email, phone, and profiles present."})
    else:
        checklist.append({
            "label": "Contact & Profile Header",
            "status": "warn" if p1["score"] >= 10 else "fail",
            "hint": f"Missing: {', '.join(missing_contacts)}" if missing_contacts else "Incomplete contact details."
        })
        if missing_contacts:
            improvements.append(f"Add missing contact fields: {', '.join(missing_contacts)}.")

    # Pillar 2 Feedback
    if p2["sections_missing"]:
        improvements.append(f"Add standard section headings: {', '.join(p2['sections_missing'])} to improve ATS parsing.")
        checklist.append({"label": "Standard Semantic Headings", "status": "warn" if len(p2['sections_missing']) <= 2 else "fail", "hint": f"Missing headings: {', '.join(p2['sections_missing'])}."})
    else:
        strengths.append("Standard semantic headings present across all core sections.")
        checklist.append({"label": "Standard Semantic Headings", "status": "pass", "hint": "All key sections (Experience, Education, Skills, Projects) detected."})

    if word_count > 2200:
        improvements.append(f"CV length ({word_count} words) exceeds standard 2-page ATS limit; trim to under 1,100 words.")
        checklist.append({"label": "Document Length & Density", "status": "fail", "hint": f"Exceeds 2,200 words ({word_count} words)." })
    elif word_count < 150:
        improvements.append(f"CV length ({word_count} words) has insufficient content; expand experience and project details.")
        checklist.append({"label": "Document Length & Density", "status": "fail", "hint": f"Too brief ({word_count} words)." })
    elif 400 <= word_count <= 1100:
        strengths.append(f"Ideal ATS text density ({word_count} words, ~{reading_time} min read).")
        checklist.append({"label": "Document Length & Density", "status": "pass", "hint": f"Optimal length ({word_count} words)."})
    else:
        checklist.append({"label": "Document Length & Density", "status": "warn", "hint": f"Current length is {word_count} words."})

    if p2["chronology_score"] == 0:
        improvements.append("Add standard chronological dates (e.g. Jun 2021 - Present) to ensure proper timeline parsing.")
        checklist.append({"label": "Chronology & Timeline Formatting", "status": "fail", "hint": "No standard date ranges detected."})
    else:
        checklist.append({"label": "Chronology & Timeline Formatting", "status": "pass", "hint": f"{p2['dates_found_count']} date ranges parsed."})

    if p2["bullet_score"] < 3:
        improvements.append("Format work experience with clear bullet points (•) rather than dense paragraphs.")
        checklist.append({"label": "Bullet Point Formatting", "status": "fail", "hint": "Fewer than 3 bullet points detected."})
    else:
        checklist.append({"label": "Bullet Point Formatting", "status": "pass", "hint": f"{p2['bullets_found_count']} structured bullet points detected."})

    # Pillar 3 Feedback
    if p3["action_verbs_count"] >= 8:
        strengths.append(f"Strong action verb variety ({p3['action_verbs_count']} unique power verbs).")
        checklist.append({"label": "Action Verb Diversity", "status": "pass", "hint": f"{p3['action_verbs_count']} unique verbs identified."})
    else:
        improvements.append("Increase action verb diversity; start bullet points with active verbs like 'Architected', 'Spearheaded', 'Optimized'.")
        checklist.append({"label": "Action Verb Diversity", "status": "warn" if p3["action_verbs_count"] >= 3 else "fail", "hint": f"Only {p3['action_verbs_count']} unique verbs found."})

    if p3["metrics_found_count"] >= 5:
        strengths.append(f"Exceptional quantitative impact ({p3['metrics_found_count']} metrics, percentages, or scale indicators).")
        checklist.append({"label": "Quantifiable Metrics & KPIs", "status": "pass", "hint": f"{p3['metrics_found_count']} metrics identified."})
    elif p3["metrics_found_count"] == 0:
        improvements.append("No quantifiable metrics or percentages found. Add numbers, scale, and business outcomes.")
        checklist.append({"label": "Quantifiable Metrics & KPIs", "status": "fail", "hint": "Zero metrics or percentages found."})
    else:
        improvements.append("Add more quantifiable metrics (e.g. % improvements, latency reductions, user scale) to demonstrate outcomes.")
        checklist.append({"label": "Quantifiable Metrics & KPIs", "status": "warn", "hint": f"{p3['metrics_found_count']} metrics found."})

    # Pillar 4 Feedback
    if p4["keyword_stuffing_detected"]:
        improvements.append("Keyword stuffing detected; balance skill list with contextual experience descriptions.")
        checklist.append({"label": "Keyword Stuffing Hygiene", "status": "fail", "hint": "Excessive repetition or high keyword density detected."})
    else:
        checklist.append({"label": "Keyword Stuffing Hygiene", "status": "pass", "hint": "Balanced keyword distribution without stuffing."})

    if p4["total_skills_detected"] >= 10 and p4["populated_categories_count"] >= 3:
        strengths.append(f"Broad technical skill foundation across {p4['populated_categories_count']} technical domains.")
        checklist.append({"label": "Technical Skills Depth & Categorization", "status": "pass", "hint": f"{p4['total_skills_detected']} skills across {p4['populated_categories_count']} categories."})
    else:
        checklist.append({"label": "Technical Skills Depth & Categorization", "status": "warn", "hint": f"{p4['total_skills_detected']} skills across {p4['populated_categories_count']} categories."})
        if p4["total_skills_detected"] < 6:
            improvements.append("Expand technical skills list with specific frameworks, databases, and cloud tools.")

    return {
        "total": total,
        "grade": grade,
        "verdict_label": verdict,
        "word_count": word_count,
        "reading_time_minutes": reading_time,
        "pillars": {
            "contact": p1,
            "structure": p2,
            "impact": p3,
            "skills": p4,
        },
        "strengths": strengths,
        "improvements": improvements,
        "checklist": checklist,
    }


def calculate_ats_score(cv_text, contact_info=None, skills_list=None):
    """Compatibility wrapper returning (ats_score, ats_json)."""
    ex = {
        "text": cv_text,
        **(contact_info or {})
    }
    res = score_cv(ex)
    return res["total"], json.dumps(res)
