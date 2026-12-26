# Digital Works (`.dwm`) Circuit Compiler

[![CI](https://github.com/lunizura/digital-works-compiler/actions/workflows/ci.yml/badge.svg)](https://github.com/lunizura/digital-works-compiler/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/lunizura/digital-works-compiler/blob/main/LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#installation)

**Ask an AI for a logic circuit, get a file that opens in Digital Works.**

**[Try it in your browser](https://lunizura.github.io/digital-works-compiler/)**: type equations, flip the switches, download the `.dwm` file. Nothing to install.

<p align="center">
  <img src="https://raw.githubusercontent.com/lunizura/digital-works-compiler/main/docs/showcase_full_adder.png" alt="Full adder compiled from Boolean DSL to Digital Works (.dwm) binary geometry" width="100%" />
</p>

Digital Works 3.04 is a closed-source logic simulator used in digital logic courses. This project documents its `.dwm` file format and gives Python scripts, the command line, and AI assistants a way to create, check, and read those files. No dependencies.

```bash
pip install digital-works-compiler
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -o half_adder.dwm --truth-table
```

If this saved you time on a circuit, a ⭐ [on GitHub](https://github.com/lunizura/digital-works-compiler) helps other students find it.

## Use it with AI

**Coding agents** (Claude Code, Cursor, Codex, and others): point them at [`AGENTS.md`](https://github.com/lunizura/digital-works-compiler/blob/main/AGENTS.md), which covers equations, flip-flops, layout, and checks.

**Chat apps that support MCP** (such as Claude Desktop): install the package, then add this server to the app's MCP configuration:

```json
{
  "mcpServers": {
    "digital-works": {
      "command": "dwm-mcp",
      "env": { "DWM_OUTPUT_DIR": "C:/Users/you/Documents/Circuits" }
    }
  }
}
```

Then ask, for example: *"Make a 2-to-4 decoder with enable for Digital Works."* The assistant creates the file in that folder and gets its truth table back to check. The server only writes `.dwm` files inside `DWM_OUTPUT_DIR` and never replaces one unless told to. It handles combinational logic; circuits with flip-flops need the Python API.

## Examples

| File | What it is |
| --- | --- |
| [`traffic_light_3way.dwm`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/traffic_light_3way.dwm) | Three-way traffic light with 4 D flip-flops. Tutorial: [English](https://github.com/lunizura/digital-works-compiler/blob/main/docs/tutorial-traffic-light.md), [Bahasa Indonesia](https://github.com/lunizura/digital-works-compiler/blob/main/docs/tutorial-lampu-lalu-lintas.md) |
| [`cpu_4bit_sap1.dwm`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/cpu_4bit_sap1.dwm) | 4-bit CPU with a shared bus, ALU, program ROM, and 7-segment output |
| [`counter_2bit.py`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/counter_2bit.py) | Clocked 2-bit counter written with the Python API |
| [`half_adder.dwm`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/half_adder.dwm) | Half adder generated from two equations |

See [`examples/README.md`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/README.md) for details and known limits.

## Why I Built This

Digital Works is widely used for digital logic coursework and lab assignments, but its native `.dwm` file format is an undocumented Borland Delphi VCL binary stream. Manually dragging gates and wiring larger circuits (adders, multiplexers, decoders, K-map truth tables) inside the GUI is tedious and error-prone.

This toolkit lets you describe circuits in Python, Boolean equations, or truth tables, automatically minimize and lay them out, simulate their truth tables to verify correctness, and compile them straight into authentic `.dwm` binary files—or inspect and simulate existing `.dwm` files from the CLI.

## Features

- **Authentic `.dwm` Binary Serializer (`dwm_builder.py`)** — Emits Borland Delphi VCL `TWriter` / `TSerializeWriter` streams (`04 dd c4 22 00`) with exact 6-sublist canvas partitioning (logic/texts, tags, inputs, outputs, `TSolder` joints, `TWire` segments), native `HasLabel` / `TGraphicText` label serialization, and automatic 3-way `TSolder` fan-out decomposition.
- **Full 20+ Component Catalog** — Supports `NOT` (exact asymmetric `-20/+30` geometry), 2/3/4-input `AND`, `OR`, `NAND`, `NOR`, `XOR`, `XNOR`, `DFF`, `TRISTATE`, `INPUT`, `CLOCK`, `SUPPLY`, `GROUND`, `SWITCH`, `LED`, `SEVEN_SEG` (4x4 pins), `NUMERIC` (4-bit hex display), and canvas `TextAnnotation`.
- **Exact Binary Reader (`dwm_reader.py`)** — Parses Digital Works 2.0 (`0x14`), 3.0 (`0x1E`), and 3.04 (`0x22`) binary streams to strict EOF across all 20 reference seeds (including 25,510-object circuits) with `DWMBuilder.load()` / `from_bytes()` round-trip support.
- **Boolean Synthesizer, Quine-McCluskey Minimizer & Auto-Layout (`dwm_synth.py`)** — Compiles Boolean equations (with common subexpression sharing and native 3/4-input gate folding) or truth tables (with don't-cares via exact Quine-McCluskey minimization) into layered, track-routed, DRC-clean circuits.
- **Built-in Combinational Simulator & DRC Validator** — Evaluate circuits in Python (`simulate()`, `truth_table()`, `format_truth_table()`) and catch short circuits, multi-driver contention, floating inputs, and off-grid geometry via `validate()`.
- **CLI (`dwm_cli.py` / `dwm-compile`)** — Compile expressions, disassemble `.dwm` files, simulate truth tables, and run DRC checks from the terminal.

## Installation

Requires Python 3.10+ with **zero external runtime dependencies**.

Install from PyPI with pip:

```bash
pip install digital-works-compiler
```

Or clone the repository and install in editable mode:

```bash
git clone https://github.com/lunizura/digital-works-compiler.git
cd digital-works-compiler
pip install -e .
```

Either way this provides the `dwm-compile` and `dwm-mcp` commands.

## Quick Start

### 1. Compile Directly From Boolean Equations

```python
from dwm_builder import DWMBuilder
from dwm_synth import format_truth_table

circuit = DWMBuilder.from_equations(
    """
    SUM  = A ^ B ^ CIN
    COUT = (A & B) | (CIN & (A ^ B))
    """,
    title="Full Adder",
)

assert circuit.validate() == []
print(format_truth_table(circuit))
circuit.save("full_adder.dwm")
```

### 2. Synthesize From a Truth Table (Quine-McCluskey Minimization)

```python
from dwm_builder import DWMBuilder

circuit = DWMBuilder.from_truth_table(
    inputs=["A", "B", "C"],
    outputs={
        "MAJ": [0, 0, 0, 1, 0, 1, 1, 1],
        "ODD": [0, 1, 1, 0, 1, 0, 0, 1],
    },
    title="Majority & Parity",
)
circuit.save("majority_parity.dwm")
```

### 3. Manual Schematic Construction

```python
from dwm_builder import DWMBuilder, CL_GREEN

circuit = DWMBuilder(title="Half Adder")

a = circuit.add_input(80, 100, label="A")
b = circuit.add_input(80, 200, label="B")

xor_gate = circuit.add_gate("XOR", 220, 120)
and_gate = circuit.add_gate("AND", 220, 220)

sum_led = circuit.add_led(360, 120, label="SUM", color=CL_GREEN)
carry_led = circuit.add_led(360, 220, label="CARRY")

circuit.connect(a.pins["out"], xor_gate.pins["in1"])
circuit.connect(b.pins["out"], xor_gate.pins["in2"])
circuit.connect(a.pins["out"], and_gate.pins["in1"])
circuit.connect(b.pins["out"], and_gate.pins["in2"])
circuit.connect(xor_gate.pins["out"], sum_led.pins["in"])
circuit.connect(and_gate.pins["out"], carry_led.pins["in"])

print(circuit.preview())
circuit.save("half_adder.dwm")
```

### 4. CLI Usage

```bash
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -o half_adder.dwm --preview --truth-table
dwm-compile inspect half_adder.dwm -v
dwm-compile simulate half_adder.dwm
dwm-compile validate half_adder.dwm
```

## Worked Example: Half Adder

The [`examples/`](https://github.com/lunizura/digital-works-compiler/tree/main/examples) directory contains a complete worked example.
The input, [`examples/half_adder_equations.txt`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/half_adder_equations.txt),
is two Boolean equations:

```text
SUM = A ^ B; CARRY = A & B
```

Compile it from the repository root:

```bash
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -t "Half Adder" -o examples/half_adder.dwm --preview --truth-table
```

The exact output of that command (also saved in
[`examples/half_adder_output.txt`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/half_adder_output.txt)) is:

```text
=== Circuit: Half Adder (6 components, 6 wires) ===
             +----------
    [INPUT:A]+              [XOR]------------------[LED:SUM]
           +-+----------
           | |
           | |
           | |
           | |
           | |
           | +----------
    [INPUT:B]               [AND]------------------[LED:CARRY]
           +------------
Components:
  [1] INPUT 'A' at (90.0, 80.0)
  [2] INPUT 'B' at (90.0, 150.0)
  [3] XOR at (240.0, 80.0)
  [4] AND at (240.0, 150.0)
  [5] LED 'SUM' at (390.0, 80.0)
  [6] LED 'CARRY' at (390.0, 150.0)

| A | B || SUM | CARRY |
|---+---++-----+-------|
| 0 | 0 ||   0 |     0 |
| 0 | 1 ||   1 |     0 |
| 1 | 0 ||   1 |     0 |
| 1 | 1 ||   0 |     1 |
Wrote examples/half_adder.dwm (2153 bytes)
```

The generated schematic is committed as
[`examples/half_adder.dwm`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/half_adder.dwm) (2,153 bytes), ready to
open in Digital Works. It passes `dwm-compile validate
examples/half_adder.dwm` with `DRC: PASS (0 issues)`. See
[`examples/README.md`](https://github.com/lunizura/digital-works-compiler/blob/main/examples/README.md) for details.

## Repository Structure

```text
.
├── dwm_builder.py                # Core VCL serializer, component catalog, TSolder router, DRC validator
├── dwm_reader.py                 # Full Borland Delphi VCL binary reader (v0x14 / v0x1E / v0x22)
├── dwm_synth.py                  # Boolean compiler, Quine-McCluskey minimizer, auto-layout, simulator
├── dwm_cli.py                    # CLI entry point (dwm-compile)
├── dwm_mcp.py                   # MCP server for AI assistants (dwm-mcp)
├── AGENTS.md                     # Usage guide for AI agents
├── DWM_FORMAT.md                 # Reverse-engineered Digital Works 3.04 .dwm binary specification
├── test_builder.py               # Standalone & pytest verification suite (43 tests)
├── tests/
│   ├── conftest.py               # Shared test fixtures
│   ├── test_e2e.py               # 4-tier E2E test suite (135 tests)
│   ├── test_tier5_adversarial.py # White-box adversarial stress tests (48 tests)
│   ├── test_examples_and_mcp.py  # Gate-level example runs, wiring, and MCP server tests
│   └── test_v2_upgrades.py       # Reader, TSolder, DRC, synthesizer, simulator, and CLI tests
├── reference_seeds/              # 20 authentic .dwm calibration files
├── examples/                     # Traffic light, CPU, counter, and half adder
├── docs/                         # Tutorials
├── pyproject.toml                # Package, CLI entry point, pytest & ruff config
├── .github/workflows/ci.yml      # GitHub Actions CI across Python 3.10–3.13
└── LICENSE                       # MIT License
```

## Running Tests

```bash
python test_builder.py
python -m pytest -v
```

## License

Released under the [MIT License](https://github.com/lunizura/digital-works-compiler/blob/main/LICENSE).

> Unofficial, independent tool — not affiliated with or endorsed by Digital Works / the .dwm format's original authors. Format notes in `DWM_FORMAT.md` are interoperability documentation from observed files; reference seeds are sample circuits for testing. The MIT licence covers this code and documentation, not third-party trademarks.
