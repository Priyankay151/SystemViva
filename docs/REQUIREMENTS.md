# SystemViva: requirements, version 2

**Status: approved by the owner on Dec 28, 2026.** Being built in the order in section 12. [PROJECT.md](PROJECT.md) describes the app as it is today.

Sources: the owner's handwritten notes and prep templates, and six research reports kept on the owner's computer, because they include notes from sites we may not reuse.

## 1. Goal

Help people prepare for system design (HLD) by really understanding it, not memorising it. Steps and questions must be clear. **Teaching something wrong is the worst thing the app can do.**

**Learners:** beginners, experienced engineers, and people preparing for interviews.

## 2. Principles

1. **Correct before complete.** One excellent problem beats two weak ones.
2. **Every fact has a source.** Every number is marked as sourced, calculated or assumed.
3. **More than one design can be right.** Judge the reasons and numbers, not the boxes. We show "one good design", never "the answer".
4. **Never guess a verdict.** The app can say "not sure" or "not tested".
5. **No false precision.** No FAANG score weights and no hiring predictions.
6. **Nothing is published without the owner's approval.**

## 3. What a learner can do

A welcome screen asks three questions: why they came, how much they have done, and which problem. It suggests a level, which they can change. They choose where to start, and nothing is locked:

| Path | What happens |
|---|---|
| **Learn** | Read a concept at Basic, Detailed or Deep level, then take a short quiz |
| **Watch** | See a worked walkthrough of the problem, one step at a time |
| **Practise** | Solve the problem step by step, with hints |
| **Interview** | Explain the design freely by voice or text and defend it |
| **See the full answer** | Open the requirements, maths, design, alternatives and model answers at any time |

Opening the answer has no penalty. That attempt is marked "with help", and a slightly changed problem is offered later.

Beginners are guided to Watch first, and experienced learners to try first. Anyone can choose differently.

## 4. The template for any HLD problem

Ten sections, in this order. They sit inside the five steps, so a beginner has only five names to remember.

| Step | Section | The learner produces |
|---|---|---|
| **Need** | 1. Functional requirements | What users can do, what is left out, and questions to ask first |
| | 2. Non-functional requirements | A target for each goal below that matters here |
| | 3. Numbers | Traffic and storage, with the working. Each number must decide something |
| **Data** | 4. Data model | What is stored, and how it is looked up |
| | 5. API calls | One call for each action, with its errors |
| **Draw** | 6. High-level design | The simplest design that works, each action traced through it, and the maths behind every count |
| | 7. Choices | The main choices, such as the database, with options compared against the requirements |
| **Stress** | 8. Failures and growth | What breaks first, the fix, what the fix costs, and what to do when it grows |
| **Judge** | 9. Running it | What to watch, how to release safely, how to recover data, and the cost |
| | 10. Security and constraints | What could be misused, how to protect it, and the limits we work within |
| | Recap | The main choice, what it gives up, one weakness, and what comes next |

**The seven goals in section 2**

| Goal | Plain question |
|---|---|
| Scalability | What happens when there is much more of everything? |
| Performance | How much work must it do each second? |
| Latency | How long does one person wait? |
| Availability | How often may it be down? |
| Reliability | Does it keep working correctly when a part breaks? |
| Durability | Can saved data ever be lost? |
| Consistency | How soon must everyone see a change? |

Each goal needs a target, a reason, and what it decides in the design.

**How deep each level goes**

| Section | Beginner | Experienced, or preparing for interviews |
|---|---|---|
| 1. Functional | All of it | All of it |
| 2. Non-functional | The 3 goals that matter most | All seven, with measurable targets |
| 3. Numbers | One sheet: traffic and storage, and what they tell you | The same, plus every other number that decides something |
| 4 and 5. Data and API | Main data, one call for each action | Errors, retries, and how data is split |
| 6. Design | Draw it, and trace the main write and the main read | Trace every action, and explain every count |
| 7. Choices | One choice | At least three, with options compared |
| 8. Failures | One failure and its fix | Several, and what each fix doesn't solve |
| 9. Running it | "How would you know it broke?" | Signals, release, recovery and cost |
| 10. Security | One misuse and its protection | Several, and each constraint |

