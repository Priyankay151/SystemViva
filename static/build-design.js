"use strict";
// Steps 4 to 10: data, API calls, the design, its choices, failures, running it and security. It uses the helpers in build.js.
// Everything here follows the numbers and features the learner chose in the first three steps.
let design = null, run = null, designFor = "", runFor = "";
const PARTS = { lb: "Load balancers", app: "App servers", cache: "Caches", db: "Copies of the database", shards: "Shards" };
const cacheAt = () => design.parts.findIndex((p) => p.text === "Cache");
const hasCache = () => state.parts.includes(cacheAt());
const ourSizes = () => design.sizes[hasCache() ? "cache" : "plain"];
const questions = () => [...design.questions, ...(run?.questions ?? [])];
const question = (key) => questions().find((q) => q.id === key);
const FACT = { ours: "Right.", poor: "Not this one." };

// What the server needs to know: the learner's numbers, target and features.
const decided = () => ({ assumptions: inputs(), target: fromGoals().target ?? null, kept: state.features });

async function loadDesign() {
  if (!lesson.design) return;
  const now = JSON.stringify(decided()), later = { ...decided(), counts: state.counts, choices: "saved" in state.choices ? { saved: state.choices.saved } : {} };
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

function designScreens() {
  const mine = (section) => questions().filter((q) => q.section === section && (level !== "beginner" || !q.experienced));
  const ask = (section, number) => mine(section).map((q, i, all) => ({ section: number, key: q.id, draw: () => chooseOne(q.id, i, all.length) }));
  const write = (key, number) => (level === "beginner" ? [] : [{ section: number, draw: () => explain([...design.writes, ...(run?.writes ?? [])].find((w) => w.id === key)) }]);
  return [
    { section: 3, draw: () => tickItems("fields", "What must you keep for each link?", "Keep only what something needs. Every field is stored for every link.", "Tick what to store") },
    ...ask("Data model", 3), ...ask("API calls", 4),
    { section: 5, draw: () => tickItems("parts", "Which parts does it need?", "Draw the simplest design that works for your numbers.", "Tick the parts to use") },
    { section: 5, draw: howMany }, ...ask("High-level design", 5), ...write("why_parts", 5),
    ...ask("Choices", 6), ...write("defend", 6),
    ...(run ? [
      ...ask("Failures and growth", 7), ...write("fix_limits", 7),
      { section: 8, draw: () => tickItems("watch", "How would you know it broke?", "Choose what to watch, so you find a problem before your users tell you.", "Tick what to watch") }, ...ask("Running it", 8),
      ...ask("Security and constraints", 9),
      ...(level === "beginner" ? [] : [{ section: 9, draw: () => tickItems("protect", "What else would you do?", "Think about what could be stolen, leaked or misused.", "Tick what to include") }]),
      ...write("sum_up", 9), { section: 9, key: "recap", draw: recap },
    ] : []),
  ];
}

function designSoFar(group) {
  if (!design) return;
  if (state.ticked.fields) group("Each link keeps", state.fields.map((i) => [design.fields[i].text]));
  const picked = (section) => questions().filter((q) => q.section === section && q.id in state.choices && !q.fact).map((q) => [q.options[state.choices[q.id]].keep]);
  const show = (title, lines) => { if (lines.length) group(title, lines); };
  show("Data", picked("Data model"));
  show("Calls", picked("API calls"));
  if (state.counts) show("Your design", Object.keys(PARTS).filter((p) => state.counts[p] && !(p === "shards" && state.counts[p] === 1)).map((p) => [`${PARTS[p]}:`, state.counts[p].toLocaleString("en")]));
  show("How it works", picked("High-level design"));
  show("Choices", picked("Choices"));
  show("As it grows", picked("Failures and growth"));
  if (run && state.ticked.watch) show("You watch", state.watch.map((i) => [run.watch[i].text]));
  show("Running it", picked("Running it"));
  show("Staying safe", [...picked("Security and constraints"), ...(run && state.ticked.protect ? state.protect.map((i) => [run.protect[i].text]) : [])]);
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
  return [el("p", `${q.section}, question ${i + 1} of ${count}`, "count"), el("h2", q.ask),
    ...(needs.length ? [el("h3", "Compare them on"), must] : []), list, more, next];
}

function drawing(counts) {
  const box = el("div", "", "drawing"), part = (name, count, more = "") => {
    const node = el("div", "", `part ${{ "Cache": "fast", "Database": "data", "App server": "compute" }[name] ?? "traffic"}`);
    node.append(el("strong", name));
    if (count) node.append(el("span", `× ${count.toLocaleString("en")}${more}`));
    return node;
  };
  const arrow = () => { const a = el("span", "→", "arrow"); a.setAttribute("aria-hidden", "true"); return a; }, stores = el("div", "", "stores");
  if (counts.cache) stores.append(part("Cache", counts.cache));
  stores.append(part("Database", counts.db, counts.shards > 1 ? ` on each of ${counts.shards.toLocaleString("en")} shards` : ""));
  box.append(part("Users"), arrow(), part("Load balancer", counts.lb), arrow(), part("App server", counts.app), arrow(), stores);
  return box;
}

function howMany() {
  const form = el("form"), fields = el("div", "", "counts"), picture = el("div"), says = el("div"), hints = el("ol", "", "hints"), next = actions(Boolean(state.tested && state.counts));
  const wanted = Object.keys(PARTS).filter((p) => p !== "cache" || hasCache());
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
    const counts = { lb: 1, app: 1, cache: 0, db: 1, shards: 1 };
    for (const p of wanted) counts[p] = Number(fields.querySelector(`#n-${p}`).value);
    return wanted.every((p) => Number.isInteger(counts[p]) && counts[p] >= 1 && counts[p] <= (p === "db" ? 10 : 10_000_000)) ? counts : null;
  }
  const run = async () => {
    const counts = read();
    if (!counts) return says.replaceChildren(el("p", "Use whole numbers from 1. A database can have up to 10 copies.", "wrong"));
    check.disabled = true;
    try {
      const result = await post(`/api/practice/${encodeURIComponent(id)}/design/test`, { ...decided(), counts });
      const list = el("ul", "", "checks");
      list.append(...result.checks.map((c) => { const item = el("li", "", c.ok ? "ok" : "no"); item.append(el("strong", c.ok ? "Works: " : "Problem: "), c.say); return item; }));
      says.replaceChildren(el("p", result.passed ? "Your design works." : "Not yet. Fix the problems, then test again.", result.passed ? "good" : "wrong"), list);
      if (result.passed) says.append(...(result.extra ? [el("p", result.extra)] : []), ...explainSizes());
      state.counts = counts; state.tested = result.passed || state.tested; save(); soFar();
      if (result.passed) { help.hidden = true; next.querySelector("#next").disabled = false; }
    } catch (error) { says.replaceChildren(el("p", error.message, "wrong")); }
    check.disabled = false;
  };
  const explainSizes = () => {
    const list = el("dl", "", "results");
    for (const r of ourSizes()) list.append(el("dt", `${r.name}: ${r.copies.toLocaleString("en")}${r.part === "db" ? " copies" : ""}${r.shards > 1 ? " of each shard" : ""}`),
      el("dd", `${r.why}, plus ${r.spares.toLocaleString("en")} spare${r.part === "db" ? (r.spares === 1 ? " copy" : " copies") : r.spares === 1 ? "" : "s"}${r.shards > 1 ? " of each" : ""}.`));
    return [el("h3", "How we worked it out"), list, el("p", "We assume each server works 99% of the time, and that servers fail separately. A standby also needs a minute or two to take over. Real teams test this.", "why")];
  };
  const check = el("button", "Test my design", "solid");
  const drawHints = () => {
    const used = state.hints.howMany ?? 0;
    hints.replaceChildren(...[design.hint, ourSizes().map((r) => `${r.name}: ${r.why}`).join(". ") + ". These have no spares yet."].slice(0, used).map((h) => el("li", h)));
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
  return [el("h2", "How many of each?"), el("p", "Enter your counts, and our simulator will send your busiest traffic through the design and break each part in turn.", "lead"),
    ...(added.length ? [el("p", `We added what you left out, because it can't work without: ${added.join(", ")}.`, "note")] : []),
    ...(dropped ? [el("p", "We left the queue out of this drawing, because links must be saved before people get them.", "note")] : []), form, hints, says, next];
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
  return [el("h2", "Your design in one page"), el("p", "In an interview, end like this: what you built, what it gives up, where it breaks first, and what you'd do next.", "lead"), list,
    ...(weak.length ? [el("h3", "Worth another look"), again] : [el("p", "None of your choices are a poor fit for this problem.", "good")]), button("See the complete diagram", () => showDiagram(run.diagram, "Your complete design", level), "solid"), actions(true, "Finish")];
}
