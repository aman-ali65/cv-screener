import collections
import csv
import hashlib
import io
import os
import queue
import re
import threading
import uuid

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_from_directory, url_for  # noqa: E402

import analyzer  # noqa: E402
import ats  # noqa: E402
import db  # noqa: E402
import github_client  # noqa: E402
import pipeline  # noqa: E402
import self_learner  # noqa: E402

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024

ALLOWED_EXT = {".pdf", ".docx", ".txt"}
STATUSES = ("new", "shortlist", "maybe", "reject")

# ---------------------------------------------------------------- background worker
work_q = queue.Queue()
_pending = set()
_lock = threading.Lock()
_booted = False


def enqueue(cid):
    with _lock:
        if cid in _pending:
            return
        _pending.add(cid)
    db.update(cid, proc_state="queued", proc_error=None)
    work_q.put(cid)


def _worker():
    while True:
        cid = work_q.get()
        try:
            pipeline.run(cid)
        except (github_client.GitHubError, analyzer.ConfigError, analyzer.AnalysisError) as e:
            if db.get(cid):
                db.update(cid, proc_state="error", proc_error=str(e)[:500])
        except Exception as e:  # never let one bad CV kill the worker
            if db.get(cid):
                db.update(cid, proc_state="error", proc_error=f"Unexpected error: {e}"[:500])
        finally:
            with _lock:
                _pending.discard(cid)
            work_q.task_done()


def boot():
    global _booted
    if _booted:
        return
    _booted = True
    db.init()
    threading.Thread(target=_worker, daemon=True).start()
    for cid in db.ids_in_states(("queued", "processing")):  # resume after a restart
        enqueue(cid)


# ---------------------------------------------------------------- view helpers
def _light(c):
    gh = db.loads(c["github_json"])
    an = db.loads(c["analysis_json"]) or {}
    heur = db.loads(c["heuristics_json"]) or {}
    archetypes = heur.get("archetypes") or []
    portfolio_breakdown = heur.get("portfolio_breakdown") or {}
    gh_small = None
    if gh and gh.get("found"):
        m = gh.get("metrics") or {}
        gh_small = {
            "original_repos": m.get("original_repos", 0),
            "days_since_last_push": m.get("days_since_last_push"),
            "active_days_90d": m.get("active_days_90d", 0),
            "stars": m.get("stars_total", 0),
            "langs": list(m.get("languages", []))[:3],
        }
    ats_data = db.loads(c.get("ats_json")) or {}
    ats_score = c.get("ats_score")
    if ats_score is None and ats_data:
        ats_score = ats_data.get("total")
    ats_grade = ats_data.get("grade")

    sl_data = db.loads(c.get("self_learner_json")) or {}
    sl_score = c.get("self_learner_score")
    if sl_score is None and sl_data:
        sl_score = sl_data.get("total")
    sl_badge_tone = sl_data.get("badge_tone")
    sl_verdict = sl_data.get("verdict_label")

    return {
        "id": c["id"],
        "name": c["name"] or c["filename"],
        "filename": c["filename"],
        "email": c["email"],
        "github_username": c["github_username"],
        "linkedin_url": c["linkedin_url"],
        "linkedin_checked": bool(c["linkedin_checked"]),
        "summary": c["summary"] or "",
        "passion": c["passion_score"],
        "confidence": an.get("passion_confidence"),
        "match": c["match_score"],
        "verdict": c["match_verdict"],
        "ats_score": ats_score,
        "ats_grade": ats_grade,
        "self_learner_score": sl_score,
        "self_learner_badge_tone": sl_badge_tone,
        "self_learner_verdict": sl_verdict,
        "self_learner": sl_data if sl_data else None,
        "status": c["status"],
        "suggested": an.get("suggested_status"),
        "proc_state": c["proc_state"],
        "proc_error": c["proc_error"],
        "skills": (an.get("skills") or [])[:5],
        "red_flags": len(an.get("red_flags") or []),
        "gh": gh_small,
        "has_notes": bool((c["notes"] or "").strip()),
        "archetypes": archetypes,
        "portfolio_breakdown": portfolio_breakdown,
    }


