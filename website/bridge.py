"""
bridge.py — turns equations into everything the web page shows, as plain JSON types.

Runs in the visitor's browser (Pyodide) and in build.py, which prepares the examples.
"""

from __future__ import annotations

import base64
import json
from typing import Any, Dict, List, Set, Tuple

from dwm_builder import DWMBuilder
from dwm_synth import compile_equations, evaluate_truth_table

MAX_TABLE_INPUTS = 8

Point = Tuple[float, float]


def _junctions(paths: List[List[Point]]) -> List[Point]:
    """Points where three or more wire directions of one signal meet."""
    segments = [(a, b) for path in paths for a, b in zip(path, path[1:]) if a != b]
    dots = []
    for x, y in sorted({p for path in paths for p in path}):
        directions: Set[str] = set()
        for (x1, y1), (x2, y2) in segments:
            if y1 == y2 == y and min(x1, x2) <= x <= max(x1, x2):
                directions |= {"left"} if x > min(x1, x2) else set()
                directions |= {"right"} if x < max(x1, x2) else set()
            elif x1 == x2 == x and min(y1, y2) <= y <= max(y1, y2):
                directions |= {"up"} if y > min(y1, y2) else set()
                directions |= {"down"} if y < max(y1, y2) else set()
        if len(directions) > 2:
            dots.append((x, y))
    return dots


def _drawing(circuit: DWMBuilder) -> Dict[str, Any]:
    pin_ref = {
        id(pin): f"{index}.{name}"
        for index, comp in enumerate(circuit.components)
        for name, pin in comp.pins.items()
    }
    parts = [
        {
            "type": comp.comp_type,
            "x": comp.x,
            "y": comp.y,
            "label": comp.label,
            "pins": {name: [p.x - comp.x, p.y - comp.y] for name, p in comp.pins.items()},
        }
        for comp in circuit.components
    ]
    wires = [
        {"from": pin_ref[id(w.source_pin)], "to": pin_ref[id(w.dest_pin)], "points": w.points}
        for w in circuit.wires
    ]
    nets: Dict[str, List[List[Point]]] = {}
    for wire in wires:
        nets.setdefault(wire["from"], []).append(wire["points"])
    dots = [{"from": ref, "at": dot} for ref, paths in nets.items() for dot in _junctions(paths)]
    return {"parts": parts, "wires": wires, "dots": dots}


def compile_circuit(equations: str, title: str) -> Dict[str, Any]:
    try:
        circuit = compile_equations(equations, title=title)
        kinds = [c.comp_type for c in circuit.components]
        if "LED" not in kinds:
            raise ValueError("No outputs: every signal starts with '_', which marks it as internal")
        issues = circuit.validate()
        if issues:
            raise ValueError("Design checks failed: " + "; ".join(issues))
        table = None
        if kinds.count("INPUT") <= MAX_TABLE_INPUTS:
            inputs, outputs, rows = evaluate_truth_table(circuit)
            table = {
                "inputs": inputs,
                "outputs": outputs,
                "rows": [[row[name] for name in inputs + outputs] for row in rows],
            }
        return {
            "ok": True,
            "inputs": kinds.count("INPUT"),
            "outputs": kinds.count("LED"),
            "gates": sum(k not in ("INPUT", "LED", "SUPPLY", "GROUND") for k in kinds),
            "table": table,
            "drawing": _drawing(circuit),
            "file": base64.b64encode(circuit.to_bytes()).decode("ascii"),
        }
    except RecursionError:
        return {"ok": False, "error": "This expression is nested too deeply"}
    except (ValueError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def compile_json(equations: str, title: str) -> str:
    return json.dumps(compile_circuit(equations, title), separators=(",", ":"))