- **When building step by step,** beginners choose from options and get hints, and experienced learners answer in their own words first. The answer is always available. Learners may use their own numbers, and our code redoes the maths for them. Each decision stays on screen and is used in later steps.
- **Security and constraints come last, but we ask about them first.** One opening question is "Are there limits we must work within?", because a late surprise can rule out a whole design. Section 10 checks that the design respects them.
- Decide what data is needed in section 4. Choose the database in section 7, once the data flow is visible.
- Never mark someone down for using another order, or for skipping a goal that doesn't matter for the problem, if they say why.
- Code refuses a pack that leaves out a section or a goal.

**Deep level adds**, from the owner's templates: a second deep dive, data migration, and laws about where data is kept.

**Where this comes from:** the owner's templates, and the topics in the architecture guides from Google Cloud and Microsoft Azure (reliability, security, cost, performance and operations), Google's book on running services, and OWASP's security guides. The order, the seven goals and the levels are our judgement.

## 5. What every problem must contain

A "problem pack": one folder of data files.

1. All ten sections of the template, checked by code
2. Requirements, out-of-scope items and clarifying questions
3. Assumptions and calculations, with every step shown
4. Data, access patterns and APIs
5. One reference design, at least two valid alternatives, and known-bad designs for testing
6. A reason for every part, and a trace of each user action
7. Failures: what really happens, the fix, and what the fix costs
8. Concepts needed, in learning order
9. Questions for each level, with model answers, accepted alternatives and common wrong answers
10. A clear checklist for judging answers
11. A walkthrough
12. A changed version for the later retry
13. Sources, and an approval record

**Categories:** each problem has one main shape (lookup, feed, realtime, transaction, media, search, pipeline, platform), plus tags for its traffic and concepts. Concept tags stay hidden until after an attempt, because they give away the design.

## 6. Concepts

**One template, and a concept map for each problem.** We don't make a separate template for every problem. All problems use the same ten sections. Each problem then has a short map that says:

- **Focus:** the three goals a beginner looks at first
- **Needed now:** the concepts its design really uses
- **Needed later:** what would trigger them, with a number when we can work one out
- **Tempting, but not needed:** at most four, with the reason

Concepts that never come up in a problem aren't shown there. Code compares the map with the design, so a cache can't be listed as needed unless the design has one, and the other way round. The full list of concepts is in `content/guide/topics.json`. The map stays hidden until after an attempt, because it gives away the design.

**"How to" pages.** One page for each goal and tool, used by every problem. Each page goes from basic to deep: what it is, signs you need it, what to try first, when to leave it out, the maths, the options with what each costs, which one suits which type of problem, what goes wrong, how to prove it works, and common mistakes.

Each page has a common misunderstanding with its correction, and a short quiz: three-option questions, then one "explain it in your own words". Every answer is explained. Reviews are suggested after about 2, 7 and 21 days.

**Order:** caching first, to agree the format. Then speed and growth, then not breaking or losing data, then the rest.

## 7. Judging

- Small yes/no checks, each backed by the learner's own words. Our code, not the model, sets the level.
- Each check is essential, conditional or optional. Example: "says how a stale cache is handled" applies only if there is a cache.
- Results are "shown", "missing", "not tested" or "not sure". When unsure, ask one follow-up question instead of saying "wrong".
- Do not mark down a missing cache, queue or shard if the learner's numbers do not need it. Do ask about a part that has no reason.
- Feedback says what was right, what was missing, why, and what to try next.
- Before relying on it, compare it with answers scored by people, in English, Hinglish and Hindi.

## 8. The simulator must be fixed first

These results were reproduced in today's app:

| Design | Today | Should be |
|---|---|---|
| No database | 100% | Fails: nowhere to save the data |
| Two shards | Each gets all the traffic | Traffic is split between them |
| A second database copy | Speeds up everything | Helps suitable reads, not writes |
| The only write service dies | 100% | Creating fails, reading works |
| Analytics dies | 0% | Main actions still work |
| The only queue worker dies | 100% | Accepted, but the work is not finished |

**Needed:**
- Separate user actions, such as "create link" and "open link", each with its own traffic
- Required, optional and background connections
- Primary databases, read copies and shards as different things
- For the Twitter feed: one post reaching many followers
- A clear list of what is not modelled, such as response time

