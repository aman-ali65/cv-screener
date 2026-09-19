"""Runs the full screening pipeline for one candidate. Each stage saves its result immediately,
so if a later stage fails (rate limit, missing API key) the earlier work is not lost."""
import json
import os
from datetime import datetime, timedelta, timezone

import analyzer
import db
import extract
import github_client

CACHE_HOURS = 12


def _fresh(iso):
    if not iso:
        return False
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - t < timedelta(hours=CACHE_HOURS)


def run(cid):
    c = db.get(cid)
    if not c:
        return
    db.update(cid, proc_state="processing", proc_error=None)
    path = os.path.join(db.CV_DIR, c["stored_name"])

    # 1. Read the CV
    try:
        ex = extract.extract_cv(path, c["filename"])
    except Exception as e:  # unreadable / corrupt / password-protected file
        db.update(cid, proc_state="error", proc_error=f"Could not read this file: {e}")
        return

    manual = bool(c.get("github_manual"))
    username = c["github_username"] if manual else ex["github_username"]
    db.update(
        cid,
        cv_text=ex["text"],
        name=c["name"] or ex["name"],
        email=ex["email"],
        phone=ex["phone"],
        linkedin_url=ex["linkedin_url"] or c["linkedin_url"],
        links_json=json.dumps(ex["other_links"]),
        cv_repo_links_json=json.dumps(ex["cv_repo_links"]),
        github_username=username,
    )
    if len(ex["text"]) < 80:
        db.update(cid, proc_state="error",
                  proc_error="No readable text in this file (probably a scanned image). Review it by hand.")
        return

    # In-flight check: if candidate was deleted by user, abort immediately
    if not db.exists(cid):
        return

    # 2. GitHub
    gh = None
    if username:
        cached = db.loads(c["github_json"])
        if cached and cached.get("username", "").lower() == username.lower() and _fresh(cached.get("fetched_at")):
            gh = cached
        else:
            gh = github_client.fetch(username)
        if not db.exists(cid):
            return
        db.update(cid, github_json=json.dumps(gh), github_fetched_at=gh["fetched_at"])
    else:
        db.update(cid, github_json=None, github_fetched_at=None)

    # 3. Plain-code cross-check (no AI)
    if not db.exists(cid):
        return
    heur = analyzer.cross_check(ex["text"], ex["cv_repo_links"], gh, username, ex["name"], ex["email"])
    db.update(cid, heuristics_json=json.dumps(heur))

    # 4. Claude evaluation
    if not db.exists(cid):
        return
    result = analyzer.analyze(ex["text"], gh, heur, username, db.get_setting("role_focus", ""))
    match = result["cv_github_match"]
    verdict, match_score = match.get("verdict"), match.get("score")
    if not username:
        verdict, match_score = "no_github", None
    elif not gh or not gh.get("found"):
        verdict, match_score = "not_found", None

    db.update(
        cid,
        analysis_json=json.dumps(result),
        passion_score=result.get("passion_score"),
        match_score=match_score,
        match_verdict=verdict,
        summary=result.get("summary"),
        name=result.get("name") or c["name"] or ex["name"],
        proc_state="done",
        proc_error=None,
    )
