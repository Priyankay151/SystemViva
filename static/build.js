"use strict";
// Builds a design one small task at a time. Every decision is kept in this browser and shown beside the task.
// The server checks each sum with the learner's own numbers. All text goes in as plain text, never as HTML.
const $ = (id) => document.getElementById(id);
const id = new URLSearchParams(location.search).get("problem") || "url-shortener";
const KEY = `build:${id}`;
const FIT = { ours: "Our choice too.", fine: "Also a fine choice.", poor: "Not a good fit here.", possible: "It can work, but other options fit better." };
let glossary = [], lesson, sections, level, screens = [], sums = [], online = false;
const fresh = () => ({ at: 0, asked: [], features: [], compared: false, words: {}, goals: {}, inputs: {}, solved: {}, hints: {},
  fields: [], parts: [], ticked: {}, choices: {}, counts: null, tested: false, watch: [], protect: [], fixing: false, met: {} }); // the second line is for steps 4 to 10
let state = fresh();

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function button(text, onClick, className) {
  const node = el("button", text, className);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* private browsing: it works, but isn't remembered */ }
}
async function post(path, body, type = "application/json") {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": type }, body: body instanceof Blob ? body : JSON.stringify(body) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Try again.");
  return data;
}
const name = (kind) => kind[0].toUpperCase() + kind.slice(1);
const readable = (n) => Number(n).toLocaleString("en", { notation: "compact", compactDisplay: "long", maximumFractionDigits: 2 });
const chosen = (kind) => lesson.goals.find((g) => g.kind === kind).options[state.goals[kind]];
const inputs = () => Object.fromEntries(lesson.inputs.map((i) => [i.id, state.inputs[i.id] ?? fromGoals()[i.id] ?? i.value]));
// A goal can set a number used later, such as how many years to plan for.
const fromGoals = () => Object.assign({}, ...Object.keys(state.goals).map((kind) => chosen(kind)?.sets ?? {}));

const ready = () => (run ? 10 : design ? 7 : 3); // how many of the ten steps can be done today

function plan() {
  const goals = level === "beginner" ? lesson.focus.map((kind) => lesson.goals.find((g) => g.kind === kind)) : lesson.goals;
  return [
    { section: 0, draw: askFirst }, { section: 0, draw: features },
    ...goals.map((goal, i) => ({ section: 1, key: goal.kind, draw: () => chooseGoal(goal, i, goals.length) })),
    ...(level === "beginner" ? [] : [{ section: 1, draw: explainGoal }]),
    { section: 2, draw: assumptions },
    ...sums.filter((t) => level !== "beginner" || t.guided).map((t) => ({ section: 2, draw: () => solve(t.id) })),
    { section: 2, draw: results }, ...(design ? designScreens() : []), { section: ready(), draw: done },
  ];
}

async function go(to) {
  // Changing an earlier decision can change what the later steps ask and say.
  if (screens[to]?.section >= 3) {
    try { await loadDesign(); } catch (error) { return $("ask").append(el("p", error.message, "wrong")); }
    screens = plan();
  }
  state.at = Math.max(0, Math.min(to, screens.length - 1));
  save();
  render(true);
}
function render(focus) {
  $("ask").replaceChildren(...screens[state.at].draw());
  terms();
  progress();
  soFar();
  if (!focus) return;
  const heading = $("ask").querySelector("h2");
  heading.tabIndex = -1;
  heading.focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}
// The buttons under every task. `ready` is false until the learner has tried.
function actions(ready = true, label = "Continue") {
  const row = el("div", "", "actions"), next = button(label, () => go(state.at + 1), "go");
  next.disabled = !ready;
  next.id = "next";
  row.append(next);
  if (state.fixing) row.append(button("Back to my recap", () => go(screens.findIndex((s) => s.key === "recap")), "quiet"));
  if (state.at) row.append(button("Back", () => go(state.at - 1), "quiet"));
  return row;
}

