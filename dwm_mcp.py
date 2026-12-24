"""
dwm_mcp.py — Model Context Protocol (MCP) server for Digital Works (.dwm) circuits

Lets AI assistants create, check, and simulate Digital Works circuits over stdio.
Zero dependencies: speaks newline-delimited JSON-RPC 2.0 directly.

Circuits are only ever written inside DWM_OUTPUT_DIR (default: current directory).
"""

from __future__ import annotations

import json
import os
import sys
import warnings
from importlib import metadata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from dwm_builder import DWMBuilder
from dwm_reader import _term_safe, read_dwm_file
from dwm_synth import compile_equations, compile_truth_table, format_truth_table

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_TABLE_INPUTS = 8

INSTRUCTIONS = (
    "Creates circuits for the Digital Works logic simulator. Describe combinational "
    "logic with create_circuit (Boolean equations) or create_circuit_from_truth_table, "
    "then compare the returned truth table with what the user asked for. These tools "
    "cannot create clocked circuits; use the Python API for flip-flops."
)

_FILENAME = {
    "type": "string",
    "description": "Output file name ending in .dwm, relative to the output folder.",
}
_OVERWRITE = {
    "type": "boolean",
    "description": "Replace the file if it already exists. Default false.",
}
_PATH = {"type": "string", "description": "Path of an existing .dwm file."}


def _output_dir() -> Path:
    return Path(os.environ.get("DWM_OUTPUT_DIR") or ".").expanduser().resolve()


def _input_path(path: str) -> str:
    return str(_output_dir() / Path(path).expanduser())


def _write(circuit: DWMBuilder, filename: str, overwrite: bool) -> Path:
    root = _output_dir()
    target = (root / filename).resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"filename must stay inside the output folder {root}")
    if target.suffix.lower() != ".dwm":
        raise ValueError("filename must end in .dwm")
    data = circuit.to_bytes()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(target, "wb" if overwrite else "xb") as f:
            f.write(data)
    except FileExistsError:
        raise ValueError(f"{target} already exists; pass overwrite=true to replace it") from None
    return target


def _table(circuit: DWMBuilder) -> str:
    count = sum(c.comp_type == "INPUT" for c in circuit.components)
    if count > MAX_TABLE_INPUTS:
        return f"Truth table omitted: {count} inputs (limit {MAX_TABLE_INPUTS})."
    return format_truth_table(circuit)


def _finish(circuit: DWMBuilder, filename: str, overwrite: bool) -> str:
    issues = circuit.validate()
    if issues:
        raise ValueError("Circuit failed design checks:\n" + "\n".join(issues))
    table = _table(circuit)
    target = _write(circuit, filename, overwrite)
    return f"Wrote {target}\nDesign checks: passed\n\n{table}"


def _load(path: str) -> DWMBuilder:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # losses are reported by the tools
        return DWMBuilder.load(_input_path(path))


def create_circuit(
    equations: str, filename: str, title: str = "Circuit", overwrite: bool = False
) -> str:
    return _finish(compile_equations(equations, title=title), filename, overwrite)


def create_circuit_from_truth_table(
    inputs: List[str],
    outputs: Dict[str, List[Optional[int]]],
    filename: str,
    title: str = "Circuit",
    overwrite: bool = False,
) -> str:
    return _finish(compile_truth_table(inputs, outputs, title=title), filename, overwrite)


def inspect_circuit(path: str) -> str:
    doc = read_dwm_file(_input_path(path))
    lines = [doc.summary()]
    for text in doc.texts[:50]:
        lines.append(f"  Note: {_term_safe(text.text)}")
    return "\n".join(lines)


def simulate_circuit(path: str) -> str:
    return _table(_load(path))


def validate_circuit(path: str) -> str:
    issues = _load(path).validate()
    if not issues:
        return "Design checks: passed"
    shown = "\n".join(f"- {_term_safe(i)}" for i in issues[:50])
    return f"Design checks: {len(issues)} issue(s)\n{shown}"


def _schema(required: List[str], **properties: Any) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


_TITLE = {"type": "string", "description": "Title stored in the file."}

