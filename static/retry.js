"use strict";
// The changed retry problem, after step 10. One requirement changes: the learner predicts which components need more
// capacity, updates their counts, and compares. Their original design is never changed here. Used by build.js.
const MORE = { more: "Needs more", same: "Stays the same", close: "Either answer" };
let retry = null, retried = null, retryFor = "", retriedFor = "";
const mine = () => state.retry?.[state.retry.change]; // what they did for the change they picked
const change = () => retry.changes.find((c) => c.id === state.retry.change);

const withReads = () => ({ ...decided(), choices: { ...decided().choices, ...(Number.isInteger(state.choices.reads) ? { reads: state.choices.reads } : {}) } });
function clearRetry(key) {
  delete state.words[`retry-${key}`]; delete state.words[`retry-${key}Done`];
  state.retry[key] = { guess: {}, counts: null, design: state.retry[key]?.design };
}

async function loadRetry() {
  if (!lesson.retry || !state.counts || (state.reached ?? 0) < ready()) return;
  const body = { ...withReads(), counts: state.counts, change: state.retry?.change ?? "" }, now = JSON.stringify(body), path = `/api/practice/${encodeURIComponent(id)}/retry`;
  // Predictions belong to one design. If the design or the numbers changed since, that change starts again.
  const design = JSON.stringify([decided(), state.counts, state.choices.reads]);
  for (const key of Object.keys(state.retry ?? {})) if (state.retry[key]?.guess && state.retry[key].design !== design) {
    if (Object.keys(state.retry[key].guess).length) state.retry.restarted = true;
    clearRetry(key); state.retry[key].design = design;
  }
  if (now !== retryFor) { retry = await post(path, body); retryFor = now; }
  if (state.retry && !retry.changes.some((c) => c.id === state.retry.change)) delete state.retry; // saved before this change was removed
  if (!mine()?.counts) { retried = null; retriedFor = ""; return; }
  const full = { ...body, later: mine().counts, guesses: mine().guess };
  if (JSON.stringify(full) !== retriedFor) { retried = await post(path, full); retriedFor = JSON.stringify(full); }
}

function retryScreens() {
  if (!lesson.retry) return [];
  const on = (key, draw) => ({ section: ready(), key, draw: () => (retry && state.counts && (key === "retry" || mine()) ? draw() : noDesign()) });
  return [on("retry", pickChange), on("retry-guess", predict), ...(level === "beginner" ? [] : [on("retry-why", whyFirst)]), on("retry-size", resize), on("retry-result", compareRetry)];
}
const toRetry = (key) => go(Math.max(screens.findIndex((s) => s.key === key), screens.findIndex((s) => s.key === "retry")));
// The later screens need predictions. If a changed design cleared them, the learner predicts again first.
const predicted = () => Boolean(retry && mine() && retry.parts.every((p) => p.id in mine().guess));
const checkedRetry = (to) => (["retry-why", "retry-size", "retry-result"].includes(screens[to]?.key) && !predicted() ? screens.findIndex((s) => s.key === (mine() ? "retry-guess" : "retry")) : to);

function noDesign() {
  const row = el("div", "", "actions");
  if (state.counts) row.append(button("Choose a change", () => toRetry("retry"), "go"));
  else row.append(button("Go to step 6", () => go(screens.findIndex((s) => s.section === 5)), "go"));
  return [el("h2", "The requirements changed"), el("p", state.counts ? "Choose what changes first." : "You changed your components, so test your design in step 6 again. Then come back here.", "lead"), ...restarted(), row];
}

const restarted = () => (state.retry?.restarted ? [el("p", "Your original design changed, so your earlier predictions were cleared.", "note")] : []);
const said = () => { const box = el("blockquote", "", "said"); box.append(el("strong", "Interviewer: "), change().said); return box; };

function pickChange() {
  const list = el("ul", "", "options"), next = actions(Boolean(state.retry));
  list.append(...retry.changes.map((c) => {
    const item = el("li"), pick = button("", () => {
      state.retry = { ...state.retry, change: c.id };
      if (!state.retry[c.id]) clearRetry(c.id);
      state.retry[c.id].design ??= JSON.stringify([decided(), state.counts, state.choices.reads]);
      save(); render(); $("ask").querySelector(".options [aria-pressed=true]").focus();
    });
    pick.setAttribute("aria-pressed", String(state.retry?.change === c.id));
    pick.append(el("strong", c.name), el("span", c.said, "note-line"));
    if (state.retry?.[c.id]?.counts) pick.append(el("span", "You've tried this one.", "far"));
    item.append(pick);
    return item;
  }));
  return [el("h2", "The requirements changed"), el("p", "Interviewers often change one requirement near the end, to see if you know which parts of your design depend on it. Your original design stays as it is.", "lead"), ...restarted(), list, next];
}

