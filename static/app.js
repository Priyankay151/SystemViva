const $ = (id) => document.getElementById(id);
let graph = { nodes: [], edges: [] };
let killed = new Set();
let latest = 0;
let problems = [];
let problem = null;
const saved = {}; // each problem keeps its own diagram and answers while the page is open
let pending = null; // the attack waiting for an answer
let fixing = null; // the attack the learner's next change has to survive
let faced = []; // attacks already answered: { id, question, traffic, killed, graph, answer, before, verdict, fixes: [{ said, graph, after }] }
let said = []; // designs described outside an attack
let busy = false;
let checking = 0; // goes up whenever an answer check is out of date
const STEPS = { // what the text box is for: label, hint, button
  design: ["Your design", $("text").placeholder, "Update diagram"],
  open: ["Your answer", "", "Send"],
  answer: ["Your answer", "What do users see, and why?", "See what happens"],
  follow: ["Your answer", "Answer in your own words, and say why", "Send answer"],
  fix: ["Your fix", "What would you change so this no longer fails?", "Fix and retry"],
};
const FIX_IT = "Now fix it. Change your design, and it will face the same attack again.";
const HOLDS = 0.99; // the same share of requests as in attacks.py
const MAX_SECONDS = 28; // Saaras accepts at most 30 seconds per request
const SILENT = 0.002; // peak level below which a recording holds nothing worth sending
let recorder = null;
let voiceReady = false;
let online = false; // a Sarvam key is set
const voice = new Audio();
let lastLine = null; // the reply that "Hear it again" repeats
let speaking = 0; // goes up whenever speech should stop, so late audio is dropped

async function post(path, body, type = "application/json") {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": type }, body: body instanceof Blob ? body : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Try again."),
    { status: response.status });
  return data;
}

function message(text, isError = false) {
  $("reply").textContent = text;
  $("reply").className = isError ? "error" : "";
}

// Only one thing at a time: recording, transcribing or updating the diagram.
function setBusy(value) {
  busy = value;
  $("send").disabled = $("clear").disabled = $("problem").disabled = busy;
  $("speak").disabled = busy || !voiceReady;
  $("photo").disabled = busy;
  $("photo-box").hidden = !online || Boolean(pending || following || ["clarify", "estimate"].includes(opening?.id)); // answers have to be the learner's own words
  $("challenge").disabled = busy || Boolean(pending || following || opening) || !graph.nodes.length;
  $("finish").disabled = busy || Boolean(pending || following || opening) || !faced.length;
  for (const id of ["more-help", "move-on", "dispute", "stop", "next-prompt", "to-design"]) $(id).disabled = busy;
  for (const button of $("ask-buttons").children) button.disabled = busy;
  $("dispute").hidden = !online || !following; // checking again needs Prism
  showTalkButton();
  // Trying things out would give away the answer.
  $("traffic").disabled = $("reset").disabled = Boolean(pending);
}

const language = () => $("language").value || "en-IN";
const translations = new Map(); // so switching back and forth asks the server only once

function translated(text, signature) {
  const key = `${language()} ${text}`;
  if (!translations.has(key)) {
    translations.set(key, post("/api/translate", { text, signature, language: language() }).catch(() => {
      translations.delete(key);
      return { text, signature }; // English is always good enough to carry on
    }));
  }
  return translations.get(key);
}

// Shows one of our lines in English at once, then in the learner's language with the English underneath.
// Returns the line to say aloud.
async function show(element, text, signature = "") {
  const run = element.run = (element.run ?? 0) + 1;
  element.line = [text, signature];
  element.dataset.line = "";
  element.textContent = text;
  if (!text || !online || language() === "en-IN") return { text, signature };
  const id = language(), line = await translated(text, signature);
  if (run === element.run && line.text !== text) {
    const own = document.createElement("span"), english = document.createElement("span");
    own.lang = id;
    own.textContent = line.text;
    english.className = "english";
    english.textContent = text;
    element.replaceChildren(own, english);
  }
  return line;
}

function showPlain(element, text) {
  element.run = (element.run ?? 0) + 1; // drops a translation that is still on its way
  delete element.dataset.line;
  element.textContent = text;
}

let questionLine = null, lessonLine = null, tipLine = null; // what the interviewer will say, once translated

