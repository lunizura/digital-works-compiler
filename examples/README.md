# Examples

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
