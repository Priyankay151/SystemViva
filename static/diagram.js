"use strict";
// The complete design in one picture. "Simple" shows the main parts. "Detailed" also shows every kind of copy,
// the traffic on each arrow, what one part can handle, and the helpers needed to run it.
// Both pages use this file. All text goes in as plain text, never as HTML.
const KIND = { client: "traffic", cdn: "traffic", load_balancer: "traffic", service: "compute", worker: "compute", cache: "fast", queue: "fast", database: "data", storage: "data" };

function showDiagram(design, title, level = "") {
  if (!level) { try { level = JSON.parse(localStorage.getItem("path"))?.level; } catch { /* use the default */ } }
  const make = (tag, text = "", className = "") => { const node = document.createElement(tag); node.textContent = text; node.className = className; return node; };
  document.getElementById("full")?.remove();
  const box = make("dialog"), head = make("div", "", "full-head"), name = make("h2", title), close = make("button", "Close"), views = make("div", "", "views"), picture = make("div", "", "picture"), kinds = make("ul", "", "kinds"), does = make("dl", "", "does");
  box.id = "full"; name.id = "full-title"; box.setAttribute("aria-labelledby", name.id);
  picture.tabIndex = 0; // so it can be scrolled with the keyboard on a small screen
  picture.setAttribute("role", "region"); picture.setAttribute("aria-label", "Diagram");
  for (const [kind, text] of [["traffic", "Traffic"], ["compute", "Servers"], ["fast", "Cache and queue"], ["data", "Data storage"]])
    if (design.parts.some((p) => p.kind === kind)) kinds.append(make("li", text, kind));
  const buttons = [["Simple", false], ["Detailed", true]].map(([text, detailed]) => {
    const pick = make("button", text);
    pick.addEventListener("click", () => draw(detailed));
    views.append(pick);
    return [pick, detailed];
  });
  function draw(detailed) {
    for (const [pick, mine] of buttons) pick.setAttribute("aria-pressed", String(mine === detailed));
    picture.replaceChildren(wholeDesign(design, detailed));
    const parts = design.parts.filter((p) => p.id !== "users");
    const who = (p) => (p.id !== "db" ? (p.copies > 1 ? "Together they get" : "It gets") : p.equal ? (p.shards > 1 ? "Each shard gets" : "It gets") : p.shards > 1 ? "The primary of each shard gets" : "The primary gets");
    const explain = (title, text, kind) => { const pair = make("div"); pair.append(make("dt", title, kind), make("dd", text)); return pair; };
    does.replaceChildren(...parts.map((p) => explain(p.name, detailed && p.load ? `${p.does} ${who(p)} ${p.load} at peak. ${p.handles}.` : p.does, p.kind)),
      ...(detailed ? design.helpers.map((h) => explain(h.name, h.does)) : []));
  }
  close.addEventListener("click", () => box.close());
  box.addEventListener("close", () => box.remove());
  head.append(name, close);
  box.append(head, views, kinds, make("p", "Swipe the diagram sideways to see all of it.", "hint swipe"), picture, does);
  document.body.append(box);
  draw(level === "experienced");
  box.showModal();
}

