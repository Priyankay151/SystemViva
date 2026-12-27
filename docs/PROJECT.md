# SystemViva: project brief

**Explain it. Defend it. Learn it.**

This is the source of truth for the build. If code and this file disagree, fix one of them on purpose.

## 1. Summary

SystemViva teaches system design through a spoken exam (a viva). The learner explains an architecture aloud and sees it drawn. The app then attacks it where it is weakest, checks the learner's answer, teaches the idea behind the failure, and runs the same attack again on the fix.

- **Event:** Sarvam Year-End Hackathon, Dec 25 to 30, 2026
- **Track:** Learn a New Skill ("a tutor or practice app for learning something new")
- **Cutoff:** 12 AM IST on Dec 30. Dec 29 is the last full day.
- **Language:** English and ten Indian languages
- **Budget:** 1,100 Sarvam credits

## 2. Problem and users

People read about system design but rarely practise explaining it. They memorise diagrams, then struggle with "What happens when this breaks?"

- **Main user:** a student or engineer with up to 5 years' experience preparing for system design interviews
- **Second user:** someone who understands the ideas better in an Indian language but will be interviewed in English

**Positioning.** Voice interviewers, speech-to-diagram tools and architecture simulators already exist separately. Do not claim to be the first. The claim is the full learning loop: explain, get attacked, learn why, fix, retry, in English or the learner's own language.

**What makes it stand out**
1. **Answer before you see.** The learner commits to an answer first, so they find out what they don't know.
2. **The attack fits the design.** It comes from simulating the learner's own diagram, not from a list of stock questions.
3. **Progress is visible.** The same attack runs before and after the fix, for example 0% then 100%.
4. **The AI never decides what is true.** The simulator finds the failure, we write the lessons, and Prism only compares the answer with those facts.
5. **Six Sarvam products, one job each:** Saaras listens, Document AI reads, Sarvam 105B understands, Prism judges, Translate localises, Bulbul speaks.
6. **Learn in your language, interview in English.** Translated lines keep the English underneath.

## 3. The learning loop

1. **Choose** a problem: URL shortener or Twitter app.
2. **Explain** the design by voice or text. The diagram updates after each turn.
3. **Defend.** SystemViva picks the attack that hurts this design most and asks what happens. The learner answers *before* seeing the result.
4. **See** the simulation: what failed and how many requests still succeed.
5. **Learn** whether the answer was right, then the idea behind the failure in one or two sentences.
6. **Fix** the design aloud and run the same attack again. Show before and after.
7. **Review** a scorecard with quotes from the learner's own answers.

## 4. Scope

**Must have**
- Two problems, push-to-talk input, spoken interviewer, live diagram
- Attack, short lesson, fix, retry, with before and after success rates
- Scorecard
- Text input everywhere voice is used
- Usage limits, live link, demo video, README

**Should have**
- Language menu: English, Hindi and two or three more, each tested by someone who speaks it
- Editing the last transcript before sending it

**Not doing:** coding rounds, accounts, a database, live interruption, more than two problems before the deadline, drag-and-drop editing.

## 5. Already built

| Part | File | State |
|---|---|---|
| Diagram and checked changes | `app/graph.py` | Tested |
| Failure and traffic simulator | `app/simulate.py` | Tested |
| Text to changes with Sarvam 105B | `app/interpreter.py` | Tested with the real API |
| Offline keyword parser (no key) | `app/interpreter.py` | Tested |
| Voice input with Saaras | `app/speech.py` | Works with the real API in Chrome. Firefox still to confirm |
| Interviewer's voice with Bulbul | `app/speech.py` | Works with the real API in English, playback tested in Chrome and Firefox |
| Two problems, easy to extend | `app/problems.py` | Tested |
| Automatic attacks | `app/attacks.py` | Tested |
| Lessons, then fix and retry | `app/lessons.py`, `static/app.js` | Tested |
| Answer check with Prism | `app/judge.py` | Tested with the real API on ten answers |
| Ten Indian languages | `app/languages.py`, `app/speech.py` | Full chain checked with the real API; native speakers still to check |
| Usage limits | `app/limits.py` | Tested |
| Web API and page | `app/main.py`, `static/` | Tested in a browser |

