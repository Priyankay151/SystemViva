"use strict";
// Steps 4 to 10: data, API calls, the design, its choices, failures, running it and security. It uses the helpers in build.js.
// Everything here follows the numbers and features the learner chose in the first three steps.
let design = null, run = null, designFor = "", runFor = "";
const PARTS = { lb: "Load balancers", app: "App servers", queue: "Queue servers", worker: "Workers", cache: "Cache servers", db: "Database servers per shard", shards: "Shards" };
// "per shard" only makes sense with more than one shard.
const partName = (p) => (p === "db" && state.counts.shards === 1 ? "Database servers" : PARTS[p]);
const cacheAt = () => design.parts.findIndex((p) => p.text === "Cache");
const hasCache = () => state.parts.includes(cacheAt()) || design.parts[cacheAt()]?.kind === "core"; // a part that the design can't work without is always in it
const ourSizes = () => design.sizes[hasCache() ? "cache" : "plain"];
const questions = () => [...design.questions, ...(run?.questions ?? [])];
const question = (key) => questions().find((q) => q.id === key);
const FACT = { ours: "Right.", fine: "Close.", poor: "Not this one." };

// What the server needs to know: the learner's numbers, target and features.
const decided = () => ({ assumptions: inputs(), target: fromGoals().target ?? null, kept: state.features, choices: Object.fromEntries(
  [...["fanout", "split", "stored", "large"].map((key) => [key, state.choices[key]]), ["availability", state.goals.availability], ["consistency", state.goals.consistency], ["cached", state.counts ? Number(state.counts.cache > 0) : undefined]].filter(([, n]) => Number.isInteger(n))) });

// The complete diagram shows these two only if the learner included them.
const extras = () => (design && state.ticked.parts ? Object.fromEntries([["cdn", "CDN"], ["files", "Object storage"]].map(([key, name]) => [key, Number(state.parts.some((i) => design.parts[i]?.text === name))])) : {});

async function loadDesign() {
  if (!lesson.design) return;
  const now = JSON.stringify(decided()), later = { ...decided(), counts: state.counts, choices: { ...decided().choices, ...Object.fromEntries(["split", "off_call", "saved", "reads", "confirm", "own_post", "deletes", "database", "photo"].filter((key) => key in state.choices).map((key) => [key, state.choices[key]])), ...extras() } };
  const [first, second] = await Promise.all([
    now === designFor ? design : post(`/api/practice/${encodeURIComponent(id)}/design`, decided()),
    !lesson.run ? null : JSON.stringify(later) === runFor ? run : post(`/api/practice/${encodeURIComponent(id)}/run`, later)]);
  [design, run, designFor, runFor] = [first, second, now, JSON.stringify(later)];
  // A saved choice may no longer exist, for example after leaving out "Turn a link off".
  for (const key of Object.keys(state.choices)) if (!question(key)?.options[state.choices[key]]) delete state.choices[key];
  state.fields = state.fields.filter((i) => design.fields[i]);
  state.parts = state.parts.filter((i) => design.parts[i]);
  for (const key of ["watch", "protect"]) state[key] = state[key].filter((i) => run?.[key][i]);
}

// Our choices for the design steps before `target` that the learner hasn't done. See jumpTo in build.js.
// One step at a time, because the options in a step depend on the choices before it.
async function fillDesign(target) {
  let filled = false;
  const tick = (key, items) => {
    if (state.ticked[key]) return;
    state[key] = items.flatMap((item, i) => (item.kind === "core" || item.kind === "ours" ? [i] : []));
    state.ticked[key] = filled = true;
  };
  for (let section = 3; section < target; section++) {
    if (section === 3) tick("fields", design.fields);
    if (section === 5) {
      const first = design.questions.find((q) => q.first); // the components follow from this choice
      if (first && !(first.id in state.choices)) { state.choices[first.id] = first.options.findIndex((o) => o.fit === "ours"); filled = true; await loadDesign(); }
      tick("parts", design.parts);
      if (!state.counts) {
        state.counts = { lb: 1, app: 1, queue: 0, worker: 0, cache: 0, db: 1, shards: 1 };
        for (const r of ourSizes()) { state.counts[r.part] = r.copies; if (r.part === "db") state.counts.shards = r.shards; }
        state.tested = filled = true;
      }
      await loadDesign();
    }
    if (section === 8 && run) tick("watch", run.watch);
    for (const q of questions()) if (sections[section] === q.section && (level !== "beginner" || !q.experienced) && !(q.id in state.choices)) {
      state.choices[q.id] = q.options.findIndex((o) => o.fit === "ours");
      filled = true;
    }
    await loadDesign();
  }
  return filled;
}

