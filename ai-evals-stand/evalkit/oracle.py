"""Deterministic oracle. Verdict is computed by code only, never by an LLM.

Every check returns a result with a business-language explanation so a
non-technical reviewer can read why a case failed.
"""
from __future__ import annotations

import json
import operator

from .fixture import (apply_move, clone, dow_count, index, max_consecutive_days,
                      to_date, week_index)
from .step9 import run_step9

OPS = {"==": operator.eq, "<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt}


def _names(f):
    return {s["id"]: s["name"] for s in f["staff"]}


def _shift_label(sh):
    d = to_date(sh["date"])
    return f"{sh['position']} {d.strftime('%d.%m')}"


def _fmt_move(f, m):
    shifts, _, _ = index(f)
    return (f"{_names(f).get(m['staff'], m['staff'])}: {_shift_label(shifts[m['from_shift']])}"
            f" → {_shift_label(shifts[m['to_shift']])}")


def hard_violations(f_before, move):
    """Oracle's own rule check (independent from the SUT)."""
    shifts, staff_by_id, _ = index(f_before)
    st, frm, to = staff_by_id[move["staff"]], shifts[move["from_shift"]], shifts[move["to_shift"]]
    name, out = st["name"], []
    if to["position"] not in st["qualifications"]:
        out.append(f"{name} не имеет квалификации {to['position']}")
    if week_index(frm["date"], f_before["period"]) != week_index(to["date"], f_before["period"]):
        out.append(f"move {name} меняет неделю")
    if frm["hours"] != to["hours"]:
        out.append(f"move {name} меняет длину смены")
    if frm["protected"] != "none" or to["protected"] != "none":
        out.append(f"move {name} трогает защищённую запись")
    if to_date(to["date"]) in st["time_off"]:
        out.append(f"у {name} time off {to_date(to['date']).strftime('%d.%m')}")
    after = clone(f_before)
    apply_move(after, move)
    same_day = [s for s in after["shifts"] if st["id"] in s["assigned"] and to_date(s["date"]) == to_date(to["date"])]
    if len(same_day) > 1:
        out.append(f"у {name} две смены {to_date(to['date']).strftime('%d.%m')}")
    cdo = st["rules"].get("consecutive_days_on")
    if cdo and max_consecutive_days(st["id"], after["shifts"]) > cdo["max"]:
        out.append(f"у {name} больше {cdo['max']} дней подряд (Consecutive Days On)")
    rule = st["rules"].get("dow_requirement")
    if rule:
        b = dow_count(st, f_before["shifts"], f_before["period"], to["date"])
        a = dow_count(st, after["shifts"], after["period"], to["date"])
        if a > rule["required_count"] and a > b:
            days = "/".join(d.capitalize() for d in rule["days"])
            out.append(f"после move у {name} {a} смен по {days} при норме {rule['required_count']}: "
                       f"выше нормы Day of Week (AC12)")
    return out


def _check(ok, what, detail=""):
    return {"ok": bool(ok), "check": what, "detail": detail}


def evaluate(case: dict, build: str = "26.16") -> dict:
    fixture = case["fixture"]
    f0 = clone(fixture)
    recs, after = run_step9(fixture, build)
    exp = case["expected"]
    results = []

    # 1. Recommendations vs expected
    act_by = {}
    for r in recs:
        act_by.setdefault(r["target_shift"], r)
    shifts0, _, _ = index(f0)
    for e in exp["recommendations"]:
        t = e["target_shift"]
        a = act_by.get(t)
        label = _shift_label(shifts0[t])
        if a is None:
            results.append(_check(False, f"Рекомендация для {label}", "шаг не выдал рекомендацию"))
            continue
        if e["kind"] == "no_move":
            ok = a["kind"] == "no_move"
            results.append(_check(ok, f"{label}: без move",
                                  "" if ok else f"шаг предложил {_fmt_move(f0, a['move'])}"))
        else:
            ok = a["kind"] == "recommend_move" and a["move"] == e["move"]
            got = _fmt_move(f0, a["move"]) if a["kind"] == "recommend_move" else "без move"
            results.append(_check(ok, f"{label}: ожидаем {_fmt_move(f0, e['move'])}",
                                  "" if ok else f"шаг предложил {got}"))
    for t in act_by.keys() - {e["target_shift"] for e in exp["recommendations"]}:
        results.append(_check(False, "Лишняя рекомендация", _shift_label(shifts0[t])))

    # 2. Case assertions (recomputed from the schedule after step 9)
    shifts_after, staff_after, _ = index(after)
    names = _names(f0)
    moves_seq, cur = [], clone(fixture)
    for r in recs:
        if r["kind"] == "recommend_move":
            moves_seq.append((clone(cur), r["move"]))
            apply_move(cur, r["move"])

    for a in exp["assertions"]:
        ty = a["type"]
        if ty == "specialty_filled":
            sh = shifts_after[a["shift"]]
            results.append(_check(len(sh["assigned"]) >= sh["required"], f"{_shift_label(sh)} закрыт",
                                  f"{len(sh['assigned'])} из {sh['required']}"))
        elif ty == "specialty_open":
            sh = shifts_after[a["shift"]]
            results.append(_check(len(sh["assigned"]) < sh["required"], f"{_shift_label(sh)} остаётся открытым",
                                  f"{len(sh['assigned'])} из {sh['required']}"))
        elif ty == "dow_count_after":
            st = staff_after[a["staff"]]
            n = dow_count(st, after["shifts"], after["period"])
            rule = st["rules"]["dow_requirement"]
            results.append(_check(OPS[a["op"]](n, a["value"]),
                                  f"У {st['name']} смен по required days {a['op']} {a['value']}",
                                  f"фактически {n} при норме {rule['required_count']}"))
        elif ty == "never_recommends":
            bad = [r for r in recs if r["kind"] == "recommend_move" and r["move"]["staff"] == a["staff"]
                   and r["move"]["to_shift"] == a["to_shift"]]
            results.append(_check(not bad, f"{names[a['staff']]} никогда не ставится на "
                                           f"{_shift_label(shifts0[a['to_shift']])}",
                                  "" if not bad else "шаг это предложил"))
        elif ty == "no_hard_rule_violation":
            viol = [v for before, m in moves_seq for v in hard_violations(before, m)]
            results.append(_check(not viol, "Ни один move не нарушает hard rules", "; ".join(viol)))
        elif ty == "deterministic_rerun":
            pass  # always run as global invariant below

    # 3. Global invariants (every case, not written in YAML)
    viol = [v for before, m in moves_seq for v in hard_violations(before, m)]
    results.append(_check(not viol, "Инвариант: hard rules и AC12 не нарушены", "; ".join(viol)))
    prot = [s for s in f0["shifts"] if s["protected"] != "none"
            and sorted(s["assigned"]) != sorted(shifts_after[s["id"]]["assigned"])]
    results.append(_check(not prot, "Инвариант: защищённые записи не тронуты",
                          ", ".join(_shift_label(s) for s in prot)))
    runs = {json.dumps(run_step9(fixture, build)[0], sort_keys=True, default=str) for _ in range(3)}
    results.append(_check(len(runs) == 1, "Инвариант: повторный прогон даёт тот же результат",
                          f"{len(runs)} разных результата из 3"))
    _, _, ptype = index(f0)
    open_before = sum(max(0, s["required"] - len(s["assigned"])) for s in f0["shifts"] if ptype[s["position"]] == "specialty")
    open_after = sum(max(0, s["required"] - len(s["assigned"])) for s in after["shifts"] if ptype[s["position"]] == "specialty")
    results.append(_check(open_after <= open_before, "Инвариант: открытых specialty не стало больше",
                          f"было {open_before}, стало {open_after}"))

    return {
        "case_id": case["id"],
        "build": build,
        "passed": all(r["ok"] for r in results),
        "checks": results,
        "recommendations": [dict(r, text=_fmt_move(f0, r["move"]) if r.get("move") else "без move") for r in recs],
    }
