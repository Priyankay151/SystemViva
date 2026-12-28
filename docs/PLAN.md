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
- [ ] 8. Test with 3 to 5 people
- [ ] 9. Twitter feed pack. The simulator needs one post reaching many followers first
- [ ] 10. The agent workflow