function designScreens() {
  const mine = (section) => questions().filter((q) => q.section === section && (level !== "beginner" || !q.experienced));
  const ask = (section, number, first = false) => mine(section).filter((q) => Boolean(q.first) === first).map((q, i, all) => ({ section: number, key: q.id, draw: () => chooseOne(q.id, i, all.length) }));
  const write = (key, number) => (level === "beginner" ? [] : [{ section: number, draw: () => explain([...design.writes, ...(run?.writes ?? [])].find((w) => w.id === key)) }]);
  return [
    { section: 3, draw: () => tickItems("fields", `Which fields does each ${design.record} need?`, `Store only what a requirement needs. Every field is repeated for every ${design.record.split(" ")[0]}.`, "Select the fields to store") },
    ...ask("Data model", 3), ...ask("API calls", 4),
    ...(design.parts.length ? [
    ...ask("High-level design", 5, true),
    { section: 5, draw: () => tickItems("parts", "Which components does it need?", "Choose the simplest design that meets your peak QPS and storage.", "Select the components") },
    { section: 5, draw: howMany }, ...ask("High-level design", 5), ...(run ? [{ section: 5, key: "follow", draw: follow }] : []), ...write("why_parts", 5),
    ...ask("Choices", 6), ...write("defend", 6)] : []),
    ...(run ? [
      ...ask("Failures and growth", 7), ...write("fix_limits", 7),
      { section: 8, draw: () => tickItems("watch", "Which metrics would you monitor?", "Choose the ones that show a problem before your users report it.", "Select the metrics") }, ...ask("Running it", 8),
      ...ask("Security and constraints", 9),
      ...(level === "beginner" ? [] : [{ section: 9, draw: () => tickItems("protect", "Which other security measures would you include?", "Think about data in transit, unsafe input and privacy.", "Select the measures") }]),
      ...write("sum_up", 9), { section: 9, key: "recap", draw: recap },
    ] : []),
  ];
}

function designSoFar(group) {
  if (!design) return;
  if (state.ticked.fields) group(design.record[0].toUpperCase() + design.record.slice(1), state.fields.map((i) => [design.fields[i].text]));
  const picked = (section) => questions().filter((q) => q.section === section && q.id in state.choices && !q.fact).map((q) => [q.options[state.choices[q.id]].keep]);
  const show = (title, lines) => { if (lines.length) group(title, lines); };
  show("Data model", picked("Data model"));
  show("API", picked("API calls"));
  if (state.counts) show("Your design", Object.keys(PARTS).filter((p) => state.counts[p] && !(p === "shards" && state.counts[p] === 1)).map((p) => [`${partName(p)}:`, state.counts[p].toLocaleString("en")]));
  show(design.so_far ?? "Consistency and replication", picked("High-level design"));
  show("Choices", picked("Choices"));
  show("Scaling", picked("Failures and growth"));
  if (run && state.ticked.watch) show("Monitoring", state.watch.map((i) => [run.watch[i].text]));
  show("Operations", picked("Running it"));
  show("Security", [...picked("Security and constraints"), ...(run && state.ticked.protect ? state.protect.map((i) => [run.protect[i].text]) : [])]);
}

