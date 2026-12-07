import glob, json
from pathlib import Path

import jsonschema
import yaml

from evalkit.oracle import evaluate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schema/eval_case.schema.json").read_text())
CASES = {p.stem: yaml.safe_load(p.read_text()) for p in sorted((ROOT / "cases/step9").glob("*.yaml"))}


def test_cases_match_schema():
    for c in CASES.values():
        jsonschema.validate(json.loads(json.dumps(c, default=str)), SCHEMA)


def test_fixed_build_all_green():
    assert all(evaluate(c, "26.16")["passed"] for c in CASES.values())


def test_buggy_build_only_ac12_red():
    red = {c["id"] for c in CASES.values() if not evaluate(c, "26.15")["passed"]}
    assert red == {"ab-step9-ac12-never-above-dow"}
