"""Runs the full screening pipeline for one candidate. Each stage saves its result immediately,
so if a later stage fails (rate limit, missing API key) the earlier work is not lost."""
import json
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

import analyzer
import ats
import db
import extract
import github_client
import self_learner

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
        if not db.get(cid):
            return
        db.update(cid, proc_state="error", proc_error=f"Could not read this file: {e}")
        return

    # In-flight deletion check after reading CV
    c = db.get(cid)
    if not c:
        return

    manual = bool(c.get("github_manual"))
    if manual:
        # Respect manually set or cleared GitHub handle; do not fallback to CV extraction
        raw_user = c.get("github_username")
        username = raw_user.strip() if isinstance(raw_user, str) and raw_user.strip() else None
    else:
        username = ex.get("github_username")

    ats_result = ats.score_cv(ex, role_focus=db.get_setting("role_focus", ""))
    initial_sl_result = self_learner.calculate_self_learner_score(
        ex,
        gh=None,
        heur=None,
        cv_repo_links=ex.get("cv_repo_links", []),
        education_tenure=ex.get("education_tenure"),
        cv_project_count=ex.get("cv_project_count"),
    )

    db.update(
        cid,
        cv_text=ex["text"],
        name=c.get("name") or ex.get("name"),
        email=ex.get("email"),
        phone=ex.get("phone"),
        linkedin_url=ex.get("linkedin_url") or c.get("linkedin_url"),
        links_json=json.dumps(ex.get("other_links", [])),
        cv_repo_links_json=json.dumps(ex.get("cv_repo_links", [])),
        github_username=username,
        ats_score=ats_result["total"],
        ats_json=json.dumps(ats_result),
        self_learner_score=initial_sl_result["total"],
        self_learner_json=json.dumps(initial_sl_result),
    )
    if len(ex["text"]) < 80:
        if not db.get(cid):
            return
        db.update(cid, proc_state="error",
                  proc_error="No readable text in this file (probably a scanned image). Review it by hand.")
        return

    # In-flight deletion guard before executing Step 2 (GitHub API)
    if not db.get(cid):
        return

    # 2. GitHub API
    gh = None
    if username:
        c = db.get(cid)
        if not c:
            return
        cached = db.loads(c.get("github_json"))
        if cached and cached.get("username", "").lower() == username.lower() and _fresh(cached.get("fetched_at")):
            gh = cached
        else:
            try:
                repo_links = ex.get("cv_repo_links") or []
                if repo_links:
                    gh = github_client.fetch(
                        username,
                        cv_repo_links=repo_links,
                        cv_name=ex.get("name") or c.get("name") or "",
                        cv_email=ex.get("email") or c.get("email") or "",
                    )
                else:
                    gh = github_client.fetch(username)
            except github_client.GitHubError as e:
                if not db.get(cid):
                    return
                db.update(cid, proc_state="error", proc_error=str(e)[:500])
                return
            except Exception as e:
                if not db.get(cid):
                    return
                db.update(cid, proc_state="error", proc_error=f"GitHub fetch failed: {e}"[:500])
                return

        # Check in-flight deletion after network call before database update
        if not db.get(cid):
            return
        db.update(cid, github_json=json.dumps(gh), github_fetched_at=gh.get("fetched_at"))
    else:
        if not db.get(cid):
            return
        db.update(cid, github_json=None, github_fetched_at=None)

    # In-flight deletion check before Step 3
    if not db.get(cid):
        return

    # 3. Plain-code cross-check (no AI)
    heur = analyzer.cross_check(ex, ex.get("cv_repo_links", []), gh, username, ex.get("name"), ex.get("email"))
    if not db.get(cid):
        return
    db.update(cid, heuristics_json=json.dumps(heur))

    # In-flight deletion guard before executing Step 4 (Gemini API)
    if not db.get(cid):
        return

    # 4. LLM / Gemini evaluation
    try:
        result = analyzer.analyze(
            ex["text"],
            gh,
            heur,
            username,
            db.get_setting("role_focus", ""),
            education_tenure=ex.get("education_tenure"),
            cv_project_count=ex.get("cv_project_count"),
        )
    except (analyzer.ConfigError, analyzer.AnalysisError) as e:
        if not db.get(cid):
            return
        db.update(cid, proc_state="error", proc_error=str(e)[:500])
        return
    except Exception as e:
        if not db.get(cid):
            return
        db.update(cid, proc_state="error", proc_error=f"AI analysis failed: {e}"[:500])
        return

    # Check in-flight deletion after network call before final database update
    c = db.get(cid)
    if not c:
        return

    match = result.get("cv_github_match") or {}
    verdict, match_score = match.get("verdict"), match.get("score")
    if not username:
        verdict, match_score = "no_github", None
    elif not gh or not gh.get("found"):
        verdict, match_score = "not_found", None

    self_learner_result = self_learner.calculate_self_learner_score(
        ex,
        gh=gh,
        heur=heur,
        cv_repo_links=ex.get("cv_repo_links", []),
        education_tenure=ex.get("education_tenure"),
        cv_project_count=ex.get("cv_project_count"),
    )

    db.update(
        cid,
        analysis_json=json.dumps(result),
        passion_score=result.get("passion_score"),
        match_score=match_score,
        match_verdict=verdict,
        ats_score=ats_result["total"],
        ats_json=json.dumps(ats_result),
        self_learner_score=self_learner_result["total"],
        self_learner_json=json.dumps(self_learner_result),
        summary=result.get("summary"),
        name=c.get("name") or result.get("name") or ex.get("name"),
        proc_state="done",
        proc_error=None,
    )
