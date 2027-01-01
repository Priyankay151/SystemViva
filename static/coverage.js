"use strict";
// The scorecard's list of points: what the learner covered, and the guided step that teaches the rest.
// The marks come from the follow-up questions. Counting them needs no AI.
const MARKED = { covered: "Covered", vague: "Partly covered", missed: "Not covered", unchecked: "Not checked" };
const HELPED = ["", "with a hint", "with a bigger hint", "after reading our answer"];

function practise(number, step, first = "") {
  const link = element("a", "practise", `Practise step ${number}: ${step}`);
  link.href = `/build?${new URLSearchParams({ problem: problem.id, step: number })}`;
  link.target = "_blank"; link.rel = "noopener"; // keeps the scorecard open
  const line = element("p", "");
  line.append(link, first && ` ${first}`);
  return line;
}

async function showCoverage() {
  const asked = problem.id;
  $("coverage").hidden = true;
  if (!script()) return;
  const points = await fetch(`/api/interview/${encodeURIComponent(asked)}/points?level=${level()}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!points || asked !== problem.id) return;
  const started = Object.keys(talk.marks).length > 0, must = points.filter((p) => p.priority === "must");
  const status = (p) => talk.marks[p.id];
  // Every critical point is listed. The others appear only if they came up.
  const shown = started ? points.filter((p) => p.priority === "must" || status(p) === "covered" || talk.asked.includes(p.id)) : [];
  // A point covered only after reading our answer is listed, but not counted.
  const own = must.filter((p) => status(p) === "covered" && (talk.helped[p.id] ?? 0) < 3).length, after = must.filter((p) => status(p) === "covered").length - own;
  const checked = must.some((p) => status(p) && status(p) !== "unchecked");
  $("covered-count").textContent = !started ? "Answer the follow-up questions to see which critical points you covered."
    : checked ? `You covered ${own} of the ${must.length} most critical points${after ? `, and ${after} more after reading our answer` : ""}.`
    : "Your answers couldn't be checked. Compare them with ours, then practise the steps you aren't sure about.";
  if (started && start.read.length) $("covered-count").append(` You also opened our answer for ${start.read.join(" and ")}, so some of these points may come from it.`);
  $("points").replaceChildren(...shown.map((p) => {
    const mark = status(p), help = mark === "covered" || mark === "vague" ? HELPED[talk.helped[p.id] ?? 0] : "";
    const item = element("li", mark ?? "missed"), head = element("p", "skill-head");
    head.append(element("span", "", p.name), element("span", "", `${MARKED[mark] ?? "Not discussed"}${help && `, ${help}`}`));
    item.append(head);
    if ((mark !== "covered" || talk.helped[p.id] > 2) && p.number <= problem.steps) item.append(practise(p.number, p.step, p.first));
    return item;
  }));
  $("coverage").hidden = false;
}