// The interview terms on this screen. A beginner sees each definition the first time the term appears. Everyone can open the rest.
function terms() {
  const ask = $("ask"), opened = ask.querySelector(".terms details")?.open;
  ask.querySelector(".terms")?.remove();
  let text = ask.innerText.toLowerCase();
  const found = glossary.flatMap((g) => [g.term, ...g.also].map((word) => [word.toLowerCase(), g])).sort((a, b) => b[0].length - a[0].length)
    .filter(([word]) => { // the longest match wins, so "read replica" isn't also counted as something shorter
      const match = new RegExp(`(?<![\\w-])${word.replace(/[-]/g, "\\-")}s?(?![\\w-])`, "g"), there = match.test(text);
      text = text.replace(match, " ");
      return there;
    }).map(([, g]) => g);
  const here = glossary.filter((g) => found.includes(g)), at = screens[state.at].key ?? String(state.at);
  if (!here.length) return;
  for (const g of here) state.met[g.term] ??= at;
  save();
  const fresh = level === "beginner" ? here.filter((g) => state.met[g.term] === at) : [], rest = here.filter((g) => !fresh.includes(g));
  const list = (some) => { const dl = el("dl"); for (const g of some) dl.append(el("dt", g.term), el("dd", g.means)); return dl; };
  const box = el("div", "", "terms");
  if (fresh.length) box.append(el("h3", "New terms"), list(fresh));
  if (rest.length) {
    const more = el("details");
    more.open = Boolean(opened);
    more.append(el("summary", `${fresh.length ? "Other terms" : "Terms"} on this screen (${rest.length})`), list(rest));
    box.append(more);
  }
  const buttons = [...ask.children].filter((node) => node.classList.contains("actions")).pop();
  ask.insertBefore(box, buttons ?? null);
}

function progress() {
  const now = screens[state.at].section, list = el("ol");
  list.append(...sections.map((section, i) => {
    const item = el("li", "", i < now ? "done" : i === now ? "now" : ""), jump = button("", () => go(screens.findIndex((s) => s.section === i)));
    jump.disabled = i >= now;
    jump.setAttribute("aria-label", `${i + 1}. ${section}${i < now ? ", done" : i === now ? ", you are here" : ", later"}`);
    jump.title = section;
    if (i === now) jump.setAttribute("aria-current", "step");
    item.append(jump);
    return item;
  }));
  $("progress").replaceChildren(list, el("p", now < ready() ? `Step ${now + 1} of ${sections.length}: ${sections[now]}` : ready() === sections.length ? `All ${sections.length} steps are done` : `Steps 1 to ${ready()} of ${sections.length} are done`));
}

function soFar() {
  const box = $("sofar"), parts = [];
  const group = (title, lines) => {
    const list = el("ul");
    list.append(...lines.map(([main, detail]) => { const item = el("li", main); if (detail) item.append(" ", el("span", detail)); return item; }));
    parts.unshift(el("h3", title), list); // the newest decisions come first, so they are always in view
  };
  if (state.compared) {
    group("Functional requirements", state.features.map((i) => [lesson.features[i].text]));
    const left = lesson.features.filter((f, i) => !state.features.includes(i));
    if (left.length) group("Out of scope", left.map((f) => [f.text]));
  }
  const goals = lesson.goals.filter((g) => g.kind in state.goals);
  if (goals.length) group("Non-functional requirements", goals.map((g) => [chosen(g.kind).keep]));
  if (screens[state.at].section >= 2) {
    const now = inputs();
    group("Assumptions", lesson.inputs.map((i) => [`${i.name}:`, `${readable(now[i.id])} ${i.unit}`]));
  }
  const solved = sums.filter((t) => state.solved[t.id]);
  if (solved.length) group("Estimates", solved.map((t) => [`${t.name}:`, t.answer]));
  designSoFar(group);
  box.replaceChildren(...(parts.length ? parts : [el("p", "Nothing yet. Each decision you make is kept here, and later steps build on it.")]));
}

