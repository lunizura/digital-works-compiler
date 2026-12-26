# Changelog

## Unreleased

### Added

- `dwm-compile expr` shows the repository link once per computer after it creates a file. It appears only in an interactive terminal, never in scripts, CI, AI agents, or the MCP server.

## 0.2.0

First version prepared for PyPI.

### Added

- Binary reader, Boolean and truth-table synthesis, combinational simulator, design checks, and the `dwm-compile` command.
- `dwm-mcp`, an MCP server that lets AI assistants create and check combinational circuits.
- `AGENTS.md`, a usage guide for AI agents.
- Traffic light, 4-bit CPU, and 2-bit counter examples.
- Loading and saving of tri-state buses, and of the drawn wire paths of fan-out nets.

### Changed

- Generated schematics give every signal its own track, so wires of different signals no longer run on top of each other.
- Saving or simulating a file that could not be loaded completely raises `ValueError`; pass `allow_lossy=True` to save anyway.
- Circular definitions and signals defined twice raise `ValueError`.

### Fixed

- The D flip-flop pins `set` and `reset` were swapped. Circuits that used either pin by name must be regenerated.
- 7-segment displays were written and read without their last field, which sets whether a segment lights on 1 or 0.
- The clock's last field is its colour, not a frequency: `add_clock(frequency=...)` is now `add_clock(color=...)`.
- Parts that cannot be loaded are reported instead of dropped silently.
- Equations may use a signal before it is defined.
