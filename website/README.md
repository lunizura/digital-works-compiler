# Website

Type equations, try the circuit, download a `.dwm` file. A static page that runs this repository's Python code in the browser with [Pyodide](https://pyodide.org).

```bash
python website/build.py _site
python -m http.server -d _site
```

Then open <http://localhost:8000>.

- `static/` is the page. `worker.js` loads Pyodide from the jsDelivr CDN at a pinned version, only when someone edits the equations.
- `bridge.py` turns equations into the JSON the page draws.
- `examples.json` holds the ready-made equations. The build compiles them, so they show before Python loads.

`.github/workflows/website.yml` publishes to GitHub Pages when `main` changes. In the repository settings, **Pages → Source** must be set to **GitHub Actions**.
