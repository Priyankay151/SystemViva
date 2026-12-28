"use strict";
// Shows one how-to page. The server has already checked the content and worked out every number.
// Text always goes in as plain text, never as HTML.
const root = document.getElementById("page");

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function list(items, tag = "ul") {
  const box = el(tag);
  box.append(...items.map((item) => el("li", item)));
  return box;
}
function table(head, rows, className) {
  const scroll = el("div", "", "scroll"), box = el("table", "", className), top = el("tr"), body = el("tbody"), thead = el("thead");
  top.append(...head.map((text) => { const th = el("th", text); th.scope = "col"; return th; }));
  thead.append(top);
  for (const row of rows) {
    const tr = el("tr");
    tr.append(...row.map((text) => el("td", text)));
    body.append(tr);
  }
  box.append(thead, body); scroll.append(box);
  return scroll;
}
function labelled(label, text) {
  const p = el("p");
  p.append(el("strong", `${label} `), text);
  return p;
}
function sourceLinks(ids, page) {
  if (!ids.length) return [];
  const p = el("p", "Source: ", "dim");
  ids.forEach((id, i) => {
    const source = page.sources.find((s) => s.id === id), link = el("a", source.title);
    link.href = source.url; link.target = "_blank"; link.rel = "noopener";
    p.append(i ? ", " : "", link);
  });
  return [p];
}

function askQuestion(question, number) {
  const box = el("fieldset", "", "ask"), result = el("div");
  result.setAttribute("role", "status");
  box.append(el("legend", `${number}. ${question.ask}`));
  const buttons = question.options.map((option) => {
    const button = el("button", option.text);
    button.type = "button";
    button.addEventListener("click", () => {
      // Every answer is explained, because knowing why the others are wrong is most of the learning.
      buttons.forEach((b, i) => {
        b.disabled = true;
        if (question.options[i].right) b.classList.add("right");
      });
      if (!option.right) button.classList.add("wrong");
      result.append(el("p", option.right ? "Correct." : "Not quite."), list(question.options.map((o) => `${o.text}: ${o.why}`)));
    });
    return button;
  });
  box.append(...buttons, result);
  return box;
}

function show(page) {
  document.title = `How to: ${page.title}`;
  const parts = [], sections = [];
  const section = (id, title) => { const h = el("h3", title); h.id = id; sections.push([id, title]); parts.push(h); };
  const add = (...nodes) => parts.push(...nodes);

  section("basics", "The basics");
  add(el("p", page.example));
  for (const path of page.paths) {
    const box = el("div", "", "path"), top = el("p");
    top.append(el("span", path.name), el("span", path.ms));
    box.append(top, list(path.steps, "ol"));
    add(box);
  }

  section("need", "Do you need it?");
  add(el("h4", "Signs that you do"), list(page.signs), el("h4", "Try these first"), list(page.try_first),
    el("h4", "Leave it out when"), list(page.skip_when));

  section("numbers", "Work it out");
  add(el("p", page.maths.intro), table(["We assume", "Value", "Why"], page.maths.assumptions.map((a) => [a.name, a.value, a.why])),
    table(["We work out", "Result", "What it tells you"], page.maths.calculations.map((c) => [c.name, c.value, c.decision])),
    el("h4", "How much does the cache have to answer?"), table(page.maths.head, page.maths.rows, "numbers"), el("p", page.maths.lesson));

  section("choices", "Choose how");
  for (const choice of page.choices) {
    const ways = el("div", "", "ways");
    for (const option of choice.options) {
      const box = el("div", "", "way");
      box.append(el("h5", option.name), el("p", option.how), labelled("Choose it when:", option.choose_when),
        labelled("Its problem:", option.problem), ...sourceLinks(option.sources, page));
      ways.append(box);
    }
    add(el("h4", choice.question), el("p", choice.note), ways);
  }

  section("problems", "Which one for which problem?");
  const shapes = el("div", "", "ways");
  for (const b of page.by_shape) {
    const box = el("div", "", "way");
    box.append(el("h5", `${b.shape[0].toUpperCase()}${b.shape.slice(1)} (${b.example})`), labelled("Start with:", b.start_with),
      labelled("Because:", b.because), labelled("Be careful:", b.careful));
    shapes.append(box);
  }
  add(el("p", "These are starting points. Your numbers and requirements decide."), shapes);
  for (const found of page.problems) {
    const box = el("details"), verdict = { now: "Needed now.", later: "Not yet.", "not needed": "Not needed." }[found.use];
    box.append(el("summary", `See the answer for ${found.problem} (try the problem first)`), el("p", `${verdict} ${found.why}`));
    if (found.when) box.append(labelled("Add it when:", found.when));
    add(box);
  }

  section("trouble", "When it goes wrong");
  for (const t of page.troubles) add(el("h4", t.what), labelled("What users see:", t.users_see), labelled("What helps:", t.fix), ...sourceLinks(t.sources, page));

  section("prove", "Prove it works");
  add(list(page.prove, "ol"));

  section("mistakes", "Common mistakes");
  for (const m of page.mistakes) {
    const box = el("div", "", "mistake");
    box.append(el("p", m.said, "said"), el("p", m.truth));
    add(box);
  }

  section("check", "Check yourself");
  page.quiz.forEach((question, i) => add(askQuestion(question, i + 1)));
  const explain = el("details");
  explain.append(el("summary", "A good answer includes"), list(page.explain.good_answer));
  add(el("h4", "Say it in your own words"), el("p", page.explain.ask), explain);

  const jump = el("ul");
  jump.id = "jump";
  jump.append(...sections.map(([id, title]) => {
    const item = el("li"), link = el("a", title);
    link.href = `#${id}`;
    item.append(link);
    return item;
  }));
  root.replaceChildren(...(page.approved ? [] : [el("p", "Preview. Learners can't see this page until it is approved.", "waiting")]),
    el("h2", page.title), el("p", page.meaning, "lead"), jump, ...parts);
}

fetch(`/api/guide/${encodeURIComponent(location.pathname.split("/").pop())}`)
  .then((r) => { if (!r.ok) throw new Error(r.status === 404 ? "There is no page with that name." : "The page didn't load. Try again."); return r.json(); })
  .then(show)
  .catch((error) => root.replaceChildren(el("p", error.message)));
