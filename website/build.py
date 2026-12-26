"""
build.py — assembles the website into a folder that any static host can serve.

    python website/build.py _site
    python -m http.server -d _site
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]

from bridge import compile_circuit  # noqa: E402

PYTHON_FILES = (ROOT / "dwm_builder.py", ROOT / "dwm_reader.py", ROOT / "dwm_synth.py", HERE / "bridge.py")
DOWNLOADS = ("traffic_light_3way.dwm", "cpu_4bit_sap1.dwm", "counter_2bit.dwm")


def build(out: Path) -> None:
    shutil.copytree(HERE / "static", out, dirs_exist_ok=True)
    (out / "py").mkdir(exist_ok=True)
    for source in PYTHON_FILES:
        shutil.copy(source, out / "py" / source.name)
    (out / "files").mkdir(exist_ok=True)
    for name in DOWNLOADS:
        shutil.copy(ROOT / "examples" / name, out / "files" / name)

    # Compiled ahead of time so the page works before Python has loaded.
    examples = json.loads((HERE / "examples.json").read_text(encoding="utf-8"))
    for example in examples:
        example["result"] = compile_circuit(example["equations"], example["name"])
        if not example["result"]["ok"]:
            raise SystemExit(f"{example['name']}: {example['result']['error']}")
    (out / "examples.json").write_text(json.dumps(examples, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python website/build.py OUTPUT_FOLDER")
    build(Path(sys.argv[1]))
