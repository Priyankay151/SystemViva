"use strict";
// Asks three questions, then suggests a level and a place to start. The answers stay in this browser.
const ask = document.getElementById("ask"), path = document.getElementById("path"), steps = document.getElementById("steps");
const KEY = "path";
const LEVELS = { beginner: "Beginner", experienced: "Experienced" };
let problems = [], template = [], choices = {};

const QUESTIONS = [
  { id: "why", ask: "What brings you here?", options: [
    ["learn", "I want to learn the basics", "Start from what a system must do."],
    ["interview", "I'm preparing for an interview", "Practise explaining and defending a design."],
    ["sharpen", "I design systems and want to get sharper", "Test your choices with numbers and failures."]] },
  { id: "experience", ask: "How much system design have you done?", options: [
    ["none", "None yet", "That's fine. Nothing is assumed."],
    ["little", "A little", "I know words like cache and load balancer."],
    ["lot", "A lot", "I've designed or run real systems."]] },
  { id: "problem", ask: "What do you want to design?", options: [] }, // filled in from the server
];

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text; // plain text only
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
  try { localStorage.setItem(KEY, JSON.stringify(choices)); } catch { /* private browsing: it still works, but isn't remembered */ }
}
function remembered() {
  try {
    const old = JSON.parse(localStorage.getItem(KEY)) ?? {};
    const valid = QUESTIONS.every((q) => q.options.some(([id]) => id === old[q.id])) && old.level in LEVELS;
    return valid ? old : {};
  } catch { return {}; }
}

// How far they got with a problem. Null if they haven't started.
function saved(id) {
  try {
    const old = JSON.parse(localStorage.getItem(`build:${id}`));
    return old.at > 0 ? old : null;
  } catch { return null; }
}
function howFar(problem) {
  const old = problem.guided && saved(problem.id), total = template.flatMap((s) => s.sections).length;
  if (!old) return "";
  if (!Number.isInteger(old.reached)) return "You've started this one."; // saved before we kept the step
  return old.reached >= total ? `You finished all ${total} steps.` : `You've reached step ${Math.min(old.reached + 1, problem.steps)} of ${total}.`;
}
// Clearing every answer can't be undone, so it asks first.
function startAgain(id) {
  const box = el("div", "", "restart"), first = button("Start this problem again", () => {
    box.replaceChildren(el("p", "This clears all your answers for this problem. You can't undo it."),
      button("Clear my answers", () => { localStorage.removeItem(`build:${id}`); plan(); }, "quiet"), button("Keep them", () => { box.replaceChildren(first); first.focus(); }, "quiet"));
    box.querySelector("button:last-child").focus();
  }, "quiet");
  box.append(first);
  return box;
}

function suggest({ why, experience }) {
  if (experience === "none") return ["beginner", "You're new to this, so each step comes with more help."];
  if (experience === "lot") return ["experienced", "You've done this before, so each step goes deeper."];
  return why === "learn" ? ["beginner", "You know some of the words. This level shows how they fit together."]
    : ["experienced", "You know the basics, so this level asks you to explain your choices."];
}

function drawPath() {
  path.classList.toggle("ready", Boolean(choices.level));
  steps.replaceChildren(...template.map(({ step, sections }) => {
    const item = el("li"), inner = el("ol");
    inner.append(...sections.map((section) => {
      const line = el("li", section.name);
      if (choices.level) line.append(el("span", section[choices.level]));
      return line;
    }));
    item.append(el("h3", step), inner);
    return item;
  }));
}

function present(title, nodes, focus) {
  const heading = el("h2", title);
  heading.tabIndex = -1;
  ask.replaceChildren(...nodes(heading));
  drawPath();
  if (focus) { heading.focus({ preventScroll: true }); window.scrollTo({ top: 0 }); }
}