// The stages along the top. Problems without a script start at the design.
function showStage() {
  const now = !$("card").hidden ? 5 : pending || fixing ? 4 : following ? 3 : { clarify: 0, estimate: 1 }[opening?.id] ?? 2;
  for (const stage of document.querySelectorAll(".scripted")) stage.hidden = !script();
  // Results and extra controls would distract, or give an answer away.
  $("try").hidden = Boolean(opening || following || pending);
  $("results").classList.toggle("later", Boolean(opening || following || pending));
  [...$("stages").children].forEach((stage, i) => { if (i === now) stage.setAttribute("aria-current", "step"); else stage.removeAttribute("aria-current"); });
}

function setStep(step, attack = null) {
  pending = step === "answer" ? attack : null;
  fixing = step === "fix" ? attack : null;
  if (step !== "follow") following = null;
  opening = step === "open" ? attack : null;
  $("skip").hidden = !opening;
  $("next-prompt").classList.remove("yes");
  $("to-design").hidden = !["clarify", "estimate"].includes(opening?.id);
  $("next-prompt").textContent = opening?.id === "clarify" ? "Move on" : "Skip this";
  setHelp();
  $("question").hidden = !attack;
  if (pending || following || opening) questionLine = show($("question"), opening ? attack.ask : attack.question, attack.signature);
  else showPlain($("question"), fixing ? FIX_IT : "");
  [$("text-label").textContent, $("text").placeholder, $("send").textContent] = STEPS[step];
  if (opening) $("text").placeholder = opening.placeholder;
  showStage();
  setBusy(busy);
}

function apply({ traffic, killed: down }) {
  killed = new Set(down.filter((id) => graph.nodes.some((n) => n.id === id)));
  $("traffic").value = String(traffic);
}

// Rounded, because the limits behind it are only for teaching.
const percent = (rate) => rate >= 1 ? "all succeed" : rate <= 0 ? "all fail" : rate >= 0.995 ? "over 99% succeed" : rate < 0.01 ? "under 1% succeed" : `about ${Math.round(rate * 100)}% succeed`;
const rough = (n) => Number(n.toPrecision(2)).toLocaleString();

function showVerdict(text, kind = "", signature = null) {
  if (signature === null) showPlain($("verdict"), text);
  else show($("verdict"), text, signature);
  $("verdict").className = kind;
  $("verdict").hidden = !text;
}

// Prism compares the answer with what the simulator found. The result and lesson never wait for it.
async function checkAnswer(entry) {
  if (!online) return;
  const run = ++checking;
  showVerdict("Checking your answer…");
  const { traffic, killed: down, answer } = entry;
  try {
    const { verdict, feedback, signature } = await post("/api/judge", { graph, problem: problem?.id, traffic, killed: down, answer });
    entry.verdict = verdict;
    if (run === checking) showVerdict(feedback, verdict, signature);
  } catch (error) {
    if (run === checking) showVerdict(`Your answer couldn't be checked. ${error.message}`);
  }
}

function clearFeedback() {
  checking++; // drops a verdict that is still on its way
  showVerdict("");
  showHeard(null);
  compare(null);
  $("card").hidden = true;
  showStage();
}

function compare(entry, result) {
  $("compare").hidden = !entry;
  if (!entry) return;
  $("compare").className = result.held ? "held" : "";
  const change = result.held ? "Fixed!" : result.success_rate > entry.before ? "Better, but not fixed yet."
    : result.success_rate < entry.before ? "That made it worse." : "No better yet.";
  $("compare").textContent = `${change} Same attack, for the action hit hardest: ${percent(entry.before)} before, ${percent(result.success_rate)} now.`;
}

function hush() {
  speaking++;
  voice.pause();
}

// The reply is always shown as text, so a voice problem never blocks the learner.
async function speakLine() {
  hush();
  const run = speaking, line = lastLine;
  $("voice-problem").textContent = "";
  try {
    if (!line.url) {
      const response = await fetch("/api/speak", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: line.text, signature: line.signature, language: language() }) });
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail);
      line.url = URL.createObjectURL(await response.blob());
    }
    if (run !== speaking) return;
    voice.src = line.url;
    await voice.play();
  } catch (error) {
    if (run !== speaking) return; // stopped on purpose
    $("voice-problem").textContent = error.name === "NotAllowedError"
      ? "Your browser blocked the sound. Press Hear it again."
      : `The voice didn't work. ${typeof error.message === "string" ? error.message : ""}`;
  }
}

