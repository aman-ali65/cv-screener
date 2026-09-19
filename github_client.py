"""Fetch a compact, evidence-style profile of a GitHub user.

Without GITHUB_TOKEN the API allows only 60 requests/hour (about 6 candidates).
With a token it allows 5,000/hour, which is plenty for a batch of 40+.
"""
import os
import re
from datetime import datetime, timezone

import requests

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
    pass


def _session():
    s = requests.Session()
    s.headers.update({
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cv-screener",
    })
    token = os.getenv("GITHUB_TOKEN")
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    return s


def _get(s, url, **kw):
    try:
        r = s.get(url, timeout=25, **kw)
    except requests.RequestException as e:
        raise GitHubError(f"Could not reach GitHub: {e}") from e
    if r.status_code in (403, 429) and r.headers.get("X-RateLimit-Remaining") == "0":
        reset = r.headers.get("X-RateLimit-Reset")
        when = ""
        if reset and reset.isdigit():
            when = datetime.fromtimestamp(int(reset)).strftime(" (resets around %H:%M)")
        hint = "" if os.getenv("GITHUB_TOKEN") else " Add GITHUB_TOKEN to .env to raise the limit to 5,000/hour."
        raise RateLimited(f"GitHub rate limit reached{when}.{hint} Use Retry failed once it resets.")
    return r


def _dt(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _days_ago(value):
    d = _dt(value)
    return None if d is None else max(0, (datetime.now(timezone.utc) - d).days)


def fetch(username):
    s = _session()
    r = _get(s, f"{API}/users/{username}")
    if r.status_code == 404:
        return {"found": False, "username": username, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if r.status_code != 200:
        raise GitHubError(f"GitHub returned {r.status_code} for user '{username}'.")
    u = r.json()

    raw_repos = []
    for page in (1, 2):
        rr = _get(s, f"{API}/users/{username}/repos", params={"per_page": 100, "sort": "pushed", "type": "owner", "page": page})
        if rr.status_code != 200:
            break
        chunk = rr.json()
        raw_repos.extend(chunk)
        if len(chunk) < 100:
            break

    repos = []
    for x in raw_repos:
        repos.append({
            "name": x["name"],
            "description": x.get("description") or "",
            "language": x.get("language"),
            "stars": x.get("stargazers_count", 0),
            "forks_count": x.get("forks_count", 0),
            "fork": bool(x.get("fork")),
            "archived": bool(x.get("archived")),
            "size_kb": x.get("size", 0),
            "homepage": x.get("homepage") or "",
            "topics": x.get("topics") or [],
            "pushed_at": x.get("pushed_at"),
            "created_at": x.get("created_at"),
            "url": x.get("html_url"),
            "has_readme": None,
            "readme_excerpt": "",
        })

    originals = [r for r in repos if not r["fork"]]
    # README check for the most recently pushed original repos
    for repo in originals[:README_LIMIT]:
        rd = _get(s, f"{API}/repos/{username}/{repo['name']}/readme", headers={"Accept": "application/vnd.github.raw"})
        if rd.status_code == 200:
            repo["has_readme"] = True
            repo["readme_excerpt"] = rd.text.strip()[:README_CHARS]
        elif rd.status_code == 404:
            repo["has_readme"] = False

    # Recent activity (public events cover roughly the last 90 days)
    push_events, active_days = 0, set()
    ev = _get(s, f"{API}/users/{username}/events/public", params={"per_page": 100})
    if ev.status_code == 200:
        for e in ev.json():
            active_days.add((e.get("created_at") or "")[:10])
            if e.get("type") == "PushEvent":
                push_events += 1

    langs = {}
    for r in originals:
        if r["language"]:
            langs[r["language"]] = langs.get(r["language"], 0) + 1

    last_push = max((r["pushed_at"] for r in originals if r["pushed_at"]), default=None)
    metrics = {
        "public_repos": len(repos),
        "original_repos": len(originals),
        "forked_repos": len(repos) - len(originals),
        "empty_repos": sum(1 for r in originals if r["size_kb"] == 0),
        "with_description": sum(1 for r in originals if r["description"]),
        "with_homepage": sum(1 for r in originals if r["homepage"]),
        "generic_named": sum(1 for r in originals if GENERIC_NAME.search(r["name"])),
        "stars_total": sum(r["stars"] for r in originals),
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
            "followers": u.get("followers", 0),
            "created_at": u.get("created_at"),
            "type": u.get("type"),
            "url": u.get("html_url"),
        },
        "metrics": metrics,
        "repo_names": [r["name"] for r in repos],
        "repos": repos[:40],
    }
