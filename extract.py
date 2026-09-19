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
}
GH_RE = re.compile(r"github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})(?:/([A-Za-z0-9._-]+))?", re.I)
LI_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[A-Za-z0-9\-_%.]+/?", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{8,18}\d")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+", re.I)
NAME_STOP = {"resume", "curriculum vitae", "cv", "profile", "contact", "summary", "objective", "about me"}


def read_file(path):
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
            texts.append(page.get_text("text"))
            for link in page.get_links():
                uri = link.get("uri")
                if uri:
                    links.append(uri)
    return "\n".join(texts), links


def _read_docx(path):
    import docx  # python-docx

    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    links = [rel.target_ref for rel in d.part.rels.values() if "hyperlink" in rel.reltype]
    return "\n".join(parts), links


def _guess_name(text, filename):
    for line in text.splitlines()[:15]:
        s = line.strip()
        if 3 <= len(s) <= 40 and len(s.split()) <= 4 and not re.search(r"[\d@/:|,]", s) and s.lower() not in NAME_STOP:
            return s.title() if s.isupper() else s
    stem = os.path.splitext(filename)[0]
    return re.sub(r"[_\-]+|\bcv\b|\bresume\b", " ", stem, flags=re.I).strip().title() or filename


def extract_cv(path, filename):
    text, links = read_file(path)
    blob = text + "\n" + "\n".join(links)

    # GitHub: profile links count double, so a candidate's own profile beats stray repo links.
    users = Counter()
    original_case = {}
    repo_links = []
    for m in GH_RE.finditer(blob):
        user, repo = m.group(1), m.group(2)
        if user.lower() in GH_RESERVED:
            continue
        original_case.setdefault(user.lower(), user)
        if repo:
            repo = re.sub(r"\.git$", "", repo.rstrip("."))
            if repo:
                repo_links.append({"owner": user, "repo": repo})
            users[user.lower()] += 1
        else:
            users[user.lower()] += 2
    github_username = original_case[users.most_common(1)[0][0]] if users else None

    linkedin = None
    m = LI_RE.search(blob)
    if m:
        linkedin = m.group(0).rstrip(".,);")
        if not linkedin.lower().startswith("http"):
            linkedin = "https://" + linkedin

    emails = [e for e in EMAIL_RE.findall(blob) if "linkedin" not in e.lower()]
    phone = None
    for p in PHONE_RE.findall(text):
        digits = re.sub(r"\D", "", p)
        if 10 <= len(digits) <= 13:
            phone = p.strip()
            break

    others = []
    for u in URL_RE.findall(blob):
        u = u.rstrip(".,);")
        low = u.lower()
        if "github.com" in low or "linkedin.com" in low or low.startswith("mailto:"):
            continue
        if u not in others:
            others.append(u)

    # de-duplicate repo links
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
        "phone": phone,
        "github_username": github_username,
        "linkedin_url": linkedin,
        "other_links": others[:10],
        "cv_repo_links": uniq_repos[:20],
    }
