# Examples

## Traffic light

[`traffic_light_3way.dwm`](traffic_light_3way.dwm) is a three-way junction driven
by a 12-state counter of 4 D flip-flops. The labels are in Indonesian: *jalan* is
road, and `m`, `k`, `h` are red, yellow, and green. How it works:
[English](../docs/tutorial-traffic-light.md), [Bahasa Indonesia](../docs/tutorial-lampu-lalu-lintas.md).

## 4-bit CPU

[`cpu_4bit_sap1.dwm`](cpu_4bit_sap1.dwm) is a small CPU in the style of SAP-1. Its
ROM program adds 1 repeatedly and shows 1, 2, 3 on the display. Known limits:

- The first pass after power-on shows 0, because the first instruction is missed.
  The count is right from the second pass, 32 clock ticks later.
- `HLT` lights its LED but does not stop the clock, so the program repeats. Open
  the switch next to the clock to stop it.
- Some wires run close to or over other parts.

## 2-bit counter

[`counter_2bit.py`](counter_2bit.py) builds [`counter_2bit.dwm`](counter_2bit.dwm).
Start here to write clocked circuits in Python.

The automated tests run all three from their wiring, gate by gate.

## Half adder (worked example)

[`half_adder_equations.txt`](half_adder_equations.txt) is the input: two
Boolean equations for a half adder.

```text
SUM = A ^ B; CARRY = A & B
```

Compile it from the repository root with:

```bash
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -t "Half Adder" -o examples/half_adder.dwm --preview --truth-table
```

This produces:

- [`half_adder.dwm`](half_adder.dwm) — the generated Digital Works 3.04
  schematic (2,153 bytes), ready to open in Digital Works.
- [`half_adder_output.txt`](half_adder_output.txt) — the exact stdout of the
  command above: an ASCII preview of the circuit, the component list, the
  simulated truth table, and the `Wrote ...` line.

The truth table in that output is:

```text
| A | B || SUM | CARRY |
|---+---++-----+-------|
| 0 | 0 ||   0 |     0 |
| 0 | 1 ||   1 |     0 |
| 1 | 0 ||   1 |     0 |
| 1 | 1 ||   0 |     1 |
```

You can check the generated file afterwards with:

```bash
dwm-compile validate examples/half_adder.dwm
dwm-compile simulate examples/half_adder.dwm
```

`validate` reports `DRC: PASS (0 issues)` for this file. For comparison,
[`../reference_seeds/circuit_half_adder.dwm`](../reference_seeds/circuit_half_adder.dwm)
is an authentic half-adder file saved by Digital Works itself; inspect it
with `dwm-compile inspect reference_seeds/circuit_half_adder.dwm`.
