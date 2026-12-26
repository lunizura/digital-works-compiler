"""The website build and the Python code it runs in the browser."""

import base64
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dwm_builder import DWMBuilder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "website"))

import bridge  # noqa: E402

EXAMPLES = {x["name"]: x["equations"] for x in json.loads((ROOT / "website/examples.json").read_text("utf-8"))}


def _table(result):
    table = result["table"]
    return [dict(zip(table["inputs"] + table["outputs"], row)) for row in table["rows"]]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    subprocess.run([sys.executable, str(ROOT / "website/build.py"), str(out)], check=True)
    return out


def test_every_local_file_the_page_uses_is_built(site):
    page = (site / "index.html").read_text("utf-8")
    links = [x for x in re.findall(r'(?:href|src)="([^"]+)"', page) if not x.startswith("http")]
    assert links and all((site / link).is_file() for link in links)
    worker = (site / "worker.js").read_text("utf-8")
    modules = re.findall(r'"(\w+\.py)"', worker)
    assert sorted(modules) == sorted(p.name for p in (site / "py").iterdir())


def test_bridge_works_with_only_the_published_modules(site):
    code = "import json, bridge; print(json.loads(bridge.compile_json('Y = A & B', 'T'))['ok'])"
    run = subprocess.run([sys.executable, "-c", code], cwd=site / "py", capture_output=True, text=True)
    assert run.stdout.strip() == "True", run.stderr


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_file_matches_its_table(name):
    result = bridge.compile_circuit(EXAMPLES[name], name)
    circuit = DWMBuilder.from_bytes(base64.b64decode(result["file"]))
    assert circuit.validate() == []
    assert circuit.truth_table()[2] == _table(result)


def test_bcd_example_shows_the_right_segments():
    digits = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"]
    for row in _table(bridge.compile_circuit(EXAMPLES["BCD to 7-segment"], "x")):
        value = row["D3"] * 8 + row["D2"] * 4 + row["D1"] * 2 + row["D0"]
        if value < 10:
            assert {s for s in "abcdefg" if row[s]} == set(digits[value]), value


def test_numbered_inputs_are_listed_highest_first():
    inputs = {name: bridge.compile_circuit(EXAMPLES[name], name)["table"]["inputs"] for name in EXAMPLES}
    assert inputs["BCD to 7-segment"] == ["D3", "D2", "D1", "D0"]
    assert inputs["Traffic light logic"] == ["Q3", "Q2", "Q1", "Q0"]
    assert inputs["4-to-1 multiplexer"] == ["S1", "S0", "D0", "D1", "D2", "D3"]


def test_junction_dots_only_where_wires_branch():
    straight = [[(0, 0), (50, 0), (50, 40)]]
    assert bridge._junctions(straight) == []
    assert bridge._junctions(straight + [[(0, 0), (90, 0)]]) == [(50, 0)]


@pytest.mark.parametrize("equations", ["", "Y = A &", "Y = Y & A", "_t = A", "Y = " + "(" * 5000 + "A"])
def test_mistakes_are_reported(equations):
    result = bridge.compile_circuit(equations, "T")
    assert result["ok"] is False and result["error"]


def test_table_is_left_out_above_eight_inputs():
    result = bridge.compile_circuit("Y = " + " ^ ".join("ABCDEFGHI"), "T")
    assert result["ok"] and result["table"] is None and result["inputs"] == 9
