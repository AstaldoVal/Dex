"""Fixture helpers shared by the step 9 model (SUT) and the oracle.

Only pure date/lookup helpers live here. Rule checks are implemented twice on
purpose: once in step9.py (system under test) and once in oracle.py, so a bug
in the SUT cannot hide itself from the oracle.
"""
from __future__ import annotations

import copy
from datetime import date, timedelta

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def to_date(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def weekday(d) -> str:
    return WEEKDAYS[to_date(d).weekday()]


def week_index(d, period: dict) -> int:
    start = to_date(period["start"])
    ws = WEEKDAYS.index(period.get("week_start", "sun"))
    first = start - timedelta(days=(start.weekday() - ws) % 7)
    return (to_date(d) - first).days // 7


def clone(fixture: dict) -> dict:
    f = copy.deepcopy(fixture)
    for s in f["shifts"]:
        s.setdefault("protected", "none")
        s["assigned"] = list(s.get("assigned", []))
    for st in f["staff"]:
        st.setdefault("rules", {})
        st["time_off"] = [to_date(x) for x in st.get("time_off", [])]
    return f


def index(fixture: dict):
    shifts = {s["id"]: s for s in fixture["shifts"]}
    staff = {s["id"]: s for s in fixture["staff"]}
    ptype = {p["id"]: p["type"] for p in fixture["positions"]}
    return shifts, staff, ptype


def dow_count(staff: dict, shifts: list, period: dict, ref_date=None) -> int | None:
    rule = staff.get("rules", {}).get("dow_requirement")
    if not rule:
        return None
    days = set(rule["days"])
    n = 0
    for s in shifts:
        if staff["id"] not in s["assigned"] or weekday(s["date"]) not in days:
            continue
        if rule["period"] == "week" and ref_date is not None:
            if week_index(s["date"], period) != week_index(ref_date, period):
                continue
        n += 1
    return n


def apply_move(fixture: dict, move: dict) -> None:
    shifts, _, _ = index(fixture)
    shifts[move["from_shift"]]["assigned"].remove(move["staff"])
    shifts[move["to_shift"]]["assigned"].append(move["staff"])


def max_consecutive_days(staff_id: str, shifts: list) -> int:
    days = sorted({to_date(s["date"]) for s in shifts if staff_id in s["assigned"]})
    best = run = 0
    prev = None
    for d in days:
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best
