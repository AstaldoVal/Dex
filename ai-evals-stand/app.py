"""AI Evals demo stand for workforce.ai Auto Balance (step 9). Run: ./run.sh"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import yaml
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from markupsafe import Markup, escape
from fastapi.templating import Jinja2Templates

from evalkit import ai, store
from evalkit.fixture import clone, index, to_date, weekday
from evalkit.oracle import evaluate
from evalkit.step9 import BUILDS

ROOT = Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(_app):
    if not store.DB.exists():
        store.reset()
    yield


app = FastAPI(title="AI Evals stand", lifespan=lifespan)
tpl = Jinja2Templates(directory=str(ROOT / "templates"))

STATUS_RU = {"draft": "draft", "in_review": "in review", "changes_requested": "changes requested",
             "approved": "approved", "retired": "retired"}
AC_MAP = {  # FLX-10739 acceptance criteria for the coverage screen
    "AC1": "The only move takes a shift off a required day", "AC2": "Katie's case: all 3 Charge shifts filled",
    "AC3": "5 of 4: move without a violation", "AC4": "A clean candidate wins", "AC5": "Smallest shortfall",
    "AC6": "A hard rule blocks the move", "AC7": "Hard rules are never broken", "AC8": "A row 3 move shows as a DOW violation",
    "AC9": "Try another", "AC10": "Regression: same as today when nothing breaks", "AC11": "Step 10 does not change specialty",
    "AC12": "Below the DOW norm is OK, above is not",
}
INVARIANT_AC = {"AC7": "global oracle invariant", "AC11": "invariant hook (step 10 is outside the stand)"}


def user_of(req: Request) -> str:
    u = req.cookies.get("user", "Katie Weigel")
    return u if u in store.USERS else "Katie Weigel"


def ctx(req: Request, **kw):
    return {"request": req, "user": user_of(req), "users": store.USERS, "status_ru": STATUS_RU,
            "ai_mode": ai.mode(), "builds": BUILDS, **kw}


def grid(fixture: dict, highlight: dict | None = None):
    """Staff x dates grid for a fixture; highlight = recommended move."""
    f = clone(fixture)
    shifts, _, ptype = index(f)
    start, end = to_date(f["period"]["start"]), to_date(f["period"]["end"])
    days = [start + timedelta(d) for d in range((end - start).days + 1)]
    rows = []
    for st in f["staff"]:
        rule = st["rules"].get("dow_requirement")
        req_days = set(rule["days"]) if rule else set()
        cells = []
        for d in days:
            items = []
            for s in f["shifts"]:
                if st["id"] in s["assigned"] and to_date(s["date"]) == d:
                    cls = "spec" if ptype[s["position"]] == "specialty" else "reg"
                    if highlight and s["id"] == highlight["from_shift"] and st["id"] == highlight["staff"]:
                        cls += " from"
                    items.append({"label": s["position"], "cls": cls, "lock": s["protected"] != "none"})
            if highlight and st["id"] == highlight["staff"] and to_date(shifts[highlight["to_shift"]]["date"]) == d:
                items.append({"label": "→ " + shifts[highlight["to_shift"]]["position"], "cls": "to", "lock": False})
            cells.append({"items": items, "off": d in st["time_off"], "req": weekday(d) in req_days})
        note = ""
        if rule:
            note = f"DOW: {rule['required_count']} on {'/'.join(x.capitalize() for x in rule['days'])}"
        rows.append({"name": st["name"], "note": note, "cells": cells})
    open_row = []
    for d in days:
        o = [s for s in f["shifts"] if to_date(s["date"]) == d and ptype[s["position"]] == "specialty"
             and len(s["assigned"]) < s["required"]]
        open_row.append([s["position"] for s in o])
    return {"days": [{"d": d.strftime("%d"), "w": weekday(d)} for d in days], "rows": rows, "open": open_row}


@app.get("/user/{name}")
def switch_user(name: str, back: str = "/"):
    r = RedirectResponse(back, status_code=303)
    r.set_cookie("user", name)
    return r


@app.get("/list", response_class=HTMLResponse)
def library(req: Request, status: str = ""):
    c = store.conn()
    cases = [x for x in store.all_cases(c) if not status or x["status"] == status]
    last = c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    last_res = {r["case_id"]: r["passed"] for r in json.loads(last["results"])} if last else {}
    return tpl.TemplateResponse(req, "library.html", ctx(req, cases=cases, status=status, last=last, last_res=last_res))


@app.get("/new", response_class=HTMLResponse)
def new_case(req: Request):
    demo = (ROOT / "seed" / "demo_prompt.txt").read_text().strip()
    return tpl.TemplateResponse(req, "new.html", ctx(req, demo=demo, text="", draft=None))


@app.post("/new", response_class=HTMLResponse)
def structurize(req: Request, text: str = Form(...)):
    out = ai.structurize(text, user_of(req))
    case = out["case"]
    draft_yaml = yaml.safe_dump(store.jsonable(case), allow_unicode=True, sort_keys=False, width=120)
    sugg = [dict(s, yaml=yaml.safe_dump(store.jsonable(s["case"]), allow_unicode=True, sort_keys=False, width=120))
            for s in out["suggestions"]]
    return tpl.TemplateResponse(req, "new.html", ctx(
        req, demo="", text=text, draft=draft_yaml, errors=store.validate(case), grid=grid(case["fixture"]),
        questions=out["questions"], suggestions=sugg, mode=out["mode"]))


@app.post("/save")
def save_draft(req: Request, case_yaml: str = Form(...), origin: str = Form("ai_draft")):
    case = yaml.safe_load(case_yaml)
    case["status"], case["approved_by"] = "draft", None
    case.setdefault("author", user_of(req))
    c = store.conn()
    store.save(c, case, by=user_of(req), note="Draft saved", origin=origin)
    c.commit()
    return RedirectResponse(f"/case/{case['id']}", status_code=303)


@app.get("/case/{case_id}", response_class=HTMLResponse)
def case_page(req: Request, case_id: str, msg: str = ""):
    c = store.conn()
    meta, case = store.get(c, case_id)
    versions = [dict(r) for r in c.execute("SELECT * FROM versions WHERE case_id=? ORDER BY version DESC", (case_id,))]
    comments = [dict(r) for r in c.execute("SELECT * FROM comments WHERE case_id=? ORDER BY rowid", (case_id,))]
    exp = case["expected"]["recommendations"][0]
    return tpl.TemplateResponse(req, "case.html", ctx(
        req, meta=meta, case=case, versions=versions, comments=comments, msg=msg,
        errors=store.validate(case), grid=grid(case["fixture"], exp.get("move"))))


@app.post("/case/{case_id}/edit")
def edit_case(req: Request, case_id: str, case_yaml: str = Form(...)):
    c = store.conn()
    meta, old = store.get(c, case_id)
    if user_of(req) != old["author"] or old["status"] not in ("draft", "changes_requested"):
        return RedirectResponse(f"/case/{case_id}?msg=Only the draft author can edit it", status_code=303)
    case = yaml.safe_load(case_yaml)
    case["id"], case["status"], case["author"], case["approved_by"] = case_id, old["status"], old["author"], None
    store.save(c, case, by=user_of(req), note="Author edit")
    c.commit()
    return RedirectResponse(f"/case/{case_id}", status_code=303)


@app.post("/case/{case_id}/{action}")
def act(req: Request, case_id: str, action: str, text: str = Form("")):
    c = store.conn()
    err = store.transition(c, case_id, user_of(req), action, text)
    return RedirectResponse(f"/case/{case_id}" + (f"?msg={err}" if err else ""), status_code=303)


@app.get("/run", response_class=HTMLResponse)
def run_page(req: Request, build: str = "26.15"):
    c = store.conn()
    runs = [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 10")]
    for r in runs:
        r["results"] = json.loads(r["results"])
    return tpl.TemplateResponse(req, "run.html", ctx(req, runs=runs, build=build))


@app.post("/run")
def run_all(req: Request, build: str = Form(...)):
    c = store.conn()
    results = []
    for m in store.all_cases(c):
        if m["status"] != "approved":
            continue
        case = yaml.safe_load(m["yaml"])
        r = evaluate(case, build)
        r["title"] = case["title"]
        r["ac"] = case["source"]["ac"]
        bad = next((x for x in r["recommendations"] if x.get("move")), None)
        r["grid"] = grid(case["fixture"], bad["move"] if bad and not r["passed"] else None)
        results.append(r)
    c.execute("INSERT INTO runs(build, at, by, results) VALUES(?,?,?,?)",
              (build, store.now(), user_of(req), json.dumps(results, default=str)))
    c.commit()
    return RedirectResponse(f"/run?build={build}", status_code=303)


@app.get("/coverage", response_class=HTMLResponse)
def coverage(req: Request):
    c = store.conn()
    cases = [yaml.safe_load(m["yaml"]) for m in store.all_cases(c)]
    latest = {}
    for b in BUILDS:
        r = c.execute("SELECT results FROM runs WHERE build=? ORDER BY id DESC LIMIT 1", (b,)).fetchone()
        latest[b] = {x["case_id"]: x["passed"] for x in json.loads(r["results"])} if r else {}
    rows = []
    for ac, title in AC_MAP.items():
        cs = [x for x in cases if x["source"]["ac"] == ac]
        rows.append({"ac": ac, "title": title, "cases": cs, "invariant": INVARIANT_AC.get(ac)})
    return tpl.TemplateResponse(req, "coverage.html", ctx(req, rows=rows, latest=latest))


COLUMNS = [
    ("draft", "Draft", "Author (business) writes text, AI builds the structure"),
    ("in_review", "In review", "BA/QA checks fixture and expected against the AC"),
    ("changes_requested", "Changes requested", "Author answers the reviewer's questions"),
    ("approved", "Approved", "Runs on every build"),
    ("retired", "Retired", "The rule changed, the case no longer runs"),
]
MOVE_ACTION = {"in_review": "submit", "approved": "approve", "changes_requested": "request_changes", "retired": "retire"}


@app.get("/", response_class=HTMLResponse)
@app.get("/board", response_class=HTMLResponse)
def board(req: Request):
    c = store.conn()
    last = c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    last_res = {r["case_id"]: r["passed"] for r in json.loads(last["results"])} if last else {}
    cards = store.all_cases(c)
    for m in cards:
        case = yaml.safe_load(m["yaml"])
        m["ac"] = case["source"]["ac"]
        m["n_comments"] = c.execute("SELECT count(*) FROM comments WHERE case_id=? AND text!=''", (m["id"],)).fetchone()[0]
    return tpl.TemplateResponse(req, "board.html", ctx(req, columns=COLUMNS, cards=cards, last=last, last_res=last_res))


@app.post("/api/move")
async def api_move(req: Request):
    body = await req.json()
    action = MOVE_ACTION.get(body.get("to"))
    if not action:
        return JSONResponse({"ok": False, "error": "A card cannot be moved to this column."})
    err = store.transition(store.conn(), body["id"], user_of(req), action, body.get("text", ""))
    return JSONResponse({"ok": err is None, "error": err})


def _highlight(raw: str, spans: list) -> Markup:
    out = str(escape(raw))
    for i, sp in enumerate(spans, 1):
        t = str(escape(sp["text"]))
        out = out.replace(t, f'<mark class="k-{sp["kind"]}" data-n="{i}">{t}<sup>{i}</sup></mark>', 1)
    return Markup(out)


def _examples():
    return yaml.safe_load((ROOT / "seed" / "transform_examples.yaml").read_text())


@app.get("/transform", response_class=HTMLResponse)
def transform(req: Request):
    items = []
    for e in _examples():
        text = (ROOT / "cases" / "step9" / e["case_file"]).read_text()
        case = yaml.safe_load(text)
        items.append(dict(e, case_yaml=text, html=_highlight(e["raw"], e["spans"]), case=case,
                          grid=grid(case["fixture"], case["expected"]["recommendations"][-1].get("move"))))
    return tpl.TemplateResponse(req, "transform.html", ctx(req, items=items))


@app.post("/transform/{ex_id}")
def transform_to_draft(req: Request, ex_id: str):
    e = next(x for x in _examples() if x["id"] == ex_id)
    case = yaml.safe_load((ROOT / "cases" / "step9" / e["case_file"]).read_text())
    case.update(id=case["id"] + "-from-" + ex_id.split("-")[0], status="draft", approved_by=None,
                author=user_of(req), business_description=" ".join(e["raw"].split()))
    c = store.conn()
    store.save(c, case, by=user_of(req), note=f"Draft from source: {e['source']}", origin="ai_draft")
    c.commit()
    return RedirectResponse("/board", status_code=303)


@app.post("/reset")
def reset():
    store.reset()
    return RedirectResponse("/board", status_code=303)