// Step 1: ask first, then decide what it must do.
function askFirst() {
  const list = el("ul", "", "talk"), next = actions(state.asked.length > 0);
  list.append(...lesson.clarify.map((c, i) => {
    const item = el("li"), ask = button(c.question, () => {
      if (!state.asked.includes(i)) state.asked.push(i);
      save(); answer(); next.querySelector("#next").disabled = false;
    });
    const answer = () => {
      ask.setAttribute("aria-expanded", "true");
      if (item.childElementCount === 1) item.append(el("p", c.our_answer), el("p", `Why it matters: ${c.if_different}`));
    };
    ask.setAttribute("aria-expanded", "false");
    item.append(ask);
    if (state.asked.includes(i)) answer();
    return item;
  }));
  return [el("h2", "Clarify the requirements"), el("p", lesson.goal, "lead"),
    el("p", "Start an interview by asking about scope, scale and constraints. Choose a question, and your interviewer will answer.", "why"), list, next];
}

function features() {
  if (level !== "beginner" && !state.compared && !state.words.featuresDone) {
    return [el("h2", lesson.features_write), el("p", "Answer in your own words. Then you'll compare it with our list.", "lead"),
      ...writing("features", () => { state.words.featuresDone = true; save(); render(true); }), el("div")];
  }
  const own = level !== "beginner", box = el("fieldset", "", "ticks"), feedback = el("div"), next = actions(state.compared);
  feedback.setAttribute("role", "status");
  box.append(el("legend", own ? "Select the requirements your answer included" : "Select what the first version must do"));
  const rows = lesson.features.map((f, i) => {
    const row = el("div", "", "tick"), tick = el("input"), words = el("label", f.text), says = el("div");
    tick.type = "checkbox"; tick.id = `f${i}`; words.htmlFor = tick.id; tick.checked = state.features.includes(i);
    words.append(says);
    const compare = () => {
      const [mark, style] = f.kind === "extra" ? (tick.checked ? ["Fine to add, if you say why.", "ours"] : ["Fine to leave out.", "core"])
        : tick.checked ? ["Yes.", "core"] : [f.kind === "core" ? "You need this one." : "We include this one.", "missed"];
      says.replaceChildren(el("span", mark, `mark ${style}`), ` ${f.note}`);
    };
    tick.addEventListener("change", () => {
      state.features = lesson.features.map((_, n) => n).filter((n) => $(`f${n}`).checked);
      save();
      if (state.compared) { compare(); soFar(); }
    });
    row.append(tick, words); box.append(row);
    if (state.compared) compare();
    return compare;
  });
  const check = button("Compare with ours", () => {
    state.compared = true; save(); rows.forEach((compare) => compare()); soFar();
    check.remove(); next.querySelector("#next").disabled = false;
    feedback.replaceChildren(el("p", "You can still change your mind. There's more than one good first version."));
  });
  return [el("h2", own ? "Which requirements did you include?" : "What are the functional requirements?"),
    ...(own && state.words.features ? [el("p", `You said: ${state.words.features}`, "note")] : []),
    el("p", "Keep the scope small. Everything you add must be built and operated.", "lead"), box, ...(state.compared ? [] : [check]), feedback, next];
}

// Step 2: choose a target for each goal, and see what it leads to.
function chooseGoal(goal, i, count) {
  const list = el("ul", "", "options"), next = actions(goal.kind in state.goals);
  let all = false;
  const draw = () => list.replaceChildren(...goal.options.map((option, n) => {
    const item = el("li"), mine = state.goals[goal.kind] === n, pick = button("", () => {
      if (option.sets) for (const key of Object.keys(option.sets)) delete state.inputs[key]; // the newest choice wins
      if (state.goals[goal.kind] !== n && Object.keys(option.sets).some((key) => lesson.inputs.some((x) => x.id === key))) state.solved = {};
      state.goals[goal.kind] = n;
      save(); draw(); soFar(); list.querySelector("[aria-pressed=true]").focus();
      next.querySelector("#next").disabled = false; more.hidden = false;
    });
    pick.setAttribute("aria-pressed", String(mine));
    pick.append(el("strong", option.text));
    if (mine || all) {
      const says = el("span", "", "note-line");
      says.append(...(mine ? [el("span", FIT[option.fit], `mark ${option.fit}`), " "] : []), option.effect);
      pick.append(says);
    }
    item.append(pick);
    return item;
  }));
  const more = button("Compare the options", () => { all = true; draw(); more.hidden = true; }, "quiet");
  more.hidden = !(goal.kind in state.goals);
  draw();
  return [el("p", `${name(goal.kind)}, requirement ${i + 1} of ${count}`, "count"), el("h2", goal.ask), list, more, next];
}