function setLine(line) {
  hush();
  if (lastLine?.url) URL.revokeObjectURL(lastLine.url);
  lastLine = line;
  $("again").disabled = !line;
  $("voice-problem").textContent = "";
}

function interviewerSays(text, signature) {
  setLine(text ? { text, signature } : null);
  if (lastLine && !$("voice").hidden && $("voice-on").checked) speakLine();
}

function svg(tag, attributes, text) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

// A worker often writes to a cache or database that something else calls too. That arrow points back, so the diagram stays narrow.
function pointsBack(e) {
  const type = (id) => graph.nodes.find((n) => n.id === id).type;
  return type(e.source) === "worker" && ["cache", "database", "storage"].includes(type(e.target)) && graph.edges.some((x) => x.target === e.target && type(x.source) !== "worker");
}

// Each part sits one column to the right of the furthest part that calls it.
function layout() {
  const forward = graph.edges.filter((e) => !pointsBack(e));
  const column = Object.fromEntries(graph.nodes.map((n) => [n.id, 0]));
  for (let i = 0; i < graph.nodes.length; i++)
    for (const e of forward) column[e.target] = Math.max(column[e.target], column[e.source] + 1);
  const columns = [];
  const queuesLast = [...graph.nodes].sort((a, b) => (a.type === "queue") - (b.type === "queue"));
  for (const n of queuesLast) (columns[column[n.id]] ??= []).push(n.id);
  const rows = Math.max(1, ...columns.map((c) => c.length));
  const height = Math.max(250, rows * 110 + 30);
  const at = {};
  columns.forEach((ids, c) => ids.forEach((id, r) => {
    at[id] = { x: 100 + c * 200, y: (height * (r + 1)) / (ids.length + 1) };
    const [caller, ...others] = forward.filter((e) => e.target === id);
    if (ids.length === 1 && caller && !others.length && graph.edges.some((e) => e.source === id && pointsBack(e))) at[id].y = at[caller.source].y; // beside its queue
  }));
  return { at, height, width: columns.length * 200 };
}

function draw(result) {
  const { at, width, height } = layout();
  const root = $("diagram");
  root.setAttribute("viewBox", `0 0 ${width} ${height}`);
  root.style.width = `${width}px`; // it shrinks to fit the board, but never so far that the text can't be read
  root.style.minWidth = `${Math.round(width * 0.68)}px`;
  $("empty").hidden = graph.nodes.length > 0;
  const marker = svg("marker", { id: "arrow", viewBox: "0 0 8 8", refX: 8, refY: 4, markerWidth: 8, markerHeight: 8, orient: "auto" });
  marker.append(svg("path", { d: "M0 0L8 4L0 8z", fill: "gray" }));
  const defs = svg("defs", {});
  defs.append(marker);
  root.replaceChildren(defs);
  for (const e of graph.edges) {
    const a = at[e.source], b = at[e.target], middle = (a.x + b.x) / 2;
    root.append(svg("path", { class: "edge", "marker-end": "url(#arrow)",
      d: pointsBack(e) && a.x > b.x && a.y > b.y + 34 ? `M${a.x} ${a.y - 34}C${a.x} ${b.y} ${a.x} ${b.y} ${b.x + 75} ${b.y}`
        : pointsBack(e) && a.x > b.x ? `M${a.x - 75} ${a.y}L${b.x + 75} ${b.y}` : `M${a.x + 75} ${a.y}C${middle} ${a.y} ${middle} ${b.y} ${b.x - 75} ${b.y}` }));
  }
  for (const n of graph.nodes) {
    const state = result.nodes[n.id], { x, y } = at[n.id];
    const canKill = n.type !== "client" && !pending && !opening && !following;
    const group = svg("g", { class: `node ${KIND[n.type]} ${opening ? "" : state.status}`, ...(canKill && {
      tabindex: 0, role: "button", "aria-pressed": killed.has(n.id), "aria-label": `${n.label}, ${state.status}. ${state.outside ? "Make it fail" : "Fail one copy"}` }) });
    group.append(svg("rect", { x: x - 75, y: y - 34, width: 150, height: 68, rx: 10 }));
    const name = n.label.length > 18 ? n.label.slice(0, 17) + "…" : n.label;
    group.append(svg("text", { x, y: y - 8 }, name));
    group.append(svg("text", { x, y: y + 9, class: "small" }, n.type === "client" ? "traffic source" : state.outside ? "another company" : n.shards > 1 ? `${n.shards} shards, ${n.replicas} ${n.replicas > 1 ? "copies" : "copy"} each`
      : n.standby && !killed.has(n.id) ? `1 primary, ${n.replicas - 1} standby`
      : `${n.replicas - killed.has(n.id)} of ${n.replicas} running`));
    group.append(svg("text", { x, y: y + 25, class: "small" }, opening ? "" : `${{ ok: "", hot: "near limit · ", idle: "not used · " }[state.status] ?? `${state.status} · `}${rough(state.load)} QPS`));
    if (canKill) {
      const toggle = () => { killed.has(n.id) ? killed.delete(n.id) : killed.add(n.id); attack(); };
      group.addEventListener("click", toggle);
      group.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); }
      });
    }
    root.append(group);
  }
}

