"""
dwm_synth.py — Logic Synthesizer, Quine-McCluskey Minimizer, Auto-Layout, and Simulator

Zero-dependency higher-level compiler layer for digital-works-compiler:
  - Boolean equation parser & DAG compiler with common subexpression sharing
  - Exact Quine-McCluskey prime implicant minimizer for truth tables (with don't-cares)
  - Layered topological schematic auto-layout with dedicated routing channels
  - Combinational digital logic simulator and truth-table verifier
"""

from __future__ import annotations

import heapq
import itertools
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

from dwm_builder import (
    DEVICE_CONFIGS,
    GATE_CONFIGS,
    Component,
    DWMBuilder,
    Pin,
    snap_to_grid,
)

__all__ = [
    "compile_equations",
    "compile_truth_table",
    "minimize_truth_table",
    "simulate_circuit",
    "evaluate_truth_table",
    "format_truth_table",
]


# ============================================================================
# 1. Boolean Expression Tokenizer & Recursive-Descent Parser
# ============================================================================

_TOKEN_RE = re.compile(
    r"""
    (?P<WS>\s+)
  | (?P<LPAREN>\()
  | (?P<RPAREN>\))
  | (?P<XNOR>~(?:\^)|\bXNOR\b)
  | (?P<NAND>~&|\bNAND\b)
  | (?P<NOR>~\||\bNOR\b)
  | (?P<NOT>~|!|\bNOT\b)
  | (?P<PRIME>')
  | (?P<AND>&|\*|\bAND\b)
  | (?P<XOR>\^|\bXOR\b)
  | (?P<OR>\||\+|\bOR\b)
  | (?P<CONST>[01]\b)
  | (?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)
    """,
    re.VERBOSE | re.IGNORECASE,
)


@dataclass(frozen=True)
class _ExprNode:
    op: str  # 'CONST', 'VAR', 'NOT', 'AND', 'OR', 'NAND', 'NOR', 'XOR', 'XNOR'
    value: Optional[Union[str, int]] = None
    children: Tuple[_ExprNode, ...] = ()


def _tokenize_expr(expr: str) -> List[Tuple[str, str]]:
    tokens: List[Tuple[str, str]] = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise ValueError(
                f"Unexpected character {expr[pos]!r} at position {pos} in expression {expr!r}"
            )
        kind = m.lastgroup
        assert kind is not None
        if kind != "WS":
            tokens.append((kind, m.group()))
        pos = m.end()
    return tokens


class _ExprParser:
    """
    Precedence (lowest to highest):
      1. OR / NOR
      2. XOR / XNOR
      3. AND / NAND
      4. Prefix NOT (~, !, NOT)
      5. Postfix PRIME (')
      6. Atoms: CONST (0, 1), IDENT, ( expr )
    """

    def __init__(self, tokens: List[Tuple[str, str]]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Optional[Tuple[str, str]]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self, expected: Optional[str] = None) -> Tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise ValueError(f"Unexpected end of expression (expected {expected})")
        if expected is not None and tok[0] != expected:
            raise ValueError(f"Expected {expected}, got {tok[0]} ({tok[1]!r})")
        self.pos += 1
        return tok

    def parse(self) -> _ExprNode:
        node = self.parse_or()
        if self.peek() is not None:
            raise ValueError(f"Unexpected trailing token {self.peek()!r}")
        return node

    def parse_or(self) -> _ExprNode:
        left = self.parse_xor()
        while (tok := self.peek()) is not None and tok[0] in ("OR", "NOR"):
            op = self.consume()[0]
            right = self.parse_xor()
            left = _ExprNode(op=op, children=(left, right))
        return left

    def parse_xor(self) -> _ExprNode:
        left = self.parse_and()
        while (tok := self.peek()) is not None and tok[0] in ("XOR", "XNOR"):
            op = self.consume()[0]
            right = self.parse_and()
            left = _ExprNode(op=op, children=(left, right))
        return left

    def parse_and(self) -> _ExprNode:
        left = self.parse_unary()
        while (tok := self.peek()) is not None and tok[0] in ("AND", "NAND"):
            op = self.consume()[0]
            right = self.parse_unary()
            left = _ExprNode(op=op, children=(left, right))
        return left

    def parse_unary(self) -> _ExprNode:
        tok = self.peek()
        if tok is not None and tok[0] == "NOT":
            self.consume("NOT")
            operand = self.parse_unary()
            return _ExprNode(op="NOT", children=(operand,))
        return self.parse_postfix()

    def parse_postfix(self) -> _ExprNode:
        node = self.parse_atom()
        while (tok := self.peek()) is not None and tok[0] == "PRIME":
            self.consume("PRIME")
            node = _ExprNode(op="NOT", children=(node,))
        return node

    def parse_atom(self) -> _ExprNode:
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of expression while expecting operand")
        kind, val = tok
        if kind == "LPAREN":
            self.consume("LPAREN")
            inner = self.parse_or()
            self.consume("RPAREN")
            return inner
        if kind == "CONST":
            self.consume("CONST")
            return _ExprNode(op="CONST", value=int(val))
        if kind == "IDENT":
            self.consume("IDENT")
            return _ExprNode(op="VAR", value=val)
        raise ValueError(f"Unexpected token {kind} ({val!r}) where operand expected")


