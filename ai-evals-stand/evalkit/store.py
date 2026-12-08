"""SQLite store: case lifecycle, versions, comments, runs."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[1]
import os
DB = Path(os.environ.get("EVALS_DB") or ("/tmp/stand.db" if os.environ.get("VERCEL") else ROOT / "data" / "stand.db"))
SCHEMA = json.loads((ROOT / "schema" / "eval_case.schema.json").read_text())
SEED_CASES = ["ac01", "ac02", "ac03", "ac04", "ac05", "ac06"]

USERS = {
    "Katie Weigel": {"role": "author", "label": "Katie (business, author)"},
    "Alexey Mykhaliov": {"role": "reviewer", "label": "Alexey (BA, reviewer)"},
    "Roman": {"role": "approver", "label": "Roman (product, approver)"},
}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def conn():
    if not DB.exists():  # cold start on serverless or first run
        reset()
    return _raw()


def _raw():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def jsonable(case: dict) -> dict:
    return json.loads(json.dumps(case, default=str))


def validate(case: dict) -> list[str]:
    v = jsonschema.Draft202012Validator(SCHEMA)
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(jsonable(case))]


def reset():
    if DB.exists():
        DB.unlink()
    c = _raw()
    c.executescript("""
    CREATE TABLE cases(id TEXT PRIMARY KEY, title TEXT, status TEXT, author TEXT, approved_by TEXT,
                       version INT, yaml TEXT, origin TEXT, updated TEXT);
    CREATE TABLE versions(case_id TEXT, version INT, yaml TEXT, by TEXT, at TEXT, note TEXT);
    CREATE TABLE comments(case_id TEXT, by TEXT, at TEXT, text TEXT, action TEXT);
    CREATE TABLE runs(id INTEGER PRIMARY KEY AUTOINCREMENT, build TEXT, at TEXT, by TEXT, results TEXT);
    """)
    for p in sorted((ROOT / "cases" / "step9").glob("*.yaml")):
        if p.name[:4] not in SEED_CASES:
            continue
        case = yaml.safe_load(p.read_text())
        case.update(status="approved", author="Roman", approved_by="Alexey Mykhaliov",
                    reviewers=["Alexey Mykhaliov", "Katie Weigel"])
        save(c, case, by="Roman", note="Imported from FLX-10739", origin="ticket")
        c.execute("INSERT INTO comments VALUES(?,?,?,?,?)",
                  (case["id"], "Alexey Mykhaliov", now(), "Fixture and expected checked against the AC.", "approve"))
    extra = yaml.safe_load((ROOT / "seed" / "ai_offline.yaml").read_text())["suggestions"][1]["case"]
    extra.update(status="changes_requested", author="Katie Weigel", approved_by=None)
    save(c, extra, by="Katie Weigel", note="AI suggestion added to drafts", origin="ai_suggestion")
    c.execute("INSERT INTO comments VALUES(?,?,?,?,?)", (extra["id"], "Roman", now(),
              "Expected depends on a business decision: leave Charge open or go above the norm. Waiting for an answer.",
              "request_changes"))
    c.commit()


def save(c, case: dict, by: str, note: str = "", origin: str | None = None):
    row = c.execute("SELECT version, origin FROM cases WHERE id=?", (case["id"],)).fetchone()
    version = (row["version"] + 1) if row else 1
    case["version"] = version
    text = yaml.safe_dump(jsonable(case), allow_unicode=True, sort_keys=False, width=120)
    origin = origin or (row["origin"] if row else "manual")
    c.execute("INSERT OR REPLACE INTO cases VALUES(?,?,?,?,?,?,?,?,?)",
              (case["id"], case["title"], case["status"], case["author"], case.get("approved_by"),
               version, text, origin, now()))
    c.execute("INSERT INTO versions VALUES(?,?,?,?,?,?)", (case["id"], version, text, by, now(), note))
    return version


def get(c, case_id):
    row = c.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    return (dict(row), yaml.safe_load(row["yaml"])) if row else (None, None)


def all_cases(c):
    return [dict(r) for r in c.execute("SELECT * FROM cases ORDER BY id")]


def comment(c, case_id, by, text, action):
    c.execute("INSERT INTO comments VALUES(?,?,?,?,?)", (case_id, by, now(), text, action))


def transition(c, case_id: str, user: str, action: str, text: str = ""):
    """Lifecycle rules live here, enforced server-side."""
    meta, case = get(c, case_id)
    if not case:
        return "Case not found (the cloud stand may have reset its state). Refresh the page."
    role = USERS[user]["role"]
    st = case["status"]
    if action == "submit":
        if user != case["author"] or st not in ("draft", "changes_requested"):
            return "Only the draft's author can submit it for review."
        errs = validate(case)
        if errs:
            return "Schema validation failed: " + "; ".join(errs[:3])
        case["status"] = "in_review"
    elif action == "request_changes":
        if st != "in_review" or role == "author":
            return "Only a reviewer or approver can request changes on a case in review."
        if not text.strip():
            return "A comment is required: what needs changing."
        case["status"] = "changes_requested"
    elif action == "approve":
        if st != "in_review":
            return "Only a case in review can be approved."
        if user == case["author"]:
            return "The author cannot approve their own case. A second person is needed."
        if role == "author":
            return "Business authors cannot approve."
        from .oracle import evaluate
        try:
            evaluate(case, "26.16")
        except Exception as e:  # dry run: case must be executable
            return f"Dry run failed, the case cannot be executed: {e}"
        case["status"], case["approved_by"] = "approved", user
    elif action == "retire":
        if role != "approver":
            return "Only the approver can retire a case."
        case["status"] = "retired"
    else:
        return "Unknown action."
    save(c, case, by=user, note=action)
    comment(c, case_id, user, text, action)
    c.commit()
    return None