async function attack() {
  const run = ++latest;
  try {
    const result = await post("/api/attack", { graph, problem: problem?.id, traffic: Number($("traffic").value), killed: [...killed] });
    if (run !== latest) return null;
    draw(result);
    $("results").hidden = !graph.nodes.length;
    const any = graph.nodes.length > 0;
    $("score").replaceChildren(...(any ? result.actions : []).map((a) => element("span", a.rate >= HOLDS ? "held" : "", `${a.name}: ${percent(a.rate)}`)));
    const items = (lines) => lines.map((text) => element("li", "", text));
    $("events").replaceChildren(...items(any ? result.events : []));
    $("notes").replaceChildren(...items(any ? result.notes : []));
    $("notes-box").hidden = !any || !result.notes.length;
    lessonLine = show($("lesson"), any ? result.lesson : "", result.signature);
    $("lesson").hidden = !any || !result.lesson;
    return result;
  } catch (error) {
    message(error.message, true);
    return null;
  }
}

$("say").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("send").disabled) return;
  if (pending) return reveal();
  if (following) return sendFollowUp();
  if (opening && opening.id !== "design" && opening.id !== "size") return sendOpening();
  if (opening && answeredDesign($("text").value)) return;
  setBusy(true);
  hush();
  message("Thinking…");
  clearFeedback();
  const words = $("text").value.trim(), entry = fixing, prompt = opening, before = JSON.stringify(graph);
  try {
    const data = await post("/api/say", { text: words, graph, problem: problem?.id, language: language() });
    if (!graph.nodes.length && data.graph.nodes.length) $("must").open = false;
    graph = data.graph;
    if (!entry) said.push(words);
    apply(entry ?? { traffic: $("traffic").value, killed: [...killed] });
    if (prompt) heardDesign(prompt, before, data); // it says back what was drawn, in place of the model's reply
    else {
      message([data.notice, data.reply, ...data.skipped].filter(Boolean).join(" "));
      interviewerSays(data.reply, data.signature); // not awaited: the diagram comes first
    }
    if (!prompt || JSON.stringify(graph) !== before) $("text").value = "";
    const result = await attack();
    if (entry && result) {
      entry.fixes.push({ said: words, graph, after: result.success_rate });
      compare(entry, result);
      if (result.held) setStep("design");
    }
  } catch (error) { message(error.message, true); }
  setBusy(false);
});

// Speaks a line once its translation has arrived, unless the learner has moved on.
async function sayWhenReady(promise, latestOne) {
  const run = speaking, line = await promise;
  if (promise === latestOne() && run === speaking) interviewerSays(line.text, line.signature);
}

// The server picks the attack and sends only the question.
async function challenge() {
  setBusy(true);
  hush();
  try {
    const { attack: next, signature } = await post("/api/next-attack",
      { graph, problem: problem?.id, used: faced.map((f) => f.id) });
    if (next) {
      next.signature = signature;
      apply({ traffic: 1, killed: [] });
      $("text").value = "";
      clearFeedback();
      setStep("answer", next);
      await attack(); // back to a healthy diagram, with no hint of what is coming
      message("Answer first, then see what happens.");
      sayWhenReady(questionLine, () => questionLine);
    } else message("You've faced every attack I have for this design. Change it, or try your own attack.");
  } catch (error) { message(error.message, true); }
  setBusy(false);
  if (pending) $("text").focus();
}

