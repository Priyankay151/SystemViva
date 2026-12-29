"use strict";
// Definitions of the interview terms on the screen, used by the guided steps and Interview mode.
// The terms are in content/glossary.json. All text goes in as plain text, never as HTML.

function termsIn(text, glossary) {
  let left = text.toLowerCase();
  const found = glossary.flatMap((g) => [g.term, ...g.also].map((word) => [word.toLowerCase(), g])).sort((a, b) => b[0].length - a[0].length)
    .filter(([word]) => { // the longest match wins, so "read replica" isn't also counted as something shorter
      const match = new RegExp(`(?<![\\w-])${word.replace(/[-]/g, "\\-")}s?(?![\\w-])`, "g"), there = match.test(left);
      left = left.replace(match, " ");
      return there;
    }).map(([, g]) => g);
  return glossary.filter((g) => found.includes(g));
}

// New terms are open. The rest are one click away.
function termsBox(fresh, rest, opened) {
  const make = (tag, text = "") => { const node = document.createElement(tag); node.textContent = text; return node; };
  const list = (some) => { const dl = make("dl"); for (const g of some) { const pair = make("div"); pair.append(make("dt", g.term), make("dd", g.means)); dl.append(pair); } return dl; };
  const box = make("div");
  box.className = "terms";
  if (fresh.length) box.append(make("h3", "New terms"), list(fresh));
  if (rest.length) {
    const more = make("details");
    more.open = Boolean(opened);
    more.append(make("summary", `${fresh.length ? "Other terms" : "Terms"} on this screen (${rest.length})`), list(rest));
    box.append(more);
  }
  return box;
}