function tickItems(key, title, lead, legend) {
  const items = (run && run[key]) || design[key], box = el("fieldset", "", "ticks"), feedback = el("div"), next = actions(Boolean(state.ticked[key]));
  feedback.setAttribute("role", "status");
  box.append(el("legend", legend));
  const rows = items.map((item, i) => {
    const row = el("div", "", "tick"), tick = el("input"), words = el("label", item.text), says = el("div");
    tick.type = "checkbox"; tick.id = `${key}${i}`; words.htmlFor = tick.id; tick.checked = state[key].includes(i);
    words.append(says);
    const compare = () => {
      const [mark, style] = {
        core: tick.checked ? ["Yes.", "core"] : ["You need this one.", "missed"], ours: tick.checked ? ["Yes.", "core"] : ["We include this one.", "missed"],
        extra: tick.checked ? ["Not needed yet.", "ours"] : ["Fine to leave out.", "core"], poor: tick.checked ? ["Better to leave this out.", "missed"] : ["Right to leave out.", "core"],
      }[item.kind];
      says.replaceChildren(el("span", mark, `mark ${style}`), ` ${item.note}`);
    };
    tick.addEventListener("change", () => {
      state[key] = items.map((_, n) => n).filter((n) => $(`${key}${n}`).checked);
      if (key === "parts") state.counts = null; // a different drawing needs testing again
      save();
      if (state.ticked[key]) { compare(); soFar(); }
    });
    row.append(tick, words); box.append(row);
    if (state.ticked[key]) compare();
    return compare;
  });
  const check = button("Compare with ours", () => {
    state.ticked[key] = true; save(); rows.forEach((compare) => compare()); soFar();
    check.remove(); next.querySelector("#next").disabled = false;
    feedback.replaceChildren(el("p", "You can still change your mind."));
  });
  return [el("h2", title), el("p", lead, "lead"), box, ...(state.ticked[key] ? [] : [check]), feedback, next];
}

function chooseOne(key, i, count) {
  const q = question(key), list = el("ul", "", "options"), next = actions(key in state.choices);
  let all = false;
  const draw = () => list.replaceChildren(...q.options.map((option, n) => {
    const item = el("li"), mine = state.choices[key] === n, pick = button("", () => {
      // The components follow from this choice, so a new answer starts them again.
      if (key === design.restart && state.choices[key] !== n) { state.counts = null; state.tested = false; state.parts = []; delete state.ticked.parts; }
      state.choices[key] = n;
      save(); draw(); soFar(); list.querySelector("[aria-pressed=true]").focus();
      next.querySelector("#next").disabled = false; more.hidden = all;
    });
    pick.setAttribute("aria-pressed", String(mine));
    pick.append(el("strong", option.text));
    if (mine || all) {
      const says = el("span", "", "note-line");
      says.append(el("span", q.fact ? FACT[option.fit] : mine ? FIT[option.fit] : { ours: "Our choice.", fine: "Also fine.", possible: "Possible.", poor: "Not a good fit here." }[option.fit], `mark ${option.fit}`), " ", option.effect);
      pick.append(says);
    }
    item.append(pick);
    if ((mine || all) && option.rows.length) {
      const facts = el("dl", "", "facts");
      for (const [need, answer] of option.rows) facts.append(el("dt", need), el("dd", answer));
      item.append(facts);
    }
    return item;
  }));
  const more = button("Compare all the options", () => { all = true; draw(); more.hidden = true; }, "quiet");
  more.hidden = !(key in state.choices);
  draw();
  const needs = q.options[0].rows.slice(0, -1).map(([need]) => need), must = el("ul");
  must.append(...needs.map((need) => el("li", need)));
  return [el("p", q.first ? `${q.section}, first decision` : `${q.section}, question ${i + 1} of ${count}`, "count"), el("h2", q.ask), ...(q.given ? [el("p", q.given, "lead")] : []),
    ...(needs.length ? [el("h3", "Compare them on"), must] : []), list, more, next];
}

// With `pick`, each component is a button, so that the learner can send a request through the diagram.
function drawing(counts, pick) {
  const box = el("div", "", "drawing"), part = (name, count, more = "") => {
    const at = { "Load balancer": "lb", "App server": "app", Queue: "queue", Worker: "worker", Cache: "cache", Database: "db" }[name], node = pick && at ? button("", () => pick(at)) : el("div");
    if (at) node.dataset.at = at;
    node.className = `part ${{ "Cache": "fast", Queue: "fast", "Database": "data", "Object storage": "data", "App server": "compute", Worker: "compute" }[name] ?? "traffic"}`;
    node.append(el("strong", name));
    if (count) node.append(el("span", `× ${count.toLocaleString("en")}${more}`));
    return node;
  };
  const arrow = () => { const a = el("span", "→", "arrow"); a.setAttribute("aria-hidden", "true"); return a; }, stores = el("div", "", "stores");
  if (counts.cache) stores.append(part("Cache", counts.cache));
  stores.append(part("Database", counts.db, counts.shards > 1 ? ` on each of ${counts.shards.toLocaleString("en")} shards` : ""));
  box.append(part("Users"), arrow(), part("Load balancer", counts.lb), arrow(), part("App server", counts.app), arrow(), stores);
  // Other paths get a line of their own, so that each line can be read from left to right.
  const all = el("div"), line = (title, ...nodes) => { const row = el("div", "", "drawing"); row.append(...nodes.flatMap((n, i) => (i ? [arrow(), n] : [n]))); all.append(el("p", title, "count"), row); };
  const uses = (name) => state.parts.some((i) => design.parts[i].text === name), files = ["CDN", "Object storage"].filter(uses);
  all.append(box);
  if (counts.queue) line("After a post is saved. The worker also reads the followers from the database.", part("App server"), part("Queue", counts.queue), part("Worker", counts.worker), part("Cache"));
  if (files.length) line("Photos", part("Users"), ...files.map((name) => part(name)));
  return all.children.length > 1 ? all : box;
}

