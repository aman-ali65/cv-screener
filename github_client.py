"""Fetch a compact, evidence-style profile of a GitHub user.

Without GITHUB_TOKEN the API allows only 60 requests/hour (about 6 candidates).
With a token it allows 5,000/hour, which is plenty for a batch of 40+.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import email.utils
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


def fetch(username):
    s = _session()
    safe_user = urllib.parse.quote(str(username or "").strip(), safe="")
    if not safe_user:
        return {"found": False, "username": username, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    r = _get(s, f"{API}/users/{safe_user}")
    if r.status_code == 404:
        return {"found": False, "username": username, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if r.status_code != 200:
        raise GitHubError(f"GitHub returned {r.status_code} for user '{username}'.")
    u = r.json() if isinstance(r.json(), dict) else {}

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

    # Parallel README check for the top most recently pushed original repos
    def _fetch_readme(repo):
        repo_name = repo.get("name") or ""
        safe_repo = urllib.parse.quote(repo_name, safe="")
        try:
            rd = _get(s, f"{API}/repos/{safe_user}/{safe_repo}/readme", headers={"Accept": "application/vnd.github.raw"})
            if rd.status_code == 200:
                repo["has_readme"] = True
                repo["readme_excerpt"] = rd.text.strip()[:README_CHARS]
            elif rd.status_code == 404:
                repo["has_readme"] = False
                repo["readme_excerpt"] = ""
            else:
                repo["has_readme"] = False
                repo["readme_excerpt"] = ""
        except RateLimited:
            raise
        except (GitHubError, Exception):
            # Gracefully handle network glitches or non-fatal errors for an individual repo
            repo["has_readme"] = False
            repo["readme_excerpt"] = ""

    target_repos = originals[:README_LIMIT]
    if target_repos:
        with ThreadPoolExecutor(max_workers=min(README_LIMIT, len(target_repos))) as pool:
            futures = {pool.submit(_fetch_readme, repo): repo for repo in target_repos}
            for fut in as_completed(futures):
                try:
                    fut.result()
                except RateLimited:
                    # Cancel pending tasks immediately and propagate rate limit
                    for f in futures:
                        f.cancel()
                    raise
                except Exception:
                    repo = futures[fut]
                    repo["has_readme"] = False
                    repo["readme_excerpt"] = ""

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
        # Non-fatal network glitch fetching events: proceed with 0 events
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

    return {
        "found": True,
        "username": u.get("login", username),
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile": {
            "name": u.get("name") or "",
            "bio": u.get("bio") or "",
            "company": u.get("company") or "",
            "blog": u.get("blog") or "",
            "email": u.get("email") or "",
            "location": u.get("location") or "",
            "followers": u.get("followers") or 0,
            "created_at": u.get("created_at"),
            "type": u.get("type") or "User",
            "url": u.get("html_url") or f"https://github.com/{safe_user}",
        },
        "metrics": metrics,
        "repo_names": [r["name"] for r in repos if r.get("name")],
        "repos": repos[:40],
    }