def _parse_expression(expr: str) -> _ExprNode:
    if len(expr) > 10_000 or expr.count("(") > 200:
        raise ValueError("Expression exceeds length/nesting cap")
    tokens = _tokenize_expr(expr)
    if not tokens:
        raise ValueError("Empty Boolean expression")
    return _ExprParser(tokens).parse()


def _flatten_associative(node: _ExprNode) -> _ExprNode:
    """
    Simplifies double negations, folds constants, and flattens associative
    AND / OR chains so the synthesizer can use native 3- and 4-input gates.
    """
    if node.op in ("CONST", "VAR"):
        return node

    children = tuple(_flatten_associative(c) for c in node.children)

    if node.op == "NOT":
        c = children[0]
        if c.op == "NOT":
            return c.children[0]
        if c.op == "CONST":
            return _ExprNode(op="CONST", value=1 - int(c.value or 0))
        return _ExprNode(op="NOT", children=(c,))

    if node.op in ("AND", "OR"):
        flat: List[_ExprNode] = []
        for c in children:
            if c.op == node.op:
                flat.extend(c.children)
            else:
                flat.append(c)
        # Deduplicate identical operands in commutative AND/OR
        deduped: List[_ExprNode] = []
        for item in flat:
            if item not in deduped:
                deduped.append(item)
        if len(deduped) == 1:
            return deduped[0]
        return _ExprNode(op=node.op, children=tuple(deduped))

    return _ExprNode(op=node.op, children=children)


# ============================================================================
# 2. Quine-McCluskey Exact Truth-Table Minimizer
# ============================================================================


def _combine_implicants(a: str, b: str) -> Optional[str]:
    diffs = 0
    out: List[str] = []
    for ca, cb in zip(a, b):
        if ca == cb:
            out.append(ca)
        elif ca != "-" and cb != "-":
            diffs += 1
            if diffs > 1:
                return None
            out.append("-")
        else:
            return None
    return "".join(out) if diffs == 1 else None


def _implicant_covers(imp: str, minterm: int, n_vars: int) -> bool:
    bits = format(minterm, f"0{n_vars}b")
    return all(ci == "-" or ci == cb for ci, cb in zip(imp, bits))


def _implicant_to_expr(imp: str, var_names: Sequence[str]) -> str:
    lits: List[str] = []
    for ch, name in zip(imp, var_names):
        if ch == "1":
            lits.append(name)
        elif ch == "0":
            lits.append(f"~{name}")
    if not lits:
        return "1"
    return " & ".join(lits)


