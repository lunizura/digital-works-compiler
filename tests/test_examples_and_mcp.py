"""Checks the showcase circuits gate by gate, the drawn wiring, and the MCP server."""

from __future__ import annotations

import itertools
import json
import os
import random
import runpy
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

import dwm_mcp
from clocked_sim import ClockedSim
from dwm_builder import DWMBuilder

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def net_clashes(circuit: DWMBuilder) -> list:
    """Points where a wire runs along, or touches a corner or joint of, another net."""
    wires, _solders, _pins = circuit._compile_netlist_with_solders()
    root: dict = {}

    def find(x: int) -> int:
        while root.setdefault(x, x) != x:
            x = root[x]
        return x

    for w in wires:
        root[find(id(w.source_pin))] = find(id(w.dest_pin))
    corners = defaultdict(set)
    segments = []
    for w in wires:
        net = find(id(w.source_pin))
        for p in w.points:
            corners[p].add(net)
        segments += [(net, min(s), max(s)) for s in zip(w.points, w.points[1:])]
    return [
        p
        for net, (x1, y1), (x2, y2) in segments
        for p, nets in corners.items()
        if x1 <= p[0] <= x2 and y1 <= p[1] <= y2 and nets != {net}
    ]


def test_generated_wiring_never_merges_two_nets() -> None:
    rng = random.Random(7)

    def expr(depth: int) -> str:
        if depth == 0:
            return rng.choice("ABCDE")
        op = rng.choice([" & ", " | ", " ^ ", " ~& "])
        count = rng.choice([2, 3, 4]) if op in (" & ", " | ") else 2
        return "(" + op.join(expr(depth - 1) for _ in range(count)) + ")"

    for _ in range(25):
        circuit = DWMBuilder.from_equations([f"Y{i} = {expr(2)}" for i in range(3)])
        assert net_clashes(circuit) == []
        reloaded = DWMBuilder.from_bytes(circuit.to_bytes())
        assert sorted(w.points for w in reloaded.wires) == sorted(w.points for w in circuit.wires)


def _leds(circuit: DWMBuilder) -> dict:
    return {(c.x, c.y): i for i, c in enumerate(circuit.components) if c.comp_type == "LED"}


def test_counter_example() -> None:
    circuit = runpy.run_path(str(EXAMPLES / "counter_2bit.py"))["build"]()
    assert circuit.validate() == [] and net_clashes(circuit) == []
    assert circuit.to_bytes() == (EXAMPLES / "counter_2bit.dwm").read_bytes()
    sim, leds = ClockedSim(circuit), _leds(circuit)
    for n in range(6):
        value = sim.read(leds[700.0, 220.0], "in") + 2 * sim.read(leds[700.0, 90.0], "in")
        assert value == n % 4
        sim.tick()


def test_traffic_light_runs_all_twelve_states() -> None:
    circuit = DWMBuilder.load(str(EXAMPLES / "traffic_light_3way.dwm"))
    assert circuit.validate() == [] and net_clashes(circuit) == []
    sim, leds = ClockedSim(circuit), _leds(circuit)
    for step in range(24):
        road, timer = divmod(step % 12, 4)
        for r, y in enumerate((160.0, 300.0, 440.0)):
            lamps = [sim.read(leds[x, y], "in") for x in (975.0, 1015.0, 1055.0)]
            green, yellow = r == road and timer < 3, r == road and timer == 3
            assert lamps == [int(r != road), int(yellow), int(green)]
        sim.tick()


def test_cpu_counts_one_two_three_from_second_pass() -> None:
    circuit = DWMBuilder.load(str(EXAMPLES / "cpu_4bit_sap1.dwm"))
    assert circuit.validate() == []
    sim, leds = ClockedSim(circuit), _leds(circuit)
    shown = []
    for _ in range(64):
        bits = [sim.read(leds[990.0, y], "in") for y in (1475.0, 1545.0, 1615.0, 1685.0)]
        value = sum(b << i for i, b in enumerate(bits))
        if not shown or shown[-1] != value:
            shown.append(value)
        sim.tick()
    assert shown == [0, 1, 2, 3]


def _call(name: str, **arguments) -> tuple:
    reply = dwm_mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return reply["result"]["content"][0]["text"], reply["result"]["isError"]


@pytest.fixture
def out_dir(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("DWM_OUTPUT_DIR", str(tmp_path / "out"))
    return tmp_path / "out"


class TestMCP:
    def test_stdio_session(self, tmp_path: Path) -> None:
        messages = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "create_circuit",
                    "arguments": {"equations": "Y = A & B", "filename": "and.dwm"},
                },
            },
            {"id": 4, "method": "nope"},
        ]
        stdin = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages) + "{bad\n"
        run = subprocess.run(
            [sys.executable, str(ROOT / "dwm_mcp.py")],
            input=stdin.encode(),
            capture_output=True,
            env={**os.environ, "DWM_OUTPUT_DIR": str(tmp_path)},
            timeout=30,
        )
        replies = [json.loads(line) for line in run.stdout.splitlines()]
        assert [r["id"] for r in replies] == [1, 2, 3, 4, None]
        assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
        assert len(replies[1]["result"]["tools"]) == 5
        assert "| 1 | 1 || 1 |" in replies[2]["result"]["content"][0]["text"]
        assert replies[3]["error"]["code"] == -32601
        assert replies[4]["error"]["code"] == -32700
        assert (tmp_path / "and.dwm").exists()

    def test_create_then_check(self, out_dir: Path) -> None:
        text, failed = _call(
            "create_circuit_from_truth_table",
            inputs=["A", "B"],
            outputs={"Y": [0, 1, 1, None]},
            filename="t.dwm",
        )
        assert not failed, text
        assert _call("validate_circuit", path="t.dwm") == ("Design checks: passed", False)
        assert "| A | B || Y |" in _call("simulate_circuit", path="t.dwm")[0]
        assert "TLEDDevice=1" in _call("inspect_circuit", path="t.dwm")[0]

    @pytest.mark.parametrize("name", ["../evil.dwm", "notes.txt"])
    def test_refuses_unsafe_file_names(self, out_dir: Path, name: str) -> None:
        _text, failed = _call("create_circuit", equations="Y = A", filename=name)
        assert failed
        assert not list(out_dir.parent.rglob("*.*"))

    def test_overwrite_must_be_explicit(self, out_dir: Path) -> None:
        for equations, extra, expect_failure in itertools.zip_longest(
            ["Y = A", "Y = ~A", "Y = ~A"], [{}, {}, {"overwrite": True}], [False, True, False]
        ):
            _text, failed = _call("create_circuit", equations=equations, filename="a.dwm", **extra)
            assert failed is expect_failure

    def test_bad_input_is_reported_to_the_model(self, out_dir: Path) -> None:
        text, failed = _call("create_circuit", equations="Y = Y & A", filename="a.dwm")
        assert failed and "Circular definition" in text
        assert _call("create_circuit", equations="Y = A")[1]
        assert _call("create_circuit", equations=5, filename="a.dwm")[1]


def test_agents_guide_examples_run(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    blocks = (ROOT / "AGENTS.md").read_text(encoding="utf-8").split("```python\n")[1:]
    assert len(blocks) == 2
    for block in blocks:
        scope: dict = {}
        exec(block.split("```")[0], scope)
        circuit = scope.get("circuit") or scope["c"]
        assert net_clashes(circuit) == []
    assert len(list(tmp_path.glob("*.dwm"))) == 2