TOOLS: Dict[str, Dict[str, Any]] = {
    "create_circuit": {
        "run": create_circuit,
        "description": (
            "Create a Digital Works circuit file from Boolean equations and return its "
            "truth table. Combinational logic only."
        ),
        "inputSchema": _schema(
            ["equations", "filename"],
            equations={
                "type": "string",
                "description": (
                    "Equations separated by ';' or newlines, in any order, e.g. "
                    "'SUM = A ^ B; CARRY = A & B'. Operators: ~ or ' (NOT), & (AND), | (OR), "
                    "^ (XOR), ~& (NAND), ~| (NOR), ~^ (XNOR), parentheses, 0 and 1. Undefined "
                    "names become input switches; defined names become LEDs unless they "
                    "start with '_'."
                ),
            },
            filename=_FILENAME,
            title=_TITLE,
            overwrite=_OVERWRITE,
        ),
    },
    "create_circuit_from_truth_table": {
        "run": create_circuit_from_truth_table,
        "description": "Create a minimized Digital Works circuit file from a truth table.",
        "inputSchema": _schema(
            ["inputs", "outputs", "filename"],
            inputs={
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": MAX_TABLE_INPUTS,
                "description": "Input names, most significant first.",
            },
            outputs={
                "type": "object",
                "additionalProperties": {
                    "type": "array",
                    "items": {"enum": [0, 1, None]},
                },
                "description": (
                    "Output name -> 2^n values in binary counting order; null is a don't-care."
                ),
            },
            filename=_FILENAME,
            title=_TITLE,
            overwrite=_OVERWRITE,
        ),
    },
    "inspect_circuit": {
        "run": inspect_circuit,
        "description": "Summarize the parts, wires, and notes in a .dwm file.",
        "inputSchema": _schema(["path"], path=_PATH),
    },
    "simulate_circuit": {
        "run": simulate_circuit,
        "description": "Return the truth table of a combinational .dwm file.",
        "inputSchema": _schema(["path"], path=_PATH),
    },
    "validate_circuit": {
        "run": validate_circuit,
        "description": "Check a .dwm file for floating inputs, short circuits, and bad wiring.",
        "inputSchema": _schema(["path"], path=_PATH),
    },
}


def _check_arguments(schema: Dict[str, Any], args: Any) -> None:
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    missing = [k for k in schema["required"] if k not in args]
    unknown = [k for k in args if k not in schema["properties"]]
    if missing or unknown:
        raise ValueError(f"missing arguments: {missing}; unknown arguments: {unknown}")
    types = {"string": str, "boolean": bool, "array": list, "object": dict}
    for key, value in args.items():
        expected = schema["properties"][key]["type"]
        if not isinstance(value, types[expected]):
            raise ValueError(f"{key} must be of type {expected}")
    if len(args.get("inputs", ())) > MAX_TABLE_INPUTS:
        raise ValueError(f"at most {MAX_TABLE_INPUTS} inputs are supported")


def _call_tool(params: Dict[str, Any]) -> Dict[str, Any]:
    tool = TOOLS[params["name"]]
    run: Callable[..., str] = tool["run"]
    args = params.get("arguments") or {}
    try:
        _check_arguments(tool["inputSchema"], args)
        text, failed = run(**args), False
    except Exception as exc:  # reported to the model so it can correct its call
        text, failed = f"{type(exc).__name__}: {exc}", True
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def _version() -> str:
    try:
        return metadata.version("digital-works-compiler")
    except metadata.PackageNotFoundError:
        return "0+source"


def handle(message: Any) -> Optional[Dict[str, Any]]:
    """Answers one JSON-RPC message; returns None for notifications."""

    def error(code: int, text: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

    msg_id = message.get("id") if isinstance(message, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        return error(-32600, "Invalid request")
    if "id" not in message:
        return None
    method = message["method"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return error(-32602, "params must be an object")

    if method == "initialize":
        asked = params.get("protocolVersion")
        result: Dict[str, Any] = {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "digital-works-compiler", "version": _version()},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [
                {"name": name, **{k: v for k, v in tool.items() if k != "run"}}
                for name, tool in TOOLS.items()
            ]
        }
    elif method == "tools/call":
        if params.get("name") not in TOOLS:
            return error(-32602, f"Unknown tool: {params.get('name')!r}")
        result = _call_tool(params)
    else:
        return error(-32601, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main() -> int:
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            reply = handle(json.loads(line))
        except ValueError:
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        if reply is not None:
            sys.stdout.buffer.write(json.dumps(reply).encode("utf-8") + b"\n")
            sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