def minimize_truth_table(
    inputs: Sequence[str],
    output_bits: Sequence[Optional[int]],
) -> str:
    """
    Minimizes a single-output Boolean truth table via Quine-McCluskey + exact cover.

    Args:
        inputs: Ordered list of input variable names (MSB first).
        output_bits: Sequence of length 2**len(inputs) containing 0, 1, or None (don't-care).

    Returns:
        Minimized Sum-of-Products Boolean expression string (e.g. '(~A & B) | (A & ~B)').
    """
    n = len(inputs)
    if n > 16:
        raise ValueError('Quine-McCluskey input cap exceeded (max 16 variables)')
    expected = 1 << n
    if len(output_bits) != expected:
        raise ValueError(
            f"Expected {expected} truth-table rows for {n} inputs, got {len(output_bits)}"
        )

    minterms: List[int] = []
    dont_cares: List[int] = []
    for idx, val in enumerate(output_bits):
        if val is None or val == "X" or val == "x" or val == "-":
            dont_cares.append(idx)
        elif int(val) == 1:
            minterms.append(idx)
        elif int(val) == 0:
            pass
        else:
            raise ValueError(f"Invalid truth-table output value {val!r} at row {idx}")

    if not minterms:
        return "0"
    if len(minterms) + len(dont_cares) == expected:
        return "1"

    # Step 1: Iterative tabular combination to find all Prime Implicants
    current: Set[str] = {format(m, f"0{n}b") for m in minterms + dont_cares}
    prime_implicants: Set[str] = set()

    while current:
        groups: Dict[int, List[str]] = {}
        for term in current:
            groups.setdefault(term.count("1"), []).append(term)

        next_gen: Set[str] = set()
        used: Set[str] = set()
        for ones in sorted(groups.keys()):
            if ones + 1 not in groups:
                continue
            for a in groups[ones]:
                for b in groups[ones + 1]:
                    merged = _combine_implicants(a, b)
                    if merged is not None:
                        next_gen.add(merged)
                        used.add(a)
                        used.add(b)

        prime_implicants.update(current - used)
        current = next_gen

    # Keep only prime implicants that cover at least one required minterm
    pi_list = sorted(prime_implicants)
    pi_covers: Dict[str, Set[int]] = {
        pi: {m for m in minterms if _implicant_covers(pi, m, n)}
        for pi in pi_list
    }
    pi_covers = {pi: cov for pi, cov in pi_covers.items() if cov}

    # Step 2: Select Essential Prime Implicants
    selected: List[str] = []
    uncovered: Set[int] = set(minterms)

    while uncovered:
        # Check for essential prime implicants
        essential: Set[str] = set()
        for m in uncovered:
            covering = [pi for pi, cov in pi_covers.items() if m in cov]
            if len(covering) == 1:
                essential.add(covering[0])

        if essential:
            for pi in sorted(essential):
                selected.append(pi)
                uncovered -= pi_covers[pi]
                pi_covers.pop(pi, None)
            continue

        # Branch-and-bound / greedy minimum-literal cover on remaining cyclic core
        remaining_pis = [
            (pi, cov & uncovered) for pi, cov in pi_covers.items() if cov & uncovered
        ]
        if len(remaining_pis) <= 14:
            # Exact minimum-term, minimum-literal search for small cyclic cores
            best_combo: Optional[Tuple[str, ...]] = None
            best_cost: Tuple[int, int] = (10**9, 10**9)

            def _search(rem: Set[int], idx: int, chosen: List[str]) -> None:
                nonlocal best_combo, best_cost
                cur_cost = (len(chosen), sum(sum(c != "-" for c in p) for p in chosen))
                if cur_cost >= best_cost:
                    return
                if not rem:
                    best_cost = cur_cost
                    best_combo = tuple(chosen)
                    return
                if idx >= len(remaining_pis):
                    return
                # Pick the uncovered minterm covered by fewest PIs (MRV heuristic)
                target = min(
                    rem,
                    key=lambda m: sum(1 for pi, cov in remaining_pis[idx:] if m in cov),
                )
                candidates = [
                    (pi, cov) for pi, cov in remaining_pis[idx:] if target in cov
                ]
                candidates.sort(key=lambda item: (-len(item[1] & rem), sum(c != "-" for c in item[0])))
                for pi, cov in candidates:
                    chosen.append(pi)
                    _search(rem - cov, idx, chosen)
                    chosen.pop()

            _search(set(uncovered), 0, [])
            if best_combo is not None:
                selected.extend(best_combo)
                uncovered.clear()
                break

        # Greedy fallback for very large cyclic cores
        best_pi, best_cov = max(
            remaining_pis,
            key=lambda item: (len(item[1]), -sum(c != "-" for c in item[0])),
        )
        selected.append(best_pi)
        uncovered -= best_cov
        pi_covers.pop(best_pi, None)

    terms = [_implicant_to_expr(pi, inputs) for pi in selected]
    if len(terms) == 1:
        return terms[0]
    return " | ".join(f"({t})" if " & " in t else t for t in terms)


# ============================================================================
# 3. DAG Gate Netlist Lowering + Automatic Layered Layout & Track Routing
# ============================================================================


@dataclass
class _DAGNode:
    node_id: int
    kind: str  # 'INPUT', 'SUPPLY', 'GROUND', 'LED', or GATE_CONFIGS key
    label: str
    sources: Tuple[int, ...] = ()
    layer: int = 0
    order: int = 0


def _expr_vars(e: _ExprNode) -> Set[str]:
    """Returns every variable name referenced by an expression."""
    if e.op == "VAR":
        return {str(e.value)}
    return set().union(*(_expr_vars(c) for c in e.children))


