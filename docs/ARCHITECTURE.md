# Architecture

Voice comes first if used: the browser sends a recording to `POST /api/transcribe`, `app/speech.py` passes it to Saaras, and the learner can edit the text before sending it.

1. The browser sends the user's words and the current diagram to `POST /api/say`.
2. `app/interpreter.py` asks Sarvam 105B for a list of small changes in a fixed JSON format. If parts are left unconnected or the diagram is still empty, it asks once more.
3. `app/graph.py` checks each change and skips invalid ones, such as loops or missing parts.
4. The browser sends the diagram, traffic level and killed parts to `POST /api/attack`.
5. `app/simulate.py` works out load, failures and the success rate. It uses no AI and no credits.

The server stores nothing: the browser holds the diagram.

## Simulator assumptions
- Normal traffic is 500 requests/s. One app server or database replica handles 1,000.
- A healthy cache answers 80% of reads.
- Killing a part removes one replica.
- Load balancers split traffic across healthy targets. Queues let slow workers catch up later.
- Database replicas simply add capacity. Real writes don't scale that way.

The numbers are simplified for teaching. They are at the top of `app/simulate.py`.
