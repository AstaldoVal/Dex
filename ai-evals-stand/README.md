# AI Evals: demo stand (workforce.ai, Auto Balance step 9)

Structured evals: the business describes a case in plain words, AI drafts it, a human reviews and approves it, and a deterministic oracle (code) gives the verdict.

## Running on a Mac

```
cd ai-evals-stand
./run.sh            # live AI, if ANTHROPIC_API_KEY is set
EVALS_AI_MODE=online ./run.sh  # live AI via the ant auth login profile
./run.sh --offline  # no network: recorded AI response
./run.sh --reset    # clean state before the presentation
```

Requires Python 3.11+. The script creates .venv, installs dependencies, runs the tests and opens http://localhost:8000.

## Demo script (8 to 10 minutes)

1. Library: 6 approved FLX-10739 cases (AC1 to AC6).
2. Katie role → "New case" → "Insert example (AC12)" → "Structure with AI". Show the schedule grid, the AI questions (protected shift on the 17th), and the two suggested boundary cases.
3. "Save draft" → "Send for review" → "Approve" as Katie: the stand blocks it (an author cannot approve their own case).
4. Alexey role → Approve.
5. "Run" → build 26.15 → Run: AC12 is red, with the explanation "Nurse A has 3 Sat/Sun shifts against a norm of 2".
6. Build 26.16 → Run: 7 of 7. "Coverage": which ticket ACs are covered and which are not (AC8 to AC10).

## Contents

- `schema/eval_case.schema.json`: case schema.
- `cases/step9/`: cases AC1 to AC6, AC12.
- `evalkit/step9.py`: reference model of step 9 (in the pilot it is replaced by a call to the real step).
- `evalkit/oracle.py`: the oracle, with its own rule checks, independent of the step model.
- `evalkit/ai.py`: turns text into a draft (Claude API or offline).
- `evalkit/store.py`: statuses, approval rules, versions (SQLite in data/).

The data is synthetic.

## Deploying to Vercel

```
cd ai-evals-stand
vercel deploy --prod
```

Vercel detects FastAPI from `app.py` on its own. On Vercel the database lives in `/tmp` and is reset on a function cold start, so the local stand is more reliable for the demo; the cloud one is good for sharing a link with colleagues. Live AI on Vercel is enabled with the ANTHROPIC_API_KEY variable in the project settings.
