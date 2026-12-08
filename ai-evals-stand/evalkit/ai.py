"""AI drafting: business text -> structured case DRAFT + questions + suggested variants.

The AI never sets status and never takes part in the pass/fail verdict.
Online mode uses the Claude API; offline mode returns a recorded answer so the
demo works without a network or a key.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MODEL = os.environ.get("EVALS_MODEL", "claude-opus-5-5")

OUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["case_yaml", "questions", "suggestions"],
    "properties": {
        "case_yaml": {"type": "string"},
        "questions": {"type": "array", "items": {"type": "string"}},
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["title", "rationale", "case_yaml"],
                "properties": {"title": {"type": "string"}, "rationale": {"type": "string"},
                               "case_yaml": {"type": "string"}},
            },
        },
    },
}


def mode() -> str:
    if os.environ.get("EVALS_AI_MODE") == "offline":
        return "offline"
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return "offline"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("EVALS_AI_MODE") == "online":
        return "online"
    return "offline"


def _offline(text: str, author: str):
    data = yaml.safe_load((ROOT / "seed" / "ai_offline.yaml").read_text())
    case = data["case"]
    case["business_description"] = text.strip() or case["business_description"]
    case["author"] = author
    for s in data["suggestions"]:
        s["case"]["author"] = author
    return {"case": case, "questions": data["questions"], "suggestions": data["suggestions"], "mode": "offline"}


def _system_prompt():
    schema = (ROOT / "schema" / "eval_case.schema.json").read_text()
    examples = "\n---\n".join((ROOT / "cases" / "step9" / n).read_text()
                              for n in ["ac04-clean-candidate-wins.yaml", "ac05-smallest-shortfall.yaml"])
    story = ROOT / "seed" / "story_step9.txt"
    return f"""You convert a business user's description of an Auto Balance step 9 scenario
(workforce.ai nurse scheduling) into ONE structured eval case DRAFT.

Rules:
- Output case_yaml that validates against the JSON Schema below. status: draft, version: 1, approved_by: null.
- Use only synthetic names. Period 2027-01-10..2027-01-23, week_start sun, unless the text says otherwise.
- expected must follow the step 9 rules in the story, not your opinion. If the text is ambiguous or misses data
  needed for a deterministic expected result, make the most likely assumption and add it to questions.
- You never judge whether the product passes. You only draft; a human reviews and a code oracle decides.
- Suggest 2 boundary variants (e.g. exactly at the norm, only candidate breaks a rule) as extra drafts.

Step 9 story:
{story.read_text() if story.exists() else '(see FLX-10739)'}

JSON Schema:
{schema}

Approved examples:
{examples}
"""


def _online(text: str, author: str):
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": OUT_SCHEMA}},
        system=_system_prompt(),
        messages=[{"role": "user", "content": f"Author: {author}\n\nScenario:\n{text}"}],
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason={resp.stop_reason}")
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    case = yaml.safe_load(data["case_yaml"])
    case["author"], case["status"], case["approved_by"] = author, "draft", None
    sugg = []
    for s in data["suggestions"]:
        try:
            sc = yaml.safe_load(s["case_yaml"])
            sc["author"], sc["status"], sc["approved_by"] = author, "draft", None
            sugg.append({"title": s["title"], "rationale": s["rationale"], "case": sc})
        except Exception:
            continue
    return {"case": case, "questions": data["questions"], "suggestions": sugg, "mode": "online"}


def structurize(text: str, author: str):
    if mode() == "online":
        try:
            return _online(text, author)
        except Exception as e:
            out = _offline(text, author)
            out["questions"].insert(0, f"(Claude API unavailable: {type(e).__name__}. Showing the recorded answer.)")
            return out
    return _offline(text, author)
