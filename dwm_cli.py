"""
dwm_cli.py — Command-Line Interface for Digital Works (.dwm) Circuit Compiler

Usage:
    dwm-compile expr "SUM = A ^ B; CARRY = A & B" -o half_adder.dwm --preview --truth-table
    dwm-compile inspect circuit.dwm
    dwm-compile simulate circuit.dwm
    dwm-compile validate circuit.dwm
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path
from typing import List, Optional

from dwm_builder import DWMBuilder
from dwm_reader import read_dwm_file, _term_safe
from dwm_synth import compile_equations, format_truth_table


REPO_URL = "https://github.com/lunizura/digital-works-compiler"

# Set by CI services and by coding agents in the shells they run.
_AUTOMATION_VARS = ("CI", "AI_AGENT", "CLAUDECODE", "CURSOR_AGENT", "GEMINI_CLI", "CODEX_SANDBOX")


def _hint_marker() -> Path:
    """File whose existence means the star hint was already shown to this user."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    else:
        base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "digital-works-compiler" / "star-hint-shown"


def _show_star_hint_once() -> None:
    """Shows the repository link once, and only to a person at a terminal."""
    if any(os.environ.get(name) for name in _AUTOMATION_VARS):
        return
    if not all(s is not None and s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        return
    try:
        marker = _hint_marker()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch(exist_ok=False)
    except (OSError, RuntimeError):
        return  # Already shown, or it could not be remembered and would repeat.
    print(f"\nMade with {REPO_URL}\nA star helps others find it. (This message is shown only once.)", file=sys.stderr)


def _cmd_expr(args: argparse.Namespace) -> int:
    circuit = compile_equations(args.equations, title=args.title)
    issues = circuit.validate()
    if args.preview:
        print(circuit.preview())
    if args.truth_table:
        print(format_truth_table(circuit))
    if args.output:
        circuit.save(args.output)
        print(f"Wrote {args.output} ({len(circuit.to_bytes())} bytes)")
    if issues:
        print(f"DRC warnings ({len(issues)}):", file=sys.stderr)
        for msg in issues:
            print(f"  - {msg}", file=sys.stderr)
    elif args.output:
        _show_star_hint_once()
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    doc = read_dwm_file(args.file)
    print(doc.summary())
    if args.verbose:
        print("\nComponents:")
        for c in doc.components:
            pos = f"({c.x:.1f}, {c.y:.1f})" if c.x is not None and c.y is not None else "(graphic)"
            lbl = f" label={c.label!r}" if c.label else ""
            print(f"  [sublist {c.sublist_index}] {_term_safe(c.delphi_class)} at {pos}{lbl} ({len(c.pins)} pins)")
    return 0


def _load_quietly(path: str) -> DWMBuilder:
    """Loads a circuit whose losses the calling command reports itself."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return DWMBuilder.load(path)


def _cmd_simulate(args: argparse.Namespace) -> int:
    circuit = _load_quietly(args.file)
    try:
        table = format_truth_table(circuit)
    except ValueError as exc:
        print(f"Cannot simulate {args.file}: {_term_safe(str(exc))}", file=sys.stderr)
        return 1
    print(f"Truth table for {args.file} ({_term_safe(circuit.title)}):")
    print(table)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    doc = read_dwm_file(args.file, strict_eof=True)
    circuit = _load_quietly(args.file)
    issues = circuit.validate()
    print(doc.summary())
    if not issues:
        print("\nDRC: PASS (0 issues)")
        return 0
    print(f"\nDRC: {len(issues)} issue(s) found:")
    for msg in issues:
        print(f"  - {_term_safe(msg)}")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dwm-compile",
        description="Digital Works (.dwm) Circuit Compiler, Disassembler, and Simulator",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_expr = sub.add_parser("expr", help="Compile Boolean equations into a .dwm circuit")
    p_expr.add_argument("equations", help="Boolean equations separated by ';' or newlines")
    p_expr.add_argument("-o", "--output", help="Output .dwm file path")
    p_expr.add_argument("-t", "--title", default="Synthesized Circuit", help="Circuit title")
    p_expr.add_argument("--preview", action="store_true", help="Print ASCII schematic preview")
    p_expr.add_argument("--truth-table", action="store_true", help="Print simulated truth table")
    p_expr.set_defaults(func=_cmd_expr)

    p_insp = sub.add_parser("inspect", help="Inspect a binary .dwm file")
    p_insp.add_argument("file", help="Path to .dwm file")
    p_insp.add_argument("-v", "--verbose", action="store_true", help="List every component")
    p_insp.set_defaults(func=_cmd_inspect)

    p_sim = sub.add_parser("simulate", help="Simulate a .dwm file and print its truth table")
    p_sim.add_argument("file", help="Path to .dwm file")
    p_sim.set_defaults(func=_cmd_simulate)

    p_val = sub.add_parser("validate", help="Validate binary format & electrical DRC on a .dwm file")
    p_val.add_argument("file", help="Path to .dwm file")
    p_val.set_defaults(func=_cmd_validate)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