function howMany() {
  const form = el("form"), fields = el("div", "", "counts"), picture = el("div"), says = el("div"), hints = el("ol", "", "hints"), next = actions(Boolean(state.tested && state.counts));
  const wanted = Object.keys(PARTS).filter((p) => design.limits[p] && (p !== "cache" || hasCache()));
  const unused = design.unused && state.parts.some((i) => ["Message queue", "Worker"].includes(design.parts[i].text));
  const added = design.parts.filter((p, i) => p.kind === "core" && !state.parts.includes(i)).map((p) => p.text.toLowerCase());
  const dropped = design.parts.filter((p, i) => p.kind === "poor" && state.parts.includes(i)).length;
  says.id = "feedback"; says.setAttribute("role", "status"); form.noValidate = true;
  for (const p of wanted) {
    const field = el("div", "", "field"), label = el("label", PARTS[p]), input = el("input"), help = el("small", design.limits[p]);
    input.type = "number"; input.min = 1; input.step = 1; input.id = `n-${p}`; label.htmlFor = input.id; input.value = state.counts?.[p] || 1;
    help.id = `${input.id}-help`; input.setAttribute("aria-describedby", help.id);
    input.addEventListener("input", () => { const now = read(); if (now) picture.replaceChildren(drawing(now)); says.replaceChildren(); });
    field.append(label, input, help); fields.append(field);
  }
  function read() {
    const counts = { lb: 1, app: 1, queue: 0, worker: 0, cache: 0, db: 1, shards: 1 };
    for (const p of wanted) counts[p] = Number(fields.querySelector(`#n-${p}`).value);
    return wanted.every((p) => Number.isInteger(counts[p]) && counts[p] >= 1 && counts[p] <= (p === "db" ? 10 : 10_000_000)) ? counts : null;
  }
  const run = async () => {
    const counts = read();
    if (!counts) return says.replaceChildren(el("p", "Use whole numbers from 1. Each shard can have up to 10 database servers.", "wrong"));
    check.disabled = true;
    try {
      const result = await post(`/api/practice/${encodeURIComponent(id)}/design/test`, { ...decided(), counts });
      const list = el("ul", "", "checks");
      list.append(...result.checks.map((c) => { const item = el("li", "", c.kind); item.append(el("strong", { works: "Works: ", watch: "Good to know: ", breaks: "Risk: " }[c.kind]), c.say); return item; }));
      says.replaceChildren(el("p", !result.passed ? "This design has a risk. Change it and test again, or continue as it is." : result.checks.some((c) => c.kind === "watch") ? "Your design works at peak. There is something to improve." : "Your design works.", result.passed ? "good" : "wrong"), list);
      if (result.passed) says.append(...explainSizes());
      says.append(...whatIf(result.scenarios));
      state.counts = counts; state.tested = true; save(); soFar();
      help.hidden = result.passed; next.querySelector("#next").disabled = false; // the sizes are estimates, so a test never blocks anyone
    } catch (error) { says.replaceChildren(el("p", error.message, "wrong")); }
    check.disabled = false;
  };
  const explainSizes = () => {
    const list = el("dl", "", "results");
    for (const r of ourSizes()) list.append(el("dt", `${r.name}: ${r.copies.toLocaleString("en")}${r.part === "db" ? " servers" : ""}${r.shards > 1 ? " of each shard" : ""}`),
      el("dd", `${r.why}, plus ${r.spares.toLocaleString("en")}${r.part === "db" ? (r.spares === 1 ? " standby" : " standbys") : r.spares === 1 ? " spare" : " spares"}${r.shards > 1 ? " of each" : ""}.`));
    return [el("h3", "How we sized it"), el("p", design.sized ?? "Divide the peak QPS by what one server handles, and round up. For the database, do the same with storage, and use the larger result. Then add spares, so that one failure doesn't stop the system. Our rule of thumb is one spare for every ten servers, and at least one. For a 99.99% target, we add a second standby. Yours can differ, and real teams load-test.", "why"), list];
  };
  // One change at a time, to see which components it affects.
  const whatIf = (cases) => {
    const row = el("div", "", "row"), shown = el("div");
    shown.setAttribute("role", "status");
    row.append(...cases.map((c) => {
      const pick = button(c.name, () => {
        for (const other of row.children) other.setAttribute("aria-pressed", String(other === pick));
        const list = el("dl", "", "change");
        for (const r of c.rows) list.append(el("dt", r.name), el("dd", r.now === r.then ? "No change" : `${r.now === "none" ? "None" : `About ${r.now}`} → about ${r.then}`, r.now === r.then ? "same" : "changes"));
        shown.replaceChildren(el("p", c.lesson), list);
      });
      pick.setAttribute("aria-pressed", "false");
      return pick;
    }));
    return [el("h3", "What if something changes?"), el("p", `Guess which components change, then choose one to see. The counts are our sizes for your numbers, so yours may differ.${(design.restart ? design.key_note : ["poor", "possible"].includes(question("split")?.options[state.choices.split]?.fit)) ? ` They use the ${design.shard_key ?? "short code"} as the shard key.` : ""}`, "why"), row, shown];
  };
  const check = el("button", "Test my design", "solid");
  const drawHints = () => {
    const used = state.hints.howMany ?? 0;
    hints.replaceChildren(...[design.hint, ourSizes().map((r) => `${r.name}: ${r.why}`).join(". ") + ". This has no redundancy yet."].slice(0, used).map((h) => el("li", h)));
    help.textContent = ["Give me a hint", "Give me a bigger hint"][used] ?? "Show me the answer";
  };
  const help = button("", () => {
    const used = state.hints.howMany ?? 0;
    if (used < 2) { state.hints.howMany = used + 1; save(); return drawHints(); }
    for (const r of ourSizes()) { fields.querySelector(`#n-${r.part}`).value = r.copies; if (r.part === "db") fields.querySelector("#n-shards").value = r.shards; }
    picture.replaceChildren(drawing(read()));
    run();
  });
  drawHints();
  const row = el("div", "", "row");
  row.append(check, help); form.append(fields, picture, row);
  form.addEventListener("submit", (event) => { event.preventDefault(); run(); });
  picture.append(drawing(read()));
  if (state.counts) run();
  return [el("h2", "How many servers of each type?"), el("p", "Enter your counts. A rough guess is fine. Our simulator sends your peak QPS through the design, then fails one server of each type.", "lead"),
    ...(added.length ? [el("p", `We added what the design can't work without: ${added.join(", ")}.`, "note")] : []),
    ...(design.key_note ? [el("p", design.key_note, "note")] : []),
    ...(unused ? [el("p", design.unused, "note")] : []),
    ...(dropped ? [el("p", "We left the queue out of this diagram, because a URL must be saved before we return it.", "note")] : []), form, hints, says, next];
}