## 6. Architecture

Browser (mic, diagram, text) -> FastAPI -> Sarvam APIs. The simulator, attack picker and lessons are our own code and use no credits.

**Rules**
- The model proposes, our code decides. Model output only becomes a diagram change after `apply_ops` checks it.
- The simulator, never the model, decides what failed.
- Lessons are written by us in a file, not generated, so they are correct and free.
- The server stores nothing except usage counts and the audio of the last 100 interviewer lines, in memory. The browser holds the session.
- The API key stays on the server.

**Files to add**

| File | Purpose |
|---|---|
| `app/problems.py` | Rubric for each problem (brief and normal traffic are built) |
| `app/scoring.py` | Prism rubric scoring |

## 7. Sarvam products

Checked against the Python SDK, `sarvamai==0.1.52`, on Dec 25, 2026.

| Product | Job | Call |
|---|---|---|
| Saaras | Speech to text | `client.speech_to_text.transcribe(file=..., model="saaras:v4", mode="transcribe", language_code="en-IN", keyterms=[...])` |
| Document AI | Photo of handwritten notes into text | `client.doc_ai.parse(file=[...], language=..., content_type="mixed")`, then `get_status`, `get_results` |
| Sarvam 105B | Speech into diagram changes, follow-up questions | `client.chat.completions_v2(model="sarvam-105b", response_format=...)` |
| Bulbul | Interviewer's voice | `client.text_to_speech.convert(text=..., model="bulbul:v4-flash", language_code="en-IN", speaker="simran_en_therapist")` |
| Prism | Checks each answer (yes/no questions), then rubric scores | `client.decisions.create(model="sarvam-prism", state=..., questions={...})` |
| Sarvam Translate | Problems, questions, feedback and lessons in ten Indian languages | `client.text.translate(input=..., source_language_code="en-IN", target_language_code=..., model="mayura:v1", mode="modern-colloquial")` |

**Limits that shape the design**
- Saaras accepts **30 seconds per request**. Stop recording at 28 seconds and show a countdown.
- `keyterms` takes up to 50 terms of up to 64 characters, on `saaras:v4` only. Use it for Redis, Kafka, sharding, load balancer and similar. It helps but guarantees nothing, so let users edit the transcript.
- Browser recordings are usually WebM or MP4. Both are accepted.
- Bulbul returns base64 audio in `response.audios` and takes up to 2,500 characters. Keep replies under 300.
- Bulbul v4 Flash covers 11 languages: en, hi, bn, gu, kn, ml, mr, od, pa, ta, te (all `-IN`).
- Prism returns probabilities, not text. `score` questions take 2 to 10 ordered levels, lowest first. `answer.score` is a decimal counted from 0.

## 8. Web API

| Endpoint | In | Out | State |
|---|---|---|---|
| `GET /api/status` | none | `mode` | Built |
| `POST /api/say` | `text`, `graph`, `problem` | `graph`, `reply`, `signature`, `notice`, `skipped` | Built |
| `POST /api/attack` | `graph`, `problem`, `traffic`, `killed` | `success_rate`, `held`, `nodes`, `events`, `lesson`, `signature` | Built |
| `GET /api/problems` | none | list of problems | Built |
| `POST /api/transcribe` | raw audio body, `?language=` | `text` | Built |
| `POST /api/read-notes` | JPEG body, `?language=` | `text` | Built |
| `POST /api/judge` | `graph`, `problem`, `traffic`, `killed`, `answer` | `verdict`, `feedback` | Built |
| `POST /api/translate` | `text`, `signature`, `language` | `text`, `signature` | Built |
| `POST /api/speak` | `text`, `signature`, `language` | MP3 audio | Built |
| `POST /api/next-attack` | `graph`, `problem`, `used` | `attack` (with its question), `signature` | Built |
| `POST /api/score` | `problem`, `graph`, `said`, `rounds` | `skills` (score, level, quote), `tip`, `signature` | Built |

