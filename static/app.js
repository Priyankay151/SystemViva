const $ = (id) => document.getElementById(id);
let graph = { nodes: [], edges: [] };
let killed = new Set();
let latest = 0;
let problems = [];
let problem = null;
const saved = {}; // each problem keeps its own diagram and answers while the page is open
let pending = null; // the attack waiting for an answer
let faced = []; // attacks already answered: { id, question, answer }
let busy = false;
const DESIGN_HINT = $("text").placeholder;
const MAX_SECONDS = 28; // Saaras accepts at most 30 seconds per request
const SILENT = 0.002; // peak level below which a recording holds nothing worth sending
let recorder = null;
let voiceReady = false;
const voice = new Audio();
let lastLine = null; // the reply that "Hear it again" repeats
let speaking = 0; // goes up whenever speech should stop, so late audio is dropped

async function post(path, body, type = "application/json") {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": type }, body: body instanceof Blob ? body : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Try again.");
  return data;
}

function message(text, isError = false) {
  $("reply").textContent = text;
  $("reply").className = isError ? "error" : "";
}

// Only one thing at a time: recording, transcribing or updating the diagram.
function setBusy(value) {
  busy = value;
  $("send").disabled = $("clear").disabled = $("problem").disabled = busy;
  $("speak").disabled = busy || !voiceReady;
  $("challenge").disabled = busy || Boolean(pending) || !graph.nodes.length;
  // Trying things out would give away the answer.
  $("traffic").disabled = $("reset").disabled = Boolean(pending);
}

// While an attack waits for an answer, the text box takes the answer instead of the design.
function setPending(attack) {
  pending = attack;
  $("question").hidden = !attack;
  $("question").textContent = attack?.question ?? "";
  $("text-label").textContent = attack ? "Your answer" : "Your design";
  $("text").placeholder = attack ? "What fails, and why?" : DESIGN_HINT;
  $("send").textContent = attack ? "See what happens" : "Update diagram";
  setBusy(busy);
}

function hush() {
  speaking++;
  voice.pause();
}

// The reply is always shown as text, so a voice problem never blocks the learner.
async function speakLine() {
  hush();
  const run = speaking, line = lastLine;
  $("voice-problem").textContent = "";
  try {
    if (!line.url) {
      const response = await fetch("/api/speak", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: line.text, signature: line.signature }) });
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail);
      line.url = URL.createObjectURL(await response.blob());
    }
    if (run !== speaking) return;
    voice.src = line.url;
    await voice.play();
  } catch (error) {
    if (run !== speaking) return; // stopped on purpose
    $("voice-problem").textContent = error.name === "NotAllowedError"
      ? "Your browser blocked the sound. Press Hear it again."
      : `The voice didn't work. ${typeof error.message === "string" ? error.message : ""}`;
  }
}

function setLine(line) {
  hush();
  if (lastLine?.url) URL.revokeObjectURL(lastLine.url);
  lastLine = line;
  $("again").disabled = !line;
  $("voice-problem").textContent = "";
}

function interviewerSays(text, signature) {
  setLine(text ? { text, signature } : null);
  if (lastLine && !$("voice").hidden && $("voice-on").checked) speakLine();
}

function svg(tag, attributes, text) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

// Each part sits one column to the right of the furthest part that calls it.
function layout() {
  const column = Object.fromEntries(graph.nodes.map((n) => [n.id, 0]));
  for (let i = 0; i < graph.nodes.length; i++)
    for (const e of graph.edges) column[e.target] = Math.max(column[e.target], column[e.source] + 1);
  const columns = [];
  for (const n of graph.nodes) (columns[column[n.id]] ??= []).push(n.id);
  const rows = Math.max(1, ...columns.map((c) => c.length));
  const height = Math.max(470, rows * 110 + 40);
  const at = {};
  columns.forEach((ids, c) => ids.forEach((id, r) => {
    at[id] = { x: 100 + c * 200, y: (height * (r + 1)) / (ids.length + 1) };
  }));
  return { at, height, width: columns.length * 200 };
}

