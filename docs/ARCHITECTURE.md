# Architecture

Voice comes first if used: the browser sends a recording to `POST /api/transcribe`, `app/speech.py` passes it to Saaras, and the learner can edit the text before sending it.

A photo of handwritten notes works the same way: the browser redraws it as a smaller JPEG, which drops hidden details such as location, and `POST /api/read-notes` passes it to Document AI (`app/notes.py`). The text goes into the design box for the learner to check. The button is hidden while an answer is due.

1. The browser sends the user's words and the current diagram to `POST /api/say`.
2. `app/interpreter.py` asks Sarvam 105B for a list of small changes in a fixed JSON format. If parts are left unconnected or the diagram is still empty, it asks once more. If the learner said "load balancer" and the model wrote "Nginx", the learner's word is used. A "Load Balancer 2" is turned into a second copy of the existing part.
3. `app/graph.py` checks each change and skips invalid ones, such as loops or missing parts.
4. The browser sends the diagram, traffic level and killed parts to `POST /api/attack`.
5. `app/simulate.py` works out load, failures and the success rate. It uses no AI and no credits.

After each reply, the browser asks `POST /api/speak` to say it aloud. `app/speech.py` checks the signature that came with the reply, so only lines this server wrote are spoken, then calls Bulbul. The voice language follows the script of the text.

The browser holds the diagram. The server keeps only the audio of recent interviewer lines, in memory, so repeats are free.

**Automatic attacks.** `POST /api/next-attack` runs every attack through the simulator and picks the one that hurts most (`app/attacks.py`). It returns only the question. The browser shows the result after the learner answers. The browser keeps the answers. `POST /api/judge` runs the simulator again and asks Prism two yes/no questions: did the learner get the outcome right, and the cause? `app/judge.py` turns the two probabilities into feedback. `app/lessons.py` turns the result into one of seven prewritten lessons. The next change the learner makes faces the same attack, and the browser shows the success rate before and after.

**Scorecard.** The browser keeps what the learner said and the design at each step, and sends them to `POST /api/score` when asked. `app/scorecard.py` works out every success rate again, then makes one Prism call: a 0 to 4 score and the best sentence for each skill. Prism returns only the sentence's number. Our code keeps scores on the scale, leaves out untested skills and limits the score while an attack still breaks the design.

## Simulator assumptions
- Normal traffic depends on the problem: 500 requests/s for the URL shortener, 1,500 for the Twitter app. One app server or database replica handles 1,000.
- A healthy cache answers 80% of reads.
- Killing a part removes one replica.
- Load balancers split traffic across healthy targets. Queues let slow workers catch up later.
- Database replicas simply add capacity. Real writes don't scale that way.

The numbers are simplified for teaching. They are at the top of `app/simulate.py`.

## Usage limits
`app/limits.py` counts usage before each Sarvam call and refuses it if a session or the day would go over. Costs come from Sarvam's price list. A recording is counted at the full 30 seconds first, then corrected to the length Saaras reports. When turns run out, `/api/say` uses the offline parser and says so.

## Languages
Our own lines are written in English and signed. The browser shows the English at once, then asks `POST /api/translate` for the learner's language and shows both. `app/languages.py` only translates lines this server wrote and keeps them in memory, so each is paid for once. Sarvam 105B is asked to reply in the chosen language; if it answers in English, the server translates the reply. Diagram labels stay in English.
