"""Pull text, contact details and profile links out of a CV file.

Links matter: many CVs show "GitHub" as clickable text only, so the real URL lives in the
PDF's link annotations and never appears in the extracted text. We read both.
"""
import os
import re
from collections import Counter

import pymupdf

GH_RESERVED = {
    "orgs", "sponsors", "topics", "features", "about", "marketplace", "settings", "login",
    "join", "pricing", "explore", "collections", "trending", "notifications", "pulls",
    "issues", "apps", "security", "enterprise", "site", "contact", "readme", "resources",
    "events", "stars", "search", "support", "team", "showcase", "customer-stories",
    "organizations", "git-lfs",
}

GH_PROFILE_SUBPAGES = {
    "repositories", "stars", "followers", "following", "projects", "packages", "tab",
}

GH_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})(?:/([A-Za-z0-9._-]+))?", re.I)
LI_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[A-Za-z0-9\-_%.]+/?", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{8,18}\d")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+", re.I)
YEAR_RANGE_RE = re.compile(r"(?:19|20)\d{2}\s*[-–—/to\s]+\s*(?:19|20)\d{2}", re.I)
CONTACT_KW_RE = re.compile(r"\b(phone|tel|telephone|mob|mobile|cell|call|contact)\b", re.I)
ID_POSTAL_KW_RE = re.compile(
    r"\b(student\s*id|roll\s*(?:no|number)|reg\s*(?:no|number)|enrollment|matric|zip(?:\s*code)?|postal(?:\s*code)?|pin(?:\s*code)?|p\.?o\.?\s*box|address|street|ave|avenue|road|rd\b|drive|dr\b|blvd|lane|suite|apt)\b",
    re.I,
)

NAME_STOP = {
    "resume", "curriculum vitae", "cv", "profile", "contact", "summary", "objective", "about me",
    "professional summary", "career summary", "executive summary", "career objective",
    "personal profile", "personal details", "contact details", "contact information",
    "experience", "work experience", "employment history", "professional experience",
    "education", "academic background", "skills", "technical skills", "core competencies",
    "projects", "personal projects", "academic projects", "key projects",
    "certifications", "certificates", "awards", "honors", "publications",
    "languages", "interests", "hobbies", "references", "portfolio",
    "software engineer", "full stack developer", "full stack", "frontend developer", "backend developer",
    "developer", "engineer", "web developer", "mobile developer", "data scientist", "intern",
    "internship", "student", "graduate", "junior developer", "senior developer",
    "junior backend developer", "junior frontend developer", "senior software engineer",
    "lead developer", "lead engineer", "software development engineer", "sde",
    "devops engineer", "cloud engineer", "machine learning engineer", "ai engineer",
}

TITLE_WORDS = {
    # Core roles
    "engineer", "engineering", "developer", "architect", "consultant", "analyst", "manager",
    "intern", "internship", "student", "specialist", "designer", "researcher", "scientist",
    "programmer", "coder", "lead", "leader", "administrator", "officer", "director",
    "coordinator", "technician", "instructor", "lecturer", "fellow", "apprentice",
    "trainee", "graduate", "undergraduate", "assistant", "practitioner",
    # Modifiers & levels
    "senior", "sr", "junior", "jr", "mid", "entry", "principal", "staff", "associate",
    "chief", "head",
    # Specializations & stacks
    "software", "fullstack", "frontend", "backend", "web", "mobile", "cloud",
    "data", "database", "devops", "qa", "sde", "swe", "embedded", "systems", "security",
    "cybersecurity", "network", "networking", "infrastructure", "platform", "product",
    "android", "ios", "machine", "learning", "ai", "ml", "computer", "science", "cs",
    "stack", "front", "back", "end", "applications", "tech", "technology",
    "python", "java", "javascript", "typescript", "golang", "rust", "react", "node",
}

CORE_ROLE_WORDS = {
    "developer", "engineer", "engineering", "architect", "scientist", "analyst", "manager",
    "intern", "internship", "student", "programmer", "coder", "specialist", "designer",
    "researcher", "consultant", "administrator", "coordinator", "technician", "instructor",
    "lecturer", "fellow", "apprentice", "trainee", "graduate", "undergraduate", "practitioner",
}