async function reveal() {
  const asked = pending, answer = $("text").value.trim();
  if (!answer) return;
  hush();
  apply(asked);
  setStep("design");
  setBusy(true);
  message(`You said: “${answer}” Here is what happened:`);
  const result = await attack();
  if (result) {
    const entry = { ...asked, graph, answer, before: result.success_rate, fixes: [] };
    faced.push(entry);
    checkAnswer(entry); // not awaited
    $("text").value = "";
    if (!result.held) setStep("fix", entry);
    setLine(null);
    sayWhenReady(lessonLine, () => lessonLine);
  } else setStep("answer", asked); // keep the answer so it can be sent again
  setBusy(false);
  $(result?.lesson ? "lesson" : "score").scrollIntoView({ block: "nearest" });
}

function element(tag, className, text = "") {
  const made = document.createElement(tag);
  made.className = className;
  made.textContent = text;
  return made;
}

function skillItem({ name, score, level, quote, step, number }) {
  const item = document.createElement("li"), head = element("p", "skill-head"), meaning = document.createElement("p");
  head.append(element("span", "", name), element("span", "", score === null ? "" : `${score} of 4`));
  item.append(head);
  if (score !== null) {
    const bar = element("div", "points");
    bar.setAttribute("aria-hidden", "true"); // the number is already in the heading
    for (let i = 0; i < 4; i++) bar.append(element("i", i < score ? "on" : ""));
    item.append(bar);
  }
  show(meaning, level);
  item.append(meaning);
  if (quote) item.append(element("blockquote", "", `You said: “${quote}”`));
  if (step && number <= (problem?.steps ?? 0)) item.append(practise(number, step));
  return item;
}

const sentence = (text) => `For the action hit hardest: ${text}`;
function roundItem({ question, signature, before, fixes }) {
  const item = document.createElement("li"), asked = document.createElement("span");
  const after = fixes.length ? fixes[fixes.length - 1].after : before, held = after >= HOLDS;
  show(asked, question, signature);
  item.append(asked, element("span", held ? "outcome held" : "outcome",
    !fixes.length ? `${sentence(percent(before))}. ${held ? "Your design held." : "Not fixed yet."}`
      : `${sentence(percent(before))} before, ${percent(after)} after your fix. ${held ? "Fixed." : "Not fixed yet."}`));
  return item;
}

// The attacks are always listed. Only the scores need Prism.
async function finish() {
  setBusy(true);
  hush();
  $("rounds").replaceChildren(...faced.map(roundItem));
  $("skills").replaceChildren();
  $("next").hidden = true;
  $("card").hidden = false;
  showStage();
  $("complete").hidden = true;
  loadComplete();
  showCoverage();
  $("card-status").textContent = online ? "Reading your answers…" : "Scores need a Sarvam key. Here is what happened to your design.";
  $("card").focus({ preventScroll: true });
  $("card").scrollIntoView({ block: "start" });
  if (online) {
    try {
      const rounds = faced.slice(-10).map(({ traffic, killed: down, graph: attacked, answer, fixes }) => ({
        traffic, killed: down, graph: attacked, answer, fixes: fixes.slice(-3).map((f) => ({ said: f.said, graph: f.graph })) }));
      const { skills, tip, signature } = await post("/api/score", { problem: problem?.id, graph, said: said.slice(-10), rounds });
      $("card-status").textContent = "";
      $("skills").replaceChildren(...skills.map(skillItem));
      tipLine = show($("tip"), tip, signature);
      $("next").hidden = false;
      setLine(null);
      sayWhenReady(tipLine, () => tipLine);
    } catch (error) {
      $("card-status").textContent = `The scores didn't work. ${error.message} Here is what happened to your design.`;
    }
  }
  setBusy(false);
}