def _order_equations(
    equations: Sequence[Tuple[str, _ExprNode]],
    declared_inputs: Set[str],
) -> List[Tuple[str, _ExprNode]]:
    """
    Orders equations so each signal is defined before it is used, keeping the
    written order wherever possible. Names in declared_inputs always mean the input.

    Raises:
        ValueError: If a signal is defined twice or depends on itself.
    """
    index: Dict[str, int] = {}
    for i, (lhs, _rhs) in enumerate(equations):
        if lhs in index:
            raise ValueError(f"Signal {lhs!r} is defined more than once")
        index[lhs] = i

    users: Dict[int, List[int]] = {}
    pending: List[int] = []
    for i, (_lhs, rhs) in enumerate(equations):
        deps = {index[v] for v in _expr_vars(rhs) - declared_inputs if v in index}
        pending.append(len(deps))
        for d in deps:
            users.setdefault(d, []).append(i)

    ready = [i for i, count in enumerate(pending) if count == 0]
    ordered: List[Tuple[str, _ExprNode]] = []
    while ready:
        i = heapq.heappop(ready)
        ordered.append(equations[i])
        for u in users.get(i, []):
            pending[u] -= 1
            if pending[u] == 0:
                heapq.heappush(ready, u)

    if len(ordered) != len(equations):
        stuck = ", ".join(equations[i][0] for i, count in enumerate(pending) if count)
        raise ValueError(f"Circular definition; cannot resolve: {stuck}")
    return ordered


def _lower_to_dag(
    equations: Sequence[Tuple[str, _ExprNode]],
    input_order: Optional[Sequence[str]] = None,
    output_names: Optional[Sequence[str]] = None,
) -> List[_DAGNode]:
    """Lowers parsed Boolean equations into a deduplicated gate DAG."""
    nodes: List[_DAGNode] = []
    memo: Dict[Tuple[str, Tuple[int, ...]], int] = {}
    var_to_node: Dict[str, int] = {}
    defined: Dict[str, int] = {}  # LHS name -> node, kept apart from same-named inputs
    declared_inputs = set(input_order or ())

    def add_node(kind: str, label: str = "", sources: Tuple[int, ...] = ()) -> int:
        if kind not in ("INPUT", "LED", "SUPPLY", "GROUND"):
            key = (kind, sources)
            if key in memo:
                return memo[key]
        nid = len(nodes)
        nodes.append(_DAGNode(node_id=nid, kind=kind, label=label, sources=sources))
        if kind not in ("INPUT", "LED", "SUPPLY", "GROUND"):
            memo[(kind, sources)] = nid
        return nid

    # Discover all free input variables (referenced on RHS before/without being LHS)
    lhs_set = {lhs for lhs, _ in equations}
    discovered_inputs: List[str] = []

    def _collect_vars(e: _ExprNode) -> None:
        if e.op == "VAR":
            name = str(e.value)
            if name not in lhs_set and name not in discovered_inputs:
                discovered_inputs.append(name)
        for ch in e.children:
            _collect_vars(ch)

    for _lhs, rhs in equations:
        _collect_vars(rhs)

    ordered_inputs = list(input_order) if input_order is not None else discovered_inputs
    for name in discovered_inputs:
        if name not in ordered_inputs:
            ordered_inputs.append(name)

    for inp_name in ordered_inputs:
        var_to_node[inp_name] = add_node("INPUT", label=inp_name)

    def _emit_balanced_nary(base_op: str, child_ids: List[int]) -> int:
        """Maps an N-input associative AND/OR list onto native 2/3/4-input gates."""
        if len(child_ids) == 1:
            return child_ids[0]
        if len(child_ids) == 2:
            return add_node(base_op, sources=tuple(child_ids))
        if len(child_ids) == 3:
            return add_node(f"{base_op}3", sources=tuple(child_ids))
        if len(child_ids) == 4:
            return add_node(f"{base_op}4", sources=tuple(child_ids))
        # Balanced chunking into groups of up to 4
        next_level: List[int] = []
        for i in range(0, len(child_ids), 4):
            chunk = child_ids[i : i + 4]
            next_level.append(_emit_balanced_nary(base_op, chunk))
        return _emit_balanced_nary(base_op, next_level)

    def _compile_expr(e: _ExprNode) -> int:
        if e.op == "CONST":
            return add_node("SUPPLY" if e.value == 1 else "GROUND")
        if e.op == "VAR":
            name = str(e.value)
            if name in defined and name not in declared_inputs:
                return defined[name]
            if name not in var_to_node:
                var_to_node[name] = add_node("INPUT", label=name)
            return var_to_node[name]
        if e.op == "NOT":
            cid = _compile_expr(e.children[0])
            return add_node("NOT", sources=(cid,))
        if e.op in ("AND", "OR"):
            cids = [_compile_expr(c) for c in e.children]
            return _emit_balanced_nary(e.op, cids)
        if e.op in ("NAND", "NOR", "XOR", "XNOR"):
            cids = [_compile_expr(c) for c in e.children]
            if len(cids) == 2:
                return add_node(e.op, sources=tuple(cids))
            if e.op in ("NAND", "NOR") and len(cids) in (3, 4):
                return add_node(f"{e.op}{len(cids)}", sources=tuple(cids))
            # Fold left for chained XOR/XNOR
            acc = cids[0]
            for nxt in cids[1:]:
                acc = add_node(e.op, sources=(acc, nxt))
            return acc
        raise ValueError(f"Unsupported AST operator: {e.op!r}")

    for lhs, rhs in _order_equations(equations, declared_inputs):
        defined[lhs] = _compile_expr(rhs)

    # Determine which LHS variables become top-level LEDs
    if output_names is not None:
        final_outputs = list(output_names)
    else:
        final_outputs = [lhs for lhs, _ in equations if not lhs.startswith("_")]

    for out_name in final_outputs:
        source = defined.get(out_name, var_to_node.get(out_name))
        if source is None:
            raise ValueError(f"Requested output {out_name!r} was not defined")
        add_node("LED", label=out_name, sources=(source,))

    return nodes