const explainGoal = () => explain({ ...lesson.goals_write, id: "goals" });

function explain({ id: key, ask, good_answer: good }) {
  const said = Boolean(state.words[`${key}Done`]), box = el("div");
  if (said) {
    const list = el("ul");
    list.append(...good.map((text) => el("li", text)));
    box.append(el("p", `You said: ${state.words[key]}`, "note"), el("h3", "Read your answer again. Is all of this true?"), list,
      button("Change my answer", () => { delete state.words[`${key}Done`]; save(); render(true); }, "quiet"));
  }
  return [el("h2", ask), ...(said ? [box] : writing(key, () => { state.words[`${key}Done`] = true; save(); render(true); })), actions(said)];
}

// Step 3: choose the assumptions, then work out what they mean.
function assumptions() {
  const form = el("form"), now = inputs(), problem = el("div");
  problem.id = "feedback"; problem.setAttribute("role", "status");
  form.noValidate = true; // the server explains what is wrong in plain words
  for (const i of lesson.inputs) {
    const field = el("div", "", "field"), label = el("label", i.name), input = el("input"), help = el("small");
    input.type = "number"; input.step = "any"; input.id = i.id; label.htmlFor = i.id; input.value = now[i.id];
    const explain = () => { help.textContent = `${input.value ? `${readable(input.value)} ${i.unit}. ` : ""}${i.why}`; };
    input.addEventListener("input", explain); explain();
    help.id = `${i.id}-help`; input.setAttribute("aria-describedby", help.id);
    field.append(label, input, help); form.append(field);
  }
  const row = el("div", "", "actions"), use = el("button", "Use these assumptions", "go");
  row.append(use, button("Back", () => go(state.at - 1), "quiet"));
  form.append(problem, row);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const mine = Object.fromEntries(lesson.inputs.map((i) => [i.id, $(i.id).value === "" ? NaN : Number($(i.id).value)]));
    if (Object.values(mine).some(Number.isNaN)) return problem.replaceChildren(el("p", "Fill in every number.", "wrong"));
    use.disabled = true;
    try {
      const fresh = await post(`/api/practice/${encodeURIComponent(id)}/numbers`, { assumptions: mine });
      if (lesson.inputs.some((i) => mine[i.id] !== now[i.id])) { state.solved = {}; state.hints = {}; } // old answers no longer fit
      sums = fresh; state.inputs = mine;
      go(state.at + 1);
    } catch (error) { problem.replaceChildren(el("p", error.message, "wrong")); use.disabled = false; }
  });
  return [el("h2", "State your assumptions"), el("p", "Nobody knows these for certain, so say what you assume. We filled in ours. Change any of them, and every later estimate follows.", "lead"), form];
}

function solve(taskId) {
  const task = sums.find((t) => t.id === taskId), form = el("form"), row = el("div", "", "row"), input = el("input"), says = el("div"), next = actions(Boolean(state.solved[taskId]));
  const hints = el("ol", "", "hints"), label = el("label", "Your estimate. Round as much as you like: only the rough size matters."), check = el("button", "Check", "solid");
  const mine = sums.filter((t) => level !== "beginner" || t.guided);
  input.type = "text"; input.id = "answer"; input.autocomplete = "off"; input.maxLength = 60; label.htmlFor = "answer"; input.placeholder = "Such as 3,500 or 1.8 billion";
  says.id = "feedback"; says.setAttribute("role", "status");
  const finish = (how, meaning) => {
    state.solved[taskId] = how; save(); soFar();
    says.replaceChildren(el("p", how === "shown" ? `It's about ${task.answer}.` : `Right, it's about ${task.answer}.`, how === "shown" ? "" : "good"), el("p", task.working), el("p", meaning));
    next.querySelector("#next").disabled = false; help.hidden = true;
  };
  const drawHints = () => {
    const used = state.hints[taskId] ?? 0;
    hints.replaceChildren(...task.hints.slice(0, used).map((h) => el("li", h)));
    help.textContent = ["Give me a hint", "Give me a bigger hint", "Show me the answer"][used] ?? "Show me the answer";
  };
  const help = button("", () => {
    const used = state.hints[taskId] ?? 0;
    if (used >= task.hints.length) return finish("shown", task.meaning);
    state.hints[taskId] = used + 1; save(); drawHints();
  });
  drawHints();
  row.append(input, check, help); form.append(label, row);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!input.value.trim()) return says.replaceChildren(el("p", "Type your answer, or ask for a hint.", "wrong"));
    check.disabled = true;
    try {
      const { right, say } = await post(`/api/practice/${encodeURIComponent(id)}/check`, { assumptions: inputs(), task: taskId, answer: input.value });
      if (right) finish(state.hints[taskId] ? "hint" : "alone", say); else says.replaceChildren(el("p", say, "wrong"));
    } catch (error) { says.replaceChildren(el("p", error.message, "wrong")); }
    check.disabled = false;
  });
  if (state.solved[taskId]) finish(state.solved[taskId], task.meaning);
  return [el("p", `Estimate ${mine.indexOf(task) + 1} of ${mine.length}`, "count"), el("h2", task.ask), form, hints, says, next];
}

