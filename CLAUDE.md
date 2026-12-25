# SystemViva

Read `docs/PROJECT.md` before planning or coding. Track progress in `docs/PLAN.md`.

## Commands
- Run: `uvicorn app.main:app --reload`
- Test: `pytest`

## Rules
- Build one item from the plan at a time. Show it working before starting the next.
- Write tests with each feature. Normal tests must never call Sarvam or spend credits.
- Never print, commit or ask for the API key. Do not open `.env` or `trial.py`.
- Check Sarvam method names and parameters against the installed SDK, not memory.
- Model output must pass through checks in our code before it changes anything.
- Keep it simple: Python, FastAPI and plain JavaScript. Ask before adding a dependency.
- Ask before pushing, deploying or doing anything that spends many credits.
