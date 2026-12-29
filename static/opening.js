// The first minutes of an interview: clarify, estimate, design, then how many of each.
// Requirements come before components. The prompts are in content/<problem>/interview.json.
const newStart = () => ({ at: 0, agreed: [], estimate: "" });
let start = newStart(); // agreed: the questions they asked, with our answers
let opening = null; // the prompt on screen
const scripts = {}; // each problem's prompts, once loaded

const script = () => scripts[problem?.id];
const opened = () => !script() || start.at >= script().opening.length;

async function loadOpening() {
  const id = problem.id;
  if (problem.followups && !scripts[id]) scripts[id] = await fetch(`/api/interview/${encodeURIComponent(id)}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (id !== problem.id) return;
  resume();
  const line = opening && questionLine;
  if (line) line.then((ready) => { if (line === questionLine && opening) setLine(ready); }); // ready for "Hear it again"; browsers block sound before a click
}

// Goes to the prompt they had reached, or to the design box when the opening is over.
function resume() {
  if (opened()) setStep("design");
  else setStep("open", script().opening[start.at]);
  showNotes();
}

function showNotes() {
  const early = Boolean(opening) && ["clarify", "estimate"].includes(opening.id);
  $("notes-card").hidden = !script();
  $("board").hidden = early && !graph.nodes.length;
  $("must").hidden = opening?.id === "clarify"; // saying what it must do is their first job
  const row = ({ question, answer }) => {
    const item = document.createElement("li");
    item.append(element("strong", "", question), ` ${answer}`);
    return item;
  };
  $("agreed").replaceChildren(...start.agreed.map(row));
  $("no-notes").hidden = start.agreed.length > 0 || Boolean(start.estimate);
  $("estimate-note").hidden = !start.estimate;
  $("estimate-note").textContent = start.estimate && `Your estimate: “${start.estimate}”`;
  const left = opening?.id === "clarify" ? script().clarify.filter((c) => !start.agreed.some((a) => a.question === c.question)) : [];
  $("ask-list").hidden = !left.length;
  $("ask-buttons").replaceChildren(...left.map((c) => {
    const button = element("button", "", c.question);
    button.type = "button";
    button.addEventListener("click", () => agree([c]));
    return button;
  }));
}

function agree(answers) {
  start.agreed = [...start.agreed, ...answers.filter((a) => !start.agreed.some((b) => b.question === a.question))];
  showNotes();
  setBusy(busy);
}

function nextPrompt(note = "") {
  start.at++;
  if (opening?.id === "design" && !graph.nodes.length) start.at++; // nothing to size yet
  $("text").value = "";
  resume();
  message(note || (!opened() ? "" : graph.nodes.length && said.length ? "Good. Press Ask me follow-up questions when you're ready." : "Describe your design here when you're ready."));
  if (opening) sayWhenReady(questionLine, () => questionLine);
  else attack(); // now the diagram may show its traffic
  if (innerWidth <= 900) $("say").scrollIntoView({ block: "start" });
}

// "2 load balancers, 3 app servers and 1 database", so a misheard design is easy to spot.
function summary() {
  const parts = graph.nodes.filter((n) => n.type !== "client").map((n) => `${n.label}: ${n.shards > 1 ? `${n.shards} shards, ${n.replicas} ${n.replicas > 1 ? "copies" : "copy"} each` : n.standby ? `1 primary and ${n.replicas - 1} standby` : n.replicas}`);
  return parts.join(". ") + ".";
}

// Attacks use this diagram, so the learner confirms the counts before moving on.
function heardDesign(prompt, before, { notice, skipped, reply }) {
  const changed = JSON.stringify(graph) !== before, extra = [notice, ...skipped].filter(Boolean).join(" ");
  if (!graph.nodes.length) return message(extra || reply || "I couldn't draw that. Name the components, and how they connect.");
  if (prompt.id === "design" && changed) return nextPrompt(extra);
  start.confirm = true;
  $("next-prompt").textContent = "Yes, that's my design";
  message(`${extra} ${changed ? "I understood this." : "I didn't hear a change, so your design stays the same."} ${summary()} Is that right? If not, tell me what to change.`.trim());
}

// Clarify and estimate change no diagram. Nothing is marked here; the words count later.
async function sendOpening() {
  const words = $("text").value.trim();
  if (!words) return;
  hush();
  if (opening.id === "estimate") {
    said.push(words);
    start.estimate = words;
    return nextPrompt("Thanks. Keep those numbers in mind.");
  }
  setBusy(true);
  message("Reading your questions…");
  try {
    const { answers, notice } = await post("/api/clarify", { problem: problem.id, text: words });
    said.push(words);
    $("text").value = "";
    agree(answers);
    message(notice || (answers.length ? "I've added my answers to the list. For anything else, make a sensible assumption and say it. Ask more, or move on."
      : "I didn't hear a question I have an answer for. Make a sensible assumption and say it, choose a question from the list, or move on."));
  } catch (error) { message(error.message, true); }
  setBusy(false);
}

$("next-prompt").addEventListener("click", () => { hush(); nextPrompt(); });
$("to-design").addEventListener("click", () => { hush(); start.at = script().opening.findIndex((o) => o.id === "design") - 1; nextPrompt(); });
