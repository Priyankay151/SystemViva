// Beginners see a definition the first time a term appears. Everyone can open the rest.
// While a follow-up or attack question waits for an answer, its definitions stay closed, because some are half the answer.
// They open once the learner has answered.
{
  const asks = ["question", "hints"].map($), tells = ["heard", "agreed", "verdict", "events", "lesson"].map($);
  const met = {}; // where a beginner first saw each term
  let words = [], place = "", asking = [], answered = []; // answered: the terms of the question just answered

  function visible(element) {
    if (!element.getClientRects().length) return "";
    const walk = document.createTreeWalker(element, NodeFilter.SHOW_TEXT), found = [];
    while (walk.nextNode()) {
      const from = walk.currentNode.parentElement;
      if (!from.closest("blockquote") && (from.closest("summary") || !from.closest("details:not([open])"))) found.push(walk.currentNode.data); // not the learner's own words
    }
    return found.join(" ");
  }

  function update() {
    if (busy) return; // the screen is still changing; it runs again when Send is ready
    const held = pending || following;
    const at = pending ? `attack ${faced.length}` : fixing ? `fix ${faced.length}` : following ? `question ${following.id}` : opening ? `opening ${opening.id}` : `design ${said.length} ${faced.length}`;
    const moved = at !== place;
    const stopped = !following && talk.next && place === `question ${talk.next.id}`; // they will meet this question again
    if (moved) [place, answered, asking] = [at, stopped ? [] : asking, []];
    const asked = termsIn(asks.map(visible).join(" "), words), told = termsIn(tells.map(visible).join(" "), words);
    if (held) asking = [...new Set([...asking, ...asked])];
    const closed = held ? asking : [];
    const here = words.filter((g) => asked.includes(g) || told.includes(g) || answered.includes(g));
    const open = here.filter((g) => !closed.includes(g));
    for (const g of open) met[g.term] ??= at;
    const fresh = level() === "beginner" ? open.filter((g) => met[g.term] === at) : [];
    const opened = !moved && $("terms").querySelector("details")?.open;
    $("terms").hidden = !here.length;
    $("terms").replaceChildren(termsBox(fresh, here.filter((g) => !fresh.includes(g)), opened));
  }

  fetch("/api/glossary").then((r) => r.json()).then((list) => {
    words = list;
    update();
    const watch = new MutationObserver(update);
    for (const element of [...asks, ...tells, $("results"), $("send")])
      watch.observe(element, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden", "open", "class", "disabled"] });
  }).catch(() => {}); // the interview works without definitions
}
