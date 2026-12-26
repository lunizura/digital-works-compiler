// Runs the project's own Python code in the browser, off the main thread.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const FILES = ["dwm_builder.py", "dwm_reader.py", "dwm_synth.py", "bridge.py"];

async function start() {
  const [pyodide, ...sources] = await Promise.all([
    loadPyodide(),
    ...FILES.map(async (name) => {
      const response = await fetch(new URL(`py/${name}`, import.meta.url));
      if (!response.ok) throw new Error(`${name}: HTTP ${response.status}`);
      return response.text();
    }),
  ]);
  FILES.forEach((name, i) => pyodide.FS.writeFile(name, sources[i]));
  return pyodide.runPython("import sys; sys.path.insert(0, '.'); import bridge; bridge.compile_json");
}

const ready = start();
ready.then(
  () => postMessage({ type: "ready" }),
  (error) => postMessage({ type: "failed", error: String(error) }),
);

onmessage = async ({ data }) => {
  const compile = await ready;
  try {
    postMessage({ type: "result", id: data.id, result: JSON.parse(compile(data.equations, data.title)) });
  } catch (error) {
    const last = String(error).trim().split("\n").pop();
    postMessage({ type: "result", id: data.id, result: { ok: false, error: last } });
  }
};
