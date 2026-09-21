"""Fetch a compact, evidence-style profile of a GitHub user.

Without GITHUB_TOKEN the API allows only 60 requests/hour (about 6 candidates).
With a token it allows 5,000/hour, which is plenty for a batch of 40+.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import email.utils
import json
import os
import re
import urllib.parse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

API = "https://api.github.com"
README_LIMIT = 6          # how many top repos get a README check
README_CHARS = 900        # excerpt size kept for the LLM
GENERIC_NAME = re.compile(
    r"todo|to-do|calculator|weather|tic-?tac|hello-?world|first-?repo|practice|assignment|"
    r"clone|^test|^demo|^untitled|snake-?game|number-?guess", re.I
)


class GitHubError(Exception):
    pass


class RateLimited(GitHubError):
    """Raised when GitHub primary, secondary, or abuse rate limit is encountered."""
    def __init__(self, message: str, retry_after: int = None, reset_epoch: int = None):
        super().__init__(message)
        self.retry_after = retry_after
        self.retry_after_seconds = retry_after
        self.reset_epoch = reset_epoch


def _session():
    s = requests.Session()
    s.headers.update({
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cv-screener",
    })
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        from dotenv import load_dotenv
        load_dotenv(override=True)
        token = os.getenv("GITHUB_TOKEN")
    if token:
        s.headers["Authorization"] = f"Bearer {token.strip()}"

    # Configure resilient connection pool with retries for transient server errors (502, 503, 504)
    retries = Retry(
        total=2,
        backoff_factor=0.3,
        status_forcelist=[502, 503, 504],
        raise_on_status=False
    )
    adapter = HTTPAdapter(
        pool_connections=README_LIMIT,
        pool_maxsize=README_LIMIT,
        max_retries=retries
    )
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s


def _parse_retry_after(header_val):
    if not header_val:
        return None
    header_val = str(header_val).strip()
    if header_val.isdigit():
        return max(1, int(header_val))
    try:
        parsed_dt = email.utils.parsedate_to_datetime(header_val)
        if parsed_dt:
            if parsed_dt.tzinfo is None:
                parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
            diff = (parsed_dt - datetime.now(timezone.utc)).total_seconds()
            return max(1, int(diff))
    except Exception:
        pass
    return None


def _parse_reset_epoch(header_val):
    if not header_val:
        return None
    try:
        return int(str(header_val).strip())
    except (ValueError, TypeError):
        return None


def _get(s, url, **kw):
    try:
        r = s.get(url, timeout=25, **kw)
    except requests.RequestException as e:
        raise GitHubError(f"Could not reach GitHub: {e}") from e

    is_rate_limited = False
    retry_after_val = _parse_retry_after(r.headers.get("Retry-After"))
    reset_epoch = _parse_reset_epoch(r.headers.get("X-RateLimit-Reset"))
    remaining = r.headers.get("X-RateLimit-Remaining")

    # 1. Status 429 is always a rate limit (primary or secondary)
    if r.status_code == 429:
        is_rate_limited = True
    elif r.status_code == 403:
        # 2. Status 403 with 0 remaining is primary rate limit
        if remaining == "0":
            is_rate_limited = True
        # 3. Status 403 with Retry-After header
        elif retry_after_val is not None:
            is_rate_limited = True
        else:
            # 4. Status 403 with secondary or abuse rate limit in body even if remaining != 0
            body_text = r.text.lower()
            abuse_indicators = (
                "secondary rate limit",
                "rate limit",
                "abuse detection",
                "please wait a few minutes",
                "too many requests",
            )
            if any(ind in body_text for ind in abuse_indicators):
                is_rate_limited = True

    if is_rate_limited:
        retry_seconds = None
        if retry_after_val is not None:
            retry_seconds = retry_after_val
        elif reset_epoch is not None:
            now_epoch = int(datetime.now(timezone.utc).timestamp())
            retry_seconds = max(1, reset_epoch - now_epoch)
        else:
            # Default secondary rate limit backoff if GitHub omits headers
            retry_seconds = 60

        when_parts = []
        if retry_seconds is not None:
            when_parts.append(f"retry after {retry_seconds}s")
        if reset_epoch is not None:
            resets_at = datetime.fromtimestamp(reset_epoch, tz=timezone.utc).strftime("%H:%M:%S UTC")
            when_parts.append(f"resets around {resets_at}")

        when = f" ({', '.join(when_parts)})" if when_parts else f" (retry after {retry_seconds}s)"
        hint = "" if os.getenv("GITHUB_TOKEN") else " Add GITHUB_TOKEN to .env to raise the limit to 5,000/hour."
        raise RateLimited(f"GitHub rate limit reached{when}.{hint} Use Retry failed once it resets.",
                          retry_after=retry_seconds,
                          reset_epoch=reset_epoch)
    return r


def _dt(value):
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _days_ago(value):
    d = _dt(value)
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - d).days)


TARGET_AUDIT_LIMIT = 8
_NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
BOILERPLATE_RE = re.compile(
    r"^(?:initial\s+commit|first\s+commit|create\s+next\s+app|create\s+react\s+app|initialize\s+project|init|commit)$",
    re.I
)


def _tokens(s):
    return [t for t in re.split(r"[^a-z0-9]+", (s or "").lower()) if t]


def _names_match(n1, n2):
    t1 = _tokens(n1)
    t2 = _tokens(n2)
    if not t1 or not t2:
        return False
    s1, s2 = set(t1), set(t2)
    common = s1 & s2
    if len(t1) >= 2 and len(t2) >= 2:
        if len(common) >= 2:
            return True
        if len(common) == 1:
            rem1 = [t for t in t1 if t not in common and t not in _NAME_SUFFIXES]
            rem2 = [t for t in t2 if t not in common and t not in _NAME_SUFFIXES]
            if not rem1 or not rem2:
                return True
            for a in rem1:
                for b in rem2:
                    if a == b or a.startswith(b) or b.startswith(a):
                        return True
            return False
        return False
    return bool(common)


def sanitize_requirements_txt(content: str) -> list:
    """Sanitize Python requirements.txt, stripping version specifiers, comments, pip flags, and extras."""
    if not content or not isinstance(content, str):
        return []
    packages = set()
    for raw_line in content.splitlines():
        # 1. Strip comments
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        # 2. Skip pip flags/options (e.g. -r, -i, -f, --extra-index-url)
        if line.startswith(("-", "--")):
            continue
        # 3. Strip environment markers (e.g. ; sys_platform == 'win32')
        line = line.split(";", 1)[0].strip()
        # 4. Strip extras / brackets (e.g. uvicorn[standard] -> uvicorn)
        line = re.sub(r"\[.*?\]", "", line).strip()
        # 5. Strip version specifiers (===, ==, ~=, !=, <=, >=, <, >)
        parts = re.split(r"(?:===|==|~=|!=|<=|>=|<|>)", line, 1)
        pkg = parts[0].strip().lower()
        # 6. Basic validity check for python package name
        if pkg and re.match(r"^[a-z0-9_.\-]+$", pkg):
            packages.add(pkg)
    return sorted(packages)


def parse_package_json(content: str) -> list:
    """Parse package.json dependencies with graceful fallback for malformed JSON."""
    if not content or not isinstance(content, str):
        return []
    try:
        data = json.loads(content)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    packages = set()
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        d = data.get(key)
        if isinstance(d, dict):
            for pkg in d:
                pkg_clean = str(pkg).strip().lower()
                if pkg_clean:
                    packages.add(pkg_clean)
    return sorted(packages)


def parse_pipfile(content: str) -> list:
    """Parse Pipfile for package names under [packages] and [dev-packages]."""
    if not content or not isinstance(content, str):
        return []
    packages = set()
    in_packages = False
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            sec = line.strip("[]").strip().lower()
            in_packages = sec in ("packages", "dev-packages")
            continue
        if in_packages and "=" in line:
            pkg = line.split("=", 1)[0].strip().strip('"\'').lower()
            if pkg and re.match(r"^[a-z0-9_.\-]+$", pkg):
                packages.add(pkg)
    return sorted(packages)


def parse_pyproject_toml(content: str) -> list:
    """Parse pyproject.toml dependencies."""
    if not content or not isinstance(content, str):
        return []
    packages = set()
    in_deps = False
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            sec = line.strip("[]").strip().lower()
            in_deps = any(d in sec for d in ("dependencies", "poetry.dependencies"))
            continue
        if in_deps:
            if "=" in line:
                pkg = line.split("=", 1)[0].strip().strip('"\'').lower()
                if pkg and re.match(r"^[a-z0-9_.\-]+$", pkg) and pkg != "python":
                    packages.add(pkg)
            elif line.startswith('"') or line.startswith("'"):
                item = line.strip(",'\" ")
                item = re.split(r"(?:===|==|~=|!=|<=|>=|<|>|;|\[)", item, 1)[0].strip().lower()
                if item and re.match(r"^[a-z0-9_.\-]+$", item) and item != "python":
                    packages.add(item)
    return sorted(packages)


def parse_go_mod(content: str) -> list:
    """Parse go.mod for module dependencies."""
    if not content or not isinstance(content, str):
        return []
    packages = set()
    in_require = False
    for raw_line in content.splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("require ("):
            in_require = True
            continue
        if in_require and line == ")":
            in_require = False
            continue
        if in_require:
            parts = line.split()
            if parts:
                mod = parts[0].strip().lower()
                base = mod.split("/")[-1]
                packages.add(base)
                packages.add(mod)
        elif line.startswith("require "):
            parts = line[len("require "):].strip().split()
            if parts:
                mod = parts[0].strip().lower()
                base = mod.split("/")[-1]
                packages.add(base)
                packages.add(mod)
    return sorted(packages)


def parse_cargo_toml(content: str) -> list:
    """Parse Cargo.toml dependencies."""
    if not content or not isinstance(content, str):
        return []
    packages = set()
    in_deps = False
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            sec = line.strip("[]").strip().lower()
            in_deps = "dependencies" in sec
            continue
        if in_deps and "=" in line:
            pkg = line.split("=", 1)[0].strip().strip('"\'').lower()
            if pkg and re.match(r"^[a-z0-9_.\-]+$", pkg):
                packages.add(pkg)
    return sorted(packages)


def parse_manifest(filename: str, content: str) -> list:
    """Parse any recognized dependency manifest file into a sanitized list of package names."""
    fn = (filename or "").lower()
    if fn == "requirements.txt" or fn.endswith(".requirements.txt"):
        return sanitize_requirements_txt(content)
    elif fn == "package.json":
        return parse_package_json(content)
    elif fn == "pipfile":
        return parse_pipfile(content)
    elif fn == "pyproject.toml":
        return parse_pyproject_toml(content)
    elif fn == "go.mod":
        return parse_go_mod(content)
    elif fn == "cargo.toml":
        return parse_cargo_toml(content)
    return []


def _is_candidate_commit(commit, candidate_login="", gh_name="", cv_name="", gh_email="", cv_email=""):
    """Check whether a git commit was authored or committed by the candidate."""
    cand_login = (candidate_login or "").lower().strip()
    c_names = {n.lower().strip() for n in (gh_name, cv_name) if n and n.strip()}
    c_emails = {e.lower().strip() for e in (gh_email, cv_email) if e and e.strip()}

    author_login = ((commit.get("author") or {}).get("login") or "").lower().strip()
    committer_login = ((commit.get("committer") or {}).get("login") or "").lower().strip()

    git_commit = commit.get("commit") or {}
    git_author = git_commit.get("author") or {}
    git_committer = git_commit.get("committer") or {}

    author_name = (git_author.get("name") or "").strip()
    committer_name = (git_committer.get("name") or "").strip()
    author_email = (git_author.get("email") or "").strip().lower()
    committer_email = (git_committer.get("email") or "").strip().lower()

    # 1. Login match
    if cand_login:
        if author_login == cand_login or committer_login == cand_login:
            return True
        if cand_login in author_email or cand_login in committer_email:
            return True

    # 2. Email match
    if author_email and author_email in c_emails:
        return True
    if committer_email and committer_email in c_emails:
        return True

    # 3. Name match
    for cn in c_names:
        if author_name and _names_match(author_name, cn):
            return True
        if committer_name and _names_match(committer_name, cn):
            return True

    # 4. Fallback name/login token overlap
    if cand_login and len(cand_login) >= 3:
        if cand_login in author_name.lower() or cand_login in committer_name.lower():
            return True

    return False


def audit_repository(s, owner, repo_name, safe_user, gh_name="", cv_name="", gh_email="", cv_email="", repo_obj=None):
    """Audit a single GitHub repository: commits, authorship %, README, and dependency manifests."""
    safe_owner = urllib.parse.quote(str(owner or "").strip(), safe="")
    safe_repo = urllib.parse.quote(str(repo_name or "").strip(), safe="")
    repo_url = (repo_obj.get("url") if repo_obj else None) or f"https://github.com/{safe_owner}/{safe_repo}"

    # 1. README check
    has_readme = repo_obj.get("has_readme") if repo_obj else None
    readme_excerpt = repo_obj.get("readme_excerpt", "") if repo_obj else ""
    if has_readme is None:
        try:
            rd = _get(s, f"{API}/repos/{safe_owner}/{safe_repo}/readme", headers={"Accept": "application/vnd.github.raw"})
            if rd.status_code == 200:
                has_readme = True
                readme_excerpt = rd.text.strip()[:README_CHARS]
            elif rd.status_code == 404:
                has_readme = False
                readme_excerpt = ""
            else:
                has_readme = False
                readme_excerpt = ""
        except RateLimited:
            raise
        except Exception:
            has_readme = False
            readme_excerpt = ""
        if repo_obj is not None:
            repo_obj["has_readme"] = has_readme
            repo_obj["readme_excerpt"] = readme_excerpt

    # 2. Commit inspection (bounded by per_page=100, page 1 only)
    commits_list = []
    total_commits = 0
    candidate_commits = 0
    authorship_pct = 0.0
    status = "ok"

    try:
        c_resp = _get(s, f"{API}/repos/{safe_owner}/{safe_repo}/commits", params={"per_page": 100})
        if c_resp.status_code == 409:
            # 409 Conflict: Empty repository with 0 commits (EC-03)
            status = "zero_commits"
        elif c_resp.status_code == 404:
            # 404 Not Found: Private or deleted repo (EC-10)
            status = "not_found"
        elif c_resp.status_code == 200:
            data = c_resp.json()
            if isinstance(data, list):
                commits_list = data
                total_commits = len(commits_list)
                candidate_commits = sum(
                    1 for c in commits_list
                    if _is_candidate_commit(c, safe_user, gh_name, cv_name, gh_email, cv_email)
                )
                authorship_pct = round((candidate_commits / total_commits) * 100, 1) if total_commits > 0 else 0.0
        else:
            status = "error"
    except RateLimited:
        raise
    except Exception:
        status = "error"

    # 3. Commit timeline & dates
    candidate_dates = []
    for c in commits_list:
        if _is_candidate_commit(c, safe_user, gh_name, cv_name, gh_email, cv_email):
            d_str = ((c.get("commit") or {}).get("author") or {}).get("date")
            d = _dt(d_str)
            if d:
                candidate_dates.append(d)

    first_commit_date = min(candidate_dates).isoformat() if candidate_dates else None
    last_commit_date = max(candidate_dates).isoformat() if candidate_dates else None
    commit_span_days = max(0, (max(candidate_dates) - min(candidate_dates)).days) if len(candidate_dates) >= 2 else 0

    # 4. Dependency Manifest Inspection
    manifest_files = []
    dependencies = set()
    if status not in ("not_found", "zero_commits"):
        try:
            cnt_resp = _get(s, f"{API}/repos/{safe_owner}/{safe_repo}/contents")
            if cnt_resp.status_code == 200:
                entries = cnt_resp.json()
                if isinstance(entries, list):
                    root_files = {e.get("name"): e for e in entries if isinstance(e, dict) and e.get("type") == "file"}
                    manifest_names = ["requirements.txt", "package.json", "Pipfile", "pyproject.toml", "go.mod", "Cargo.toml"]
                    for mf in manifest_names:
                        matched_name = next((k for k in root_files if k.lower() == mf.lower()), None)
                        if matched_name:
                            manifest_files.append(matched_name)
                            try:
                                m_raw = _get(
                                    s,
                                    f"{API}/repos/{safe_owner}/{safe_repo}/contents/{urllib.parse.quote(matched_name)}",
                                    headers={"Accept": "application/vnd.github.raw"}
                                )
                                if m_raw.status_code == 200:
                                    deps = parse_manifest(matched_name, m_raw.text)
                                    dependencies.update(deps)
                            except RateLimited:
                                raise
                            except Exception:
                                pass
        except RateLimited:
            raise
        except Exception:
            pass

    # 5. Heuristic classification
    commit_messages = [
        (((c.get("commit") or {}).get("message") or "").strip().lower())
        for c in commits_list
    ]
    is_boilerplate = False
    if total_commits <= 2 and commit_messages:
        if any(BOILERPLATE_RE.match(m) for m in commit_messages):
            is_boilerplate = True

    if status == "not_found":
        heuristic_status = "not_found"
        heuristic_notes = "Repository not found or private."
    elif status == "zero_commits" or total_commits == 0:
        heuristic_status = "zero_commits"
        heuristic_notes = "Repository is empty (0 commits)."
    elif total_commits == 1 or (candidate_commits == 1 and total_commits == 1):
        heuristic_status = "single_commit_dump"
        heuristic_notes = "Single-commit code dump with no incremental development history."
    elif is_boilerplate and candidate_commits <= 1:
        heuristic_status = "boilerplate_template"
        heuristic_notes = "Boilerplate template or starter project with minimal candidate changes."
    elif candidate_commits == 0 and total_commits > 0:
        heuristic_status = "zero_candidate_commits"
        heuristic_notes = f"Candidate authored 0 of {total_commits} commits in this repository."
    elif authorship_pct < 50.0:
        heuristic_status = "collaborator_repo"
        heuristic_notes = f"Collaborator repository: candidate authored {candidate_commits}/{total_commits} ({authorship_pct}%) commits."
    else:
        heuristic_status = "authentic_original"
        if commit_span_days >= 7 or candidate_commits >= 5:
            heuristic_notes = f"Authentic iterative development: {candidate_commits} candidate commits spanning {commit_span_days} days."
        else:
            heuristic_notes = f"Authentic original: candidate authored {candidate_commits}/{total_commits} ({authorship_pct}%) commits."

    return {
        "name": repo_name,
        "owner": owner,
        "full_name": f"{owner}/{repo_name}",
        "url": repo_url,
        "is_fork": bool(repo_obj.get("fork")) if repo_obj else False,
        "language": repo_obj.get("language") if repo_obj else None,
        "stars": repo_obj.get("stars", 0) if repo_obj else 0,
        "total_commits": total_commits,
        "candidate_commits": candidate_commits,
        "candidate_authorship_pct": authorship_pct,
        "first_commit_date": first_commit_date,
        "last_commit_date": last_commit_date,
        "commit_span_days": commit_span_days,
        "has_readme": has_readme,
        "readme_excerpt": readme_excerpt,
        "manifest_files": manifest_files,
        "dependencies": sorted(list(dependencies)),
        "heuristic_status": heuristic_status,
        "heuristic_notes": heuristic_notes,
    }


def fetch(username, cv_repo_links=None, cv_name="", cv_email=""):
    s = _session()
    safe_user = urllib.parse.quote(str(username or "").strip(), safe="")
    if not safe_user:
        return {
            "found": False,
            "username": username,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "deep_audit": {
                "audited_repos": [],
                "overall_authorship_percent": 0.0,
                "total_commits_analyzed": 0,
                "total_candidate_commits": 0,
                "verified_manifest_skills": [],
                "iteration_level": "none",
                "anomalies": [],
            }
        }

    r = _get(s, f"{API}/users/{safe_user}")
    if r.status_code == 404:
        return {
            "found": False,
            "username": username,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "deep_audit": {
                "audited_repos": [],
                "overall_authorship_percent": 0.0,
                "total_commits_analyzed": 0,
                "total_candidate_commits": 0,
                "verified_manifest_skills": [],
                "iteration_level": "none",
                "anomalies": [],
            }
        }
    if r.status_code != 200:
        raise GitHubError(f"GitHub returned {r.status_code} for user '{username}'.")
    u = r.json() if isinstance(r.json(), dict) else {}

    gh_name = u.get("name") or ""
    gh_email = u.get("email") or ""

    raw_repos = []
    for page in (1, 2):
        rr = _get(s, f"{API}/users/{safe_user}/repos", params={"per_page": 100, "sort": "pushed", "type": "owner", "page": page})
        if rr.status_code != 200:
            break
        chunk = rr.json()
        if not isinstance(chunk, list):
            break
        raw_repos.extend(chunk)
        if len(chunk) < 100:
            break

    repos = []
    for x in raw_repos:
        if not isinstance(x, dict):
            continue
        repos.append({
            "name": x.get("name") or "unnamed",
            "description": x.get("description") or "",
            "language": x.get("language"),
            "stars": x.get("stargazers_count") or 0,
            "forks_count": x.get("forks_count") or 0,
            "fork": bool(x.get("fork")),
            "archived": bool(x.get("archived")),
            "size_kb": x.get("size") or 0,
            "homepage": x.get("homepage") or "",
            "topics": x.get("topics") if isinstance(x.get("topics"), list) else [],
            "pushed_at": x.get("pushed_at"),
            "created_at": x.get("created_at"),
            "url": x.get("html_url") or "",
            "has_readme": None,
            "readme_excerpt": "",
        })

    originals = [r for r in repos if not r["fork"]]

    # -------------------------------------------------------------
    # Deep Repository & Project Audit (target repos up to 8)
    # Priority 1: CV project links
    # Priority 2: Candidate original repos (sorted by pushed_at / stars)
    # -------------------------------------------------------------
    target_audit_repos = []
    seen_target_names = set()

    if cv_repo_links and isinstance(cv_repo_links, list):
        for link in cv_repo_links:
            if not isinstance(link, dict):
                continue
            r_owner = link.get("owner") or safe_user
            r_name = link.get("repo")
            if not r_name:
                continue
            key = (str(r_owner).lower(), str(r_name).lower())
            if key not in seen_target_names:
                seen_target_names.add(key)
                matched_obj = next((r for r in repos if r["name"].lower() == str(r_name).lower()), None)
                target_audit_repos.append({
                    "owner": str(r_owner),
                    "name": str(r_name),
                    "repo_obj": matched_obj,
                })
            if len(target_audit_repos) >= TARGET_AUDIT_LIMIT:
                break

    if len(target_audit_repos) < TARGET_AUDIT_LIMIT:
        sorted_originals = sorted(
            originals,
            key=lambda r: (r.get("pushed_at") or "", r.get("stars") or 0),
            reverse=True
        )
        for r in sorted_originals:
            key = (safe_user.lower(), r["name"].lower())
            if key not in seen_target_names:
                seen_target_names.add(key)
                target_audit_repos.append({
                    "owner": safe_user,
                    "name": r["name"],
                    "repo_obj": r,
                })
            if len(target_audit_repos) >= TARGET_AUDIT_LIMIT:
                break

    audited_repos = []
    if target_audit_repos:
        with ThreadPoolExecutor(max_workers=min(4, len(target_audit_repos))) as pool:
            futures = {
                pool.submit(
                    audit_repository,
                    s,
                    t["owner"],
                    t["name"],
                    safe_user,
                    gh_name=gh_name,
                    cv_name=cv_name,
                    gh_email=gh_email,
                    cv_email=cv_email,
                    repo_obj=t.get("repo_obj")
                ): t for t in target_audit_repos
            }
            for fut in as_completed(futures):
                try:
                    repo_audit = fut.result()
                    audited_repos.append(repo_audit)
                except RateLimited:
                    for f in futures:
                        f.cancel()
                    raise
                except Exception:
                    pass

    # Ensure remaining top original repos (up to README_LIMIT) have README fetched if not audited
    remaining_readme_repos = [r for r in originals[:README_LIMIT] if r.get("has_readme") is None]
    if remaining_readme_repos:
        def _fetch_readme(repo):
            repo_name = repo.get("name") or ""
            safe_repo = urllib.parse.quote(repo_name, safe="")
            try:
                rd = _get(s, f"{API}/repos/{safe_user}/{safe_repo}/readme", headers={"Accept": "application/vnd.github.raw"})
                if rd.status_code == 200:
                    repo["has_readme"] = True
                    repo["readme_excerpt"] = rd.text.strip()[:README_CHARS]
                else:
                    repo["has_readme"] = False
                    repo["readme_excerpt"] = ""
            except RateLimited:
                raise
            except Exception:
                repo["has_readme"] = False
                repo["readme_excerpt"] = ""

        with ThreadPoolExecutor(max_workers=min(README_LIMIT, len(remaining_readme_repos))) as pool:
            futures = {pool.submit(_fetch_readme, repo): repo for repo in remaining_readme_repos}
            for fut in as_completed(futures):
                try:
                    fut.result()
                except RateLimited:
                    for f in futures:
                        f.cancel()
                    raise
                except Exception:
                    repo = futures[fut]
                    repo["has_readme"] = False
                    repo["readme_excerpt"] = ""

    # Sort audited repos matching target_audit_repos order
    audited_map = {f"{r['owner'].lower()}/{r['name'].lower()}": r for r in audited_repos}
    ordered_audited_repos = []
    for t in target_audit_repos:
        key = f"{t['owner'].lower()}/{t['name'].lower()}"
        if key in audited_map:
            ordered_audited_repos.append(audited_map[key])

    # Recent activity (public events cover roughly the last 90 days)
    push_events, active_days = 0, set()
    try:
        ev = _get(s, f"{API}/users/{safe_user}/events/public", params={"per_page": 100})
        if ev.status_code == 200:
            events_data = ev.json()
            if isinstance(events_data, list):
                for e in events_data:
                    if isinstance(e, dict):
                        created = e.get("created_at") or ""
                        if len(created) >= 10:
                            active_days.add(created[:10])
                        if e.get("type") == "PushEvent":
                            push_events += 1
    except RateLimited:
        raise
    except GitHubError:
        pass

    langs = {}
    for r in originals:
        lang = r.get("language")
        if lang:
            langs[lang] = langs.get(lang, 0) + 1

    last_push = max((r["pushed_at"] for r in originals if r.get("pushed_at")), default=None)
    metrics = {
        "public_repos": len(repos),
        "original_repos": len(originals),
        "forked_repos": len(repos) - len(originals),
        "empty_repos": sum(1 for r in originals if (r.get("size_kb") or 0) == 0),
        "with_description": sum(1 for r in originals if r.get("description")),
        "with_homepage": sum(1 for r in originals if r.get("homepage")),
        "generic_named": sum(1 for r in originals if GENERIC_NAME.search(r.get("name") or "")),
        "stars_total": sum(r.get("stars") or 0 for r in originals),
        "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        "last_push": last_push,
        "days_since_last_push": _days_ago(last_push),
        "push_events_90d": push_events,
        "active_days_90d": len([d for d in active_days if d]),
        "account_age_days": _days_ago(u.get("created_at")),
    }

    # Aggregate deep audit metrics
    total_commits_analyzed = sum(r.get("total_commits", 0) for r in ordered_audited_repos)
    total_candidate_commits = sum(r.get("candidate_commits", 0) for r in ordered_audited_repos)
    overall_authorship_pct = (
        round((total_candidate_commits / total_commits_analyzed) * 100, 1)
        if total_commits_analyzed > 0 else 0.0
    )

    all_deps = set()
    for r in ordered_audited_repos:
        all_deps.update(r.get("dependencies", []))
    verified_manifest_skills = sorted(list(all_deps))

    if total_candidate_commits == 0:
        iteration_level = "none"
    elif any(r.get("heuristic_status") == "authentic_original" and r.get("commit_span_days", 0) >= 14 for r in ordered_audited_repos):
        iteration_level = "high"
    elif any(r.get("heuristic_status") == "authentic_original" for r in ordered_audited_repos) or total_candidate_commits >= 10:
        iteration_level = "moderate"
    elif all(r.get("heuristic_status") in ("single_commit_dump", "boilerplate_template", "zero_candidate_commits") for r in ordered_audited_repos if r.get("total_commits", 0) > 0):
        iteration_level = "single_burst"
    else:
        iteration_level = "low"

    deep_audit_anomalies = []
    for r in ordered_audited_repos:
        if r.get("heuristic_status") == "single_commit_dump":
            deep_audit_anomalies.append({
                "repo": r["name"],
                "type": "single_commit_dump",
                "message": f"Single-commit code dump detected in '{r['name']}' ({r['total_commits']} commit)."
            })
        elif r.get("heuristic_status") == "zero_candidate_commits":
            deep_audit_anomalies.append({
                "repo": r["name"],
                "type": "zero_candidate_commits",
                "message": f"Candidate authored 0 of {r['total_commits']} commits in '{r['name']}'."
            })

    return {
        "found": True,
        "username": u.get("login", username),
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile": {
            "name": gh_name,
            "bio": u.get("bio") or "",
            "company": u.get("company") or "",
            "blog": u.get("blog") or "",
            "email": gh_email,
            "location": u.get("location") or "",
            "followers": u.get("followers") or 0,
            "created_at": u.get("created_at"),
            "type": u.get("type") or "User",
            "url": u.get("html_url") or f"https://github.com/{safe_user}",
        },
        "metrics": metrics,
        "repo_names": [r["name"] for r in repos if r.get("name")],
        "repos": repos[:40],
        "deep_audit": {
            "audited_repos": ordered_audited_repos,
            "overall_authorship_percent": overall_authorship_pct,
            "total_commits_analyzed": total_commits_analyzed,
            "total_candidate_commits": total_candidate_commits,
            "verified_manifest_skills": verified_manifest_skills,
            "iteration_level": iteration_level,
            "anomalies": deep_audit_anomalies,
        }
    }

