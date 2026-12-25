# SystemViva

**Explain it. Defend it. Learn it.**

Learn system design through a spoken exam. Explain an architecture, watch it draw itself, defend it while parts fail and traffic grows, then learn why it broke and fix it.

Built for the Sarvam Year-End Hackathon 2026, track: Learn a New Skill.

## Run it

Needs Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

Put your key in `.env` as `SARVAM_API_KEY=...`, then:

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000. Restart the server after changing `.env`. With no key, the app runs in offline mode using a simple keyword parser.

Run the tests, which use no credits: `pytest`

## Status

| Feature | State |
|---|---|
| Typed text to diagram, with Sarvam 105B | Built, needs testing with a real key |
| Failure and traffic simulator | Working |
| Voice input (Saaras) | Built, needs testing with a real key |
| Interviewer voice (Bulbul) | Next |
| Scorecard (Prism) | Planned |
| Choice of Indian languages | Planned |

More: [project brief](docs/PROJECT.md), [pitch](docs/PITCH.md), [architecture](docs/ARCHITECTURE.md), [build plan](docs/PLAN.md)