// One good answer from the approved pack, offered only at the end. Not every problem has one yet.
let complete = null;
async function loadComplete() {
  const asked = problem?.id;
  complete = await fetch(`/api/practice/${encodeURIComponent(asked)}/diagram`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  $("complete").hidden = !complete || asked !== problem?.id;
}

// Tracks the loudest sound so far, so a dead or wrong microphone is easy to spot.
function listenToLevel(stream) {
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 8192; // about 170 ms, longer than the gap between reads
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  const level = { peak: null, close: () => context.close() };
  level.read = () => {
    if (context.state !== "running") return 0;
    analyser.getFloatTimeDomainData(samples);
    const now = samples.reduce((loudest, s) => Math.max(loudest, Math.abs(s)), 0);
    level.peak = Math.max(level.peak ?? 0, now);
    return now;
  };
  return level;
}

async function record() {
  hush(); // or the microphone would hear the interviewer
  setBusy(true);
  message("Opening the microphone…");
  let stream, level;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recorder = new MediaRecorder(stream);
    level = listenToLevel(stream);
    const microphone = stream.getAudioTracks()[0].label || "your microphone";
    const chunks = [], started = Date.now();
    const stopped = new Promise((resolve, reject) => {
      recorder.onstop = resolve;
      recorder.onerror = () => reject(new Error("Recording failed. Try again, or type instead."));
    });
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.start();
    const tick = () => {
      $("level").value = Math.sqrt(level.read()); // square root makes quiet speech visible
      const left = Math.ceil(MAX_SECONDS - (Date.now() - started) / 1000);
      $("speak").textContent = `Stop (${Math.max(left, 0)}s left)`;
      if (left <= 0 && recorder?.state === "recording") recorder.stop();
    };
    tick();
    const timer = setInterval(tick, 100);
    $("speak").classList.add("recording");
    $("speak").disabled = false;
    $("level").hidden = false;
    message(`Listening to ${microphone}. The bar should move as you talk.`);
    try { await stopped; } finally {
      clearInterval(timer);
      $("speak").classList.remove("recording");
      $("level").hidden = true;
      $("speak").textContent = "Speak";
      $("speak").disabled = true;
    }
    if (Date.now() - started < 500) throw new Error("That was too short. Press Speak, talk, then press Stop.");
    if (level.peak !== null && level.peak < SILENT)
      throw new Error(`No sound came from ${microphone}, so nothing was sent. Choose another microphone in System Settings > Sound > Input, or type instead.`);
    message("Writing down what you said…");
    // Firefox leaves recorder.mimeType empty and puts the type on the recorded data.
    const audio = new Blob(chunks, { type: chunks[0]?.type || recorder.mimeType });
    const { text } = await post(`/api/transcribe?language=${language()}`, audio, audio.type).catch((error) => {
      if (error.status !== 422) throw error; // only "no words heard" is about the microphone
      const loudest = level.peak === null ? "unknown" : `${(level.peak * 100).toFixed(1)}%`;
      throw new Error(`${error.message} (${microphone}, loudest sound ${loudest})`);
    });
    const box = $("text");
    box.value = `${box.value.trim()} ${text}`.trim().slice(0, box.maxLength);
    box.focus();
    message(`Check the text, fix any mistakes, then press ${$("send").textContent}.`);
  } catch (error) {
    const blocked = { NotAllowedError: "Microphone access is blocked. Allow it in the browser, or type instead.",
      NotFoundError: "No microphone was found. You can type instead." };
    message(blocked[error.name] ?? error.message, true);
  } finally {
    stream?.getTracks().forEach((track) => track.stop());
    level?.close();
    recorder = null;
    setBusy(false);
  }
}

// Draws the photo again as a smaller JPEG. That also drops hidden details, such as where it was taken.
async function cleanPhoto(file) {
  const image = await createImageBitmap(file).catch(() => { throw new Error("This file isn't a photo I can read. Try a JPEG or PNG."); });
  const scale = Math.min(1, 2000 / Math.max(image.width, image.height)), canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.width * scale));
  canvas.height = Math.max(1, Math.round(image.height * scale));
  const pen = canvas.getContext("2d");
  pen.fillStyle = "white"; // or see-through images would turn black
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("The photo couldn't be opened.")), "image/jpeg", 0.85));
}

async function readPhoto(file) {
  hush();
  setBusy(true);
  message("Reading your notes…");
  try {
    const { text } = await post(`/api/read-notes?language=${language()}`, await cleanPhoto(file), "image/jpeg");
    const box = $("text");
    box.value = `${box.value.trim()}\n${text}`.trim().slice(0, box.maxLength);
    box.focus();
    message(`Check the text. Drawn arrows are missed, so add how the parts connect if needed, then press ${$("send").textContent}.`);
  } catch (error) { message(error.message, true); }
  setBusy(false);
}