Until this is done, the app must not mark a learner wrong on sharding, copies, queues, or reads and writes.

## 9. The agent workflow

It prepares problems before learners arrive, never during an interview. The owner starts the scout, picks a problem, and the rest runs one step after another.

| Step | Who | Result |
|---|---|---|
| 1. Trend scout | Agent with web search | New problems and changes in interview format, with links, dates and how sure it is |
| 2. Choose | **Owner** | One problem |
| 3. Research | Several agents in parallel: requirements and numbers, real company designs, known solutions, failures and mistakes | Saved sources and notes |
| 4. Requirements | Designer agent, then **owner approves** | Requirements and assumptions |
| 5. Design | Designer agent, with maths and simulator runs done by our code, then **owner approves** | One good design, two alternatives, known-bad designs |
| 6. Compare | Comparer agent | How our design and template compare with 3 to 5 good solutions |
| 7. Teach | Teacher agent | Lessons, questions, model answers, checks, walkthrough |
| 8. Check | Checker agent, on a different model | Mistakes, and claims with no source |
| 9. Try it | 2 or 3 people, without the answers | What confused them |
| 10. Final review | **Owner approves**, ideally with a backend engineer | Published pack |

**The harness** is our own plain Python. It starts the agents in order, passes files between them, runs the checks, stops at limits, waits for the owner, and sends feedback to the right step.

- **Files, not chat.** Each agent reads approved files and writes a new one, so a failed step can run again alone.
- **Fixes restart from the step at fault,** and every later step runs again.
- **Automatic checks can send work back twice.** Then it stops and asks the owner. The owner can ask for any number of fixes.
- **Agents cannot approve, publish or change sources.** Web text is treated as data, never as instructions.
- **Any change to an approved pack needs approval again.**

**Scoring our template.** The comparer lists the important points in other good solutions and marks each one: covered, missed, different but valid, or wrong in theirs. The result is a count and the list, such as "covered 18 of 20". A point missed in several problems means the template needs changing. We never score how closely we match, because popular solutions can be wrong too.

**Tools.** Try Sarvam Managed Agents first, because its documentation lists web search, sub-agents, schedules and approvals. Its tool prices are unknown, so run one small test before relying on it. RAG and fine-tuning are not needed now.

**How we get there**
1. Fix the simulator.
2. Make the URL shortener pack mostly by hand. It becomes the example of "good".
3. Build the comparer and checker, and test them on a copy with planted mistakes.
4. Try the researchers on Twitter, and compare them with the research we already have.
5. Run everything on a new problem, such as a rate limiter.
6. Turn on the monthly scout.

## 10. Adding new problems

The scout may read company blogs, papers, official documentation, openly licensed guides and links people send us. It must not collect from LeetCode or Reddit automatically: the terms we read forbid it. The owner can still read those and give the scout a name.

If a problem needs something the simulator cannot test, the workflow must say so.

A problem qualifies when it:
- is a general problem, written in our own words, with nothing confidential
- teaches something the list does not
- has at least two reasonable designs
- has at least two primary sources
- can be tested fairly in the simulator

**Company names:** "Common practice problem" by default, or "Reported by candidates" with the count and date. Never "a Google question".

## 11. Content rules

- Write our own words and diagrams. Link to sources.
- Credit CC BY sources. Do not adapt "no derivatives" sources, such as ByteByteGo's `system-design-101`.
- Do not use Hello Interview as research material: its terms forbid using the site to prepare a similar product.
- Say what year a real-world fact is from, and never present a teaching design as what a company does today.

## 12. Build order

Each item is shown working and approved before the next one starts.

1. Fix the simulator, with the cases in section 8 as tests
2. URL shortener pack: requirements, maths, designs
3. Full answer page and walkthrough
4. The welcome screen, then guided practice, following the ten-section template
5. "How to" pages with quizzes, caching first
6. New judging, with "not sure"
7. Changed retry problem and progress saved in the browser
8. Test with 3 to 5 people, then fix what confused them
9. Twitter feed pack
10. The agent workflow (section 9), then add problems two or three at a time

**Not now:** accounts, more than two problems, automatic publishing, company-specific tracks.