function draw(result) {
  const { at, width, height } = layout();
  const root = $("diagram");
  root.setAttribute("width", width);
  root.setAttribute("height", height);
  $("empty").hidden = graph.nodes.length > 0;
  const marker = svg("marker", { id: "arrow", viewBox: "0 0 8 8", refX: 8, refY: 4, markerWidth: 8, markerHeight: 8, orient: "auto" });
  marker.append(svg("path", { d: "M0 0L8 4L0 8z", fill: "gray" }));
  const defs = svg("defs", {});
  defs.append(marker);
  root.replaceChildren(defs);
  for (const e of graph.edges) {
    const a = at[e.source], b = at[e.target], middle = (a.x + b.x) / 2;
    root.append(svg("path", { class: "edge", "marker-end": "url(#arrow)",
      d: `M${a.x + 75} ${a.y}C${middle} ${a.y} ${middle} ${b.y} ${b.x - 75} ${b.y}` }));
  }
  for (const n of graph.nodes) {
    const state = result.nodes[n.id], { x, y } = at[n.id];
    const canKill = n.type !== "client" && !pending;
    const group = svg("g", { class: `node ${state.status}`, ...(canKill && {
      tabindex: 0, role: "button", "aria-pressed": killed.has(n.id), "aria-label": `${n.label}, ${state.status}. Kill one replica` }) });
    group.append(svg("rect", { x: x - 75, y: y - 34, width: 150, height: 68, rx: 8 }));
    const name = n.label.length > 18 ? n.label.slice(0, 17) + "…" : n.label;
    group.append(svg("text", { x, y: y - 8 }, name));
    group.append(svg("text", { x, y: y + 9, class: "small" }, n.type === "client" ? "traffic source" : `${n.replicas - killed.has(n.id)} of ${n.replicas} running`));
    group.append(svg("text", { x, y: y + 25, class: "small" }, `${state.status} · ${Math.round(state.load).toLocaleString()}/s`));
    if (canKill) {
      const toggle = () => { killed.has(n.id) ? killed.delete(n.id) : killed.add(n.id); attack(); };
      group.addEventListener("click", toggle);
      group.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); }
      });
    }
    root.append(group);
  }
}

async function attack() {
  const run = ++latest;
  try {
    const result = await post("/api/attack", { graph, problem: problem?.id, traffic: Number($("traffic").value), killed: [...killed] });
    if (run !== latest) return;
    draw(result);
    const any = graph.nodes.length > 0;
    $("score").textContent = any ? `${(result.success_rate * 100).toFixed(1)}% of requests succeed` : "";
    $("events").replaceChildren(...(any ? result.events : []).map((text) => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    }));
  } catch (error) { message(error.message, true); }
}

$("say").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("send").disabled) return;
  if (pending) return reveal();
  setBusy(true);
  hush();
  message("Thinking…");
  try {
    const data = await post("/api/say", { text: $("text").value, graph, problem: problem?.id });
    graph = data.graph;
    killed = new Set([...killed].filter((id) => graph.nodes.some((n) => n.id === id)));
    message([data.reply, ...data.skipped].join(" "));
    interviewerSays(data.reply, data.signature); // not awaited: the diagram comes first
    $("text").value = "";
    await attack();
  } catch (error) { message(error.message, true); }
  setBusy(false);
});

// The server picks the attack and sends only the question.
async function challenge() {
  setBusy(true);
  hush();
  try {
    const { attack: next, signature } = await post("/api/next-attack",
      { graph, problem: problem?.id, used: faced.map((f) => f.id) });
    if (next) {
      killed.clear();
      $("traffic").value = "1";
      $("text").value = "";
      setPending(next);
      await attack(); // back to a healthy diagram, with no hint of what is coming
      message("Answer first, then see what happens.");
      interviewerSays(next.question, signature);
    } else message("You've faced every attack I have for this design. Change it, or try your own attack.");
  } catch (error) { message(error.message, true); }
  setBusy(false);
  if (pending) $("text").focus();
}

async function reveal() {
  const { id, question, killed: down, traffic } = pending;
  const answer = $("text").value.trim();
  if (!answer) return;
  hush();
  faced.push({ id, question, answer });
  killed = new Set(down);
  $("traffic").value = String(traffic);
  $("text").value = "";
  setPending(null);
  setBusy(true);
  message(`You said: “${answer}” Here is what happened:`);
  await attack();
  setBusy(false);
  $("score").scrollIntoView({ block: "nearest" });
}

// Tracks the loudest sound so far, so a dead or wrong microphone is easy to spot.
function listenToLevel(stream) {
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 8192; // about 170 ms, longer than the gap between reads
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  const level = { peak: null, close: () => context.close() };
  level.read = () => {
    if (context.state !== "running") return 0;
    analyser.getFloatTimeDomainData(samples);
    const now = samples.reduce((loudest, s) => Math.max(loudest, Math.abs(s)), 0);
    level.peak = Math.max(level.peak ?? 0, now);
    return now;
  };
  return level;
}