function question(index, focus = true) {
  const q = QUESTIONS[index];
  delete choices.level; // the path fills in again once every question is answered
  present(q.ask, (heading) => {
    const list = el("ul", "", "options"), first = index === 0;
    list.append(...q.options.map(([id, name, detail]) => {
      const item = el("li"), pick = button("", () => {
        choices[q.id] = id;
        if (index + 1 < QUESTIONS.length) question(index + 1); else finish();
      });
      pick.append(el("strong", name), el("span", detail));
      const far = q.id === "problem" && howFar(problems.find((p) => p.id === id));
      if (far) pick.append(el("span", far, "far"));
      pick.setAttribute("aria-pressed", String(choices[q.id] === id));
      item.append(pick);
      return item;
    }));
    return [
      ...(first ? [el("p", "Learn system design by building one, step by step, and finding out what breaks.", "lead intro")] : []),
      el("p", `Question ${index + 1} of ${QUESTIONS.length}`, "count"), heading, list,
      ...(first ? [] : [button("Back", () => question(index - 1), "quiet")])];
  }, focus);
}

function finish() {
  [choices.level] = suggest(choices);
  save();
  plan();
}

function plan(focus = true) {
  const problem = problems.find((p) => p.id === choices.problem), [suggested, reason] = suggest(choices);
  present(`Design a ${problem.title}`, (heading) => {
    const levels = el("div", "", "levels");
    levels.setAttribute("role", "group");
    levels.setAttribute("aria-label", "Level");
    levels.append(...Object.entries(LEVELS).map(([id, name]) => {
      const pick = button(name, () => { choices.level = id; save(); plan(false); ask.querySelector(".levels [aria-pressed=true]").focus(); });
      pick.setAttribute("aria-pressed", String(choices.level === id));
      return pick;
    }));
    const old = problem.guided && saved(problem.id), same = old && (!old.level || old.level === choices.level), step = old?.section + 1;
    const go = el("a", !problem.guided ? "Start in Interview mode" : !same ? "Start step 1" : step <= problem.steps ? `Carry on from step ${step}` : step ? "Open my finished design" : "Carry on building", "go");
    go.href = `/${problem.guided ? "build" : "interview"}?problem=${encodeURIComponent(problem.id)}`;
    return [heading, el("p", problem.brief, "lead"), el("h3", "Your level"), levels,
      el("p", choices.level === suggested ? `We suggest this one. ${reason}` : `You chose this one. We suggested ${LEVELS[suggested]}.`, "why"),
      ...(problem.guided ? [] : [el("p", "Building it step by step isn't ready yet. Today you can describe your whole design in Interview mode, by voice or text, and defend it.", "note")]),
      ...(problem.guided && problem.steps < 10 ? [el("p", `The first ${problem.steps} of ten steps are ready. Interview mode covers the design and its failures.`, "note")] : []),
      ...(old ? [el("p", same ? howFar(problem) : `${howFar(problem)} That was at the ${LEVELS[old.level]} level. This level has different tasks, so it starts from step 1 and keeps your decisions.`, "note saved")] : []),
      go, ...(old ? [startAgain(problem.id)] : []), button("Answer the three questions again", () => question(0), "quiet")];
  }, focus);
}

const load = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r.json(); });
Promise.all([load("/api/problems"), load("/api/template")]).then(([list, sections]) => {
  [problems, template] = [list, sections];
  QUESTIONS[2].options = list.map((p) => [p.id, p.title, p.brief]);
  choices = remembered();
  if (choices.level) plan(false); else question(0, false);
}).catch(() => {
  const link = el("a", "Go to Interview mode", "go");
  link.href = "/interview";
  ask.replaceChildren(el("h2", "The questions didn't load"), el("p", "Refresh the page to try again.", "lead"), link);
  path.hidden = true;
});
load("/api/guide").then((pages) => {
  const guide = document.getElementById("guide");
  guide.append(...pages.map((page) => Object.assign(el("a", `How to: ${page.title}`), { href: `/guide/${encodeURIComponent(page.id)}` })));
  guide.hidden = !pages.length;
}).catch(() => {});