// The learner sends each request through their own design, by choosing the component that it reaches next.
function follow() {
  let walk = 0, at = 0;
  const walks = run.walks.filter((w) => level !== "beginner" || !w.experienced), past = el("div");
  const NAME = { lb: "Load balancer", app: "App server", queue: "Queue", worker: "Worker", cache: "Cache", db: "Database" }, next = actions(Boolean(state.followed));
  const title = el("h3"), start = el("p"), ask = el("p", "", "asks"), says = el("div"), path = el("ol", "", "path"), row = el("div", "", "row");
  says.setAttribute("role", "status");
  const picture = drawing(state.counts, (part) => {
    const hop = walks[walk].hops[at];
    if (!hop) return;
    if (part === hop.at) return arrive();
    const all = walks[walk].hops, been = all.slice(0, at).some((h) => h.at === part), later = all.slice(at).some((h) => h.at === part);
    // A component that this request never reaches must not sound as if it comes later.
    says.replaceChildren(el("p", hop.not_yet[part] ?? (been ? `The request has already reached the ${NAME[part].toLowerCase()}.` : later ? "Not yet. Follow the arrows: another component comes first." : all.map((h) => h.not_yet[part]).find(Boolean) ?? "This request doesn't go there."), "wrong"));
  });
  const help = button("Show me the next one", () => arrive());
  function add(hop) {
    const item = el("li");
    item.append(el("strong", NAME[hop.at] + (hop.load && `: ${hop.load}`)), el("p", hop.says));
    path.append(item);
  }
  function arrive() {
    const now = walks[walk], hop = now.hops[at];
    add(hop);
    says.replaceChildren(el("p", `${NAME[hop.at]}. ${hop.says}`, "heard"));
    at += 1;
    show();
    if (at < now.hops.length) return terms();
    const done = el("li");
    done.append(el("strong", now.hops.some((h) => h.at === "worker") ? "In the end" : "Back to the user"), el("p", now.end));
    path.append(done, el("li", now.lesson, "lesson"));
    says.replaceChildren(el("p", `${hop.says} ${now.end} ${now.lesson}`, "heard"));
    if (walk + 1 < walks.length) {
      const more = button(`Now trace ${walks[walk + 1].name}`, () => { keep(now); walk += 1; begin(); terms(); picture.querySelector("button").focus(); }, "solid");
      row.replaceChildren(more); path.after(row);
      more.focus();
    } else {
      row.replaceChildren();
      state.followed = true; save();
      next.querySelector("#next").disabled = false; next.querySelector("#next").focus();
    }
    terms();
  }
  function show() {
    const now = walks[walk], here = now.hops[at - 1]?.at;
    ask.textContent = now.hops[at]?.ask ?? "";
    for (const node of picture.querySelectorAll("[data-at]")) {
      node.classList.toggle("been", now.hops.slice(0, at).some((h) => h.at === node.dataset.at));
      node.classList.toggle("here", node.dataset.at === here);
    }
  }
  // The last request stays one click away, so the two paths can be compared.
  function keep(now) {
    const box = el("details"), list = el("ol", "", "path");
    list.append(...path.childNodes);
    box.append(el("summary", `What happened: ${now.name}`), list);
    past.append(box);
  }
  function begin() {
    const now = walks[walk];
    at = 0;
    title.textContent = `${walk + 1} of ${walks.length}: trace ${now.name}`; start.textContent = now.start;
    says.replaceChildren(); path.replaceChildren(); row.replaceChildren(help); path.before(row);
    // Every request starts the same way, so after the first one we fill that part in.
    while (walk && ["lb", "app"].includes(now.hops[at]?.at)) add(now.hops[at++]);
    show();
  }
  const body = el("div");
  body.append(title, start, picture, ask, says, row, path, past);
  begin();
  return [el("h2", "Trace a request through your design"), el("p", "Choose the component that the request reaches next. The QPS counts only this kind of request, at your peak.", "lead"), body, next];
}

