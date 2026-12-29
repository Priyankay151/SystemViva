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
- Learner-facing text follows section 16 of `docs/REQUIREMENTS.md`: interview terms, clear sentences.
- After adding or changing a problem in `content/`, run the `problem-reviewer` agent for each of its jobs (correct, language, flow, then confirm) and fix what it confirms before asking for approval.
- When the owner gives feedback on a problem or a screen, add the general rule to `docs/FEEDBACK.md` in the same piece of work. Update the `problem-reviewer` agent, and add a test for every problem if code can check it. Read that file before writing a new problem.