def _ledger(heur, gh):
    """Side-by-side rows: what the CV claims vs what GitHub shows. Plain code, no AI."""
    rows = []
    if not heur or not heur.get("profile_found") or not gh or not gh.get("found"):
        return rows
    support = {label: sup for label, _, sup in analyzer.CLAIMS}
    originals = [r for r in gh["repos"] if not r["fork"]]
    for label in heur.get("claimed_languages", []):
        wanted = support.get(label, set())
        n = sum(1 for r in originals if r["language"] in wanted)
        langs = ", ".join(sorted(wanted & set(gh["metrics"]["languages"])))
        rows.append({
            "says": f"Skill: {label}",
            "shows": f"{n} original repo{'s' if n != 1 else ''} mainly in {langs}" if n else "No original repo in this language",
            "ok": True if n > 0 else None,
        })
    by_name = {r["name"].lower(): r for r in gh["repos"]}
    for link in heur.get("repo_links", []):
        says = f"Project link: {link['owner']}/{link['repo']}"
        if link["status"] == "found":
            r = by_name.get(link["repo"].lower())
            when = f" · last push {r['pushed_at'][:10]}" if r and r.get("pushed_at") else ""
            rows.append({"says": says, "shows": f"Repository exists{when}", "ok": True})
        elif link["status"] == "not_found":
            rows.append({"says": says, "shows": "Not among public repos (private, renamed or deleted?)", "ok": False})
        else:
            rows.append({"says": says, "shows": f"Owned by {link['owner']}, not this account", "ok": None})
    return rows


def _detail(c):
    gh = db.loads(c["github_json"])
    heur = db.loads(c["heuristics_json"])

    gh_da = (gh.get("deep_audit") or {}) if (gh and isinstance(gh, dict)) else {}
    heur_da = (heur.get("deep_audit") or {}) if (heur and isinstance(heur, dict)) else {}
    if not isinstance(gh_da, dict):
        gh_da = {}
    if not isinstance(heur_da, dict):
        heur_da = {}

    audited_repos = gh_da.get("audited_repos") or heur_da.get("audited_repos") or []
    matched_projects = heur_da.get("matched_projects") or []
    manifest_verified_skills = heur_da.get("manifest_verified_skills") or []

    overall_authorship = gh_da.get("overall_authorship_percent")
    if overall_authorship is None:
        overall_authorship = heur_da.get("overall_authorship_percent", 0.0)
    total_commits = gh_da.get("total_commits_analyzed", 0)
    candidate_commits = gh_da.get("total_candidate_commits", 0)
    verified_skills = gh_da.get("verified_manifest_skills") or []
    iteration_level = gh_da.get("iteration_level") or heur_da.get("iteration_level") or "none"
    anomalies = gh_da.get("anomalies") or []

    deep_audit = {
        "audited_repos": audited_repos,
        "matched_projects": matched_projects,
        "manifest_verified_skills": manifest_verified_skills,
        "overall_authorship_percent": overall_authorship or 0.0,
        "total_commits_analyzed": total_commits,
        "total_candidate_commits": candidate_commits,
        "verified_manifest_skills": verified_skills,
        "iteration_level": iteration_level,
        "anomalies": anomalies,
    }

    ats_data = db.loads(c.get("ats_json"))
    if not ats_data:
        ats_data = ats.score_cv({
            "text": c.get("cv_text") or "",
            "name": c.get("name"),
            "email": c.get("email"),
            "phone": c.get("phone"),
            "linkedin_url": c.get("linkedin_url"),
            "github_username": c.get("github_username"),
            "other_links": db.loads(c.get("links_json"), []),
        }, role_focus=db.get_setting("role_focus", ""))

    sl_data = db.loads(c.get("self_learner_json"))
    if not sl_data:
        sl_data = self_learner.calculate_self_learner_score(
            {
                "text": c.get("cv_text") or "",
                "name": c.get("name"),
                "email": c.get("email"),
                "phone": c.get("phone"),
                "linkedin_url": c.get("linkedin_url"),
                "github_username": c.get("github_username"),
                "other_links": db.loads(c.get("links_json"), []),
                "cv_repo_links": db.loads(c.get("cv_repo_links_json"), []),
            },
            gh=gh,
            heur=heur,
            cv_repo_links=db.loads(c.get("cv_repo_links_json"), []),
            education_tenure=None,
        )

    return {
        **_light(c),
        "ledger": _ledger(heur, gh),
        "phone": c["phone"],
        "notes": c["notes"] or "",
        "analysis": db.loads(c["analysis_json"]),
        "ats": ats_data,
        "self_learner": sl_data,
        "self_learner_score": sl_data.get("total") if sl_data else c.get("self_learner_score"),
        "github": gh,
        "heur": heur,
        "deep_audit": deep_audit,
        "other_links": db.loads(c["links_json"], []),
        "cv_repo_links": db.loads(c["cv_repo_links_json"], []),
        "cv_text": c["cv_text"] or "",
        "is_pdf": c["stored_name"].lower().endswith(".pdf"),
        "github_manual": bool(c["github_manual"]),
    }