@dataclass
class _Slot:
    """One vertical position in a layout column: a component, or a net passing through."""

    net: int  # DAG node id whose output this slot carries onwards
    node: Optional[_DAGNode] = None  # None for a pass-through
    y: float = 0.0


def _build_layout_circuit(
    nodes: List[_DAGNode],
    title: str,
    col_spacing: float = 150.0,
    row_spacing: float = 70.0,
    margin_x: float = 90.0,
    margin_y: float = 80.0,
) -> DWMBuilder:
    """
    Places DAG nodes in topological columns and routes every net on its own tracks.

    Wires of different nets may cross but never share a line: each net gets a
    private vertical track per channel, nets that skip a column get their own
    pass-through row in it, and no two nets enter one channel at the same height.
    """
    # 1. Topological layers (inputs/constants=0, gates=1+max(pred), LEDs last)
    for n in nodes:
        if n.kind in ("INPUT", "SUPPLY", "GROUND"):
            n.layer = 0
        elif n.kind != "LED":
            n.layer = 1 + max((nodes[s].layer for s in n.sources), default=0)
    led_layer = 1 + max((n.layer for n in nodes if n.kind != "LED"), default=0)
    for n in nodes:
        if n.kind == "LED":
            n.layer = led_layer

    # 2. Columns of components plus pass-through slots for nets that skip a column
    columns: List[List[_Slot]] = [[] for _ in range(led_layer + 1)]
    for n in nodes:
        columns[n.layer].append(_Slot(net=n.node_id, node=n))
    last_use = {n.node_id: n.layer for n in nodes}
    for n in nodes:
        for s in n.sources:
            last_use[s] = max(last_use[s], n.layer)
    for n in nodes:
        for layer in range(n.layer + 1, last_use[n.node_id]):
            columns[layer].append(_Slot(net=n.node_id))

    # 3. Barycenter ordering to reduce crossings
    for _sweep in range(2):
        for left, column in zip(columns, columns[1:]):
            rank = {slot.net: i for i, slot in enumerate(left)}

            def _barycenter(slot: _Slot) -> float:
                nets = slot.node.sources if slot.node else (slot.net,)
                return sum(rank[s] for s in nets) / len(nets)

            column.sort(key=_barycenter)

    def _pin_offsets(n: _DAGNode) -> Tuple[List[float], float]:
        """Returns (input dy values from top to bottom, output dy)."""
        cfg = GATE_CONFIGS.get(n.kind) or DEVICE_CONFIGS[n.kind]
        dys = [dy for _name, ptype, _dx, dy in cfg["pins"] if ptype == "input"]
        out = [dy for _name, ptype, _dx, dy in cfg["pins"] if ptype == "output"]
        return sorted(dys), out[0] if out else 0.0

    # 4. Vertical placement; a row moves down until no other net shares its height
    def _gap(a: _Slot, b: _Slot) -> float:
        if a.node and b.node:
            return row_spacing
        return row_spacing / 2.0 if a.node or b.node else 15.0

    heights = [sum(_gap(a, b) for a, b in zip(col, col[1:])) for col in columns]
    incoming: Dict[int, float] = {}  # net -> height where it enters the current channel
    entries: List[Dict[int, List[float]]] = []  # per column: net -> heights it leaves at
    exits: List[Dict[int, float]] = []
    for col, height in zip(columns, heights):
        uses: Dict[int, int] = {}
        for slot in col:
            for s in slot.node.sources if slot.node else (slot.net,):
                uses[s] = uses.get(s, 0) + 1
        y = snap_to_grid(margin_y + (max(heights) - height) / 2.0)
        entry: Dict[int, List[float]] = {}
        leaving: Dict[int, float] = {}
        for i, slot in enumerate(col):
            if i:
                y = snap_to_grid(y + _gap(col[i - 1], slot))
            if slot.node:
                in_dys, out_dy = _pin_offsets(slot.node)
                arrivals = list(zip(slot.node.sources, in_dys))
            else:
                arrivals, out_dy = [(slot.net, 0.0)], 0.0
            while any(
                level == y + dy and (net != s or uses[s] > 1)
                for s, dy in arrivals
                for net, level in incoming.items()
            ):
                y += 5.0
            slot.y = y
            for s, dy in arrivals:
                entry.setdefault(s, []).append(y + dy)
            leaving[slot.net] = y + out_dy
        entries.append(entry)
        exits.append(leaving)
        incoming = leaving

    # 5. One vertical track per net in each channel; channels widen to fit them
    column_x = [snap_to_grid(margin_x)]
    tracks: List[Dict[int, float]] = [{}]
    for layer in range(1, len(columns)):
        falling: List[Tuple[float, int]] = []
        rising: List[Tuple[float, int]] = []
        for net, levels in entries[layer].items():
            start = exits[layer - 1][net]
            if levels != [start]:
                mean = sum(levels) / len(levels)
                (falling if mean > start else rising).append((start, net))
        # Nested order: the topmost falling net turns last, the topmost rising net first
        order = [net for _, net in sorted(rising)]
        order += [net for _, net in sorted(falling, reverse=True)]
        first = column_x[-1] + 45.0
        tracks.append({net: first + 10.0 * i for i, net in enumerate(order)})
        width = max(col_spacing, 45.0 + 10.0 * len(order) + 35.0)
        column_x.append(snap_to_grid(column_x[-1] + width))

    # 6. Emit components in DAG order, then the wires
    builder = DWMBuilder(title=title)
    slot_y = {slot.node.node_id: slot.y for col in columns for slot in col if slot.node}
    placed: List[Component] = []
    for n in nodes:
        x, y = column_x[n.layer], slot_y[n.node_id]
        if n.kind == "INPUT":
            placed.append(builder.add_input(x, y, label=n.label))
        elif n.kind == "SUPPLY":
            placed.append(builder.add_supply(x, y, label=n.label))
        elif n.kind == "GROUND":
            placed.append(builder.add_ground(x, y, label=n.label))
        elif n.kind == "LED":
            placed.append(builder.add_led(x, y, label=n.label))
        else:
            placed.append(builder.add_gate(n.kind, x, y, label=n.label))

    for n in nodes:
        in_pins = sorted(
            (p for p in placed[n.node_id].pins.values() if p.pin_type == "input"),
            key=lambda p: p.y,
        )
        for src_id, dst_pin in zip(n.sources, in_pins):
            src_pin = placed[src_id].pins["out"]
            waypoints: List[Tuple[float, float]] = []
            level = src_pin.y
            for layer in range(nodes[src_id].layer + 1, n.layer + 1):
                target = dst_pin.y if layer == n.layer else exits[layer][src_id]
                track_x = tracks[layer].get(src_id)
                if track_x is not None:
                    waypoints += [(track_x, level), (track_x, target)]
                level = target
            builder.connect(src_pin, dst_pin, waypoints=waypoints)

    return builder


