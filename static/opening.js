// The first minutes of an interview: clarify, estimate, design, then how many of each.
// Requirements come before components. The prompts are in content/<problem>/interview.json.
const newStart = () => ({ at: 0, agreed: [], estimate: "", read: [] });
let start = newStart(); // agreed: the questions they asked, with our answers; read: the prompts whose answer they opened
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
  start.confirm = false;
  if (opening?.id === "design" && !graph.nodes.length) start.at++; // nothing to size yet
  $("text").value = "";
  resume();
  message(note || (!opened() ? "" : graph.nodes.length && said.length ? "Good. Press Ask me follow-up questions when you're ready." : "Describe your design here when you're ready."));
  if (opening) sayWhenReady(questionLine, () => questionLine);
  else attack(); // now the diagram may show its traffic
  if (innerWidth <= 900) $("say").scrollIntoView({ block: "start" });
}

// "Yes" and "nothing to change" in the learner's words, in English or Hindi. Anything that names a part or a number is a change.
const AGREES = /^(yes|yeah|yep|yup|ok|okay|sure|correct|right|perfect|fine|done|haan?|ha|ji|sahi|theek|thik|हाँ|हां|जी|सही|ठीक)( |$)|\b(no|nothing|not?hing|don'?t|do not|without)\b.*\bchang(e|es|ed|ing)\b|\b(that'?s|that is|it'?s|it is|looks?|this is|all) (all |also )?(right|correct|good|fine|ok|okay|it|my design)\b|\b(same|as it is|keep it|leave it|kuch nahi|koi change nahi|koi badlav nahi|badalna nahi)\b|कुछ नहीं|बदलना नहीं|कोई बदलाव नहीं/;
const CHANGES = /\d|\b(but|except|wrong|incorrect|isn'?t|not (right|correct)|add|remove|more|one|two|three|four|five|six|do|teen|char|balancers?|servers?|databases?|db|cache|redis|queue|standby|replicas?|shards?|cdn|galat)\b|गलत|लेकिन|सर्वर|डेटाबेस|कैश/;
const plainWords = (words) => words.toLowerCase().replace(/[’`]/g, "'").replace(/[.,!?।"]/g, " ").replace(/\s+/g, " ").trim();
const agrees = (words) => { const said = plainWords(words); return said.length < 80 && AGREES.test(said) && !CHANGES.test(said); };
const refuses = (words) => /^(no|nope|nah|wrong|incorrect|not right|not correct|that'?s (wrong|not right|not correct)|nahi|nahin|galat|नहीं|गलत)$/.test(plainWords(words));

// Answers "Is that right?" without the model. Returns false if the words may describe a change.
function answeredDesign(words) {
  if (opening?.id !== "size" && !start.confirm || !graph.nodes.length) return false;
  if (agrees(words)) { hush(); nextPrompt(); return true; }
  if (!start.confirm || !refuses(words)) return false;
  hush();
  $("text").value = "";
  message("What should I change? For example: 3 app servers and 2 load balancers.");
  return true;
}

// Attacks use this diagram, so the learner confirms the counts before moving on.
function heardDesign(prompt, before, { notice, skipped, reply, heard, heard_signature: signature }) {
  const changed = JSON.stringify(graph) !== before, extra = [notice, ...skipped].filter(Boolean).join(" ");
  if (!graph.nodes.length) return message(extra || reply || "I couldn't draw that. Name the components, and how they connect.");
  if (prompt.id === "design" && changed) return nextPrompt(extra);
  if (start.confirm && !changed) return nextPrompt("I still didn't hear a change, so I'll use this design. You can change it at any time."); // never ask the same thing again and again
  start.confirm = true;
  $("next-prompt").classList.add("yes");
  $("next-prompt").textContent = "Yes, that's my design";
  message(extra);
  const line = document.createElement("span"), said = show(line, heard, signature);
  $("reply").replaceChildren(...(extra ? [element("span", "also", extra)] : []), line);
  sayWhenReady(said, () => said);
}

// Clarify and estimate change no diagram. Nothing is marked here; the words count later.
// "No more questions" in the learner's words ends the first step, like the button does. Every word must be one of these,
// so "Users post and read a feed, that's all" is still read as a requirement.
const ENDING = new Set(("no nope none nothing done next skip more other further any questions question else that's thats that is all it i i'm im am have don't dont do not from me my side for now "
  + "thank you thanks ok okay move on let's lets nahi nahin bas aur koi kuch sawal और कोई कुछ सवाल नहीं मेरे मेरा मेरी तरफ से हैं है बस").split(" "));
const ENDS = /(^| )(no|nope|none|nothing|done|next|skip|move on|(that's|thats|that is) (all|it)|(don't|dont|do not) have|nahi|nahin|bas|नहीं|बस)( |$)/;
const noMore = (words) => {
  const said = plainWords(words).replaceAll(",", " ").replace(/ +/g, " ");
  return !words.includes("?") && ENDS.test(said) && said.split(" ").every((word) => ENDING.has(word));
};

async function sendOpening() {
  const words = $("text").value.trim();
  if (!words) return;
  hush();
  if (opening.id === "clarify" && noMore(words)) return nextPrompt();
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