def _sorted_ready():
    rows = [c for c in db.all_candidates() if c["proc_state"] == "done"]
    rows.sort(key=lambda c: (-(c["passion_score"] or 0), -(c["match_score"] or 0), c["id"]))
    return rows


@app.context_processor
def inject_globals():
    load_dotenv(override=True)
    return {
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY")),
        "has_github_token": bool(os.getenv("GITHUB_TOKEN")),
        "model_name": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
    }


# ---------------------------------------------------------------- pages
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/candidate/<int:cid>")
def candidate_page(cid):
    c = db.get(cid)
    if not c:
        abort(404)
    return render_template("candidate.html", c=_detail(c))


@app.get("/next/<int:cid>")
def next_candidate(cid):
    """Next undecided, fully analysed candidate (best passion score first)."""
    for c in _sorted_ready():
        if c["status"] == "new" and c["id"] != cid:
            return redirect(url_for("candidate_page", cid=c["id"]))
    return redirect(url_for("index", done=1))


@app.get("/compare")
def compare():
    ids = [int(x) for x in request.args.get("ids", "").split(",") if x.strip().isdigit()][:4]
    rows = [_detail(c) for c in (db.get(i) for i in ids) if c]
    return render_template("compare.html", rows=rows)


@app.route("/settings", methods=["GET", "POST"])
def settings():
    saved = False
    if request.method == "POST":
        db.set_setting("role_focus", request.form.get("role_focus", "").strip())
        saved = True
    return render_template("settings.html", role_focus=db.get_setting("role_focus", ""), saved=saved)


@app.get("/analytics")
def analytics():
    return render_template("analytics.html")


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_csv(val):
    """Neutralize formula execution in Excel/Sheets if val begins with =, +, -, @, \\t, or \\r."""
    if val is None:
        return ""
    val_str = str(val)
    if val_str.startswith(FORMULA_PREFIXES) or val_str.lstrip(" ").startswith(FORMULA_PREFIXES):
        return "'" + val_str
    return val_str


def normalize_text(val):
    """Normalize \\r\\n and \\r to spaces in text columns."""
    if val is None:
        return ""
    return str(val).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def sanitize_download_name(filename):
    """Sanitize filename to remove ASCII control characters, newlines, path separators, and quotes."""
    if not filename or not isinstance(filename, str):
        return "download"
    base = os.path.basename(filename.replace("\\", "/"))
    cleaned = "".join(ch for ch in base if not (ord(ch) < 32 or ord(ch) == 127 or ch in '/\\"'))
    cleaned = cleaned.strip(". ")
    return cleaned or "download"


@app.get("/cv/<cid>")
def cv_file(cid):
    try:
        cid_int = int(cid)
        if cid_int <= 0:
            abort(400)
    except (ValueError, TypeError):
        abort(400)
    c = db.get(cid_int)
    if not c:
        abort(404)
    download_name = sanitize_download_name(c["filename"])
    return send_from_directory(db.CV_DIR, c["stored_name"], download_name=download_name,
                               as_attachment=not c["stored_name"].lower().endswith(".pdf"))


@app.get("/export.csv")
def export_csv():
    wanted = request.args.get("status")
    if wanted and wanted not in STATUSES:
        abort(400)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "name", "email", "phone", "status", "passion", "match", "match_verdict", "github", "linkedin",
                "summary", "skills", "red_flags", "notes"])
    for c in db.all_candidates():
        if wanted and c["status"] != wanted:
            continue
        an = db.loads(c["analysis_json"]) or {}
        skills_str = "; ".join(safe_csv(s) for s in (an.get("skills") or []))
        red_flags_str = "; ".join(safe_csv(f) for f in (an.get("red_flags") or []))
        w.writerow([
            c["id"],
            safe_csv(normalize_text(c["name"])),
            safe_csv(normalize_text(c["email"])),
            safe_csv(normalize_text(c["phone"])),
            c["status"],
            c["passion_score"],
            c["match_score"],
            c["match_verdict"],
            f"https://github.com/{c['github_username']}" if c["github_username"] else "",
            safe_csv(normalize_text(c["linkedin_url"] or "")),
            safe_csv(normalize_text(c["summary"])),
            normalize_text(skills_str),
            normalize_text(red_flags_str),
            safe_csv(normalize_text(c["notes"])),
        ])
    name = f"candidates_{wanted or 'all'}.csv"
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


# ---------------------------------------------------------------- JSON API
@app.get("/api/candidates")
def api_candidates():
    rows = [_light(c) for c in db.all_candidates()]
    pending = sum(1 for r in rows if r["proc_state"] in ("queued", "processing"))
    return jsonify({"candidates": rows, "pending": pending})