$("photo").addEventListener("click", () => $("photo-file").click());
$("photo-file").addEventListener("change", () => {
  const [file] = $("photo-file").files;
  $("photo-file").value = ""; // so the same photo can be chosen again
  if (file && !busy) readPhoto(file);
});
$("speak").addEventListener("click", () => {
  if (recorder?.state === "recording") recorder.stop();
  else if (!recorder) record();
});
$("again").addEventListener("click", speakLine);
$("voice-on").addEventListener("change", () => {
  if (!$("voice-on").checked) hush();
  localStorage.setItem("voice", $("voice-on").checked ? "on" : "off");
});
function choose(id) {
  if (problem) saved[problem.id] = { graph, faced, said, talk, start };
  problem = problems.find((p) => p.id === id);
  ({ graph, faced, said, talk, start } = saved[id] ?? { graph: { nodes: [], edges: [] }, faced: [], said: [], talk: newTalk(), start: newStart() });
  $("must").open = !graph.nodes.length; // read it first; it folds away once there is a design
  setStep("design");
  clearFeedback();
  setLine(null);
  message("");
  show($("brief"), problem.brief);
  $("needs").replaceChildren(...problem.needs.map((text) => {
    const item = document.createElement("li");
    show(item, text);
    return item;
  }));
  apply({ traffic: 1, killed: [] });
  for (const option of $("traffic").options) {
    const rate = `${rough(problem.normal_rps * option.value)} QPS`;
    option.textContent = `${option.value === "1" ? "Normal" : `${option.value}x`} (${rate})`;
  }
  attack();
  loadOpening();
}

$("challenge").addEventListener("click", challenge);
$("finish").addEventListener("click", finish);
$("see-complete").addEventListener("click", () => showDiagram(complete, "One complete design"));
$("problem").addEventListener("change", () => choose($("problem").value));
$("traffic").addEventListener("change", attack);
$("reset").addEventListener("click", () => { apply({ traffic: 1, killed: [] }); attack(); });
$("clear").addEventListener("click", () => {
  graph = { nodes: [], edges: [] }; faced = []; said = []; talk = newTalk(); start = newStart(); apply({ traffic: 1, killed: [] }); clearFeedback(); resume(); message(""); setLine(null); attack();
});
$("language").addEventListener("change", () => {
  hush();
  localStorage.setItem("language", language());
  redraw();
});

// Shows every line on the page again in the chosen language.
function redraw() {
  for (const element of document.querySelectorAll("[data-line]")) {
    const line = show(element, ...element.line);
    if (element === $("question")) questionLine = line;
    if (element === $("lesson")) lessonLine = line;
    if (element === $("tip")) tipLine = line;
  }
}

// A quick reply must not run before followups.js and opening.js have loaded: the voice would stay off.
const scriptsLoaded = new Promise((done) => document.addEventListener("DOMContentLoaded", done));
const load = (path) => Promise.all([fetch(path).then((r) => r.json()), scriptsLoaded]).then(([data]) => data);

load("/api/status").then(({ mode, languages }) => {
  $("mode").textContent = mode === "sarvam" ? "Using Sarvam 105B" : "Offline mode: no Sarvam key found";
  online = mode === "sarvam";
  $("language").replaceChildren(...languages.map((l) => new Option(l.name, l.id)));
  if (online && languages.some((l) => l.id === localStorage.getItem("language"))) $("language").value = localStorage.getItem("language");
  $("language-box").hidden = !online;
  redraw();
  const canRecord = Boolean(navigator.mediaDevices && window.MediaRecorder);
  voiceReady = mode === "sarvam" && canRecord;
  setBusy(busy);
  $("voice").hidden = mode !== "sarvam";
  $("voice-on").checked = localStorage.getItem("voice") !== "off";
  $("voice-hint").textContent = mode !== "sarvam" ? "Voice needs a Sarvam key. Typing works without one."
    : `${canRecord ? "Speak for up to 28 seconds at a time." : "This browser can't record here, so type instead."} Your audio and text are sent to Sarvam. We don't store them.`;
});
load("/api/problems").then((list) => {
  problems = list;
  $("problem").replaceChildren(...list.map((p) => new Option(p.title, p.id)));
  const asked = new URLSearchParams(location.search).get("problem"); // set by the welcome screen
  if (list.some((p) => p.id === asked)) $("problem").value = asked;
  choose($("problem").value);
}).catch(() => message("The problems didn't load. Refresh the page to try again.", true));

// How-to pages. Only approved ones are listed, so this stays hidden until there is one.
fetch("/api/guide").then((r) => (r.ok ? r.json() : [])).then((pages) => {
  for (const page of pages) {
    const link = document.createElement("a");
    link.href = `/guide/${encodeURIComponent(page.id)}`; link.target = "_blank"; link.rel = "noopener"; // keeps the learner's design open
    link.textContent = `How to: ${page.title}`;
    $("guide").append(link);
  }
  $("guide").hidden = !pages.length;
}).catch(() => {});