def read_file(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")
    if os.path.getsize(path) == 0:
        return "", []
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return _read_pdf(path)
    if ext == ".docx":
        return _read_docx(path)
    if ext in (".txt", ".md"):
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(), []
    raise ValueError(f"Unsupported file type: {ext}")


def _read_pdf(path):
    texts, links = [], []
    with pymupdf.open(path) as doc:
        for page in doc:
            t = page.get_text("text")
            if t:
                texts.append(t)
            for link in page.get_links():
                uri = link.get("uri")
                if uri and isinstance(uri, str):
                    links.append(uri.strip())
    return "\n".join(texts), links


def _read_docx(path):
    import docx  # python-docx

    d = docx.Document(path)
    parts = []
    for p in d.paragraphs:
        if p.text:
            parts.append(p.text)

    for table in d.tables:
        for row in table.rows:
            row_cells = []
            for cell in row.cells:
                ctext = cell.text.strip() if cell.text else ""
                if ctext:
                    row_cells.append(ctext)
            if row_cells:
                parts.append(" | ".join(row_cells))

    links = []
    try:
        if hasattr(d, "part") and hasattr(d.part, "rels"):
            for rel in d.part.rels.values():
                if "hyperlink" in getattr(rel, "reltype", ""):
                    target = getattr(rel, "target_ref", None)
                    if target and isinstance(target, str):
                        links.append(target.strip())
    except Exception:
        pass

    return "\n".join(parts), links


def _guess_name(text, filename):
    if text:
        for line in text.splitlines()[:20]:
            s = line.strip()
            if not s:
                continue
            low = s.lower()
            # Must be reasonable length and word count for a name
            words = re.findall(r"[a-zA-Z]+", low)
            if not (1 <= len(words) <= 4 and 3 <= len(s) <= 40):
                continue
            # Must not contain digits, email/url indicators, or structural punctuation
            if re.search(r"[\d@/:|\\*=<>{}[\]]", s):
                continue
            # Check stop phrases
            if low in NAME_STOP or any(stop == low for stop in NAME_STOP):
                continue
            # Check contact indicators
            if re.search(r"\b(phone|email|tel|mobile|cell|github|linkedin|contact|website|portfolio)\b", low):
                continue
            # Title / headline heuristics: reject lines containing role titles
            if set(words) & CORE_ROLE_WORDS:
                continue
            title_matches = sum(1 for w in words if w in TITLE_WORDS)
            if title_matches >= 2:
                continue
            if len(words) >= 3 and (title_matches / len(words)) >= 0.5:
                continue
            return s.title() if s.isupper() else s

    stem = os.path.splitext(filename)[0]
    stem = re.sub(r"[_\-]+", " ", stem)
    cleaned = re.sub(r"\b(?:cv|resume)\b", " ", stem, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.title() if cleaned else filename


def _extract_phone(text):
    if not text:
        return None

    lines = text.splitlines()
    contact_lines = []
    intl_bracket_lines = []
    other_lines = []

    for idx, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        # If line is explicitly an address, ID, postal code, or roll number, skip entirely
        if ID_POSTAL_KW_RE.search(s):
            continue

        if CONTACT_KW_RE.search(s):
            contact_lines.append(s)
        elif re.search(r"\+\d|(?:\(\d{2,4}\))", s):
            intl_bracket_lines.append(s)
        elif idx < 20:
            other_lines.append(s)

    def _find_valid_phone(line_list):
        for line in line_list:
            for p in PHONE_RE.findall(line):
                digits = re.sub(r"\D", "", p)
                # ZIP+4 format check: 5 digits - 4 digits is a postal code, never a phone
                if re.search(r"^\d{5}[-\s]\d{4}$", p.strip()):
                    continue
                # Unprefixed numbers with less than 10 digits are typically postal codes/IDs
                if len(digits) < 10 and not p.strip().startswith("+"):
                    continue
                if not (10 <= len(digits) <= 14 or (len(digits) == 9 and p.strip().startswith("+"))):
                    continue
                # Reject academic year ranges like '2020 2024', '2019 - 2023', '2020-2024'
                if YEAR_RANGE_RE.search(p):
                    continue
                if re.match(r"^(?:19|20)\d{2}\s*(?:19|20)\d{2}", digits):
                    continue
                # Also reject if the line itself looks like an education/employment degree date line
                # without contact keywords
                if YEAR_RANGE_RE.search(line) and not CONTACT_KW_RE.search(line):
                    continue
                # Reject repeated digits (e.g. 0000000000)
                if len(set(digits)) <= 2:
                    continue
                return p.strip()
        return None

    # Priority 1: Lines with contact keywords
    phone = _find_valid_phone(contact_lines)
    if phone:
        return phone

    # Priority 2: Lines with + or bracketed area codes
    phone = _find_valid_phone(intl_bracket_lines)
    if phone:
        return phone

    # Priority 3: Early header lines
    phone = _find_valid_phone(other_lines)
    if phone:
        return phone

    return None


CURRENT_REFERENCE_YEAR = 2026

DEGREE_PRIORITIES = {
    "phd": 4,
    "master": 3,
    "bachelor": 2,
    "associate": 1,
}

DEGREE_PATTERNS = [
    ("phd", re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.I), 4),
    ("master", re.compile(r"\b(m\.?s|m\.?sc|master'?s?|m\.?tech|m\.?eng|mba|postgraduate)\b", re.I), 3),
    ("bachelor", re.compile(r"\b(b\.?s|b\.?sc|bachelor'?s?|b\.?tech|b\.?e|undergraduate)\b", re.I), 2),
    ("associate", re.compile(r"\b(associate'?s?|a\.?s)\b", re.I), 1),
]

HIGH_SCHOOL_RE = re.compile(
    r"\b(high\s*school|secondary|matriculation|matric|a-?levels?|o-?levels?|intermediate|fsc|ics)\b",
    re.I,
)


def extract_education_tenure(text: str) -> dict:
    """Extract academic tenure details from CV text.

    Returns dict with start_year, grad_year, tenure_years, is_current_student,
    degree_level ("bachelor", "master", "phd", or None), and raw_degree_text.
    """
    default_res = {
        "start_year": None,
        "grad_year": None,
        "tenure_years": None,
        "is_current_student": False,
        "degree_level": None,
        "raw_degree_text": None,
    }
    if not text:
        return default_res

    edu_match = re.search(
        r"(?im)^\s*(?:###?\s*|\d+[\.\)]\s*)?(?:education|academic\s+background|academics|qualifications)\b[^\n]*",
        text,
    )
    if edu_match:
        sub = text[edu_match.start():]
        sec_match = re.search(
            r"(?im)\n\s*(?:###?\s*|\d+[\.\)]\s*)?(?:experience|work\s+experience|employment|projects|skills|technical\s+skills|certifications|awards|publications|leadership|interests|languages|references|contact)\b[^\n]*",
            sub[1:],
        )
        edu_text = sub[1:sec_match.start() + 1] if sec_match else sub
    else:
        edu_text = text

def _parse_edu_lines(lines, YEAR_RANGE, YEAR_ONGOING, GRAD_EXP):
    candidates = []
    for i in range(len(lines)):
        chunk_lines = lines[max(0, i - 1):min(len(lines), i + 3)]
        chunk = " ".join(chunk_lines)

        deg_level = None
        deg_prio = -1
        raw_text = None

        # First check current line for degree
        for name, rx, prio in DEGREE_PATTERNS:
            if rx.search(lines[i]):
                deg_level = name
                deg_prio = prio
                raw_text = lines[i]
                break

        if deg_level is None:
            if HIGH_SCHOOL_RE.search(lines[i]):
                deg_level = None
                deg_prio = 0
                raw_text = lines[i]
            else:
                # Search adjacent chunk lines
                for l in chunk_lines:
                    for name, rx, prio in DEGREE_PATTERNS:
                        if rx.search(l):
                            deg_level = name
                            deg_prio = prio
                            raw_text = l
                            break
                    if deg_level:
                        break

        sy, gy, ongoing = None, None, False
        # Check current line for year range first
        m_range = YEAR_RANGE.search(lines[i])
        if m_range:
            sy = int(m_range.group(1))
            gy = int(m_range.group(2))
        else:
            m_ong = YEAR_ONGOING.search(lines[i])
            if m_ong:
                sy = int(m_ong.group(1))
                ongoing = True
            else:
                m_exp = GRAD_EXP.search(lines[i])
                if m_exp:
                    gy = int(m_exp.group(1))
                else:
                    # Fallback to chunk only if current line is not explicitly high school
                    if deg_prio != 0:
                        m_range = YEAR_RANGE.search(chunk)
                        if m_range:
                            sy = int(m_range.group(1))
                            gy = int(m_range.group(2))
                        else:
                            m_ong = YEAR_ONGOING.search(chunk)
                            if m_ong:
                                sy = int(m_ong.group(1))
                                ongoing = True
                            m_exp = GRAD_EXP.search(chunk)
                            if m_exp:
                                gy = int(m_exp.group(1))

        if sy is not None or gy is not None or deg_prio >= 0:
            candidates.append({
                "sy": sy,
                "gy": gy,
                "ongoing": ongoing,
                "deg_level": deg_level,
                "deg_prio": deg_prio,
                "raw_text": raw_text or lines[i],
            })
    return candidates


def extract_education_tenure(text: str) -> dict:
    """Extract academic tenure details from CV text.

    Returns dict with start_year, grad_year, tenure_years, is_current_student,
    degree_level ("bachelor", "master", "phd", or None), and raw_degree_text.
    """
    default_res = {
        "start_year": None,
        "grad_year": None,
        "tenure_years": None,
        "is_current_student": False,
        "degree_level": None,
        "raw_degree_text": None,
    }
    if not text:
        return default_res

    edu_match = re.search(
        r"(?im)^\s*(?:###?\s*|\d+[\.\)]\s*)?(?:education|academic\s+background|academics|qualifications)\b[^\n]*",
        text,
    )
    if edu_match:
        sub = text[edu_match.start():]
        sec_match = re.search(
            r"(?im)\n\s*(?:###?\s*|\d+[\.\)]\s*)?(?:experience|work\s+experience|employment|projects|skills|technical\s+skills|certifications|awards|publications|leadership|interests|languages|references|contact)\b[^\n]*",
            sub[1:],
        )
        edu_text = sub[1:sec_match.start() + 1] if sec_match else sub
    else:
        edu_text = text

    YEAR_RANGE = re.compile(r"\b(19\d{2}|20\d{2})\s*(?:[-–—/~\u2010-\u2015\ufffd]|to|[^\w\s\d])\s*(19\d{2}|20\d{2})\b")
    YEAR_ONGOING = re.compile(r"\b(19\d{2}|20\d{2})\s*(?:[-–—/~\u2010-\u2015\ufffd]|to|[^\w\s\d])\s*(?:Present|Current|Ongoing|Now)\b", re.I)
    GRAD_EXP = re.compile(
        r"(?:expected\s*(?:graduation|graduating|date|completion)?|graduation\s*(?:date)?|class\s+of|anticipated\s*(?:graduation|completion)?|graduating)\s*[:\-\s]*\s*(?:in\s*)?(?:[A-Za-z]+\s+)?(202[0-9])",
        re.I,
    )

    lines = [l.strip() for l in edu_text.splitlines() if l.strip()]
    candidates = _parse_edu_lines(lines, YEAR_RANGE, YEAR_ONGOING, GRAD_EXP) if lines else []

    # If section parsing produced no university degree, fall back to parsing full document text
    has_university_deg = any(c.get("deg_level") in ("bachelor", "master", "phd") for c in candidates)
    if not candidates or (not has_university_deg and edu_match):
        full_lines = [l.strip() for l in text.splitlines() if l.strip()]
        full_candidates = _parse_edu_lines(full_lines, YEAR_RANGE, YEAR_ONGOING, GRAD_EXP)
        if full_candidates:
            if any(c.get("deg_level") in ("bachelor", "master", "phd") for c in full_candidates) or not candidates:
                candidates = full_candidates

    if not candidates:
        return default_res

    def score_entry(c):
        score = c["deg_prio"] * 100
        is_cur = False
        if c["gy"] is not None and c["gy"] >= CURRENT_REFERENCE_YEAR:
            is_cur = True
        elif c["ongoing"]:
            is_cur = True
        if is_cur:
            score += 50
        if c["sy"] is not None:
            score += 10
        if c["gy"] is not None:
            score += 10
        return score

    best = max(candidates, key=score_entry)

    sy = best["sy"]
    gy = best["gy"]
    ongoing = best["ongoing"]
    deg = best["deg_level"]
    if deg not in ("bachelor", "master", "phd"):
        deg = None

    if gy is not None:
        if sy is None:
            default_span = 4 if deg == "bachelor" else (2 if deg == "master" else (4 if deg == "phd" else 4))
            sy = gy - default_span
        tenure = max(1, gy - sy)
        is_current = (gy >= CURRENT_REFERENCE_YEAR)
    elif ongoing and sy is not None:
        tenure = max(1, CURRENT_REFERENCE_YEAR - sy)
        is_current = True
    elif sy is not None:
        default_span = 4 if deg == "bachelor" else (2 if deg == "master" else 4)
        gy = sy + default_span
        tenure = default_span
        is_current = (gy >= CURRENT_REFERENCE_YEAR)
    else:
        tenure = None
        is_current = False

    return {
        "start_year": sy,
        "grad_year": gy,
        "tenure_years": tenure,
        "is_current_student": is_current,
        "degree_level": deg,
        "raw_degree_text": best["raw_text"],
    }


def estimate_cv_project_count(text: str, cv_repo_links: list = None) -> int:
    """Detect project section markers and estimate total distinct projects listed on CV."""
    repo_count = len(cv_repo_links) if isinstance(cv_repo_links, list) else 0
    if not text:
        return repo_count

    # Count repo link phrases in text (e.g. 'github repo', 'github.com/')
    explicit_repo_mentions = len(re.findall(r"(?i)\bgithub(?:\.com/|\s+repo)\b", text))

    proj_header_re = re.compile(
        r"(?im)^\s*(?:###?\s*|\d+[\.\)]\s*)?(?:(?:key|academic|personal|selected|technical|featured|final\s+year)?\s*projects?|project\s+experience)\b[^\n]*"
    )
    m = proj_header_re.search(text)
    if not m:
        return max(repo_count, explicit_repo_mentions)

    sub = text[m.end():]
    next_sec_re = re.compile(
        r"(?im)\n\s*(?:###?\s*|\d+[\.\)]\s*)?(?:education|academic\s+background|experience|work\s+experience|employment|skills|technical\s+skills|certifications|awards|publications|leadership|interests|languages|references|contact)\b[^\n]*"
    )
    m_next = next_sec_re.search(sub)
    proj_text = sub[:m_next.start()] if m_next else sub
    lines = [l.strip() for l in proj_text.splitlines() if l.strip()]
    if not lines:
        return max(repo_count, explicit_repo_mentions, 1 if m else 0)

    # 1. Bold project titles
    bold_projects = [l for l in lines if re.match(r"^\s*[\u2022\*\-\u25aa\u25cf]?\s*\*\*([^*]{3,60})\*\*", l)]
    if bold_projects:
        return max(len(bold_projects), repo_count)

    # 2. Numbered items
    numbered = [l for l in lines if re.match(r"^\s*\d+[\.\)]\s+([A-Za-z0-9][^\n]{3,60})", l)]
    if numbered:
        return max(len(numbered), repo_count)

    # 3. Paragraph blocks separated by empty lines
    blocks = [b.strip() for b in re.split(r"\n\s*\n", proj_text) if b.strip()]
    if len(blocks) > 1:
        return max(len(blocks), repo_count)

    # 4. Top-level bullet items with title/stack separators
    bullet_items = []
    for l in lines:
        if re.match(r"^\s*[\u2022\*\-\u25aa\u25cf]\s+[A-Za-z0-9]", l):
            if re.search(r"[:|–—]|\b(202[0-9]|201[0-9])\b", l) or not any(
                w in l.lower() for w in ["developed", "built", "implemented", "created", "designed", "worked on", "responsible"]
            ):
                bullet_items.append(l)
    if bullet_items:
        return max(len(bullet_items), repo_count)

    # 5. Non-bullet title lines
    title_lines = [l for l in lines if not re.match(r"^\s*[\u2022\*\-\u25aa\u25cf]", l) and 3 <= len(l) <= 60]
    if title_lines:
        return max(len(title_lines), repo_count)

    return max(1 if lines else 0, repo_count, explicit_repo_mentions)


def extract_cv_info(text: str, filename: str = "resume.pdf", links: list = None) -> dict:
    """Extract candidate details, contact info, links, education tenure, and project count."""
    if links is None:
        links = []
    blob = text + "\n" + "\n".join(links)

    profile_users = Counter()
    repo_users = Counter()
    original_case = {}
    repo_links = []

    for m in GH_RE.finditer(blob):
        user, repo = m.group(1), m.group(2)
        if user.lower() in GH_RESERVED:
            continue
        original_case.setdefault(user.lower(), user)

        if repo:
            clean_repo = re.sub(r"\.git$", "", repo.rstrip(".,);:!?'\"/"), flags=re.I)
            if not clean_repo:
                profile_users[user.lower()] += 1
                continue
            if clean_repo.lower() in GH_PROFILE_SUBPAGES:
                profile_users[user.lower()] += 1
                continue
            repo_links.append({"owner": user, "repo": clean_repo})
            repo_users[user.lower()] += 1
        else:
            profile_users[user.lower()] += 1

    # Only assign a personal GitHub handle if an explicit profile link exists,
    # preventing third-party orgs (e.g. torvalds/linux or facebook/react) from being misattributed.
    if profile_users:
        github_username = original_case[profile_users.most_common(1)[0][0]]
    else:
        github_username = None

    linkedin = None
    m = LI_RE.search(blob)
    if m:
        linkedin = m.group(0).rstrip(".,);:!?'\"")
        if not linkedin.lower().startswith("http"):
            linkedin = "https://" + linkedin

    emails = [e.rstrip(".,);:!?'\"") for e in EMAIL_RE.findall(blob) if "linkedin" not in e.lower()]
    phone = _extract_phone(text)

    others = []
    for u in URL_RE.findall(blob):
        u = u.rstrip(".,);:!?'\"")
        low = u.lower()
        if "github.com" in low or "linkedin.com" in low or low.startswith("mailto:"):
            continue
        if u not in others:
            others.append(u)

    # de-duplicate repo links preserving order
    seen, uniq_repos = set(), []
    for r in repo_links:
        key = (r["owner"].lower(), r["repo"].lower())
        if key not in seen:
            seen.add(key)
            uniq_repos.append(r)

    education_tenure = extract_education_tenure(text)
    cv_project_count = estimate_cv_project_count(text, cv_repo_links=uniq_repos)

    return {
        "text": text.strip(),
        "name": _guess_name(text, filename),
        "email": emails[0] if emails else None,
        "emails": emails,
        "phone": phone,
        "github_username": github_username,
        "linkedin_url": linkedin,
        "other_links": others[:10],
        "cv_repo_links": uniq_repos[:20],
        "repo_links": uniq_repos[:20],
        "education_tenure": education_tenure,
        "cv_project_count": cv_project_count,
    }


def extract_cv(path, filename):
    text, links = read_file(path)
    return extract_cv_info(text, filename=filename, links=links)
