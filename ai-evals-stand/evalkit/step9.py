"""Reference model of Auto Balance step 9 (Balance Specialty), per FLX-10739 + AC12.

This is the *system under test* for the demo. In a real pilot it is replaced by
a harness that calls the production step on the same fixture.

Builds:
  26.16 (fix)  check_dow_above=True   -> AC12 respected
  26.15 (bug)  check_dow_above=False  -> step may push staff ABOVE the DOW norm
"""
from __future__ import annotations

from .fixture import (apply_move, clone, dow_count, index, max_consecutive_days,
                      to_date, week_index, weekday)

BUILDS = {
    "26.16": {"label": "26.16 (FLX-10739 fix)", "check_dow_above": True},
    "26.15": {"label": "26.15 (FLX-10739 bug: DOW above the norm)", "check_dow_above": False},
}


def _hard_ok(f, staff, frm, to, flags) -> bool:
    shifts, _, _ = index(f)
    if to["position"] not in staff["qualifications"]:
        return False
    if week_index(frm["date"], f["period"]) != week_index(to["date"], f["period"]):
        return False
    if frm["hours"] != to["hours"]:
        return False
    if frm["protected"] != "none" or to["protected"] != "none":
        return False
    if to_date(to["date"]) in staff["time_off"]:
        return False
    for s in f["shifts"]:
        if s["id"] != frm["id"] and staff["id"] in s["assigned"] and to_date(s["date"]) == to_date(to["date"]):
            return False
    cdo = staff["rules"].get("consecutive_days_on")
    trial = clone(f)
    apply_move(trial, {"staff": staff["id"], "from_shift": frm["id"], "to_shift": to["id"]})
    if cdo and max_consecutive_days(staff["id"], trial["shifts"]) > cdo["max"]:
        return False
    if flags.get("check_dow_above", True):
        rule = staff["rules"].get("dow_requirement")
        if rule:
            before = dow_count(staff, f["shifts"], f["period"], to["date"])
            after = dow_count(staff, trial["shifts"], f["period"], to["date"])
            if after > rule["required_count"] and after > before:
                return False
    return True


def _classify(f, staff, frm, to):
    rule = staff["rules"].get("dow_requirement")
    if not rule:
        return 1, 0
    trial = clone(f)
    apply_move(trial, {"staff": staff["id"], "from_shift": frm["id"], "to_shift": to["id"]})
    before = dow_count(staff, f["shifts"], f["period"], to["date"])
    after = dow_count(staff, trial["shifts"], f["period"], to["date"])
    req = rule["required_count"]
    if after >= req:
        on_required_day = weekday(frm["date"]) in rule["days"]
        return (2 if on_required_day and after < before else 1), 0
    if after < before:
        return 3, req - after
    return 1, 0


def _candidates(f, target, flags, rejected):
    shifts, staff_by_id, ptype = index(f)
    out = []
    for st in f["staff"]:
        if st["id"] in target["assigned"]:
            continue
        for frm in f["shifts"]:
            if frm["id"] == target["id"] or st["id"] not in frm["assigned"]:
                continue
            is_spec = ptype[frm["position"]] == "specialty"
            if is_spec and len(frm["assigned"]) <= frm["required"]:
                continue  # specialty source only if overstaffed
            key = (st["id"], frm["id"], target["id"])
            if key in rejected or not _hard_ok(f, st, frm, target, flags):
                continue
            row, shortfall = _classify(f, st, frm, target)
            req = frm["required"] or 1
            vr = (frm["required"] - len(frm["assigned"])) / req
            sort_key = (0 if row in (1, 2) else 1, shortfall, 0 if is_spec else 1, vr,
                        st["id"], str(frm["date"]), frm["id"])
            out.append((sort_key, row, {"staff": st["id"], "from_shift": frm["id"], "to_shift": target["id"]}))
    out.sort(key=lambda x: x[0])
    return out


def run_step9(fixture: dict, build: str = "26.16", rejected=frozenset()):
    """Return (recommendations, schedule_after). Each recommendation is Accepted
    before the next one is computed (simulated scheduler)."""
    flags = BUILDS[build]
    f = clone(fixture)
    _, _, ptype = index(f)
    targets = sorted((s for s in f["shifts"] if ptype[s["position"]] == "specialty"
                      and len(s["assigned"]) < s["required"]),
                     key=lambda s: (str(s["date"]), s["id"]))
    recs = []
    for t in targets:
        while len(t["assigned"]) < t["required"]:
            cands = _candidates(f, t, flags, set(rejected))
            if not cands:
                recs.append({"target_shift": t["id"], "kind": "no_move", "row": 4})
                break
            _, row, move = cands[0]
            recs.append({"target_shift": t["id"], "kind": "recommend_move", "row": row, "move": move})
            apply_move(f, move)
    return recs, f
