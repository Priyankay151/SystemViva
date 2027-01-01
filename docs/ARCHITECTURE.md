# Architecture

Voice comes first if used: the browser sends a recording to `POST /api/transcribe`, `app/speech.py` passes it to Saaras, and the learner can edit the text before sending it.

A photo of handwritten notes works the same way: the browser redraws it as a smaller JPEG, which drops hidden details such as location, and `POST /api/read-notes` passes it to Document AI (`app/notes.py`). The text goes into the design box for the learner to check. The button is hidden while an answer is due.

1. The browser sends the user's words and the current diagram to `POST /api/say`.
2. `app/interpreter.py` asks Sarvam 105B for a list of small changes in a fixed JSON format. If parts are left unconnected or the diagram is still empty, it asks once more. If the learner said "load balancer" and the model wrote "Nginx", the learner's word is used. A "Load Balancer 2" is turned into a second copy of the existing part. A cache, queue, CDN, worker or storage that the learner never mentioned is left out, and a database standby is read from the learner's own words. In the interview opening, the app says back the counts and waits for a yes.
3. `app/graph.py` checks each change and skips invalid ones, such as loops or missing parts.
4. The browser sends the diagram, traffic level and killed parts to `POST /api/attack`.
5. `app/simulate.py` works out load, failures and the success rate. It uses no AI and no credits.

After each reply, the browser asks `POST /api/speak` to say it aloud. `app/speech.py` checks the signature that came with the reply, so only lines this server wrote are spoken, then calls Bulbul. The voice language follows the script of the text.

The browser holds the diagram. The server keeps only the audio of recent interviewer lines, in memory, so repeats are free.

**Automatic attacks.** `POST /api/next-attack` runs every attack through the simulator (`app/attacks.py`). If the problem has an approved `interview.json`, it follows the owner's order: the most critical flow that breaks first, then the ranked attacks. Otherwise it picks the one that hurts most. It returns only the question. The browser shows the result after the learner answers. The browser keeps the answers. `POST /api/judge` runs the simulator again and asks Prism two yes/no questions: did the learner get the outcome right, and the cause? `app/judge.py` turns the two probabilities into feedback. `app/lessons.py` turns the result into one of the prewritten lessons. The next change the learner makes faces the same attack, and the browser shows the success rate before and after.

**Follow-up questions.** `content/<problem>/interview.json` holds the points an interviewer must cover, ranked and approved by the owner (`app/interview.py`). `POST /api/follow-up` gets everything said so far, because the server stores nothing. Prism answers one yes/no question for each thing a good answer says, and picks the sentence that shows it. Our code decides what is covered, and offers Sarvam 105B up to three gaps from the most critical priority. The model picks one and writes a short lead-in. `safe_lead()` drops a lead-in that judges the answer, or adds a term or number the learner didn't use. The approved question is never rewritten. If a model fails, the next approved question is asked and learners compare their answer with ours.

**Building step by step.** `/build` keeps the learner's decisions in the browser and sends them with each request. It also keeps the step they are on and the furthest step they reached, and the front page reads the same record. `app/practice.py` covers steps 1 to 3 and checks each sum. `app/practice_design.py` covers steps 4 to 7: it sizes a design for the learner's own numbers, and runs the design they entered through the simulator. `app/practice_run.py` covers steps 8 to 10, and works out which part of their design fills up first and a one-page recap. `static/diagram.js` draws the complete design at the end: beginners start with a simple view and experienced learners with a detailed one. Interview mode offers our own complete design beside the scorecard. `app/practice_retry.py` and `static/retry.js` change one requirement after step 10, and work out which components need more capacity from the learner's own design. None of these use AI or credits. Only speaking an answer calls Sarvam. Each part stays hidden until the owner approves it. `app/practice_feed.py` covers steps 6 and 7 for an app where one post reaches many feeds: the learner first chooses when feeds are filled, and the components, sizes and later questions follow. It is approved separately, so steps 4 and 5 stay live. `app/practice_feed_run.py` does the same for tracing a request and steps 8 to 10, and follows every earlier choice, such as the kind of database.

**Scorecard.** The browser keeps what the learner said and the design at each step, and sends them to `POST /api/score` when asked. `app/scorecard.py` works out every success rate again, then makes one Prism call: a 0 to 4 score and the best sentence for each skill. Prism returns only the sentence's number. Our code keeps scores on the scale, leaves out untested skills and limits the score while an attack still breaks the design. `static/coverage.js` lists the critical points and what the follow-up questions found, with no AI. Links open a guided step with `/build?problem=…&step=6`; steps the learner hasn't done get our choices.

## Simulator assumptions
- Each problem lists what users do (`actions` in `app/problems.py`). URL shortener: 35 links created and 3,472 opened a second, from its approved pack. Twitter app: 174 posts created and 3,472 feeds loaded a second, from its own pack. These are teaching assumptions.
- Each action is followed from the user to where the data is kept. With no path to a database or storage, it fails. The headline result is the action that does worst.
- One app server handles 2,000 requests a second and one database copy 5,000. Database copies share reads, but each stores every write. A standby answers no reads. Shards split both.
- A healthy cache answers 80% of reads and never helps writes. It isn't counted as a safe place to keep data. A CDN helps only when everyone gets the same answer.
- Killing a part removes one copy. Losing the only copy of a shard loses only that shard's data.
- Work behind a queue may be late, but if its only worker dies, it isn't done.
- Parts named like analytics, logging or photos are extras: users can do the main actions without them. A read service or write service is used only by its own actions. Everything assumed is returned in `notes` and shown on the page.
- Load balancers split traffic across healthy targets. Queues let slow workers catch up later.
- Not modelled: response time, delays between copies, failover, lost data, hot keys, and one post reaching many followers.

The numbers are simplified for teaching. They are at the top of `app/simulate.py`.

## Usage limits
`app/limits.py` counts usage before each Sarvam call and refuses it if a session or the day would go over. Costs come from Sarvam's price list. A recording is counted at the full 30 seconds first, then corrected to the length Saaras reports. When turns run out, `/api/say` uses the offline parser and says so.

## Languages
Our own lines are written in English and signed. The browser shows the English at once, then asks `POST /api/translate` for the learner's language and shows both. `app/languages.py` only translates lines this server wrote and keeps them in memory, so each is paid for once. Sarvam 105B is asked to reply in the chosen language; if it answers in English, the server translates the reply. Diagram labels stay in English.
