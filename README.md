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

## Two ways to use it

**1. Learn: build it step by step.** Ten small steps take you from requirements to a complete URL shortener. Each step says where it fits, why it matters and how to do it. You make every decision, and a weak choice explains itself instead of blocking you. Change one number, such as the traffic, and everything that depends on it changes. Then test your own design and trace a request through it. There is a beginner and an experienced path.

**2. Prove it: Interview mode.** The same knowledge, tested the way an interview does.

| Stage | What happens |
|---|---|
| 1. **Clarify** | You say what the system must do and ask questions. The interviewer answers. |
| 2. **Estimate** | You give rough traffic and storage. |
| 3. **Design** | You speak or type your design, and it draws itself. It says back what it understood before you go on. |
| 4. **Questions** | Up to six follow-ups, most critical first. Each answer shows which points you covered, with your own words as proof. Stuck? Ask for a hint, a bigger hint or the answer. |
| 5. **Attacks** | "In your Database, a server that takes writes just failed. What do users see, and why?" You answer **before** you see the result. Then you fix the design and face the same attack again. |
| 6. **Scorecard** | Five skills from 0 to 4, quotes from your own answers, and links to the exact steps to practise. |

The **URL shortener** has both modes. The **Twitter app** can be designed and attacked in Interview mode, without the clarifying stage and follow-up questions yet.

## Learn in your language, interview in English

Choose English, Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu. In Interview mode, you speak and listen in that language, mixing in English terms as people really do. Each translated question and lesson keeps its **English version underneath**, because that is the language of most interviews. Buttons, simulator results, definitions and the step-by-step mode stay in English.

![A real round in Hindi, with the English underneath each line](docs/images/hindi.png)

## Six Sarvam products, one job each

| Product | Job | How we use it |
|---|---|---|
| **Saaras v4** | Listen | Transcribes the learner, with 35 technical terms as `keyterms` so "Redis" and "Kafka" survive. The learner can edit the text before it counts. |
| **Document AI** | Read | Turns a photo of handwritten notes into text, which the learner checks before it is used. It reads words, not drawn arrows. |
| **Sarvam 105B** | Understand | Turns natural speech, including Hindi mixed with English, into structured diagram changes. In an interview, it also picks which approved follow-up question fits best, and links it to what you said. |
| **Prism** | Judge | Answers two yes/no questions about each answer: right outcome? right cause? It also checks each follow-up answer point by point, matches your clarifying questions to our answers, scores five skills and picks the sentence that shows each one best. It returns probabilities, so there is no generated text to trust or parse. |
| **Mayura** | Localise | Puts the problem, questions, feedback and lessons into the learner's language, with the English underneath. |
| **Bulbul v4 Flash** | Speak | Reads the questions and lessons aloud, with voices made for eight of the ten Indian languages. Repeated lines are cached, so they are paid for once. |

## The AI never decides what is true

A tutor that confidently teaches something wrong is worse than no tutor. Sarvam's models listen, understand, check answers and speak. Our own simulator works out what really fails.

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
    L --> T[Mayura<br/>your language]
    T --> B
```

- **Diagram changes are checked.** Loops, missing parts and unknown types are refused. If a part is left unconnected, the app asks the model once more.
- **The simulator decides what fails.** It is plain Python: repeatable, tested and free to run.
- **Lessons are written by us**, not generated. So are the follow-up questions, their order and what a good answer must say.
- **A lead-in from the AI is dropped** if it judges you, gives something away or repeats the question.
- **Prism gets the simulator's facts from the server**, never from the browser.
- **Scorecard quotes are always real.** Prism returns the number of a sentence, never text, so it can't invent a quote.

## What we measured

Our first version looked finished and passed its tests, but with the real Sarvam 105B it connected the parts in **0 of 3** tries. We gave connections their own field in the answer format, added worked examples, and made our code check the result.

| Check with the real API | Result |
|---|---|
| Diagrams, 10 sentences x 5 runs, English and mixed Hindi | **41 of 43** correct (7 more hit the rate limit) |
| Whole chain in all 10 Indian languages: Mayura writes a design, Bulbul speaks it, Saaras hears it, Sarvam 105B draws it | **10 of 10** diagrams correct |
| Prism answer check, final wording, English and mixed Hindi | **5 of 5** correct (4 of 5 before we tightened one rule) |
| Follow-up answers marked by Prism, 25 samples | **22 of 25** agreed with us, and no wrong answer was marked as covered |

These are small tests that we wrote ourselves, not a benchmark.

## Tested by real engineers

Three backend engineers have tried SystemViva. They really liked it and said it was good for learning. It was also tested in two languages.

## New problems come from a team of AI agents

1. **Research and draft.** Agents research a system design problem and draft its numbers, questions and answers.
2. **Review.** Reviewer agents check that it is correct, clear and in the right order. Another pass challenges their findings.
3. **Test.** Automated tests run strong and weak designs through our simulator.
4. **Learn.** Every mistake becomes a [rule](docs/FEEDBACK.md), so the next problem starts better.
5. **Approve.** I give the final approval, because a learning tool must never teach something wrong.

In a trial, I planted 10 mistakes and the reviewer found all 10. Until the agents are accurate enough over many problems, nothing reaches learners without my approval.

I plan to keep adding new problems every day.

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
- [ ] Tests with more learners
- [ ] New problems, added every day
- [ ] The same ten steps and follow-up questions for the Twitter app

More: [project brief](docs/PROJECT.md), [pitch](docs/PITCH.md), [architecture](docs/ARCHITECTURE.md), [build plan](docs/PLAN.md)
