# Build plan

Cutoff: 12 AM IST on Dec 30. See [PROJECT.md](PROJECT.md) for details.

**Dec 25: foundation**
- [x] Diagram, simulator, typed input, tests
- [x] Works with a real Sarvam key (Saaras in Chrome; Firefox still to confirm)
- [x] First public commit

**Dec 26: voice in, voice out**
- [x] Push-to-talk with a 28-second limit, Saaras with `keyterms`
- [x] Editable transcript
- [x] Bulbul interviewer voice, with cached audio (one real English call made; other languages still to check)
- Done when: a spoken sentence updates the diagram and the interviewer answers aloud

**Dec 27: the learning loop**
- [x] Two problems: URL shortener and Twitter app
- [x] Attack picker: answer first, then see the result
- [x] Lessons
- [x] Prism checks each answer: right outcome, right cause
- [x] Fix and retry the same attack, with before and after
- Done when: one problem can be finished from start to end

**Dec 28: score, languages, launch**
- [x] Prism scorecard with checked quotes
- [x] Usage limits
- [x] First walkthrough video ([docs/demo/walkthrough.mp4](demo/walkthrough.mp4))
- [x] Live link: https://systemviva.onrender.com
- [x] Language menu: English and ten Indian languages, still to be checked by native speakers
- Done when: a stranger can use the live link without help

**Dec 29: polish and submit**
- [ ] Tests with 3 to 5 people
- [ ] Final demo video, README, feedback form
- [ ] Final submission, well before midnight IST

**If time runs short, cut in this order:** extra languages, second problem, spoken lessons. Never cut: usage limits, the attack-lesson-fix loop, the demo video.

# Version 2

Built from [REQUIREMENTS.md](REQUIREMENTS.md), one item at a time, each shown working before the next.

- [x] 1. Fix the simulator: separate reads and writes, shards, copies, extras, queues, and a path to the data
- [x] 2. URL shortener pack: requirements, maths, designs
- [ ] 3. Full answer page and walkthrough
- [x] 4. Guided practice, following the ten-section template
  - [x] Welcome screen with three questions, a level and the path. The old screen is now Interview mode
  - [x] Need: functional requirements, non-functional requirements, numbers
  - [x] Data and API, then design and choices
  - [x] Failures, running it, security, recap
- [ ] 5. "How to" guide: one page for each goal and tool, with quizzes. Caching first
- [ ] 6. New judging, with "not sure"
- [ ] 7. Changed retry problem, and progress saved in the browser
  - [x] Saved progress: built, tested and approved by the owner. Going back keeps the furthest step, the front page shows the step for each problem, and clearing answers asks first
  - [ ] Changed retry problem. Changes approved by the owner: reads grow 10 times, or writes grow 10 times
    - [x] URL shortener: built, reviewed, tested and approved by the owner, in `app/practice_retry.py`
    - [ ] Twitter app
- [ ] 8. Test with 3 to 5 people
- [ ] 9. Twitter feed pack
  - [x] Interview mode and guided steps 1 to 5: written, reviewed, tested and approved by the owner
  - [x] Steps 6 and 7: built, reviewed, tested and approved by the owner. `app/practice_feed.py` sizes a queue, workers, cache and shards, the fan-out choice comes before the sizes, and a test checks that both modes judge the same design alike. Tracing a request through the design comes with steps 8 to 10
  - [x] The simulator models one post reaching many feeds: fan-out on write, on read, and large caches
  - [x] Interview mode: requirements, 18 follow-up points and 7 attacks, approved. Live check on 20 sample answers: 19 agree, and no weak answer was marked as covered
  - [x] Guided steps 8 to 10, with tracing a request: built, reviewed, tested and approved by the owner, in `app/practice_feed_run.py`
- [ ] 10. The agent workflow
- [ ] 11. Notification service
  - [x] Requirements and numbers: written, reviewed and approved by the owner
  - [x] Simulator, in `app/delivery.py`: urgent before campaigns, slow and failed providers, and a path to a provider for each channel. The problem is in `DRAFTS`, so learners can't see it yet
  - [ ] Interview mode: 19 follow-up points and 7 attacks, written, reviewed, tested and approved by the owner. Live check: 18 of 20 sample answers agree, no weak answer was marked as covered, and spoken-style designs are drawn with their providers. Nine lines were reworded after that check and wait for the owner's approval
  - [ ] Guided steps
- [ ] 12. Ticket booking
  - [x] Requirements and numbers: written, reviewed and approved by the owner

## Next: the owner's review of Dec 29

Rules are in [REQUIREMENTS.md](REQUIREMENTS.md), section 16. These come before items 3 and 5 to 10 above. Waiting for the owner's go-ahead.

- [x] A. Teaching rules written down, and the `problem-reviewer` agent drafted
- [x] A2. Test the reviewer on a copy with planted mistakes: found 10 of 10, and rejected 4 of 4 false findings
- [ ] B. Interview language: glossary and the ten URL shortener steps rewritten and reviewed, waiting for the owner. Definitions in Interview mode done. The caching guide still to do
- [x] B2. Teach links, not exact numbers: one tolerance in every step, what-if cases, no blocking
- [x] B3. [FEEDBACK.md](FEEDBACK.md): past mistakes as rules, read by the reviewer, with tests for every problem
- [x] C. A "where, why, how" header on every step, from the shared template
- [x] C2. Trace a create and a redirect through the learner's own design, at the end of step 6. Experienced learners also trace a disable
- [x] D. One estimation sheet instead of separate calculations: limits shown first, questions about what the numbers mean
- [ ] C3. Extra features in the numbers: click analytics should add writes and storage, and editing should bring up cached redirects
- [ ] E. The learner's diagram always visible, with an early failure to fix
- [ ] F. Fewer screens, "Say it in the interview", and "continue where you left off"
- [ ] G. Run the reviewer, fix what it finds, then test with 3 to 5 people

## Interview mode: the final test of the ten steps

Agreed with the owner on Dec 29. Learn it in the guided steps, prove it in Interview mode, then go back to what was weak. The owner approves what matters, AI runs the conversation, and our code keeps it fair. Up to 6 follow-ups. Guided steps are recommended first, not required.

- [x] I1. Ranked points and attacks for the URL shortener, in `interview.json`. Approved. The owner accepts that a disabled URL may work for a few seconds, until a cached copy expires, if the learner says so
- [x] I2. Follow-ups: Prism marks each point covered, vague or missed and points to the sentence that shows it, our code shortlists the most critical gaps, and Sarvam 105B picks one and adds a short lead-in to the approved question. Live test on 25 sample answers: 22 agreed, and no wrong answer was marked as covered. The three misses were too strict: a primary key wasn't heard as a fast lookup, an encrypted counter as unique, and several zones as another server. Approved
- [x] I3. A calmer screen, one thing at a time, that opens in interview order: clarify, estimate, design, then how many of each. Interview terms and rounded results. No component list before the requirements. Approved Dec 29, 2026. An optional timer is left for later
- [x] I4. Critical attacks first, then a scorecard that links to the guided steps. Approved Dec 29, 2026
