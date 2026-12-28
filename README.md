# SystemViva

**Explain it. Defend it. Learn it.**

**[Try it live](https://systemviva.onrender.com)** in Chrome. After a quiet spell, the first load can take about a minute.

**Watch it work** (about 1 minute each, with sound):
- **[The learning loop](docs/demo/learning-loop.mp4)**: two attacks, two fixes and a scorecard
- **[Your own language](docs/demo/languages.mp4)**: a spoken design and a full round in Hindi, then a question in Tamil. The learner's voice is computer-made.

*"Your cache just died. What happens to your users, and why?"*

Most people prepare for system design interviews by reading. Then someone asks what happens when a part breaks, and the memorised diagram doesn't help. **SystemViva is a spoken exam (a viva) that teaches you to answer.** You explain a design aloud and it draws itself. Then the app attacks the design where it is weakest, checks your answer, teaches you why it failed, and lets you fix it and face the same attack again.

![SystemViva after an attack: the diagram with the failed part, the learner's answer, the verdict and the lesson](docs/images/verdict.png)

*Built for the Sarvam Year-End Hackathon 2026. Track: Learn a New Skill.*

## One round, start to finish

| Step | What happens |
|---|---|
| 1. **Explain** | You say: "Clients hit a load balancer, then two app servers, a Redis cache and a database." The diagram appears. |
| 2. **Defend** | The app finds the attack that hurts *your* design most and asks: "One copy of your Load Balancer just died. What happens to your users, and why?" You answer **before** you see the result. |
| 3. **See** | The simulator runs it: 0% of requests succeed. |
| 4. **Get checked** | "That is partly correct. You know what happens to users, but you missed the real cause." |
| 5. **Learn** | "If you have only one copy and it fails, everything stops. Keep at least two copies." |
| 6. **Fix and retry** | You say: "Add a second load balancer." The same attack runs again: **0% before, 100% now.** |
| 7. **Review** | A scorecard rates five skills from 0 to 4, quotes your own words, and says what to practise next. |

There are two problems to practise: a **URL shortener** and a **Twitter app** with three times the traffic. Everything works by voice or by typing.

## Learn in your language, interview in English

Choose English, Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu. You speak and listen in that language, mixing in English terms as people really do. Each translated question and lesson keeps its **English version underneath**, because that is the language of most interviews. Buttons and simulator results stay in English.

![A real round in Hindi, with the English underneath each line](docs/images/hindi.png)

## Six Sarvam products, one job each

| Product | Job | How we use it |
|---|---|---|
| **Saaras v4** | Listen | Transcribes the learner, with 35 technical terms as `keyterms` so "Redis" and "Kafka" survive. The learner can edit the text before it counts. |
| **Document AI** | Read | Turns a photo of handwritten notes into text, which the learner checks before it is used. It reads words, not drawn arrows. |
| **Sarvam 105B** | Understand | Turns natural speech, including Hindi mixed with English, into structured diagram changes, and asks a follow-up question. |
| **Prism** | Judge | Answers two yes/no questions about each answer: right outcome? right cause? Then it scores five skills and picks the sentence that shows each one best. It returns probabilities, so there is no generated text to trust or parse. |
| **Sarvam Translate** | Localise | Puts the problem, questions, feedback and lessons into the learner's language, with the English underneath. |
| **Bulbul v4 Flash** | Speak | Reads the questions and lessons aloud, with voices made for eight of the ten Indian languages. Repeated lines are cached, so they are paid for once. |

## The AI never decides what is true

A tutor that confidently teaches something wrong is worse than no tutor. So each model has a narrow job, and our own code has the final say.

```mermaid
flowchart LR
    V([Your voice]) --> S[Saaras<br/>speech to text]
    S --> E[You check the text]
    E -->|design or fix| M[Sarvam 105B<br/>proposes changes]
    M --> C{Our checks}
    C --> D[Diagram]
    D --> X[Simulator<br/>finds the worst attack]
    X -->|question| T
    B[Bulbul<br/>speaks]
    E -->|answer| P[Prism<br/>compares with the facts]
    X -->|what really failed| P
    P --> F[Feedback]
    X --> L[Prewritten lesson]
    L --> T[Sarvam Translate<br/>your language]
    T --> B
```

- **Diagram changes are checked.** Loops, missing parts and unknown types are refused. If a part is left unconnected, the app asks the model once more.
- **The simulator decides what fails.** It is plain Python: repeatable, tested and free to run.
- **Lessons are written by us**, not generated.
- **Prism gets the simulator's facts from the server**, never from the browser.
- **Scorecard quotes are always real.** Prism returns the number of a sentence, never text, so it can't invent a quote.

## What we measured

Our first version looked finished and passed its tests, but with the real Sarvam 105B it connected the parts in **0 of 3** tries. We gave connections their own field in the answer format, added worked examples, and made our code check the result.

| Check with the real API | Result |
|---|---|
| Diagrams, 10 sentences x 5 runs, English and mixed Hindi | **41 of 43** correct (7 more hit the rate limit) |
| Whole chain in all 10 Indian languages: Translate writes a design, Bulbul speaks it, Saaras hears it, Sarvam 105B draws it | **10 of 10** diagrams correct |
| Prism answer check, final wording, English and mixed Hindi | **5 of 5** correct (4 of 5 before we tightened one rule) |

These are small tests that we wrote ourselves, not a benchmark.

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

Open http://localhost:8000 in Chrome. The first page asks three questions, and Interview mode is at `/interview`. **No key?** It still runs in a typed offline mode with a simple keyword parser, and the attacks, lessons and retry all work.

Run the tests, which use no credits: `pytest`

## Privacy and cost

- The API key stays on the server. Audio and text go to Sarvam, and the page says so.
- We don't store or log audio, and transcripts are not saved. There are no accounts and no database.
- We don't store photos either, but Sarvam Document AI keeps them for up to 8 days, and the page says so next to the button. Location and other hidden photo details are removed before a photo leaves the browser.
- The server only speaks lines it wrote itself, so nobody can spend the credits on their own text.
- Silent and oversized recordings are refused before they cost anything.
- Each session gets 25 AI turns and 5 minutes of voice, and the whole app has a daily credit cap (`DAILY_CREDITS` in `.env`). After that, typing still works in basic mode, along with the attacks, lessons and retry.
- A random session cookie is used only to count usage.

## Honest limits

- The simulator is simplified for teaching. It doesn't test response time, delays between copies, lost data, one very popular link or person, or one post reaching many followers. The page says this too.
- It works out what some parts are for from their names, such as "Analytics" or "Write Service". The page lists what it assumed.
- The languages were tested with Sarvam's own voices, not yet with native speakers.
- Voice input is confirmed with a real microphone in Chrome only.
- Feedback is for practice. It does not predict interview results.

## Next

- [ ] Native speakers checking each language
- [ ] The full demo video, and tests with real learners

More: [project brief](docs/PROJECT.md), [pitch](docs/PITCH.md), [architecture](docs/ARCHITECTURE.md), [build plan](docs/PLAN.md)