def compile_equations(
    equations: Union[str, Sequence[str]],
    title: str = "Synthesized Circuit",
    inputs: Optional[Sequence[str]] = None,
    outputs: Optional[Sequence[str]] = None,
) -> DWMBuilder:
    """
    Compiles one or more Boolean equations into a DRC-clean, auto-laid-out DWMBuilder.

    Example:
        circuit = compile_equations('''
            SUM  = A ^ B ^ CIN
            COUT = (A & B) | (CIN & (A ^ B))
        ''', title="Full Adder")
    """
    raw_lines: List[str] = []
    if isinstance(equations, str):
        for chunk in re.split(r"[;\r\n]+", equations):
            stripped = re.sub(r"(#|//).*$", "", chunk).strip()
            if stripped:
                raw_lines.append(stripped)
    else:
        for item in equations:
            stripped = re.sub(r"(#|//).*$", "", str(item)).strip()
            if stripped:
                raw_lines.append(stripped)

    if not raw_lines:
        raise ValueError("No equations provided")

    parsed_eqs: List[Tuple[str, _ExprNode]] = []
    for line in raw_lines:
        if "=" not in line:
            raise ValueError(f"Equation must contain '=': {line!r}")
        lhs, rhs = line.split("=", 1)
        lhs = lhs.strip()
        rhs = rhs.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", lhs):
            raise ValueError(f"Invalid output signal name: {lhs!r}")
        ast = _flatten_associative(_parse_expression(rhs))
        parsed_eqs.append((lhs, ast))

    dag = _lower_to_dag(parsed_eqs, input_order=inputs, output_names=outputs)
    return _build_layout_circuit(dag, title=title)