`/api/speak` must only speak text this server produced, so each reply comes with a signature that the browser sends back. Otherwise anyone could spend the credits on their own text.

## 9. Attacks and lessons

**Picking an attack:** simulate killing one replica of each part, and 3x and 10x traffic. Choose the unused attack with the lowest success rate. If nothing drops below 99%, praise the design and use 50x. A design that already fails at normal traffic is asked about that first.

| Failure | Lesson |
|---|---|
| Part down, no spare | If you have only one copy and it fails, everything stops. Keep at least two copies. |
| Database overloaded after cache loss | The cache answers most requests, so the database gets only a few. If the cache fails, all of them go to the database. Make sure it can handle that. |
| Too few copies left after losing one | When one copy fails, the other copies must handle all the traffic. Keep enough copies for that. |
| App servers overloaded | Do not store data on the app servers. Then you can add more app servers behind a load balancer and handle more traffic. |
| Database overloaded by traffic | Extra copies of the database help with reading data. For writing data, use sharding, batching or a queue. |
| Workers overloaded behind a queue | The queue keeps requests safe, but the work is done later. Check how much work is waiting in the queue. |
| Any other part overloaded | Every part has a limit. Add more copies of the busiest part, or send it less work. |

The simulator treats replicas as extra capacity for everything, including writes. Say so in the app.

## 10. Scorecard

Five scores from 0 to 4: requirements, structure, scaling, failure handling, explanation.

- Prism scores the answers against one written rubric (`app/scorecard.py`), using each problem's list of needs.
- Scaling and failure handling say "Not tested yet" until an attack of that kind is faced, and stay at 2 or below while one still breaks the design.
- The simulator supplies the facts: success rate before and after each fix.
- Prism picks a quote by its number, so a quote is always the learner's exact words. Our code ignores unknown numbers.
- Call it practice feedback, not a hiring prediction.

## 11. Limits, safety and privacy

- Per session: 25 turns (designs, fixes and checked answers), 5 minutes of audio, 5,000 spoken and 10,000 translated characters 10 scorecards and 5 photos, counted with a random cookie. Per day: a total credit cap set in `.env` as `DAILY_CREDITS`, 100 by default. Counts live in memory, so a server restart resets them.
- At a limit, show a clear message and keep typed offline mode working.
- Reject audio over 5 MB before sending it to Sarvam.
- Do not store photos. Sarvam Document AI keeps them for 8 days, so say so next to the button.
- Do not store audio. Do not log transcripts. Tell users that audio and text go to Sarvam.
- Show model and user text as plain text only, never as HTML.
- `.env` and `trial.py` stay out of Git.

## 12. Testing

| Level | What |
|---|---|
| Unit, no credits | Graph, simulator, attack picker, lessons, limits, quote check |
| API, no credits | Every endpoint, with Sarvam replaced by a stand-in |
| Live, few credits | `pytest -m live`: one call per product, run by hand |
| Speech | 20 recorded sentences with technical terms. Record how many give the right diagram |
| People | 3 to 5 testers do one problem twice. Record how many failures they handle each time |

**Definition of done for each feature:** tests pass, it works in the browser, errors show a helpful message, it is committed, and `docs/PLAN.md` is updated.

## 13. Budget

About 12 credits for a 10-minute voice session: speech in 5, speech out 6, models 1. Plan for 400 building, 200 testing and video, 500 judges and visitors. Develop with typed text and cache repeated audio.

## 14. Submission

- Public GitHub repo with a commit every day
- README with setup steps, live link and demo video
- Posts tagging @SarvamAI and @SarvamForDevs with #SarvamYearEndHackathon
- Progress updates on the hackathon page, and the product feedback form
- Final submission: a separate form, with details on Discord

**Demo video, about 2 minutes:** the problem (15s), explain a design by voice (30s), the cache dies and the database fails (30s), the lesson and the fix (25s), scorecard and a second language (20s).