function results() {
  const list = el("dl", "", "results"), rest = sums.filter((t) => !state.solved[t.id]);
  for (const t of sums) list.append(el("dt", t.name + (rest.includes(t) ? " (we worked this one out for you)" : "")), el("dd", t.answer, "big"), el("dd", t.meaning));
  return [el("h2", "What your estimates decide"), el("p", "An estimate is only useful if it drives a decision. The capacity limits are for teaching. A real team would load-test its own.", "lead"), list, actions()];
}

function done() {
  const link = el("a", "Try the whole design in Interview mode", "go"), row = el("div", "", "actions"), alone = Object.values(state.solved).filter((how) => how === "alone").length;
  link.href = `/interview?problem=${encodeURIComponent(id)}`;
  row.append(link, button("Back", () => go(state.at - 1), "quiet"));
  return [el("h2", run ? "You finished all ten steps" : design ? "You have a working design" : "You have clear requirements"), el("p", design ? "You went from a one-line problem to a complete design, and saw what changes when traffic grows or a server fails." : "You defined the functional and non-functional requirements, and estimated the scale. Every later decision depends on them.", "lead"),
    el("p", `You worked out ${alone} of ${Object.keys(state.solved).length} estimates without a hint.`, "why"),
    el("p", run ? "Next, try Interview mode. You describe a design in your own words, and it gets attacked. It uses our numbers instead of yours." : `The next steps, from ${design ? "failures" : "data"} to security, aren't ready yet. Interview mode covers the design and its failures today, using our numbers instead of yours.`, "note"), row,
    ...(run ? [button("See the complete diagram", () => showDiagram(run.diagram, "Your complete design", level), "solid")] : []),
    button("Start this problem again", () => { state = fresh(); refresh().then(() => go(0)); }, "quiet")];
}

// A box to write in, or speak into when a Sarvam key is set.
function writing(key, onDone) {
  const form = el("form"), label = el("label", "Your answer"), text = el("textarea"), row = el("div", "", "row"), use = el("button", "Compare my answer", "solid"), says = el("div");
  text.id = "words"; text.rows = 5; text.maxLength = 1000; text.value = state.words[key] ?? ""; label.htmlFor = text.id;
  says.id = "feedback"; says.setAttribute("role", "status");
  row.append(use); form.append(label, text, row, says);
  if (online && navigator.mediaDevices && window.MediaRecorder) row.append(speakButton(text, says, use), el("small", "Your voice is sent to Sarvam to be written down. We don't store it.", "dim"));
  text.addEventListener("input", () => { state.words[key] = text.value; save(); });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!text.value.trim()) return says.replaceChildren(el("p", "Write a sentence or two first.", "wrong"));
    state.words[key] = text.value.trim(); onDone();
  });
  return [form];
}

