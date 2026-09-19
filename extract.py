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


def extract_cv(path, filename):
    text, links = read_file(path)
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
    }
