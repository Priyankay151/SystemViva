# Feedback log

What the owner or a review found wrong, written as a rule for **every** problem. The `problem-reviewer` agent reads this before each review. Whoever writes a problem reads it first.

**When new feedback arrives:** add or sharpen a row in the same piece of work. Write the general rule, not only the case. If code can check it, add a test for every problem. If it needs judgement, make sure one of the agent's checks covers it.

| # | What went wrong | Rule for every problem | Checked by |
|---|---|---|---|
| 1 | Steps didn't say where they fit, why they matter or how to do them | Each step gives its stage, the earlier decision it uses, its reason and a method. The text is in `content/template.json`, so it must be true for every problem | `test_every_problem.py`, agent: flow 1 to 3 |
| 2 | Technical terms were replaced with everyday phrases | Use the interview term, with a short definition for beginners | `test_language.py`, agent: language |
| 3 | Too much maths, over many screens | One estimation sheet. Each number drives a decision | `test_every_problem.py`, agent: flow 4 |
| 4 | A design failed for 99.989% against 99.99% | Never fail or block over a small difference in a guess. Don't show a figure that rests on a made-up input | `test_every_problem.py`, agent: flow 8 |
| 5 | Server counts looked like magic | Say how each count follows: peak ÷ capacity, then spares. State any rule of thumb as ours | Agent: correct 3 and 4 |
| 6 | The lesson was about numbers, not links | Show what changes when one thing changes, and what stays the same | Agent: flow 8 |
| 7 | One step called a design fine, and a later one called it overloaded | Every step uses the same limits and the same tolerance | `test_every_problem.py`, agent: correct 8 |
| 8 | A design with no standby was told that it fails over to one | Text about a component appears only if the learner's design has it | `test_every_problem.py`, agent: correct 8 |
| 9 | A fixed explanation sat above results that denied it | Build an explanation from the result, or make it true for every allowed input | `test_every_problem.py`, agent: correct 8 |
| 10 | Going from 1 to 1.1 million a day flipped the database choice | Close to a limit, say "right around the limit, plan for it" | `test_every_problem.py`, agent: flow 8 |
| 11 | A near tie was marked wrong | If two answers are close with rough numbers, say so | Agent: correct 5 |
| 12 | "Traffic grows" quietly kept another input fixed | Say what is held the same when one thing changes | Agent: correct 3 |
| 13 | A rewrite dropped a condition, and a true sentence became false | After rewording, compare the meaning with the old text | Agent: correct 2 |
| 14 | A fix was named without its cost or its limit | Say what the fix costs, and what it doesn't fix | Agent: correct 6 |
| 15 | The label we kept said something else than the option chosen | The kept label means the same as the option | Agent: language 5 |
| 16 | The learner did multiplication that a calculator could do | Our code does the arithmetic. Ask what a number tells you, and offer an answer that mixes up two numbers, such as QPS and storage | Agent: flow 4 |
| 17 | We asked what a number means, but showed the limit only after the answer | Show the limit or fact a question depends on before the learner answers | `practice.py` requires it, agent: flow 2 |
| 18 | Help text described our number after the learner changed it | Text beside an input follows the learner's value, or says that it is about ours | Agent: correct 8 |
| 19 | Close to a limit, one place said "it fits" and another said "plan to shard" | A close result stays "close" everywhere it appears, including in what we keep | `test_every_problem.py`, agent: correct 8 |
| 20 | A general method was true for one component and wrong for another. A "this step uses…" line named a link that didn't exist | Check each general sentence against every component, and against what the app really does with the learner's choices | Agent: correct 2 and 8 |
| 21 | "Not yet" was said about a component that the request never reaches, and a later screen ignored an earlier choice (the shard key) | A wrong choice gets the real reason. Every decision that a sentence depends on must reach the code that writes it | `test_every_problem.py`, agent: correct 8 |
| 22 | Interview follow-ups and attacks had no order of importance | Ask about what is critical for this problem first. The owner approves the ranked list in `interview.json`. AI may word a question, but never decides what matters or what is correct | `test_interview.py`, agent: correct 9 |
| 23 | The interview accepted answers that an approved step calls a poor fit, and hints assumed a standby that the learner may not have | What Interview mode accepts must agree with the steps. If an answer depends on a requirement, the question states that requirement. Hints fit any design | `test_interview.py`, agent: correct 9 |
| 24 | Interview mode opened with "Describe your design" and a list of components and server counts | Follow interview order: requirements and questions, estimates, design, then how many of each. Never ask for, or show as an example, components before requirements | `test_interview.py`, agent: flow 9 |
| 25 | A definition answered the question it was shown with, and a common word ("misses") showed the wrong definition | While a follow-up or attack question waits, its definitions stay closed, hints included, and open once it is answered. An alias must mean only that term | `test_language.py`, agent: language 2 |
| 26 | An attack failed a component that changed nothing, because the design was already failing. A shortcut filled in answers for screens the learner never sees | Ask about a failure only if it does the damage. Fill in only decisions that this level makes, one step at a time, and say so | `test_attacks.py`, agent: correct 6 |
| 27 | "Is that right?" kept coming back when the learner said there was nothing to change. Only a button moved on | Every question can be answered in words, typed or spoken, as well as with a button. The same question is never repeated for the same answer: say what we will use, and move on. An ending such as "that's all" counts only when nothing else was said, so a learner's words are never lost | browser check, agent: flow 9 |
| 28 | The interviewer asked the same question twice in a row, because the AI copied it into its lead-in | AI wording never repeats or rewords our question. If a lead-in adds nothing, show only the approved question | `test_followups.py` |
| 29 | Twitter's photo storage was given all the traffic, background workers got the reads, and overloaded workers counted as fine | Before writing a problem, run its usual good designs, and common variants, through the simulator. A good design must hold, and each weak one must fail for its real reason | `test_simulate.py`, `test_interview.py`, agent: correct 6 |
| 30 | A follow-up, a hint or the list of limits assumed one approach (prepared feeds, workers) | If a problem has more than one good approach, every question and hint fits each of them, and none names the approach first | Agent: flow 9 |
| 31 | Good spoken answers were marked as partly covered, because a criterion was a list of options or said "this work" | Write what a good answer says as one plain statement that makes sense without the question. Before approval, try good, thin and weak sample answers on the real model | `python -m app.followups try`, agent: correct 9 |
| 32 | More followers flipped the recommended method, because one estimate grew with them and the other was held fixed | If two inputs move together in real life, never let a verdict depend on changing only one. Say what the estimate holds fixed | `test_practice_feed.py`, agent: correct 1 and 5 |
| 33 | The facts shown pointed to one answer, and the verdict used a fact that was not shown | The verdict follows from the facts on the screen and the learner's own earlier choices, such as a target. If a choice matters, send it to the step that needs it | `test_practice_feed.py`, agent: flow 2 |
| 34 | The cache got one lookup where the database got 20 queries, so it seemed to absorb any growth for free | Count the same work in the same way for every component, in the steps and in the simulator | `test_simulate.py`, `test_practice_feed.py`, agent: correct 1 |