## 13. How we will know it works

- No known factual error in an approved pack
- Valid alternative designs are not marked wrong
- Testers can solve a changed problem without help some days later
- Testers can say what each question was asking

A test with 3 to 5 people can find confusion. It cannot prove that the app works.

## 14. Still uncertain

- No study was found that tests these teaching methods on system design. They come from other subjects.
- The step order, review days and three levels are our judgement.
- The accuracy of Prism on real learner answers, especially in Hindi and Hinglish, is not known.
- How much one database can handle depends on the setup. Load-test before stating a figure.

## 15. Decisions for the owner

| # | Question | Suggested |
|---|---|---|
| 1 | Use the five-step template, now with ten sections inside it? | Yes |
| 2 | Fix the simulator first? | Yes |
| 3 | Finish the URL shortener before Twitter? | Yes |
| 4 | Who is the second technical reviewer? | A working backend engineer |
| 5 | May a non-Sarvam model look for mistakes while preparing content? | Yes, offline only |
| 6 | Save progress only in the learner's browser at first? | Yes |

## 16. Teaching rules from the owner's review

**Status: from the owner's feedback on Dec 29, 2026. The rules are the owner's. The details marked "proposed" wait for approval.** These apply to every problem. Where they differ from an earlier section, these win.

**1. Every step answers three questions first**

| Question | What the screen says |
|---|---|
| Where are we? | The stage, the step, and which earlier decision it uses |
| Why is it needed? | What it decides, and what goes wrong without it |
| How do we do it? | A short method that works on any problem |

The text lives in `content/template.json`, once for each of the ten steps. It is open on the first screen of a step and one click away on the others.

**2. Use interview language**
- The reader is an engineer. Use the standard term: throughput, QPS, p99 latency, replica, failover, idempotency.
- Keep the sentences around the terms short and clear. Clear English is good. Replacing a term with an everyday phrase is not.
- Beginners see a short definition the first time a term appears. Experienced learners can open one if they want it.
- Use one name for one thing, everywhere.
- Main decisions include "Say it in the interview": the decision, the reason and the trade-off.

**3. Put the maths in one place**
- One estimation sheet for each problem: a few inputs, then QPS and storage together. No separate screens for per day, per second and per year.
- Our code does the arithmetic. The learner chooses the inputs and says what the result means.
- Round the numbers. Each result names the decision it drives. Leave out an estimate that changes nothing.
- The full working is one click away, so every number can still be checked. Per-day and per-year totals appear only there.
- Every result shows the decision it drives, such as peak read QPS → app servers and cache, or total storage → sharding.
- Ask "What does this number tell you?", not "What is this times that?"
- Each problem names the one or two figures that matter most, and says which common estimates it can skip and why.

**4. Teach how things are linked, not exact numbers**
- The numbers are guesses, so they only need to be in the right range. Never fail or block a learner over a small difference.
- Say what happens and why: which component is the bottleneck, what fails, and what each fix costs.
- Show what changes what. More reads affect the app servers and database. More data affects only storage. A higher availability target needs redundancy, not capacity.
- Don't show precision we don't have, such as "99.989%".

**5. Keep people going (proposed)**
- The learner's diagram is visible from the start and grows with each decision.
- Something can be broken and fixed early, not only near the end.
- No screen that only repeats. No long reading without a decision to make.
- No streaks, points or leaderboards for now.

**6. Check it every time**
- The `problem-reviewer` agent (`.claude/agents/problem-reviewer.md`) reviews every new or changed problem against these rules before the owner sees it.
- Past mistakes are kept in [FEEDBACK.md](FEEDBACK.md) as rules for every problem. The agent reads it before each review, and new feedback is added to it.
- Code checks what it can first, such as sums, missing parts and banned phrases. The agent handles what needs judgement.
- It runs three separate jobs, each starting fresh: correct, language and flow. A fourth run tries to disprove what they found.
- It can answer "not sure", which goes to the owner. It cannot approve, and it does not write the fixes.
- Before we rely on it, test it on a copy with planted mistakes and some correct text that looks suspicious. Record what it missed and its false alarms. Test again after changing its instructions or model.
- It does not replace testing with real learners, or a review by a working backend engineer.