@app.get("/api/analytics")
def api_analytics():
    try:
        summary = db.get_analytics_summary()
        return jsonify(summary)
    except Exception as e:
        return jsonify({"error": f"Failed to compute analytics: {e}"}), 500


@app.post("/api/upload")
def api_upload():
    added, duplicates, rejected = 0, [], []
    for f in request.files.getlist("files"):
        name = f.filename or "file"
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_EXT:
            rejected.append(name)
            continue
        data = f.read()
        stored = f"{uuid.uuid4().hex}{ext}"
        path = os.path.join(db.CV_DIR, stored)
        with open(path, "wb") as out:
            out.write(data)
        cid = db.add_candidate(name, stored, hashlib.sha256(data).hexdigest())
        if cid is None:
            os.remove(path)
            duplicates.append(name)
            continue
        enqueue(cid)
        added += 1
    return jsonify({"added": added, "duplicates": duplicates, "rejected": rejected})


def _candidate_or_404(cid):
    try:
        cid_int = int(cid)
        if cid_int <= 0:
            abort(400)
    except (ValueError, TypeError):
        abort(400)
    c = db.get(cid_int)
    if not c:
        abort(404)
    return c


@app.get("/api/candidate/<int:cid>/state")
def api_candidate_state(cid):
    c = _candidate_or_404(cid)
    return jsonify({
        "id": c["id"],
        "proc_state": c["proc_state"],
        "proc_error": c["proc_error"],
        "status": c["status"],
    })


@app.post("/api/candidate/<cid>/status")
def api_status(cid):
    c = _candidate_or_404(cid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    status = data.get("status")
    if status not in STATUSES:
        abort(400)
    db.update(c["id"], status=status)
    return jsonify({"ok": True})


@app.post("/api/bulk_status")
def api_bulk_status():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    status = data.get("status")
    if status not in STATUSES:
        abort(400)
    ids = data.get("ids")
    if not isinstance(ids, list):
        abort(400)
    if len(ids) > 1000:
        abort(400)
    for cid in ids:
        if type(cid) is not int or cid <= 0:
            abort(400)
    for cid in ids:
        if db.exists(cid):
            db.update(cid, status=status)
    return jsonify({"ok": True})


@app.post("/api/candidate/<cid>/notes")
def api_notes(cid):
    c = _candidate_or_404(cid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    fields = {}
    if "notes" in data:
        fields["notes"] = str(data["notes"])[:5000]
    if "linkedin_checked" in data:
        fields["linkedin_checked"] = 1 if data["linkedin_checked"] else 0
    db.update(c["id"], **fields)
    return jsonify({"ok": True})


@app.post("/api/candidate/<cid>/links")
def api_links(cid):
    """Fix a wrong or missing GitHub username by hand, then re-run the analysis."""
    c = _candidate_or_404(cid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    github_val = data.get("github_username")
    if github_val is not None and not isinstance(github_val, str):
        abort(400)
    linkedin_val = data.get("linkedin_url")
    if linkedin_val is not None and not isinstance(linkedin_val, str):
        abort(400)
    if github_val and len(github_val) > 255:
        abort(400)
    if linkedin_val and len(linkedin_val) > 2048:
        abort(400)
    username = (github_val or "").strip().lstrip("@")
    username = username.split("github.com/")[-1].split("/")[0]
    fields = {}
    if "github_username" in data:
        fields["github_username"] = username or None
        fields["github_manual"] = 1
    if "linkedin_url" in data:
        fields["linkedin_url"] = (linkedin_val or "").strip() or None
    db.update(c["id"], **fields)
    enqueue(c["id"])
    return jsonify({"ok": True})


@app.post("/api/candidate/<cid>/reanalyze")
def api_reanalyze(cid):
    c = _candidate_or_404(cid)
    enqueue(c["id"])
    return jsonify({"ok": True})


@app.post("/api/candidate/<cid>/delete")
def api_delete(cid):
    c = _candidate_or_404(cid)
    db.delete(c["id"])
    try:
        os.remove(os.path.join(db.CV_DIR, c["stored_name"]))
    except OSError:
        pass
    return jsonify({"ok": True})


@app.post("/api/retry_failed")
def api_retry_failed():
    ids = db.ids_in_states(("error",))
    for cid in ids:
        enqueue(cid)
    return jsonify({"requeued": len(ids)})


@app.post("/api/reanalyze_all")
def api_reanalyze_all():
    ids = [c["id"] for c in db.all_candidates()]
    for cid in ids:
        enqueue(cid)
    return jsonify({"requeued": len(ids)})


boot()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print(f"\n  CV Screener running at http://127.0.0.1:{port}\n")
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)