function figuresTable() {
  const table = el("table", "", "sheet"), head = el("tr"), top = el("thead"), body = el("tbody");
  for (const title of ["Estimate", "Before", "Now"]) { const cell = el("th", title); cell.scope = "col"; head.append(cell); }
  for (const f of change().figures) {
    const row = el("tr"), first = el("th", f.name);
    first.scope = "row";
    row.append(first, el("td", f.now), el("td", f.changed ? f.then : "No change", f.changed ? "big" : "")); body.append(row);
  }
  top.append(head); table.append(top, body);
  return table;
}

function predict() {
  const list = el("div"), locked = predicted() && Boolean(mine().counts || mine().seen), next = actions();
  const check = () => { next.querySelector("#next").disabled = !retry.parts.every((p) => p.id in mine().guess); };
  list.append(...retry.parts.map((p) => {
    const block = el("section"), row = el("div", "", "row predict"), title = el("h3", p.name);
    title.id = `guess-${p.id}`; row.setAttribute("role", "group"); row.setAttribute("aria-labelledby", title.id);
    row.append(...["more", "same"].map((answer) => {
      const pick = button(MORE[answer], () => {
        mine().guess[p.id] = answer; delete state.retry.restarted; save(); check();
        for (const other of row.children) other.setAttribute("aria-pressed", String(other === pick));
      });
      pick.setAttribute("aria-pressed", String(mine().guess[p.id] === answer));
      pick.disabled = locked;
      return pick;
    }));
    block.append(title, el("p", `You have ${p.have}. ${p.limit}`), row);
    return block;
  }));
  check();
  return [el("h2", "Which components need more capacity?"), ...restarted(), said(), el("p", change().stays, "lead"), figuresTable(), el("h3", "Predict for each component"),
    ...(locked ? [el("p", "You've already seen some answers, so your predictions are kept.", "note")] : []), list, next];
}

function whyFirst() {
  const key = `retry-${state.retry.change}`, have = el("ul");
  if (state.words[`${key}Done`]) { mine().seen = true; save(); }
  have.append(...retry.parts.map((p) => el("li", `${p.name}: you have ${p.have}. ${p.limit}`)));
  const [heading, ...rest] = explain({ id: key, ask: "Which component is the bottleneck now, and why?", good_answer: change().bottleneck });
  return [heading, said(), figuresTable(), have, ...rest];
}

function checksList(checks) {
  const list = el("ul", "", "checks");
  list.append(...checks.map((c) => { const item = el("li", "", c.kind); item.append(el("strong", { works: "Works: ", watch: "Good to know: ", breaks: "Risk: " }[c.kind]), c.say); return item; }));
  return list;
}

