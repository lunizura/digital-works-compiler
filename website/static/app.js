import { createSchematic } from "./schematic.js";

const REPO = "https://github.com/lunizura/digital-works-compiler";
const TIME_LIMIT = 20000;
const $ = (id) => document.getElementById(id);
const [picker, equations, title, status, download, share, after, canvas, table] =
  ["example", "equations", "title", "status", "download", "share", "after", "canvas", "table"].map($);

let examples = [];
let current = null; // the compiled circuit on screen, or null while it is out of date
let worker = null;
let workerReady = false;
let request = 0;
let editTimer;
let limitTimer;

// ---- Showing a result ------------------------------------------------------

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function setStatus(message, isError = false) {
  status.textContent = message;
  status.classList.toggle("error", isError);
}

function setStale(stale) {
  canvas.classList.toggle("stale", stale);
  table.classList.toggle("stale", stale);
  download.disabled = stale;
  if (stale) current = null;
}

function show(result) {
  if (!result.ok) {
    setStale(true);
    setStatus(result.error, true);
    return;
  }
  setStale(false);
  current = result;
  setStatus(`${plural(result.gates, "gate")}, ${plural(result.inputs, "input")}, ${plural(result.outputs, "output")}. Design checks passed.`);

  let rows = [];
  const schematic = createSchematic(result.drawing, title.value, (bits) => {
    const now = parseInt(bits.join("") || "0", 2);
    rows.forEach((row, i) => row.classList.toggle("now", i === now));
  });
  canvas.replaceChildren(schematic.svg);
  rows = drawTable(result, schematic.setRow);
  schematic.setRow([]);
}

function drawTable(result, setRow) {
  if (!result.table) {
    const note = document.createElement("p");
    note.textContent = `The table is shown for up to 8 inputs. This circuit has ${result.inputs}, but the switches and the download still work.`;
    table.replaceChildren(note);
    return [];
  }
  const { inputs, outputs, rows } = result.table;
  const node = document.createElement("table");
  const head = node.createTHead().insertRow();
  [...inputs, ...outputs].forEach((name, i) => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = name;
    cell.classList.toggle("out", i === inputs.length);
    head.append(cell);
  });
  const body = node.createTBody();
  const nodes = rows.map((bits) => {
    const row = body.insertRow();
    bits.forEach((bit, i) => {
      const cell = row.insertCell();
      cell.textContent = bit;
      cell.classList.toggle("out", i === inputs.length);
      cell.classList.toggle("high", i >= inputs.length && bit === 1);
    });
    row.addEventListener("click", () => setRow(bits));
    return row;
  });
  table.replaceChildren(node);
  return nodes;
}

// ---- Compiling edited equations --------------------------------------------

function startPython() {
  if (worker) return;
  workerReady = false;
  worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
  worker.onerror = () => stopPython("Couldn't load Python. Check your connection, then edit the equations to try again.");
  worker.onmessage = ({ data }) => {
    if (data.type === "ready") {
      workerReady = true;
      if (limitTimer) startLimit();
    } else if (data.type === "failed") {
      worker.onerror();
    } else if (data.id === request) {
      clearTimeout(limitTimer);
      limitTimer = null;
      show(data.result);
    }
  };
}

function stopPython(message) {
  worker?.terminate();
  worker = null;
  clearTimeout(limitTimer);
  const waiting = limitTimer !== null && limitTimer !== undefined;
  limitTimer = null;
  if (waiting) show({ ok: false, error: message });
}

function startLimit() {
  clearTimeout(limitTimer);
  limitTimer = setTimeout(
    () => stopPython("This circuit took too long to build. Try fewer or shorter equations."),
    workerReady ? TIME_LIMIT : 120000, // the first download can be slow
  );
}

function compile() {
  startPython();
  request += 1;
  setStatus(workerReady ? "Building…" : "Loading Python (about 6 MB, first time only)…");
  startLimit();
  worker.postMessage({ id: request, equations: equations.value, title: title.value.trim() || "Circuit" });
}

function edited() {
  setStale(true);
  after.textContent = "";
  if (examples.some((x) => x.name === title.value)) title.value = "My circuit";
  picker.value = "";
  request += 1; // ignore any answer still on its way
  clearTimeout(editTimer);
  editTimer = setTimeout(compile, 350);
}

// ---- Examples and links ----------------------------------------------------

function openExample(index) {
  const example = examples[index];
  clearTimeout(editTimer);
  clearTimeout(limitTimer);
  limitTimer = null;
  request += 1;
  picker.value = String(index);
  equations.value = example.equations;
  title.value = example.name;
  after.textContent = "";
  show(example.result);
}

// Circuits travel in the part of the link after '#', which is never sent to a server.
function openLink() {
  const link = new URLSearchParams(location.hash.slice(1));
  if (!link.get("e")) return false;
  equations.value = link.get("e");
  title.value = (link.get("t") || "Shared circuit").slice(0, 60);
  const known = examples.findIndex((x) => x.equations === equations.value);
  if (known >= 0) {
    show(examples[known].result);
    picker.value = String(known);
  } else {
    edited();
  }
  return true;
}

const fileName = () =>
  (title.value.trim().replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_+|_+$/g, "") || "circuit") + ".dwm";

function saveFile() {
  if (!current) return;
  const bytes = Uint8Array.from(atob(current.file), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: fileName() });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);

  const star = Object.assign(document.createElement("a"), { href: REPO, textContent: "a ⭐ on GitHub" });
  after.replaceChildren(
    `Downloading ${fileName()}. Open it in Digital Works with File, Open. If this saved you time, `,
    star,
    " helps other students find it.",
  );
}

async function copyLink() {
  const hash = new URLSearchParams({ t: title.value.trim(), e: equations.value });
  history.replaceState(null, "", `#${hash}`);
  try {
    await navigator.clipboard.writeText(location.href);
    after.textContent = "Link copied. It opens this circuit.";
  } catch {
    after.textContent = "Copy the link from the address bar. It opens this circuit.";
  }
}

equations.addEventListener("focus", startPython, { once: true });
equations.addEventListener("input", edited);
picker.addEventListener("change", () => picker.value && openExample(Number(picker.value)));
download.addEventListener("click", saveFile);
share.addEventListener("click", copyLink);
addEventListener("hashchange", openLink);

try {
  const response = await fetch("examples.json");
  if (!response.ok) throw new Error(response.status);
  examples = await response.json();
} catch {
  setStatus("Couldn't load the examples. You can still type your own equations.", true);
}
picker.append(new Option("Your own equations", ""), ...examples.map((x, i) => new Option(x.name, i)));
if (!openLink() && examples.length) openExample(0);
