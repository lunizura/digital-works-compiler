"""Unit-delay gate simulator for clocked circuits, used to check the showcase examples."""

from __future__ import annotations

from typing import Dict, List, Tuple

from dwm_builder import DWMBuilder
from dwm_synth import _eval_gate


class ClockedSim:
    """Simulates gates, D flip-flops, tri-state buses and switches from the wiring alone."""

    def __init__(self, circuit: DWMBuilder) -> None:
        self.components = circuit.components
        root: Dict[int, int] = {}

        def find(x: int) -> int:
            while root.setdefault(x, x) != x:
                x = root[x]
            return x

        for w in circuit.wires:
            root[find(id(w.source_pin))] = find(id(w.dest_pin))
        for c in self.components:
            if c.comp_type == "SWITCH" and c.properties.get("switch_state"):
                root[find(id(c.pins["t1"]))] = find(id(c.pins["t2"]))
        self.nets = [{n: find(id(p)) for n, p in c.pins.items()} for c in self.components]
        self.q: List[int] = [0] * len(self.components)
        self.clock = 0
        self.values: Dict[int, int] = {}
        self.settle()

    def _drive(self) -> Tuple[Dict[int, int], bool]:
        """Returns the next value of every net, and whether two drivers disagree."""
        old, new, conflict = self.values, {}, False
        for i, (c, net) in enumerate(zip(self.components, self.nets)):
            kind = c.comp_type
            driven: Dict[str, int] = {}
            if kind == "CLOCK":
                driven = {"out": self.clock}
            elif kind == "INPUT":
                driven = {"out": int(bool(c.properties.get("switch_state")))}
            elif kind in ("SUPPLY", "GROUND"):
                driven = {"out": int(kind == "SUPPLY")}
            elif kind == "DFF":
                driven = {"q": self.q[i], "q_bar": 1 - self.q[i]}
            elif kind == "TRISTATE":
                if old.get(net["enable"], 0):
                    driven = {"out": old.get(net["in"], 0)}
            elif "out" in net:
                pins = [old.get(n, 0) for p, n in net.items() if p != "out"]
                driven = {"out": _eval_gate(kind, pins)}
            for pin, value in driven.items():
                conflict |= new.setdefault(net[pin], value) != value
        return new, conflict

    def settle(self) -> None:
        for _ in range(500):
            old, q_before = self.values, list(self.q)
            self.values, conflict = self._drive()
            for i, (c, net) in enumerate(zip(self.components, self.nets)):
                if c.comp_type != "DFF":
                    continue
                if self.values.get(net["reset"], 0):
                    self.q[i] = 0
                elif self.values.get(net["set"], 0):
                    self.q[i] = 1
                elif old.get(net["clk"], 1) == 0 and self.values.get(net["clk"], 0) == 1:
                    self.q[i] = old.get(net["d"], 0)
            if self.values == old and self.q == q_before:
                assert not conflict, "two outputs drive one net to different values"
                return
        raise AssertionError("circuit does not settle")

    def tick(self) -> None:
        """Runs one full clock period: low to high to low."""
        for level in (1, 0):
            self.clock = level
            self.settle()

    def read(self, index: int, pin: str) -> int:
        return self.values.get(self.nets[index][pin], 0)
