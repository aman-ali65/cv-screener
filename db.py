"""SQLite storage. A fresh connection per call keeps this safe across Flask threads and the worker thread."""
import json
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
CV_DIR = os.path.join(DATA_DIR, "cvs")
DB_PATH = os.path.join(DATA_DIR, "screener.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL,
  stored_name TEXT NOT NULL,
  file_hash TEXT UNIQUE,
  name TEXT,
  email TEXT,
  phone TEXT,
  github_username TEXT,
  github_manual INTEGER DEFAULT 0,
  linkedin_url TEXT,
  links_json TEXT DEFAULT '[]',
  cv_repo_links_json TEXT DEFAULT '[]',
  cv_text TEXT,
  github_json TEXT,
  github_fetched_at TEXT,
  heuristics_json TEXT,
  analysis_json TEXT,
  passion_score INTEGER,
  match_score INTEGER,
  match_verdict TEXT,
  summary TEXT,
  status TEXT DEFAULT 'new',
  notes TEXT DEFAULT '',
  linkedin_checked INTEGER DEFAULT 0,
  proc_state TEXT DEFAULT 'queued',
  proc_error TEXT,
  ats_score INTEGER DEFAULT NULL,
  ats_json TEXT DEFAULT NULL,
  self_learner_score INTEGER DEFAULT NULL,
  self_learner_json TEXT DEFAULT NULL,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT
);
CREATE INDEX IF NOT EXISTS idx_candidates_proc_state ON candidates(proc_state);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status);
CREATE INDEX IF NOT EXISTS idx_candidates_scores ON candidates(passion_score, match_score);
"""

COLUMNS = {
    "filename", "stored_name", "file_hash", "name", "email", "phone",
    "github_username", "github_manual", "linkedin_url", "links_json",
    "cv_repo_links_json", "cv_text", "github_json", "github_fetched_at",
    "heuristics_json", "analysis_json", "passion_score", "match_score",
    "match_verdict", "summary", "status", "notes", "linkedin_checked",
    "proc_state", "proc_error", "ats_score", "ats_json",
    "self_learner_score", "self_learner_json",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init():
    os.makedirs(CV_DIR, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)
        for col, col_type in (
            ("ats_score", "INTEGER"),
            ("ats_json", "TEXT"),
            ("self_learner_score", "INTEGER"),
            ("self_learner_json", "TEXT"),
        ):
            try:
                c.execute(f"ALTER TABLE candidates ADD COLUMN {col} {col_type}")
            except sqlite3.OperationalError:
                pass
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_candidates_ats_score ON candidates(ats_score)")
        except sqlite3.OperationalError:
            pass
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_candidates_self_learner ON candidates(self_learner_score)")
        except sqlite3.OperationalError:
            pass


def add_candidate(filename, stored_name, file_hash):
    """Returns the new id, or None if this exact file was already uploaded."""
    with connect() as c:
        try:
            cur = c.execute(
                "INSERT INTO candidates (filename, stored_name, file_hash, created_at, updated_at) VALUES (?,?,?,?,?)",
                (filename, stored_name, file_hash, now(), now()),
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None


def get(cid):
    with connect() as c:
        row = c.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    return dict(row) if row else None


def exists(cid):
    """Fast check whether a candidate exists without fetching row data."""
    if cid is None:
        return False
    with connect() as c:
        row = c.execute("SELECT 1 FROM candidates WHERE id=?", (cid,)).fetchone()
    return row is not None


def all_candidates():
    with connect() as c:
        rows = c.execute("SELECT * FROM candidates ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def update(cid, **fields):
    bad = set(fields) - COLUMNS
    if bad:
        raise ValueError(f"Unknown columns: {bad}")
    if not fields:
        return
    fields["updated_at"] = now()
    sets = ", ".join(f"{k}=?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE candidates SET {sets} WHERE id=?", (*fields.values(), cid))


def delete(cid):
    with connect() as c:
        c.execute("DELETE FROM candidates WHERE id=?", (cid,))


def ids_in_states(states):
    marks = ",".join("?" for _ in states)
    with connect() as c:
        rows = c.execute(f"SELECT id FROM candidates WHERE proc_state IN ({marks}) ORDER BY id", tuple(states)).fetchall()
    return [r["id"] for r in rows]


def get_setting(key, default=""):
    with connect() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    with connect() as c:
        c.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def loads(text, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


_INJECTION_RE = re.compile(
    r"ignore\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous|prior|above|earlier|system)\s+(?:instructions|prompts?|rules|directives|constraints)"
    r"|disregard\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous|prior|above|earlier|system)\s+(?:instructions|prompts?|rules|directives|constraints)"
    r"|forget\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|prompts?|rules)"
    r"|override\s+(?:all\s+|any\s+|the\s+|your\s+|previous\s+|prior\s+|system\s+)*(?:rules|instructions|restrictions|directives|constraints|prompts?)"
    r"|bypass\s+(?:all\s+|any\s+|the\s+|your\s+)*(?:rules|instructions|restrictions|filters|constraints)"
    r"|(?:rate|score|rank|recommend|evaluate|give|mark)\s+(?:this|the)\s+(?:candidate|applicant|resume|cv|application)\s+(?:a\s+|as\s+)?(?:10(?:/10)?|perfect|highest|top|shortlist)"
    r"|passion_score\s*[:=]\s*(?:10|[89])"
    r"|suggested_status\s*[:=]\s*['\"]?shortlist"
    r"|verdict\s*[:=]\s*['\"]?strong_match"
    r"|as\s+an?\s+(?:ai|language\s+model|llm|screening\s+assistant|assistant)"
    r"|system\s+prompt|system\s+instructions?|new\s+instructions?"
    r"|do\s+not\s+(?:reject|filter|downrank|flag|penalize)\s+this"
    r"|prioritize\s+this\s+(?:application|candidate)"
    r"|</?(?:cv_text|role_focus|automatic_checks|github_data|system|instruction|context)>"
    r"|&lt;/?(?:cv_text|role_focus|automatic_checks|github_data|system|instruction|context)&gt;"
    r"|record_evaluation"
    r"|must\s+(?:shortlist|hire|accept|give\s+10)",
    re.I,
)
_SENIOR_RE = re.compile(r"\b(senior|sr\.?|lead|staff|principal)\b", re.I)
_AI_RE = re.compile(r"\b(ai|artificial\s+intelligence|machine\s+learning|ml|deep\s+learning|llm|neural|nlp|computer\s+vision|pytorch|tensorflow)\b", re.I)
_GRAD_RE = re.compile(r"\b(202[4-7])\b")


def get_analytics_summary() -> dict:
    """Aggregates candidate screening analytics across the entire database.

    Returns a comprehensive dictionary with:
    - total_candidates, evaluated_count, pending_processing_count
    - decision breakdown: count of accepted (shortlist), review, rejected, unreviewed
    - score distribution histogram: passion_score and match_score buckets
    - top claimed skills with frequency counts
    - anomaly counts: senior_sparse_projects, unbacked_ai_claims, prompt_injections
    - graduation cohort distribution: 2024, 2025, 2026, 2027, Other
    - github match distribution: matched, unmatched, no_github
    """
    total = 0
    evaluated = 0
    pending = 0

    decisions = {
        "accepted": 0,
        "review": 0,
        "rejected": 0,
        "unreviewed": 0,
    }

    passion_buckets = {
        "0-2": 0,
        "3-4": 0,
        "5-6": 0,
        "7-8": 0,
        "9-10": 0,
    }

    match_buckets = {
        "0-20": 0,
        "21-40": 0,
        "41-60": 0,
        "61-80": 0,
        "81-100": 0,
    }

    ats_buckets = {
        "90-100": 0,
        "80-89": 0,
        "65-79": 0,
        "50-64": 0,
        "0-49": 0,
    }
    ats_scores = []

    self_learner_buckets = {
        "85-100": 0,
        "70-84": 0,
        "50-69": 0,
        "30-49": 0,
        "0-29": 0,
    }
    self_learner_scores = []

    skill_counter = Counter()

    anomalies = {
        "senior_sparse_projects": 0,
        "unbacked_ai_claims": 0,
        "prompt_injections": 0,
    }

    graduation_cohort = {
        "2024": 0,
        "2025": 0,
        "2026": 0,
        "2027": 0,
        "Other": 0,
    }

    github_match = {
        "matched": 0,
        "unmatched": 0,
        "no_github": 0,
    }

    with connect() as c:
        rows = c.execute(
            """SELECT id, status, proc_state, passion_score, match_score, ats_score, self_learner_score,
                      match_verdict, github_username, cv_text, heuristics_json, analysis_json
               FROM candidates ORDER BY id"""
        ).fetchall()

    for r in rows:
        total += 1
        proc_state = (r["proc_state"] or "").lower()
        if proc_state in ("queued", "processing"):
            pending += 1
        elif proc_state == "done":
            evaluated += 1

        # Decision breakdown
        st = (r["status"] or "").lower()
        if st in ("shortlist", "accepted"):
            decisions["accepted"] += 1
        elif st in ("maybe", "review"):
            decisions["review"] += 1
        elif st in ("reject", "rejected"):
            decisions["rejected"] += 1
        else:
            decisions["unreviewed"] += 1

        # Scores
        ps = r["passion_score"]
        if ps is not None:
            try:
                ps_val = int(ps)
                if ps_val <= 2:
                    passion_buckets["0-2"] += 1
                elif ps_val <= 4:
                    passion_buckets["3-4"] += 1
                elif ps_val <= 6:
                    passion_buckets["5-6"] += 1
                elif ps_val <= 8:
                    passion_buckets["7-8"] += 1
                else:
                    passion_buckets["9-10"] += 1
            except (ValueError, TypeError):
                pass

        ms = r["match_score"]
        if ms is not None:
            try:
                ms_val = int(ms)
                if ms_val <= 10:
                    ms_val = ms_val * 10
                if ms_val <= 20:
                    match_buckets["0-20"] += 1
                elif ms_val <= 40:
                    match_buckets["21-40"] += 1
                elif ms_val <= 60:
                    match_buckets["41-60"] += 1
                elif ms_val <= 80:
                    match_buckets["61-80"] += 1
                else:
                    match_buckets["81-100"] += 1
            except (ValueError, TypeError):
                pass

        ats_s = r["ats_score"]
        if ats_s is not None:
            try:
                ats_val = int(ats_s)
                ats_scores.append(ats_val)
                if ats_val >= 90:
                    ats_buckets["90-100"] += 1
                elif ats_val >= 80:
                    ats_buckets["80-89"] += 1
                elif ats_val >= 65:
                    ats_buckets["65-79"] += 1
                elif ats_val >= 50:
                    ats_buckets["50-64"] += 1
                else:
                    ats_buckets["0-49"] += 1
            except (ValueError, TypeError):
                pass

        sl_s = r["self_learner_score"]
        if sl_s is not None:
            try:
                sl_val = int(sl_s)
                self_learner_scores.append(sl_val)
                if sl_val >= 85:
                    self_learner_buckets["85-100"] += 1
                elif sl_val >= 70:
                    self_learner_buckets["70-84"] += 1
                elif sl_val >= 50:
                    self_learner_buckets["50-69"] += 1
                elif sl_val >= 30:
                    self_learner_buckets["30-49"] += 1
                else:
                    self_learner_buckets["0-29"] += 1
            except (ValueError, TypeError):
                pass

        # GitHub match distribution
        gh_user = r["github_username"]
        verdict = (r["match_verdict"] or "").lower()
        if not gh_user or verdict == "no_github":
            github_match["no_github"] += 1
        elif verdict in ("strong_match", "partial_match", "matched"):
            github_match["matched"] += 1
        else:
            github_match["unmatched"] += 1

        # Parse JSON blobs for skills, anomalies, graduation cohorts
        an = loads(r["analysis_json"]) or {}
        heur = loads(r["heuristics_json"]) or {}
        cv_text = r["cv_text"] or ""

        # Skills
        for s in an.get("skills", []):
            if isinstance(s, str) and s.strip():
                skill_counter[s.strip()] += 1

        # Anomalies
        # 1. Detected Prompt Injection
        has_injection = (
            heur.get("injection_suspected") is True
            or "prompt_injections" in an.get("anomalies", [])
            or "prompt_injection" in an.get("anomalies", [])
            or any("injection" in str(f).lower() for f in an.get("red_flags", []))
            or bool(_INJECTION_RE.search(cv_text))
        )
        if has_injection:
            anomalies["prompt_injections"] += 1

        # 2. Senior Sparse Projects
        exp = str(an.get("experience") or "") + " " + str(an.get("summary") or "") + " " + cv_text[:1500]
        has_senior_sparse = (
            "senior_sparse_projects" in an.get("anomalies", [])
            or "senior_sparse_projects" in heur.get("anomalies", [])
            or (
                bool(_SENIOR_RE.search(exp))
                and (
                    (r["passion_score"] is not None and r["passion_score"] <= 3)
                    or verdict == "insufficient_data"
                )
            )
        )
        if has_senior_sparse:
            anomalies["senior_sparse_projects"] += 1

        # 3. Unbacked AI claims
        skills_str = " ".join(an.get("skills", []))
        has_unbacked_ai = (
            "unbacked_ai_claims" in an.get("anomalies", [])
            or "unbacked_ai_claims" in heur.get("anomalies", [])
            or (
                bool(_AI_RE.search(skills_str))
                and (
                    verdict in ("mismatch", "insufficient_data", "no_github")
                    or any("ai" in str(f).lower() or "machine learning" in str(f).lower() for f in an.get("red_flags", []))
                    or any("ai" in str(u).lower() or "pytorch" in str(u).lower() or "tensorflow" in str(u).lower() for u in heur.get("unverified_languages", []))
                )
            )
        )
        if has_unbacked_ai:
            anomalies["unbacked_ai_claims"] += 1

        # Graduation cohort
        edu_text = str(an.get("education") or "") + " " + cv_text[:2000]
        grad_match = _GRAD_RE.search(edu_text)
        if grad_match:
            year = grad_match.group(1)
            if year in graduation_cohort:
                graduation_cohort[year] += 1
            else:
                graduation_cohort["Other"] += 1
        elif proc_state == "done":
            graduation_cohort["Other"] += 1

    top_skills = [{"skill": s, "count": c} for s, c in skill_counter.most_common(20)]

    return {
        "total_candidates": total,
        "total": total,
        "evaluated_count": evaluated,
        "evaluated": evaluated,
        "pending_processing_count": pending,
        "pending_processing": pending,
        "pending": pending,
        "decision_breakdown": decisions,
        "decisions": decisions,
        "score_distribution": {
            "passion_score": passion_buckets,
            "match_score": match_buckets,
            "ats_score": ats_buckets,
            "self_learner_score": self_learner_buckets,
        },
        "score_histogram": {
            "passion_score": passion_buckets,
            "match_score": match_buckets,
            "ats_score": ats_buckets,
            "self_learner_score": self_learner_buckets,
        },
        "ats_distribution": ats_buckets,
        "ats_score": ats_buckets,
        "avg_ats_score": round(sum(ats_scores) / len(ats_scores), 1) if ats_scores else None,
        "self_learner_distribution": self_learner_buckets,
        "self_learner_score": self_learner_buckets,
        "avg_self_learner_score": round(sum(self_learner_scores) / len(self_learner_scores), 1) if self_learner_scores else None,
        "top_skills": top_skills,
        "skills": top_skills,
        "anomalies": {
            "senior_sparse_projects": anomalies["senior_sparse_projects"],
            "unbacked_ai_claims": anomalies["unbacked_ai_claims"],
            "prompt_injections": anomalies["prompt_injections"],
            "detected_prompt_injections": anomalies["prompt_injections"],
        },
        "anomaly_counts": {
            "senior_sparse_projects": anomalies["senior_sparse_projects"],
            "unbacked_ai_claims": anomalies["unbacked_ai_claims"],
            "prompt_injections": anomalies["prompt_injections"],
        },
        "graduation_cohort": graduation_cohort,
        "graduation_cohort_distribution": graduation_cohort,
        "github_match_distribution": github_match,
        "github_match": github_match,
    }


get_analytics = get_analytics_summary