def compile_truth_table(
    inputs: Sequence[str],
    outputs: Dict[str, Sequence[Optional[int]]],
    title: str = "Truth Table Circuit",
) -> DWMBuilder:
    """
    Minimizes each output column via Quine-McCluskey and synthesizes an
    auto-laid-out Digital Works circuit.
    """
    if not inputs:
        raise ValueError("At least one input variable is required")
    if not outputs:
        raise ValueError("At least one output column is required")

    eq_lines: List[str] = []
    for out_name, bits in outputs.items():
        expr = minimize_truth_table(inputs, bits)
        eq_lines.append(f"{out_name} = {expr}")

    return compile_equations(
        eq_lines,
        title=title,
        inputs=list(inputs),
        outputs=list(outputs.keys()),
    )


# ============================================================================
# 4. Built-In Combinational Digital Logic Simulator
# ============================================================================


def _eval_gate(comp_type: str, values: List[int]) -> int:
    if comp_type == "NOT":
        return 1 - values[0]
    if comp_type in ("AND", "AND3", "AND4"):
        return 1 if all(v == 1 for v in values) else 0
    if comp_type in ("OR", "OR3", "OR4"):
        return 1 if any(v == 1 for v in values) else 0
    if comp_type in ("NAND", "NAND3", "NAND4"):
        return 0 if all(v == 1 for v in values) else 1
    if comp_type in ("NOR", "NOR3", "NOR4"):
        return 0 if any(v == 1 for v in values) else 1
    if comp_type == "XOR":
        acc = 0
        for v in values:
            acc ^= v
        return acc
    if comp_type == "XNOR":
        acc = 0
        for v in values:
            acc ^= v
        return 1 - acc
    raise ValueError(f"Unsupported gate type for combinational simulation: {comp_type!r}")


def _component_label_map(
    components: Sequence[Component], prefix: str
) -> List[Tuple[str, Component]]:
    """Assigns deterministic unique signal names to unlabeled INPUT/LED components."""
    out: List[Tuple[str, Component]] = []
    used: Set[str] = set()
    for idx, comp in enumerate(components, 1):
        name = comp.label.strip() if comp.label else f"{prefix}{idx}"
        base = name
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        used.add(name)
        out.append((name, comp))
    return out


