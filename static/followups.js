// Follow-up questions, asked before the attacks. The server decides what to ask; see app/followups.py.
const newTalk = () => ({ said: [], asked: [], covered: [], marks: {}, helped: {}, next: null, over: false });
let talk = newTalk(); // answers: { text, about }, and the ids of points already asked or covered
let following = null; // the question waiting for an answer
const STATUS = { covered: "You covered this.", vague: "I heard part of this.", missed: "I didn't hear this yet.", unchecked: "Compare your answer with ours." };

const level = () => { try { return JSON.parse(localStorage.getItem("path"))?.level === "experienced" ? "experienced" : "beginner"; } catch { return "beginner"; } };
const everythingSaid = () => [...said.map((text) => ({ text })), ...talk.said].slice(-20);

function showTalkButton() {
  $("follow").hidden = !problem?.followups;
  $("follow").disabled = busy || Boolean(pending || fixing || following || opening) || !said.length || talk.over;
  $("follow").textContent = talk.next && !following ? "Continue the questions" : "Ask me follow-up questions";
}

function setHelp(shown = 0) {
  if (opening && shown > 2 && !start.read.includes(opening.name)) start.read.push(opening.name);
  if (following) talk.helped[following.id] = Math.max(talk.helped[following.id] ?? 0, shown);
  const now = following ?? opening, { hint, bigger_hint: bigger, answer } = now ?? {};
  $("help").hidden = $("number").hidden = !now;
  $("next-step").hidden = Boolean(now || pending); // one thing at a time
  $("number").textContent = following ? `Question ${following.number} of ${following.rounds}` : opening?.name ?? "";
  $("stop").hidden = !following;
  $("hints").replaceChildren(...[["Hint", hint], ["Bigger hint", bigger], ["Our answer", answer]].slice(0, shown).map(([title, text]) => {
    const line = element("p", "");
    line.append(element("strong", "", `${title}: `), text);
    return line;
  }));
  $("more-help").textContent = ["Give me a hint", "Bigger hint", "Show our answer"][shown] ?? "";
  $("more-help").hidden = shown > 2;
  $("move-on").hidden = shown < 3 || !following; // once they have read our answer, they needn't type it back
  $("more-help").onclick = () => setHelp(shown + 1);
}

// What a good answer says, with what the learner said ticked. Shown only after they answered.
function showHeard(mark, asked) {
  $("heard").hidden = !mark;
  if (!mark) return;
  const checked = mark.status !== "unchecked", list = document.createElement("ul");
  list.append(...mark.needs.map((n) => element("li", checked ? (n.said ? "yes" : "no") : "", checked ? `${n.said ? "You said it" : "I didn't hear"}: ${n.text}` : n.text)));
  const ours = document.createElement("details");
  ours.append(element("summary", "", "Our answer"), element("p", "", asked.answer));
  $("heard").className = mark.status;
  $("heard").replaceChildren(element("h3", "", `${mark.name}: ${STATUS[mark.status]}`),
    ...(mark.quote ? [element("blockquote", "", `You said: “${mark.quote}”`)] : []), ...(checked ? [] : [element("p", "", "A good answer says:")]), list,
    ...(mark.status === "vague" || mark.status === "missed" ? [element("p", "hint", "This check is done by AI and can miss things. If you did say it, trust your answer.")] : []), ours);
}

function askNext(next, rounds) {
  if (next) next.rounds = rounds;
  following = talk.next = next;
  if (!next) {
    talk.over = true;
    setStep("design");
    message("Those are all my questions. Next, let's see how your design copes when something fails.");
    return;
  }
  $("text").value = "";
  setStep("follow", next);
  sayWhenReady(questionLine, () => questionLine);
}

async function requestNext(extra = {}) {
  return post("/api/follow-up", { problem: problem.id, level: level(), said: everythingSaid(), asked: talk.asked, covered: talk.covered, ...extra });
}

function remember(marks) {
  for (const m of marks) if (talk.marks[m.id] !== "covered") talk.marks[m.id] = m.status;
  talk.covered = [...new Set([...talk.covered, ...marks.filter((m) => m.status === "covered").map((m) => m.id)])];
}

async function startTalk() {
  if (talk.next) { clearFeedback(); return askNext(talk.next, talk.next.rounds); }
  setBusy(true);
  hush();
  clearFeedback();
  message("Reading what you said so far…");
  try {
    const { marks, next, rounds, notice } = await requestNext();
    remember(marks);
    message(notice);
    askNext(next, rounds);
  } catch (error) { message(error.message, true); }
  setBusy(false);
  if (following) $("text").focus();
}

// `skipped`: they read our answer instead of giving one.
async function sendFollowUp(skipped = false) {
  const asked = following, words = $("text").value.trim(), before = { said: talk.said, asked: talk.asked };
  if (!skipped && !words) return;
  setBusy(true);
  hush();
  message("Reading your answer…");
  if (!skipped) talk.said = [...talk.said, { text: words, about: asked.id }];
  talk.asked = [...talk.asked, asked.id];
  try {
    const { marks, next, rounds, notice } = await requestNext();
    remember(marks);
    showHeard(skipped ? null : marks.find((m) => m.id === asked.id), asked);
    message(notice);
    askNext(next, rounds);
    $(skipped ? "question" : "heard").scrollIntoView({ block: "nearest" });
  } catch (error) { // keep the answer, so it can be sent again
    Object.assign(talk, before);
    message(error.message, true);
  }
  setBusy(false);
}

async function dispute() {
  const asked = following;
  setBusy(true);
  hush();
  message("Checking what you said again…");
  try {
    const { marks, next, rounds } = await requestNext({ disputed: asked.id });
    if (marks[0].status === "covered") {
      remember(marks);
      showHeard(marks[0], asked);
      message("You're right, you did cover this.");
      askNext(next, rounds);
    } else message(marks[0].status === "vague" ? "I found part of it, but not all. Say the rest in a sentence or two." : "I couldn't find it in what you said. Say it again in a sentence or two.");
  } catch (error) { message(error.message, true); }
  setBusy(false);
}

function stopTalk() {
  following = null; // talk.next stays, so they can continue later
  hush();
  setStep("design");
  message("You can continue the questions at any time.");
}

$("follow").addEventListener("click", startTalk);
$("move-on").addEventListener("click", () => sendFollowUp(true));
$("dispute").addEventListener("click", dispute);
$("stop").addEventListener("click", stopTalk);
