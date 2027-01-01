"use strict";
// Builds a design one small task at a time. Every decision is kept in this browser and shown beside the task.
// The server works out each estimate from the learner's own numbers. All text goes in as plain text, never as HTML.
const $ = (id) => document.getElementById(id);
const id = new URLSearchParams(location.search).get("problem") || "url-shortener";
const KEY = `build:${id}`;
const FIT = { ours: "Our choice too.", fine: "Also a fine choice.", poor: "Not a good fit here.", possible: "It can work, but other options fit better." };
let canSave = true, glossary = [], lesson, template, sections, level, screens = [], sheet = null, online = false;
const fresh = () => ({ at: 0, asked: [], features: [], compared: false, words: {}, goals: {}, inputs: {}, read: {}, hints: {},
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
  try { localStorage.setItem(KEY, JSON.stringify(state)); canSave = true; } catch { canSave = false; } // the page still works, and says that nothing is kept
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

const roughly = (f) => (f.answer.startsWith("less") ? f.answer : `about ${f.answer}`);

const ready = () => (run ? 10 : design ? design.ready : 3); // how many of the ten steps can be done today

function plan() {
  const goals = level === "beginner" ? lesson.focus.map((kind) => lesson.goals.find((g) => g.kind === kind)) : lesson.goals;
  return [
    { section: 0, draw: askFirst }, { section: 0, draw: features },
    ...goals.map((goal, i) => ({ section: 1, key: goal.kind, draw: () => chooseGoal(goal, i, goals.length) })),
    ...(level === "beginner" ? [] : [{ section: 1, draw: explainGoal }]),
    { section: 2, key: "sheet", draw: estimate }, ...(design ? designScreens() : []), { section: ready(), draw: done }, ...retryScreens(),
  ];
}

async function go(to) {
  // Changing an earlier decision can change what the later steps ask and say.
  if (screens[to]?.section >= 2) {
    try { await loadSheet(); if (screens[to].section >= 3) await loadDesign(); await loadRetry(); } catch (error) { return $("ask").append(el("p", error.message, "wrong")); }
    screens = plan();
    to = checkedRetry(to);
  }
  state.at = Math.max(0, Math.min(to, screens.length - 1));
  if (state.retry && screens[state.at].key?.startsWith("retry")) state.retry.at = screens[state.at].key;
  state.section = screens[state.at].section; // the front page shows this step
  state.reached = Math.max(state.reached ?? 0, state.section); // going back to change something must not lose their place
  save();
  render(true);
}
function render(focus) {
  $("ask").replaceChildren(...stepGuide(), ...screens[state.at].draw());
  terms();
  progress();
  soFar();
  if (!focus) return;
  const heading = $("ask").querySelector("h2");
  heading.tabIndex = -1;
  heading.focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}
// Where this step fits, why it matters and how to do it. The text is in the template, so every problem has it.
// It is open on the first screen of a step, and one click away on the others.
function stepGuide() {
  const now = screens[state.at].section, stage = template.findIndex((s) => s.sections.some((x) => x.name === sections[now]));
  if (stage < 0 || now >= ready()) return [];
  const step = template[stage].sections.find((x) => x.name === sections[now]), first = screens.findIndex((s) => s.section === now) === state.at;
  const facts = {
    estimates: sheet.figures.map((f) => `${f.name} ${roughly(f)}`).join(", "),
    design: state.counts ? Object.keys(PARTS).filter((p) => state.counts[p] && !(p === "shards" && state.counts[p] === 1)).map((p) => `${state.counts[p].toLocaleString("en")} ${state.counts[p] === 1 ? partName(p).toLowerCase().replace(/(balancer|server|worker)s/, "$1") : partName(p).toLowerCase()}`).join(", ") : "your components and server counts",
  };
  const uses = step.uses.replace(/\{(\w+)\}/g, (_, key) => facts[key]), box = el("details", "", "guide"), list = el("dl"), how = el("dd"), steps = el("ol");
  steps.append(...step.how.map((text) => el("li", text)));
  how.append(steps);
  list.append(el("dt", "Where"), el("dd", `Stage ${stage + 1} of ${template.length}: ${template[stage].step}. This step uses ${uses}`), el("dt", "Why"), el("dd", step.why), el("dt", "How"), how);
  box.open = first;
  box.append(el("summary", "Where this fits, why it matters and how to do it"), list);
  return [box];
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
  const here = termsIn(ask.innerText, glossary), at = screens[state.at].key ?? String(state.at);
  if (!here.length) return;
  for (const g of here) state.met[g.term] ??= at;
  save();
  const fresh = level === "beginner" ? here.filter((g) => state.met[g.term] === at) : [], rest = here.filter((g) => !fresh.includes(g));
  const buttons = [...ask.children].filter((node) => node.classList.contains("actions")).pop();
  ask.insertBefore(termsBox(fresh, rest, opened), buttons ?? null);
}

// Opens one step directly, from the Interview mode scorecard. Steps the learner hasn't done yet get our choices.
// Nothing they already chose is changed. Going forward again after a change uses this too, in case the change cleared a later answer.
async function jumpTo(number) {
  const target = Math.min(Math.max(Math.round(number) || 1, 1), ready()) - 1;
  let filled = false;
  if (screens[state.at].section < target) {
    if (!state.compared) { state.features = lesson.features.flatMap((f, i) => (f.kind === "extra" ? [] : [i])); state.compared = filled = true; }
    if (target > 1) for (const goal of lesson.goals) if ((level !== "beginner" || lesson.focus.includes(goal.kind)) && !(goal.kind in state.goals)) { state.goals[goal.kind] = goal.options.findIndex((o) => o.fit === "ours"); filled = true; }
    await refresh();
    if (target > 3 && await fillDesign(target)) filled = true;
  }
  await go(screens.findIndex((s) => s.section === target));
  if (filled) $("ask").prepend(el("p", "Some earlier steps had no answer, so we filled them in with our choices. Go back to any step to change them.", "note filled"));
}

function progress() {
  const now = screens[state.at].section, here = now < ready() ? now : -1, list = el("ol"); // the last screen is not a step
  const reached = Math.max(state.reached ?? 0, now), furthest = Math.min(reached, ready() - 1);
  const forward = (i) => jumpTo(i + 1).catch((error) => $("ask").append(el("p", error.message, "wrong")));
  list.append(...sections.map((section, i) => {
    const item = el("li", "", i === here ? "now" : i < reached ? "done" : i === reached ? "open" : "");
    const jump = button("", () => (i > now ? forward(i) : go(screens.findIndex((s) => s.section === i))));
    jump.disabled = i === here || i > furthest;
    jump.setAttribute("aria-label", `${i + 1}. ${section}${i === here ? ", you are here" : i < reached ? ", done" : i === reached && i <= furthest ? ", started" : ", later"}`);
    jump.title = section;
    if (i === here) jump.setAttribute("aria-current", "step");
    item.append(jump);
    return item;
  }));
  const kept = el("p", canSave ? "Your progress is saved in this browser. You can close this page and carry on later." : "This browser isn't saving your progress. Keep this page open until you finish.", canSave ? "" : "unsaved");
  if (now < ready() && state.retry?.at && state.reached >= ready()) kept.prepend(button("Back to the changed problem", () => { toRetry(state.retry.at); }, "quiet return"), " ");
  else if (now < furthest) kept.prepend(button(`Return to step ${furthest + 1}`, () => forward(furthest), "quiet return"), " ");
  $("progress").replaceChildren(list, el("p", now < ready() ? `Step ${now + 1} of ${sections.length}: ${sections[now]} (${template.find((s) => s.sections.some((x) => x.name === sections[now])).step} stage)` : ready() === sections.length ? `All ${sections.length} steps are done` : `Steps 1 to ${ready()} of ${sections.length} are done`), kept);
}

function soFar() {
  const box = $("sofar"), parts = [];
  $("path-title").textContent = screens[state.at].key?.startsWith("retry") ? "Your original design" : "Your design so far";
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
  if (screens[state.at].section >= 2) group("Estimates", sheet.figures.map((f) => [`${f.name}:`, roughly(f)]));
  const told = sheet.readings.filter((q) => q.id in state.read);
  if (told.length) group("What the estimates decide", told.map((q) => [q.keep]));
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
      if (state.goals[goal.kind] !== n && Object.keys(option.sets).some((key) => lesson.inputs.some((x) => x.id === key))) state.read = {};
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

// Step 3: one sheet. The learner chooses the inputs, the server does the arithmetic, and the learner says what the result means.
function estimate() {
  const form = el("form", "", "inputs"), figures = el("div"), questions = el("div"), problem = el("div"), next = actions();
  let latest = 0, usable = true;
  problem.id = "feedback"; problem.setAttribute("role", "status");
  form.noValidate = true; // the server explains what is wrong in plain words
  const asked = () => sheet.readings.filter((q) => level !== "beginner" || !q.experienced);
  const ready = () => { next.querySelector("#next").disabled = !usable || !asked().every((q) => q.id in state.read); };

  const drawFigures = () => {
    const open = figures.querySelector("details")?.open, table = el("table", "", "sheet"), head = el("tr"), body = el("tbody"), more = el("details"), steps = el("ul");
    for (const title of ["Estimate", "Rough value", "What it decides"]) { const cell = el("th", title); cell.scope = "col"; head.append(cell); }
    for (const f of sheet.figures) {
      const row = el("tr"), first = el("th", f.name);
      first.scope = "row";
      row.append(first, el("td", f.answer, "big"), el("td", f.drives)); body.append(row);
    }
    const top = el("thead"); top.append(head); table.append(top, body);
    steps.append(...[...new Set(sheet.figures.flatMap((f) => f.working))].map((line) => el("li", line)));
    more.open = Boolean(open);
    more.append(el("summary", "Show the exact working"), steps);
    figures.replaceChildren(table, el("p", sheet.matter), more);
  };
  const drawQuestions = () => questions.replaceChildren(...asked().map((q) => {
    const list = el("ul", "", "options"), block = el("section"), title = el("h3", q.ask);
    list.append(...q.options.map((option, n) => {
      const item = el("li"), mine = state.read[q.id] === n, pick = button("", () => {
        state.read[q.id] = n; save(); drawQuestions(); ready();
        soFar();
        questions.querySelector(`[data-reading="${q.id}"] [aria-pressed=true]`).focus();
      });
      pick.setAttribute("aria-pressed", String(mine));
      pick.append(el("strong", option.text));
      if (mine) {
        const says = el("span", "", "note-line");
        says.append(el("span", { ours: "Right.", fine: "Close.", poor: "Not this one." }[option.fit], `mark ${option.fit}`), " ", option.effect);
        pick.append(says);
      }
      item.append(pick);
      return item;
    }));
    block.dataset.reading = q.id;
    block.append(title, el("p", q.given), list);
    return block;
  }));

  const update = async () => {
    const mine = Object.fromEntries(lesson.inputs.map((i) => [i.id, $(i.id).value === "" ? NaN : Number($(i.id).value)])), turn = ++latest, now = inputs();
    const refuse = (text) => { usable = false; ready(); problem.replaceChildren(el("p", text, "wrong")); };
    if (Object.values(mine).some(Number.isNaN)) return refuse("Fill in every number.");
    try {
      const found = await post(`/api/practice/${encodeURIComponent(id)}/numbers`, { assumptions: mine });
      if (turn !== latest) return; // a newer change is on its way
      if (lesson.inputs.some((i) => mine[i.id] !== now[i.id])) { state.read = {}; state.inputs = mine; } // old answers may no longer be right
      sheet = found; usable = true;
      problem.replaceChildren(); save(); drawFigures(); drawQuestions(); ready(); soFar();
    } catch (error) { if (turn === latest) refuse(error.message); }
  };
  for (const i of lesson.inputs) {
    const field = el("div", "", "field"), label = el("label", i.name), input = el("input"), help = el("small");
    input.type = "number"; input.step = "any"; input.id = i.id; label.htmlFor = i.id; input.value = inputs()[i.id];
    const explain = () => { help.textContent = Number(input.value) === i.value ? `${readable(i.value)} ${i.unit}. ${i.why}` : `${input.value ? `${readable(input.value)} ${i.unit}. ` : ""}We assumed ${readable(i.value)}.`; };
    input.addEventListener("input", explain); explain();
    input.addEventListener("change", update);
    help.id = `${i.id}-help`; input.setAttribute("aria-describedby", help.id);
    field.append(label, input, help); form.append(field);
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); update(); });
  const skipped = el("details"), list = el("ul");
  for (const x of sheet.skip) { const item = el("li"); item.append(el("strong", `${x.name}: `), x.why); list.append(item); }
  skipped.append(el("summary", "Which estimates can you skip?"), list);
  drawFigures(); drawQuestions(); ready();
  return [el("h2", "Estimate the traffic and storage"),
    el("p", "Estimate only what changes a decision. State your assumptions, and we do the arithmetic. Your job is to say what the results mean.", "lead"),
    el("h3", "Your assumptions"), form, problem, el("h3", "Your estimates"), figures, el("h3", "What do they tell you?"), questions, skipped, next];
}

function done() {
  const link = el("a", "Try the whole design in Interview mode", "go"), row = el("div", "", "actions");
  link.href = `/interview?problem=${encodeURIComponent(id)}`;
  if (lesson.retry) { link.className = "quiet"; row.append(button("Try a changed requirement", () => go(state.at + 1), "go")); }
  row.append(link, button("Back", () => go(state.at - 1), "quiet"));
  return [el("h2", run ? "You finished all ten steps" : ready() === 5 ? "You have a data model and an API" : design ? "You have a working design" : "You have clear requirements"), el("p", ready() === 5 ? "You know what the system must do, what it stores and how clients use it. The design comes next, and it must serve all three." : design ? "You went from a one-line problem to a complete design, and saw what changes when traffic grows or a server fails." : "You defined the functional and non-functional requirements, and estimated the scale. Every later decision depends on them.", "lead"),
    el("p", lesson.retry ? "Next, one requirement changes, and you decide what it affects. After that, try Interview mode, which uses our numbers instead of yours." : run ? "Next, try Interview mode. You describe a design in your own words, and it gets attacked. It uses our numbers instead of yours." : `The next steps, from ${ready() === 5 ? "the high-level design" : design ? "failures" : "data"} to security, aren't ready yet. Interview mode covers the design and its failures today, using our numbers instead of yours.`, "note"), row,
    ...(run ? [button("See the complete diagram", () => showDiagram(run.diagram, "Your complete design", level), "solid")] : []),
    startAgain()];
}

// Clearing every answer can't be undone, so it asks first.
function startAgain() {
  const box = el("div", "", "restart"), first = button("Start this problem again", () => {
    box.replaceChildren(el("p", "This clears all your answers for this problem. You can't undo it."),
      button("Clear my answers", () => { state = { ...fresh(), level }; refresh().then(() => go(0)); }, "quiet"), button("Keep them", () => { box.replaceChildren(first); first.focus(); }, "quiet"));
    box.querySelector("button:last-child").focus();
  }, "quiet");
  box.append(first);
  return box;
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

async function loadSheet() {
  sheet = await post(`/api/practice/${encodeURIComponent(id)}/numbers`, { assumptions: inputs() });
}
async function refresh() {
  await loadSheet();
  await loadDesign();
  await loadRetry();
  screens = plan();
}
function restore() {
  try {
    const old = JSON.parse(localStorage.getItem(KEY));
    if (!old || typeof old !== "object") return;
    const merged = { ...state, ...old };
    const fits = merged.features.every((i) => lesson.features[i]) && merged.asked.every((i) => lesson.clarify[i])
      && Object.entries(merged.goals).every(([kind, n]) => lesson.goals.find((g) => g.kind === kind)?.options[n]);
    if (!old.read) merged.at = 0; // saved before the estimates moved to one screen
    if (fits && merged.level === level) state = merged;
    else if (fits) state = { ...merged, at: 0, section: 0, reached: 0 }; // a new level has different tasks, so start from the top but keep the decisions
  } catch { /* damaged or missing: start fresh */ }
}

const load = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); });
(async () => {
  let status;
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
  $("ask").addEventListener("toggle", (event) => { if (!event.target.closest(".terms")) terms(); }, true); // opened text can use new terms
  $("interview").href = `/interview?problem=${encodeURIComponent(id)}`;
  await refresh().catch(() => { state.inputs = {}; return refresh(); }); // saved numbers may no longer be allowed
  $("title").textContent = `${lesson.title} · ${name(level)}${lesson.approved && (!design || design.approved) && (!run || run.approved) ? "" : " · Preview"}`;
  const step = new URLSearchParams(location.search).get("step"), moved = screens[state.at]?.section !== state.section;
  if (Number.isInteger(state.section) && moved) state.at = Math.max(0, screens.findIndex((s) => s.section === state.section)); // the problem gained or lost a screen since
  if (!step) return go(state.at);
  await jumpTo(Number(step));
  history.replaceState(null, "", `/build?problem=${encodeURIComponent(id)}`); // refreshing must not jump again
})().catch((error) => {
  const link = el("a", "Go to Interview mode", "go"), missing = error.message === "404";
  link.href = missing ? `/interview?problem=${encodeURIComponent(id)}` : "/interview";
  $("ask").replaceChildren(el("h2", missing ? "This one isn't ready yet" : "The steps didn't load"),
    el("p", missing ? "You can still describe and defend a whole design in Interview mode." : "Refresh the page to try again.", "lead"), link);
  $("path").hidden = true;
});