async function record() {
  hush(); // or the microphone would hear the interviewer
  setBusy(true);
  message("Opening the microphone…");
  let stream, level;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recorder = new MediaRecorder(stream);
    level = listenToLevel(stream);
    const microphone = stream.getAudioTracks()[0].label || "your microphone";
    const chunks = [], started = Date.now();
    const stopped = new Promise((resolve, reject) => {
      recorder.onstop = resolve;
      recorder.onerror = () => reject(new Error("Recording failed. Try again, or type instead."));
    });
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.start();
    const tick = () => {
      $("level").value = Math.sqrt(level.read()); // square root makes quiet speech visible
      const left = Math.ceil(MAX_SECONDS - (Date.now() - started) / 1000);
      $("speak").textContent = `Stop (${Math.max(left, 0)}s left)`;
      if (left <= 0 && recorder?.state === "recording") recorder.stop();
    };
    tick();
    const timer = setInterval(tick, 100);
    $("speak").classList.add("recording");
    $("speak").disabled = false;
    $("level").hidden = false;
    message(`Listening to ${microphone}. The bar should move as you talk.`);
    try { await stopped; } finally {
      clearInterval(timer);
      $("speak").classList.remove("recording");
      $("level").hidden = true;
      $("speak").textContent = "Speak";
      $("speak").disabled = true;
    }
    if (Date.now() - started < 500) throw new Error("That was too short. Press Speak, talk, then press Stop.");
    if (level.peak !== null && level.peak < SILENT)
      throw new Error(`No sound came from ${microphone}, so nothing was sent. Choose another microphone in System Settings > Sound > Input, or type instead.`);
    message("Writing down what you said…");
    // Firefox leaves recorder.mimeType empty and puts the type on the recorded data.
    const audio = new Blob(chunks, { type: chunks[0]?.type || recorder.mimeType });
    const { text } = await post("/api/transcribe?language=en-IN", audio, audio.type).catch((error) => {
      const loudest = level.peak === null ? "unknown" : `${(level.peak * 100).toFixed(1)}%`;
      throw new Error(`${error.message} (${microphone}, loudest sound ${loudest})`);
    });
    const box = $("text");
    box.value = `${box.value.trim()} ${text}`.trim().slice(0, box.maxLength);
    box.focus();
    message(`Check the text, fix any mistakes, then press ${$("send").textContent}.`);
  } catch (error) {
    const blocked = { NotAllowedError: "Microphone access is blocked. Allow it in the browser, or type instead.",
      NotFoundError: "No microphone was found. You can type instead." };
    message(blocked[error.name] ?? error.message, true);
  } finally {
    stream?.getTracks().forEach((track) => track.stop());
    level?.close();
    recorder = null;
    setBusy(false);
  }
}

$("speak").addEventListener("click", () => {
  if (recorder?.state === "recording") recorder.stop();
  else if (!recorder) record();
});
$("again").addEventListener("click", speakLine);
$("voice-on").addEventListener("change", () => {
  if (!$("voice-on").checked) hush();
  localStorage.setItem("voice", $("voice-on").checked ? "on" : "off");
});
function choose(id) {
  if (problem) saved[problem.id] = { graph, faced };
  problem = problems.find((p) => p.id === id);
  ({ graph, faced } = saved[id] ?? { graph: { nodes: [], edges: [] }, faced: [] });
  killed.clear();
  setPending(null);
  setLine(null);
  message("");
  $("brief").textContent = problem.brief;
  $("needs").replaceChildren(...problem.needs.map((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
  $("traffic").value = "1";
  for (const option of $("traffic").options) {
    const rate = `${(problem.normal_rps * option.value).toLocaleString()} requests/s`;
    option.textContent = `${option.value === "1" ? "Normal" : `${option.value}x`} (${rate})`;
  }
  attack();
}

$("challenge").addEventListener("click", challenge);
$("problem").addEventListener("change", () => choose($("problem").value));
$("traffic").addEventListener("change", attack);
$("reset").addEventListener("click", () => { killed.clear(); $("traffic").value = "1"; attack(); });
$("clear").addEventListener("click", () => {
  graph = { nodes: [], edges: [] }; faced = []; killed.clear(); setPending(null); $("traffic").value = "1"; message(""); setLine(null); attack();
});
fetch("/api/status").then((r) => r.json()).then(({ mode }) => {
  $("mode").textContent = mode === "sarvam" ? "Using Sarvam 105B" : "Offline mode: no Sarvam key found";
  const canRecord = Boolean(navigator.mediaDevices && window.MediaRecorder);
  voiceReady = mode === "sarvam" && canRecord;
  $("speak").disabled = !voiceReady;
  $("voice").hidden = mode !== "sarvam";
  $("voice-on").checked = localStorage.getItem("voice") !== "off";
  $("voice-hint").textContent = mode !== "sarvam" ? "Voice needs a Sarvam key. Typing works without one."
    : `${canRecord ? "Speak for up to 28 seconds at a time." : "This browser can't record here, so type instead."} Your audio and text are sent to Sarvam. We don't store them.`;
});
fetch("/api/problems").then((r) => r.json()).then((list) => {
  problems = list;
  $("problem").replaceChildren(...list.map((p) => new Option(p.title, p.id)));
  choose(list[0].id);
}).catch(() => message("The problems didn't load. Refresh the page to try again.", true));