function wholeDesign(design, detailed) {
  const make = (tag, attributes, text) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const count = (n) => n.toLocaleString("en"), wide = detailed ? 190 : 170, more = design.parts.length > 5, gap = detailed ? (more ? 76 : 90) : 60;
  // Up to three copies are drawn. More than that is said in words.
  const copies = (p) => {
    if (!detailed || p.id === "users" || !p.handles) return [];
    const shown = Array.from({ length: Math.min(p.copies, 3) }, (_, i) => (p.id !== "db" ? [`${p.name} ${i + 1}`, false] : p.equal ? [`Copy ${i + 1}`, false] : i ? [p.copies > 2 ? `Standby ${i}` : "Standby", true] : ["Primary", false]));
    if (p.copies > 3) shown.push([`and ${count(p.copies - 3)} more`, true]);
    return shown;
  };
  const about = (p) => {
    if (p.id === "users") return design.users ?? "create and open URLs";
    if (!p.handles) return p.id === "cdn" ? "near each user" : "holds the photos";
    const spare = p.copies - 1;
    if (p.id !== "db") return detailed ? `${count(p.copies)} running` : `× ${count(p.copies)}`;
    const each = p.equal ? `${count(p.copies)} ${p.copies === 1 ? "copy" : "equal copies"}` : !spare ? "1 server, no standby" : `1 primary, ${spare === 1 ? "1 standby" : `${spare} standbys`}`;
    return p.shards > 1 ? `${count(p.shards)} shards${detailed ? ", each with:" : ""}` : each;
  };
  const tall = (p) => 62 + copies(p).length * 32 + (detailed && p.handles ? 30 : 0);
  const has = (i) => design.parts.some((p) => p.id === i), rows = has("queue") || has("cdn") || has("files");
  const columns = (rows ? [["users"], ["lb", "cdn"], ["app", "files", "queue"], ["worker"], ["cache", "db"]] : [["users"], ["lb"], ["app"], ["cache", "db"]])
    .map((ids) => ids.map((i) => design.parts.find((p) => p.id === i)).filter(Boolean)).filter((c) => c.length);
  // With more paths, each one gets a row: photos and the database on top, the request in the middle, the queue and workers below.
  const rowOf = (p) => (["queue", "worker"].includes(p.id) ? 2 : ["cdn", "files"].includes(p.id) || p.id === "db" && has("cache") ? 0 : 1);
  const high = [0, 1, 2].map((r) => Math.max(0, ...design.parts.filter((p) => rowOf(p) === r).map(tall)));
  const top = (r) => 24 + high.slice(0, r).reduce((sum, h) => sum + (h ? h + 56 : 0), 0);
  const helperRoom = !detailed ? 0 : rows ? 64 : 100, main = rows ? top(2) + high[2] - 24 : Math.max(...columns.map((c) => c.reduce((sum, p) => sum + tall(p) + 24, -24)));
  const lift = rows ? helperRoom : 0; // there the helpers go above, because the rows below are in use
  const width = 24 * 2 + columns.length * wide + (columns.length - 1) * gap, height = main + 48 + helperRoom, at = {};
  const root = make("svg", { class: "whole", viewBox: `0 0 ${width} ${height}`, role: "img" });
  root.style.minWidth = `${Math.round(width * 0.8)}px`;
  root.style.maxWidth = `${Math.round(width * 1.15)}px`;
  root.style.margin = "0 auto";
  root.setAttribute("aria-label", design.edges.map(([from, to, rate, unit = "QPS"]) => `${design.parts.find((p) => p.id === from).name} to ${design.parts.find((p) => p.id === to).name}${detailed && rate ? `, ${rate} ${unit}` : ""}`).join(". "));
  const marker = make("marker", { id: "whole-arrow", viewBox: "0 0 8 8", refX: 8, refY: 4, markerWidth: 8, markerHeight: 8, orient: "auto" }), defs = make("defs", {});
  marker.append(make("path", { d: "M0 0L8 4L0 8z", fill: "gray" })); defs.append(marker); root.append(defs);
  columns.forEach((column, c) => {
    let y = 24 + (main - column.reduce((sum, p) => sum + tall(p) + 24, -24)) / 2;
    for (const p of column) {
      const x = 24 + c * (wide + gap), h = tall(p);
      if (rows) y = lift + top(rowOf(p)) + (high[rowOf(p)] - h) / 2;
      const group = make("g", { class: p.kind });
      at[p.id] = { x, y, h };
      if (p.shards > 1) group.append(make("rect", { class: "box", x: x + 7, y: y - 7, width: wide, height: h, rx: 12 })); // a second card behind it
      group.append(make("rect", { class: "box", x, y, width: wide, height: h, rx: 12 }), make("text", { class: "title", x: x + 14, y: y + 27 }, p.name), make("text", { class: "dim", x: x + 14, y: y + 47 }, about(p)));
      copies(p).forEach(([text, spare], i) => group.append(make("rect", { class: spare ? "copy spare" : "copy", x: x + 12, y: y + 58 + i * 32, width: wide - 24, height: 26, rx: 6 }), make("text", { x: x + 22, y: y + 76 + i * 32 }, text)));
      if (detailed && p.handles) group.append(make("text", { class: "dim", x: x + 14, y: y + h - 13 }, p.handles.replace(/One (handles|does) /, "Each: ").replace(/ a second$/, "/s")));
      root.append(group);
      y += h + 24;
    }
  });
  for (const [from, to, rate, unit = "QPS"] of design.edges) {
    const a = at[from], b = at[to];
    if (a.x === b.x) { // the queue is right below the app servers, and photos are above them
      const x = a.x + wide / 2;
      root.append(make("path", { class: "line", "marker-end": "url(#whole-arrow)", d: b.y > a.y ? `M${x} ${a.y + a.h}V${b.y - 2}` : `M${x} ${a.y}V${b.y + b.h + 2}` }));
      if (detailed && rate) root.append(make("text", { class: "rate beside", x: x + 10, y: (a.y + a.h + b.y) / 2 + 4 }, `${rate} ${unit}`));
      continue;
    }
    const x1 = a.x + wide, y1 = a.y + a.h / 2, x2 = b.x - 2, up = from === "worker", y2 = b.y + b.h * (up ? 0.85 : 0.5), mid = (x1 + x2) / 2;
    root.append(make("path", { class: "line", "marker-end": "url(#whole-arrow)", d: `M${x1} ${y1}C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}` }));
    if (detailed && rate) root.append(make("text", { class: "rate", x: y1 === y2 ? mid - 3 : up ? x2 - 54 : x2 - 34, y: y2 > y1 ? y2 + 20 : y2 - 9 }, `${rate} ${unit}`));
  }
  for (const h of detailed ? design.helpers : []) {
    const under = at[h.under], beside = rows && h.under !== "db"; // monitoring watches everything, so it gets a place of its own
    const y = beside ? lift + top(high[2] ? 2 : 1) + (high[2] ? high[2] / 2 : high[1]) - 20 : rows ? under.y - 64 : main + 24 + 48, x = beside ? at[high[2] ? "lb" : "users"].x : under.x;
    if (!beside) root.append(make("path", { class: "helper", d: `M${x + wide / 2} ${rows ? under.y : under.y + under.h}V${rows ? y + 40 : y}` }));
    root.append(make("rect", { class: "helper", x, y, width: wide, height: 40, rx: 8 }), make("text", { x: x + 14, y: y + 25 }, h.name));
  }
  return root;
}