def simulate_circuit(
    builder: DWMBuilder,
    input_values: Dict[str, int],
) -> Dict[str, int]:
    """
    Simulates a combinational DWMBuilder circuit for one set of input values.

    Args:
        builder: The DWMBuilder circuit to evaluate.
        input_values: Mapping of input label -> 0 or 1.

    Returns:
        Mapping of output LED label -> evaluated bit (0 or 1).

    Raises:
        ValueError: If the circuit was loaded incompletely, or cannot be evaluated.
    """
    if builder.load_losses:
        raise ValueError(
            f"Cannot simulate an incompletely loaded circuit ({builder._describe_losses()})"
        )
    inputs = _component_label_map(
        [c for c in builder.components if c.comp_type == "INPUT"], "IN"
    )
    leds = _component_label_map(
        [c for c in builder.components if c.comp_type == "LED"], "OUT"
    )

    # Map each input pin -> driving output pin
    driver_of_pin: Dict[int, Pin] = {}
    for w in builder.wires:
        if isinstance(w.source_pin, Pin) and isinstance(w.dest_pin, Pin):
            sp, dp = w.source_pin, w.dest_pin
            if sp.pin_type == dp.pin_type == "bidirectional":
                raise ValueError("Cannot simulate a bus shared by several tri-state or switch pins")
            if sp.pin_type == "input" and dp.pin_type == "output":
                sp, dp = dp, sp
            driver_of_pin[id(dp)] = sp

    pin_vals: Dict[int, int] = {}

    # Seed INPUT / SUPPLY / GROUND outputs
    for name, comp in inputs:
        if name not in input_values:
            raise KeyError(f"Missing simulation value for input {name!r}")
        pin_vals[id(comp.pins["out"])] = 1 if input_values[name] else 0

    for comp in builder.components:
        if comp.comp_type == "SUPPLY":
            pin_vals[id(comp.pins["out"])] = 1
        elif comp.comp_type == "GROUND":
            pin_vals[id(comp.pins["out"])] = 0

    # Iteratively evaluate combinational gates until fixed point
    gate_comps = [
        c
        for c in builder.components
        if c.comp_type not in ("INPUT", "LED", "SUPPLY", "GROUND", "CLOCK", "NUMERIC", "SEVEN_SEG")
    ]
    remaining = list(gate_comps)
    for _ in range(len(gate_comps) + 2):
        if not remaining:
            break
        progressed = False
        next_remaining: List[Component] = []
        for comp in remaining:
            in_pins = [p for p in comp.pins.values() if p.pin_type == "input"]
            vals: List[int] = []
            ready = True
            for p in in_pins:
                drv = driver_of_pin.get(id(p))
                if drv is None or id(drv) not in pin_vals:
                    ready = False
                    break
                vals.append(pin_vals[id(drv)])
            if ready:
                if comp.comp_type == "TRISTATE":
                    en_drv = driver_of_pin.get(id(comp.pins["enable"]))
                    in_drv = driver_of_pin.get(id(comp.pins["in"]))
                    assert en_drv is not None and in_drv is not None
                    pin_vals[id(comp.pins["out"])] = (
                        pin_vals[id(in_drv)] if pin_vals[id(en_drv)] else 0
                    )
                else:
                    pin_vals[id(comp.pins["out"])] = _eval_gate(comp.comp_type, vals)
                progressed = True
            else:
                next_remaining.append(comp)
        remaining = next_remaining
        if not progressed:
            break

    if remaining:
        unresolved = ", ".join(repr(c) for c in remaining[:5])
        raise ValueError(
            f"Unable to evaluate {len(remaining)} gate(s) — floating input or combinational cycle: {unresolved}"
        )

    result: Dict[str, int] = {}
    for name, comp in leds:
        drv = driver_of_pin.get(id(comp.pins["in"]))
        if drv is None or id(drv) not in pin_vals:
            raise ValueError(f"Output LED {name!r} is undriven")
        result[name] = pin_vals[id(drv)]
    return result


def evaluate_truth_table(
    builder: DWMBuilder,
) -> Tuple[List[str], List[str], List[Dict[str, int]]]:
    """Evaluates all 2**N input combinations and returns (input_names, output_names, rows)."""
    inputs = _component_label_map(
        [c for c in builder.components if c.comp_type == "INPUT"], "IN"
    )
    leds = _component_label_map(
        [c for c in builder.components if c.comp_type == "LED"], "OUT"
    )
    in_names = [name for name, _ in inputs]
    out_names = [name for name, _ in leds]

    rows: List[Dict[str, int]] = []
    for combo in itertools.product((0, 1), repeat=len(in_names)):
        assignment = dict(zip(in_names, combo))
        outputs = simulate_circuit(builder, assignment)
        rows.append({**assignment, **outputs})
    return in_names, out_names, rows


def format_truth_table(builder: DWMBuilder) -> str:
    """Formats the circuit's truth table as a clean Markdown/ASCII table."""
    in_names, out_names, rows = evaluate_truth_table(builder)
    cols = in_names + out_names
    widths = {c: max(len(c), 1) for c in cols}

    def fmt_row(vals: Dict[str, Union[int, str]]) -> str:
        left = " | ".join(f"{str(vals[c]):>{widths[c]}}" for c in in_names)
        right = " | ".join(f"{str(vals[c]):>{widths[c]}}" for c in out_names)
        return f"| {left} || {right} |"

    header = fmt_row({c: c for c in cols})
    sep_l = "-+-".join("-" * widths[c] for c in in_names)
    sep_r = "-+-".join("-" * widths[c] for c in out_names)
    sep = f"|-{sep_l}-++-{sep_r}-|"
    body = [fmt_row(r) for r in rows]
    return "\n".join([header, sep] + body)