function resize() {
  const LABEL = { lb: "Load balancers", app: "App servers", cache: "Cache servers (0 for no cache)", db: "Database servers per shard", shards: "Shards" };
  const form = el("form"), fields = el("div", "", "counts"), says = el("div"), next = actions(Boolean(mine().counts)), test = el("button", "Test my new design", "solid"), row = el("div", "", "row");
  const start = { ...state.counts, ...mine().counts };
  says.id = "feedback"; says.setAttribute("role", "status"); form.noValidate = true;
  for (const p of Object.keys(LABEL)) {
    const field = el("div", "", "field"), label = el("label", LABEL[p]), input = el("input"), help = el("small", `You had ${state.counts[p].toLocaleString("en")}. ${p === "db" ? "One is the primary. The others are standbys." : retry.limits[p === "shards" ? "db" : p]}`);
    input.type = "number"; input.min = p === "cache" ? 0 : 1; input.step = 1; input.id = `r-${p}`; label.htmlFor = input.id; input.value = start[p];
    help.id = `${input.id}-help`; input.setAttribute("aria-describedby", help.id);
    input.addEventListener("input", () => { says.replaceChildren(el("p", "Test your new counts to continue.")); next.querySelector("#next").disabled = true; });
    field.append(label, input, help); fields.append(field);
  }
  const show = () => says.replaceChildren(el("p", retried.passed ? "Your new design handles the change." : "This design has a risk. Change it and test again, or continue as it is.", retried.passed ? "good" : "wrong"), checksList(retried.checks),
    ...(retried.key_problem ? [el("p", "More shards can't fix this, because the problem is your shard key. To change it, go back to step 4. Or continue, and say in the interview that you would change it.", "note")] : []));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const counts = { ...state.counts }, before = mine().counts;
    for (const p of Object.keys(LABEL)) counts[p] = fields.querySelector(`#r-${p}`).value === "" ? NaN : Number(fields.querySelector(`#r-${p}`).value);
    if (!Object.keys(LABEL).every((p) => Number.isInteger(counts[p]) && counts[p] >= (p === "cache" ? 0 : 1) && counts[p] <= (p === "db" ? 10 : 10_000_000))) {
      return says.replaceChildren(el("p", "Use whole numbers from 1, or 0 for no cache. Each shard can have up to 10 database servers.", "wrong"));
    }
    test.disabled = true;
    try { mine().counts = counts; await loadRetry(); save(); show(); next.querySelector("#next").disabled = false; }
    catch (error) { mine().counts = before; says.replaceChildren(el("p", error.message, "wrong")); }
    test.disabled = false;
  });
  row.append(test); form.append(fields, row);
  if (retried) show();
  return [el("h2", "Update your design"), said(), el("p", "Change only what needs to change. Then our simulator sends the new traffic through your design.", "lead"), figuresTable(), form, says, next];
}

function compareRetry() {
  if (!retried) return noDesign();
  const mineFor = mine().design, before = state.counts, after = mine().counts, changed = el("ul");
  const LABEL = { lb: "Load balancers", app: "App servers", cache: "Cache servers", db: "Database servers per shard", shards: "Shards" };
  changed.append(...Object.keys(LABEL).filter((p) => before[p] !== after[p]).map((p) => el("li", `${LABEL[p]}: ${before[p].toLocaleString("en")} → ${after[p].toLocaleString("en")}`)));
  if (!changed.children.length) changed.append(el("li", "You changed nothing."));
  const right = retried.predictions.filter((p) => p.right).length, total = retried.predictions.length, list = el("ul", "", "again"), row = el("div", "", "actions"), sizes = el("details"), ours = el("ul");
  list.append(...retried.predictions.map((p) => {
    const item = el("li");
    item.append(el("strong", `${p.name}: ${MORE[p.need].toLowerCase()}`), " ", el("span", !p.guess ? "You didn't predict this one." : p.right ? "You predicted this." : `You predicted "${MORE[p.guess].toLowerCase()}".` , p.right ? "mark ours" : "mark poor"),
      el("p", p.why), el("p", p.load, "why"));
    if (p.review) item.append(button(`Review step ${p.step}: ${sections[p.step - 1]}`, () => { go(screens.findIndex((s) => s.section === p.step - 1)); }, "quiet"));
    return item;
  }));
  ours.append(...retried.sizes.map((r) => el("li", `${r.name}: ${r.copies.toLocaleString("en")}${r.shards > 1 ? ` on each of ${r.shards.toLocaleString("en")} shards` : ""}. ${r.why}, plus ${r.spares.toLocaleString("en")} ${r.part === "db" ? "standby" : "spare"}${r.spares === 1 ? "" : "s"}${r.shards > 1 ? " of each" : ""}.`)));
  sizes.append(el("summary", "See our sizes for this change"), el("p", "They use the short code as the shard key. Yours can differ.", "why"), ours);
  const other = retry.changes.find((c) => c.id !== state.retry.change && !state.retry[c.id]?.counts), link = el("a", "Try Interview mode", other ? "quiet" : "go");
  link.href = `/interview?problem=${encodeURIComponent(id)}`;
  if (other) row.append(button(`Try the other change: ${other.name}`, () => { state.retry.change = other.id; if (!state.retry[other.id]) clearRetry(other.id); state.retry[other.id].design ??= mineFor; toRetry("retry-guess"); }, "go"));
  row.append(link, button("Back", () => go(state.at - 1), "quiet"));
  return [el("h2", "What did the change affect?"), el("p", `You predicted ${right} of ${total} correctly. The answers follow your original design and your numbers.`, "lead"), list,
    el("h3", "Your new design"), drawing(after), changed, checksList(retried.checks), sizes, row,
    button("Do this change again", () => { clearRetry(state.retry.change); toRetry("retry-guess"); }, "quiet")];
}