function speakButton(text, says, use) {
  const LONGEST = 28; // Saaras accepts at most 30 seconds
  let recorder = null;
  const speak = button("Speak", async () => {
    if (recorder) { if (recorder.state === "recording") recorder.stop(); return; }
    speak.disabled = use.disabled = true;
    let stream, timer;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => { throw new Error("The microphone is blocked. Allow it in your browser, or type instead."); });
      recorder = new MediaRecorder(stream);
      const chunks = [], started = Date.now();
      const stopped = new Promise((resolve, reject) => { recorder.onstop = resolve; recorder.onerror = () => reject(new Error("Recording failed. Try again, or type instead.")); });
      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.start(); speak.disabled = false;
      const tick = () => {
        const left = Math.ceil(LONGEST - (Date.now() - started) / 1000);
        speak.textContent = `Stop (${Math.max(left, 0)}s left)`;
        if ((left <= 0 || !speak.isConnected) && recorder?.state === "recording") recorder.stop();
      };
      tick(); timer = setInterval(tick, 100);
      await stopped;
      clearInterval(timer);
      if (!speak.isConnected) return; // the learner moved on, so nothing is sent
      if (Date.now() - started < 500) throw new Error("That was too short. Press Speak, talk, then press Stop.");
      speak.disabled = true; speak.textContent = "Speak";
      says.replaceChildren(el("p", "Writing down what you said…"));
      const audio = new Blob(chunks, { type: chunks[0]?.type || recorder.mimeType });
      const { text: heard } = await post("/api/transcribe", audio, audio.type);
      text.value = `${text.value} ${heard}`.trim().slice(0, text.maxLength);
      text.dispatchEvent(new Event("input"));
      says.replaceChildren(el("p", "Check the text and fix any mistakes."));
    } catch (error) { says.replaceChildren(el("p", error.message, "wrong")); }
    clearInterval(timer); stream?.getTracks().forEach((track) => track.stop());
    recorder = null; speak.textContent = "Speak"; speak.disabled = use.disabled = false;
  });
  return speak;
}

async function refresh() {
  sums = await post(`/api/practice/${encodeURIComponent(id)}/numbers`, { assumptions: inputs() });
  await loadDesign();
  screens = plan();
}
function restore() {
  try {
    const old = JSON.parse(localStorage.getItem(KEY));
    if (!old || typeof old !== "object") return;
    const merged = { ...state, ...old };
    const fits = merged.features.every((i) => lesson.features[i]) && merged.asked.every((i) => lesson.clarify[i])
      && Object.entries(merged.goals).every(([kind, n]) => lesson.goals.find((g) => g.kind === kind)?.options[n]);
    if (fits && merged.level === level) state = merged;
    else if (fits) state = { ...merged, at: 0 }; // a new level has different tasks, so start from the top but keep the decisions
  } catch { /* damaged or missing: start fresh */ }
}

const load = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); });
(async () => {
  let template, status;
  [lesson, template, status, glossary] = await Promise.all([load(`/api/practice/${encodeURIComponent(id)}`), load("/api/template"), load("/api/status"), load("/api/glossary")]);
  sections = template.flatMap((s) => s.sections.map((x) => x.name));
  online = status.mode === "sarvam";
  try { level = JSON.parse(localStorage.getItem("path"))?.level; } catch { /* use the default */ }
  if (level !== "experienced") level = "beginner";
  restore();
  state.level = level;
  // Feedback can bring in new terms after the screen is drawn.
  const watch = new MutationObserver(() => { watch.disconnect(); if (screens.length) terms(); watch.observe($("ask"), { childList: true, subtree: true }); });
  watch.observe($("ask"), { childList: true, subtree: true });
  $("interview").href = `/interview?problem=${encodeURIComponent(id)}`;
  await refresh().catch(() => { state.inputs = {}; return refresh(); }); // saved numbers may no longer be allowed
  $("title").textContent = `${lesson.title} · ${name(level)}${lesson.approved && (!design || design.approved) && (!run || run.approved) ? "" : " · Preview"}`;
  go(state.at);
})().catch((error) => {
  const link = el("a", "Go to Interview mode", "go"), missing = error.message === "404";
  link.href = missing ? `/interview?problem=${encodeURIComponent(id)}` : "/interview";
  $("ask").replaceChildren(el("h2", missing ? "This one isn't ready yet" : "The steps didn't load"),
    el("p", missing ? "You can still describe and defend a whole design in Interview mode." : "Refresh the page to try again.", "lead"), link);
  $("path").hidden = true;
});