// The last screen of the ten: what they built, worked out by our server, and any choice worth another look.
function recap() {
  state.fixing = false;
  const list = el("dl", "", "results"), again = el("ul", "", "again");
  for (const [title, text] of run.recap) list.append(el("dt", title), el("dd", text));
  const weak = [
    ...lesson.goals.filter((g) => g.kind in state.goals && chosen(g.kind).fit === "poor").map((g) => ({ key: g.kind, text: chosen(g.kind).keep, why: chosen(g.kind).effect })),
    ...questions().filter((q) => !q.fact && q.options[state.choices[q.id]]?.fit === "poor").map((q) => ({ key: q.id, text: q.options[state.choices[q.id]].keep, why: q.options[state.choices[q.id]].effect })),
  ].filter((w) => screens.some((s) => s.key === w.key));
  again.append(...weak.map((w) => {
    const item = el("li");
    item.append(el("strong", w.text), el("p", w.why), button("Change this", () => { state.fixing = true; go(screens.findIndex((s) => s.key === w.key)); }, "quiet"));
    return item;
  }));
  return [el("h2", "Your design in one page"), el("p", "Close an interview the same way: the design, its trade-offs, its bottleneck and how you would scale it.", "lead"), list,
    ...(weak.length ? [el("h3", "Worth another look"), again] : [el("p", "None of your decisions is a poor fit for this problem.", "good")]), button("See the complete diagram", () => showDiagram(run.diagram, "Your complete design", level), "solid"), actions(true, "Finish")];
}
