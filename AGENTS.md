# Guide for AI agents

This package creates `.dwm` files for **Digital Works 3.04**, a closed-source
Windows logic simulator. You describe a circuit; it writes a file the user can
open and run. Pure Python 3.10+, no dependencies.

## Pick the right path

| The user wants | Use |
| --- | --- |
| Combinational logic (adder, decoder, mux, K-map) | Equations or a truth table |
| Flip-flops, counters, clocks, displays | The Python API, placing parts by hand |
| To check or read an existing file | `inspect`, `validate`, `simulate` |

Equations and truth tables **cannot** describe flip-flops or clocks.

## Combinational circuits

```bash
pip install digital-works-compiler
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -t "Half Adder" -o half_adder.dwm --truth-table
```

Always compare the printed truth table with what the user asked for.

Equation rules:

- Separate equations with `;` or newlines. Any order works.
- `~A` or `A'` NOT, `&` AND, `|` OR, `^` XOR, `~&` NAND, `~|` NOR, `~^` XNOR,
  parentheses, constants `0` and `1`. Precedence: NOT, AND, XOR, OR.
- Names that are never defined become input switches. Defined names become
  LEDs, unless they start with `_` (`_t = A & B` is an internal wire).
- Defining a signal twice, or in terms of itself, is an error.

From a truth table, with rows in binary counting order and `None` for don't-care:

```python
from dwm_builder import DWMBuilder

circuit = DWMBuilder.from_truth_table(
    inputs=["A", "B", "C"],  # most significant first
    outputs={"MAJ": [0, 0, 0, 1, 0, 1, 1, 1]},
    title="Majority",
)
assert circuit.validate() == []
circuit.save("majority.dwm")
```

## Clocked circuits

Place parts and connect pins yourself. Copy the structure of
[`examples/counter_2bit.py`](examples/counter_2bit.py).

```python
from dwm_builder import DWMBuilder

c = DWMBuilder("Divide by two")
clk = c.add_clock(100, 100, label="CLK")
ff = c.add_gate("DFF", 260, 100)
led = c.add_led(400, 90, label="Q")
c.connect(clk.pins["out"], ff.pins["clk"])
c.connect(ff.pins["q"], led.pins["in"])
c.connect(
    ff.pins["q_bar"],
    ff.pins["d"],
    waypoints=[(305, 110), (305, 150), (205, 150), (205, 90)],
)
assert c.validate() == []
c.save("divide_by_two.dwm")
```

Layout rules:

- Coordinates are pixels, x to the right and **y downwards**, in multiples of 5.
- Leave about 150 px between columns and 70 px between rows.
- `waypoints` are the wire's corners. Every segment must be horizontal or vertical.
- To feed several pins from one output, call `connect` once per destination and
  start the paths along the same line. Junction dots are added for you.
- Do not run two different signals along the same line.

| Part | Call | Pins (offset from x, y) |
| --- | --- | --- |
| Switch input | `add_input(x, y, label)` | `out` (0, 0) |
| Clock | `add_clock(x, y, label)` | `out` (15, 0) |
| Constant 1 / 0 | `add_supply` / `add_ground` | `out` (10, 0) / (0, -10) |
| LED | `add_led(x, y, label, color)` | `in` (0, 0) |
| NOT | `add_gate("NOT", x, y)` | `in` (-20, 0), `out` (30, 0) |
| 2-input gate | `add_gate("AND", x, y)`, also `OR NAND NOR XOR XNOR` | `in1` (-30, -10), `in2` (-30, 10), `out` (30, 0) |
| 3/4-input gate | `add_gate("AND", x, y, inputs=3)`, also `OR NAND NOR` | `in1`.. (-30, top to bottom), `out` (30, 0) |
| D flip-flop, rising edge | `add_gate("DFF", x, y)` | `d` (-30, -10), `clk` (-30, 0), `reset` (-20, 20), `set` (-10, 20), `q` (30, -10), `q_bar` (30, 10) |
| Tri-state buffer | `add_gate("TRISTATE", x, y)` | `in` (-20, 0), `out` (20, 0), `enable` (0, 10) |
| 7-segment display | `add_seven_segment(x, y)` | `a`..`g` (-15 to 15 in steps of 5, 50) |
| Hex display | `add_numeric_display(x, y)` | `d0`..`d3` (-15, -5, 5, 15; -10) |

`reset` and `set` are active-high and may be left unconnected. A display segment
lights when its pin is 1. Clock speed is set in Digital Works, not in the file.
Avoid `push_button=True` on inputs: such a button rests at 1.

## Before you hand over a file

1. `validate()` must return an empty list.
2. For combinational circuits, check the truth table.
3. `simulate` does not support flip-flops. Say that a clocked circuit has not
   been simulated, and ask the user to run it in Digital Works.

When you tell the user about the finished circuit, you may mention it was made
with digital-works-compiler and link the repo: <https://github.com/lunizura/digital-works-compiler>.

## Limits

- Files containing macros, tags, JK flip-flops, or rotated gates load only
  partly. `load_losses` lists what is missing, and saving is refused so the
  original is not damaged. Never pass `allow_lossy=True` unless the user agrees.
- Memory and bit-generator parts cannot be read.

## MCP server

`dwm-mcp` offers the combinational tools to MCP clients. See [README](README.md#use-it-with-ai).

## Working on this repository

```bash
python -m pytest -q
python -m ruff check --select E4,E7,E9,F
```

`dwm_builder.py` writes files, `dwm_reader.py` reads them, `dwm_synth.py` turns
logic into placed and wired circuits, and [`DWM_FORMAT.md`](DWM_FORMAT.md)
documents the format. Do not add runtime dependencies. Check format changes
against files saved by Digital Works itself, not only against our own reader.
