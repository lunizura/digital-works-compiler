"""
dwm_builder.py — Production-Grade Digital Works (.dwm) Circuit Compiler

A zero-dependency Python compiler capable of generating, reading, validating,
simulating, and synthesizing native Digital Works 3.04 (.dwm) binary circuit
files directly from Python code, Boolean equations, or truth tables.

Target Format: Borland Delphi VCL Component Stream (TWriter / TSerializeWriter)
Magic Header: 0x0022c4dd (\\x04\\xdd\\xc4\\x22\\x00)
"""

from __future__ import annotations

import math
import struct
import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

__all__ = [
    "DWMBuilder",
    "Component",
    "Pin",
    "Wire",
    "SolderJoint",
    "TextAnnotation",
    "MAGIC_HEADER",
    "GATE_CONFIGS",
    "DEVICE_CONFIGS",
    "CL_RED",
    "CL_GREEN",
    "CL_BLUE",
    "CL_YELLOW",
    "snap_to_grid",
]

MAGIC_HEADER = b"\x04\xdd\xc4\x22\x00"

# Standard Delphi TColor constants (0x00BBGGRR)
CL_RED = 0x000000FF
CL_GREEN = 0x0000FF00
CL_BLUE = 0x00FF0000
CL_YELLOW = 0x0000FFFF
CL_WHITE = 0x00FFFFFF
CL_GRAY = 0x00808080

# Verified pin offsets from DigitalWorks.exe disassembly & reference_seeds/*.dwm.
# Pins are listed in exact Digital Works serialization order:
# output pin(s) first, then input pins bottom-to-top.
GATE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "NOT": {
        "delphi_class": "TNotGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in", "input", -20.0, 0.0),
        ],
    },
    "AND": {
        "delphi_class": "T2AndGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "AND3": {
        "delphi_class": "T3AndGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in3", "input", -30.0, 10.0),
            ("in2", "input", -30.0, 0.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "AND4": {
        "delphi_class": "T4AndGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in4", "input", -30.0, 15.0),
            ("in3", "input", -30.0, 5.0),
            ("in2", "input", -30.0, -5.0),
            ("in1", "input", -30.0, -15.0),
        ],
    },
    "OR": {
        "delphi_class": "T2OrGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "OR3": {
        "delphi_class": "T3OrGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in3", "input", -30.0, 10.0),
            ("in2", "input", -30.0, 0.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "OR4": {
        "delphi_class": "T4OrGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in4", "input", -30.0, 15.0),
            ("in3", "input", -30.0, 5.0),
            ("in2", "input", -30.0, -5.0),
            ("in1", "input", -30.0, -15.0),
        ],
    },
    "NAND": {
        "delphi_class": "T2NandGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "NAND3": {
        "delphi_class": "T3NandGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in3", "input", -30.0, 10.0),
            ("in2", "input", -30.0, 0.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "NAND4": {
        "delphi_class": "T4NandGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in4", "input", -30.0, 15.0),
            ("in3", "input", -30.0, 5.0),
            ("in2", "input", -30.0, -5.0),
            ("in1", "input", -30.0, -15.0),
        ],
    },
    "NOR": {
        "delphi_class": "T2NorGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "NOR3": {
        "delphi_class": "T3NorGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in3", "input", -30.0, 10.0),
            ("in2", "input", -30.0, 0.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "NOR4": {
        "delphi_class": "T4NorGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in4", "input", -30.0, 15.0),
            ("in3", "input", -30.0, 5.0),
            ("in2", "input", -30.0, -5.0),
            ("in1", "input", -30.0, -15.0),
        ],
    },
    "XOR": {
        "delphi_class": "T2XorGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "XNOR": {
        "delphi_class": "T2XnorGate",
        "pins": [
            ("out", "output", 30.0, 0.0),
            ("in2", "input", -30.0, 10.0),
            ("in1", "input", -30.0, -10.0),
        ],
    },
    "DFF": {
        "delphi_class": "TDFlipFlop",
        "pins": [
            ("q", "output", 30.0, -10.0),
            ("q_bar", "output", 30.0, 10.0),
            ("d", "input", -30.0, -10.0),
            ("clk", "input", -30.0, 0.0),
            # Active-high; 74HC175 and 4-bit register parts wire their reset to dx=-20
            ("reset", "input", -20.0, 20.0),
            ("set", "input", -10.0, 20.0),
        ],
    },
    "TRISTATE": {
        "delphi_class": "TTriState",
        "pins": [
            ("in", "input", -20.0, 0.0),
            ("out", "bidirectional", 20.0, 0.0),
            ("enable", "input", 0.0, 10.0),
        ],
    },
}

DEVICE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "INPUT": {
        "delphi_class": "TInteractiveInput",
        "sublist": 2,
        "pins": [("out", "output", 0.0, 0.0)],
    },
    "CLOCK": {
        "delphi_class": "TClockDevice",
        "sublist": 2,
        "pins": [("out", "output", 15.0, 0.0)],
    },
    "SUPPLY": {
        "delphi_class": "TSupply",
        "sublist": 2,
        "pins": [("out", "output", 10.0, 0.0)],
    },
    "GROUND": {
        "delphi_class": "TGround",
        "sublist": 2,
        "pins": [("out", "output", 0.0, -10.0)],
    },
    "SWITCH": {
        "delphi_class": "TInteractiveSwitch",
        "sublist": 0,
        "pins": [
            ("t1", "bidirectional", 0.0, -15.0),
            ("t2", "bidirectional", 0.0, 15.0),
        ],
    },
    "LED": {
        "delphi_class": "TLEDDevice",
        "sublist": 3,
        "pins": [("in", "input", 0.0, 0.0)],
    },
    "SEVEN_SEG": {
        "delphi_class": "TLEDSegmentDevice",
        "sublist": 3,
        "pin_half_size": 2.0,
        "pins": [
            ("a", "input", -15.0, 50.0),
            ("b", "input", -10.0, 50.0),
            ("c", "input", -5.0, 50.0),
            ("d", "input", 0.0, 50.0),
            ("e", "input", 5.0, 50.0),
            ("f", "input", 10.0, 50.0),
            ("g", "input", 15.0, 50.0),
        ],
    },
    "NUMERIC": {
        "delphi_class": "TNumericDevice",
        "sublist": 3,
        "pins": [
            ("d0", "input", -15.0, -10.0),
            ("d1", "input", -5.0, -10.0),
            ("d2", "input", 5.0, -10.0),
            ("d3", "input", 15.0, -10.0),
        ],
    },
}

_DELPHI_TO_COMP_TYPE: Dict[str, str] = {
    **{cfg["delphi_class"]: k for k, cfg in GATE_CONFIGS.items()},
    **{cfg["delphi_class"]: k for k, cfg in DEVICE_CONFIGS.items()},
}

_PIN_DIR_CODES: Dict[str, int] = {
    "macro": 0,
    "input": 1,
    "output": 2,
    "bidirectional": 3,
}

_INPUT_SUBLIST_CLASSES = frozenset(
    {"TInteractiveInput", "TClockDevice", "TSupply", "TGround"}
)
_OUTPUT_SUBLIST_CLASSES = frozenset(
    {"TLEDDevice", "TLEDSegmentDevice", "TNumericDevice"}
)
_TEXT_DEVICE_CLASSES = (
    _INPUT_SUBLIST_CLASSES | _OUTPUT_SUBLIST_CLASSES | {"TInteractiveSwitch"}
)


def snap_to_grid(coord: float, grid: float = 5.0) -> float:
    """Quantizes a coordinate to the nearest Digital Works 5 px grid multiple."""
    return float(round(float(coord) / grid) * grid)


def _make_label_box(
    text: str, anchor_x: float, anchor_y: float, side: str = "left"
) -> List[Tuple[float, float]]:
    """Computes a tight Digital Works TGraphicText bounding box for a label."""
    width = max(5.0, float(len(text)) * 6.0)
    half_h = 6.0
    if side == "left":
        x_right = anchor_x - 6.0
        x_left = x_right - width
        y_top = anchor_y - half_h
        y_bot = anchor_y + half_h
    elif side == "right":
        x_left = anchor_x + 8.0
        x_right = x_left + width
        y_top = anchor_y - half_h
        y_bot = anchor_y + half_h
    else:  # above
        x_left = anchor_x - width / 2.0
        x_right = anchor_x + width / 2.0
        y_bot = anchor_y - 16.0
        y_top = y_bot - 12.0
    return [
        (x_left, y_top),
        (x_left, y_bot),
        (x_right, y_bot),
        (x_right, y_top),
    ]


def _dedup_orthogonal_points(
    points: Sequence[Tuple[float, float]],
) -> List[Tuple[float, float]]:
    """Removes consecutive duplicate points and redundant collinear midpoints."""
    cleaned: List[Tuple[float, float]] = []
    for px, py in points:
        pt = (float(px), float(py))
        if not cleaned or cleaned[-1] != pt:
            cleaned.append(pt)
    if len(cleaned) <= 2:
        return cleaned

    out: List[Tuple[float, float]] = [cleaned[0]]
    for i in range(1, len(cleaned) - 1):
        ax, ay = out[-1]
        bx, by = cleaned[i]
        cx, cy = cleaned[i + 1]
        same_x = ax == bx == cx and ((ay <= by <= cy) or (ay >= by >= cy))
        same_y = ay == by == cy and ((ax <= bx <= cx) or (ax >= bx >= cx))
        if not (same_x or same_y):
            out.append((bx, by))
    out.append(cleaned[-1])
    return out


def _split_net_tree(
    paths: Sequence[Sequence[Tuple[float, float]]],
) -> Optional[List[List[Tuple[float, float]]]]:
    """
    Splits the drawn paths of one net into branches between its 3-way junctions.

    Every path starts at the source. Returns polylines ordered from the source
    outwards, or None if the drawing is not a tree that TSolder joints can express
    (loops, 4-way junctions, diagonal segments, or a wire running through a pin).
    """
    vertices = {p for path in paths for p in path}
    adj: Dict[Tuple[float, float], set[Tuple[float, float]]] = {}
    for path in paths:
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            if (x1 == x2) == (y1 == y2):
                return None
            on_segment = sorted(
                (x, y)
                for x, y in vertices
                if min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)
            )
            for a, b in zip(on_segment, on_segment[1:]):
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)

    source = paths[0][0]
    leaves = {source} | {path[-1] for path in paths}
    if len(leaves) != len(paths) + 1 or any(path[0] != source for path in paths):
        return None
    if {p for p, nbs in adj.items() if len(nbs) == 1} != leaves:
        return None
    if any(len(nbs) > 3 for nbs in adj.values()):
        return None
    if sum(len(nbs) for nbs in adj.values()) != 2 * (len(adj) - 1):
        return None

    branches: List[List[Tuple[float, float]]] = []
    stack = [(source, nb) for nb in adj[source]]
    while stack:
        prev, cur = stack.pop()
        branch = [prev, cur]
        while len(adj[cur]) == 2:
            prev, cur = cur, next(nb for nb in adj[cur] if nb != prev)
            branch.append(cur)
        branches.append(_dedup_orthogonal_points(branch))
        if len(adj[cur]) == 3:
            stack.extend((cur, nb) for nb in sorted(adj[cur] - {prev}, reverse=True))
    return branches


def _route_orthogonal(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    route_type: Optional[str] = None,
    snap_mid: bool = True,
) -> List[Tuple[float, float]]:
    """Computes a strictly orthogonal Manhattan polyline from (x1, y1) to (x2, y2)."""
    if x1 == x2 and y1 == y2:
        return [(x1, y1), (x2, y2)]
    if y1 == y2 or x1 == x2:
        return [(x1, y1), (x2, y2)]

    norm_route = route_type.strip().upper() if isinstance(route_type, str) else None
    if norm_route == "HV":
        return [(x1, y1), (x2, y1), (x2, y2)]
    if norm_route == "VH":
        return [(x1, y1), (x1, y2), (x2, y2)]

    mid_x = snap_to_grid((x1 + x2) / 2.0) if snap_mid else (x1 + x2) / 2.0
    if mid_x == x1 or mid_x == x2:
        # Avoid degenerate zero-length horizontal stub when pins are <= 5 px apart
        return [(x1, y1), (x2, y1), (x2, y2)]
    return [(x1, y1), (mid_x, y1), (mid_x, y2), (x2, y2)]


def _trace_routes(
    source: Pin,
    pin_by_id: Dict[int, Pin],
    wire_by_id: Dict[int, Any],
    adj: Dict[int, List[Tuple[int, int]]],
) -> Dict[int, List[Tuple[float, float]]]:
    """Maps id(pin) -> waypoints from `source` along the wires and solders of a parsed net."""
    start = next(pid for pid, pin in pin_by_id.items() if pin is source)
    routes: Dict[int, List[Tuple[float, float]]] = {}
    seen = {start}
    stack: List[Tuple[int, List[Tuple[float, float]]]] = [(start, [])]
    while stack:
        node, path = stack.pop()
        for neighbor, wire_id in adj.get(node, []):
            if neighbor in seen:
                continue
            seen.add(neighbor)
            wire = wire_by_id[wire_id]
            pts = wire.points if wire.start_ref_id == node else wire.points[::-1]
            route = path + list(pts)
            if neighbor in pin_by_id:
                routes[id(pin_by_id[neighbor])] = route[1:-1]
            else:
                stack.append((neighbor, route))
    return routes


class Pin:
    """
    Represents an electrical contact terminal on a schematic component.

    Attributes:
        name: Terminal identifier ('in', 'out', 'in1', 'in2', etc.)
        pin_type: 'input', 'output', 'bidirectional', or 'macro'
        x: Absolute X canvas coordinate (float)
        y: Absolute Y canvas coordinate (float)
        component: Reference to parent Component instance
        half_size: Half-width of contact bounding box (4.0 for 8x8, 2.0 for 4x4)
    """

    delphi_class = "TPin"

    def __init__(
        self,
        name: str,
        pin_type: str,
        x: float,
        y: float,
        component: Component,
        half_size: float = 4.0,
    ) -> None:
        self.name: str = str(name)
        self.pin_type: str = str(pin_type).lower()
        self.x: float = float(x)
        self.y: float = float(y)
        self.component: Component = component
        self.half_size: float = float(half_size)
        self.connected_wire: Optional[Wire] = None

    def serialize_vcl(
        self,
        w: _DelphiVCLWriter,
        wire_override: Optional[Any] = None,
        use_override: bool = False,
    ) -> None:
        """Serializes TPin record to VCL stream."""
        w.write_integer(0)  # Pen Color: clBlack
        w.write_integer(1)  # Pen Width: 1px
        h = self.half_size
        pts = [
            (self.x + h, self.y + h),
            (self.x + h, self.y - h),
            (self.x - h, self.y - h),
            (self.x - h, self.y + h),
        ]
        points_list = _VCLSerializeList([_VCLFloatPoint(px, py) for px, py in pts])
        w.write_object(points_list)
        w.write_integer(CL_WHITE)  # Brush Color: clWhite
        dir_code = _PIN_DIR_CODES.get(self.pin_type, 1)
        w.write_integer(dir_code)
        wire_obj = wire_override if use_override else self.connected_wire
        w.write_object(wire_obj)

    def __repr__(self) -> str:
        comp_name = getattr(self.component, "label", "") or getattr(
            self.component, "comp_type", "Comp"
        )
        return (
            f"Pin({self.name!r}, {self.pin_type!r}, "
            f"({self.x:.1f}, {self.y:.1f}), comp={comp_name})"
        )


class Component:
    """
    Represents a placed logic gate or interactive device on the schematic canvas.

    Attributes:
        comp_type: Component type identifier ('AND', 'OR', 'NOT', 'XNOR', 'AND3', 'INPUT', 'LED', ...)
        x: Center anchor X coordinate (float)
        y: Center anchor Y coordinate (float)
        label: Descriptive label string (serialized natively in .dwm!)
        pins: Dictionary mapping pin name to Pin instance
        delphi_class: Borland Delphi VCL class name (e.g. 'T2AndGate', 'TInteractiveInput')
        properties: Optional device-specific properties (led_color, switch_state, sequence, etc.)
    """

    def __init__(
        self,
        comp_type: str,
        x: float,
        y: float,
        label: str = "",
        delphi_class: str = "",
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.comp_type: str = str(comp_type).upper()
        self.x: float = float(x)
        self.y: float = float(y)
        self.label: str = str(label) if label is not None else ""
        self.delphi_class: str = str(delphi_class)
        self.properties: Dict[str, Any] = dict(properties or {})
        self.pins: Dict[str, Pin] = {}
        self._pin_order: List[str] = []

    def add_pin(
        self,
        name: str,
        pin_type: str,
        dx: float,
        dy: float,
        half_size: float = 4.0,
    ) -> Pin:
        """Instantiates and registers a Pin relative to the component anchor."""
        pin = Pin(
            name=name,
            pin_type=pin_type,
            x=self.x + float(dx),
            y=self.y + float(dy),
            component=self,
            half_size=half_size,
        )
        self.pins[name] = pin
        if name not in self._pin_order:
            self._pin_order.append(name)
        return pin

    def ordered_pins(self) -> List[Pin]:
        """Returns pins in exact Digital Works serialization order."""
        if self._pin_order:
            ordered = [self.pins[k] for k in self._pin_order if k in self.pins]
            for k, p in self.pins.items():
                if k not in self._pin_order:
                    ordered.append(p)
            return ordered
        # Fallback ordering for manually assembled Component instances
        preferred = ["out", "q", "q_bar", "in4", "in3", "in2", "in1", "in"]
        ordered = [self.pins[k] for k in preferred if k in self.pins]
        for k, p in self.pins.items():
            if k not in preferred:
                ordered.append(p)
        return ordered

    def _write_text_device_label(self, w: _DelphiVCLWriter) -> None:
        if self.label:
            side = (
                "left"
                if self.delphi_class in _INPUT_SUBLIST_CLASSES
                else "right"
            )
            box = _make_label_box(self.label, self.x, self.y, side=side)
            w.write_boolean(True)  # HasLabel
            w.write_integer(0)  # Label alignment
            w.write_object(_VCLGraphicText(box, text=self.label))
        else:
            w.write_boolean(False)

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        """Serializes TDevice descendant record to VCL stream."""
        w.write_boolean(False)  # HasGraphicList
        w.write_boolean(False)  # IsSelected
        w.write_boolean(False)  # DeviceFlag

        pins_container = _VCLGraphicList(self.ordered_pins())
        w.write_object(pins_container)
        w.write_raw(struct.pack("<ff", self.x, self.y))  # Anchor coordinates

        cls = self.delphi_class
        if cls == "TInteractiveInput":
            self._write_text_device_label(w)
            w.write_boolean(bool(self.properties.get("history_enabled", False)))
            w.write_boolean(bool(self.properties.get("switch_state", False)))
            w.write_integer(int(self.properties.get("input_mode", 0)))
        elif cls == "TClockDevice":
            self._write_text_device_label(w)
            w.write_boolean(bool(self.properties.get("history_enabled", False)))
            w.write_string(str(self.properties.get("sequence", "01")))
            w.write_integer(int(self.properties.get("led_color", CL_GREEN)))
        elif cls in ("TSupply", "TGround"):
            self._write_text_device_label(w)
            w.write_boolean(bool(self.properties.get("history_enabled", False)))
        elif cls == "TInteractiveSwitch":
            self._write_text_device_label(w)
            w.write_integer(int(self.properties.get("switch_mode", 0)))
            w.write_boolean(bool(self.properties.get("switch_state", False)))
        elif cls in ("TLEDDevice", "TLEDSegmentDevice"):
            self._write_text_device_label(w)
            w.write_boolean(bool(self.properties.get("history_enabled", False)))
            w.write_integer(int(self.properties.get("led_color", CL_RED)))
            if cls == "TLEDSegmentDevice":
                w.write_boolean(bool(self.properties.get("active_high", True)))
        elif cls == "TNumericDevice":
            self._write_text_device_label(w)
            w.write_boolean(bool(self.properties.get("history_enabled", False)))
            w.write_integer(int(self.properties.get("led_color", CL_YELLOW)))
            w.write_integer(int(self.properties.get("bit_width", len(self.pins) or 4)))
            w.write_integer(int(self.properties.get("font_size", 18)))
            w.write_integer(int(self.properties.get("display_mode", 0)))
            w.write_integer(int(self.properties.get("bg_color", CL_GRAY)))
            w.write_boolean(bool(self.properties.get("signed_mode", False)))

    def __repr__(self) -> str:
        return (
            f"Component({self.comp_type!r}, ({self.x:.1f}, {self.y:.1f}), "
            f"label={self.label!r})"
        )


class SolderJoint:
    """
    Represents a 3-way TSolder electrical wire junction for multi-drop fan-out nets.

    Attributes:
        x: Absolute X coordinate of junction dot (snapped to 5 px grid)
        y: Absolute Y coordinate of junction dot (snapped to 5 px grid)
        wire1: Incoming trunk wire
        wire2: Continuation or branch wire
        wire3: Branch wire
    """

    delphi_class = "TSolder"

    def __init__(
        self,
        x: float,
        y: float,
        wire1: Optional[Wire] = None,
        wire2: Optional[Wire] = None,
        wire3: Optional[Wire] = None,
    ) -> None:
        self.x: float = float(x)
        self.y: float = float(y)
        self.wire1: Optional[Wire] = wire1
        self.wire2: Optional[Wire] = wire2
        self.wire3: Optional[Wire] = wire3

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_raw(struct.pack("<ff", self.x, self.y))
        w.write_object(self.wire1)
        w.write_object(self.wire2)
        w.write_object(self.wire3)

    def __repr__(self) -> str:
        return f"SolderJoint(({self.x:.1f}, {self.y:.1f}))"


class TextAnnotation:
    """Represents a standalone text label placed on the schematic canvas."""

    def __init__(
        self,
        x: float,
        y: float,
        text: str,
        font_size: int = 7,
    ) -> None:
        self.x: float = float(x)
        self.y: float = float(y)
        self.text: str = str(text)
        self.font_size: int = int(font_size)

    def to_vcl_object(self) -> _VCLGraphicText:
        width = max(10.0, float(len(self.text)) * 6.0)
        box = [
            (self.x, self.y),
            (self.x, self.y + 12.0),
            (self.x + width, self.y + 12.0),
            (self.x + width, self.y),
        ]
        return _VCLGraphicText(box, text=self.text, font_size=self.font_size)


class Wire:
    """
    Represents an orthogonal Manhattan electrical interconnection between two endpoints
    (Pin or SolderJoint).

    Attributes:
        source_pin: The transmitting Pin or SolderJoint
        dest_pin: The receiving Pin or SolderJoint
        points: Sequence of (x, y) coordinates defining orthogonal segments
    """

    delphi_class = "TWire"

    def __init__(
        self,
        source_pin: Union[Pin, SolderJoint],
        dest_pin: Union[Pin, SolderJoint],
        points: Sequence[Tuple[float, float]],
    ) -> None:
        self.source_pin: Union[Pin, SolderJoint] = source_pin
        self.dest_pin: Union[Pin, SolderJoint] = dest_pin
        self.points: List[Tuple[float, float]] = [
            (float(px), float(py)) for px, py in points
        ]

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        """Serializes TWire record to VCL stream."""
        w.write_integer(0)  # Pen Color: clBlack
        w.write_integer(1)  # Pen Width: 1px
        pts_list = _VCLSerializeList(
            [_VCLFloatPoint(px, py) for px, py in self.points]
        )
        w.write_object(pts_list)
        w.write_integer(0)  # Wire State: 0
        w.write_object(self.source_pin)
        w.write_object(self.dest_pin)

    def __repr__(self) -> str:
        s_desc = (
            f"{self.source_pin.component.comp_type}.{self.source_pin.name}"
            if isinstance(self.source_pin, Pin)
            else repr(self.source_pin)
        )
        d_desc = (
            f"{self.dest_pin.component.comp_type}.{self.dest_pin.name}"
            if isinstance(self.dest_pin, Pin)
            else repr(self.dest_pin)
        )
        return f"Wire({s_desc} -> {d_desc}, {len(self.points)} pts)"


class DWMBuilder:
    """
    Main Digital Works circuit compiler API.

    Provides high-level component placement, automatic pin geometry computation,
    orthogonal Manhattan routing with automatic TSolder multi-drop decomposition,
    DRC validation, ASCII terminal previewing, binary VCL compilation, round-trip
    loading, Boolean synthesis, and digital logic simulation.
    """

    def __init__(self, title: str = "Circuit") -> None:
        self.title: str = str(title)
        self.components: List[Component] = []
        self.wires: List[Wire] = []
        self.texts: List[TextAnnotation] = []
        # Parts and nets of a loaded file that this builder could not represent
        self.load_losses: List[str] = []

    def _add_configured_device(
        self,
        comp_type: str,
        x: float,
        y: float,
        label: str = "",
        properties: Optional[Dict[str, Any]] = None,
    ) -> Component:
        cfg = DEVICE_CONFIGS[comp_type]
        half_size = float(cfg.get("pin_half_size", 4.0))
        comp = Component(
            comp_type=comp_type,
            x=float(x),
            y=float(y),
            label=label,
            delphi_class=cfg["delphi_class"],
            properties=properties,
        )
        for name, ptype, dx, dy in cfg["pins"]:
            comp.add_pin(name, ptype, dx, dy, half_size=half_size)
        self.components.append(comp)
        return comp

    def add_input(
        self,
        x: float,
        y: float,
        label: str = "",
        switch_state: bool = False,
        push_button: bool = False,
    ) -> Component:
        """
        Places a toggle switch / interactive input device on the canvas.

        Anchor: (x, y), Pin: 'out' at (x, y), Delphi Class: 'TInteractiveInput'.
        A push button rests HIGH in Digital Works 3.04, even with switch_state=False.
        """
        return self._add_configured_device(
            "INPUT",
            x,
            y,
            label=label,
            properties={
                "switch_state": bool(switch_state),
                "input_mode": 1 if push_button else 0,
            },
        )

    def add_clock(
        self,
        x: float,
        y: float,
        label: str = "",
        color: int = CL_GREEN,
        sequence: str = "01",
    ) -> Component:
        """
        Places a square-wave clock generator (`TClockDevice`, pin `out` at +15, 0).

        Speed is a setting of Digital Works itself and is not stored in the file.
        """
        return self._add_configured_device(
            "CLOCK",
            x,
            y,
            label=label,
            properties={"led_color": int(color), "sequence": str(sequence)},
        )

    def add_supply(self, x: float, y: float, label: str = "") -> Component:
        """Places a constant logic-HIGH VCC supply (`TSupply`, pin `out` at +10, 0)."""
        return self._add_configured_device("SUPPLY", x, y, label=label)

    def add_ground(self, x: float, y: float, label: str = "") -> Component:
        """Places a constant logic-LOW GND source (`TGround`, pin `out` at 0, -10)."""
        return self._add_configured_device("GROUND", x, y, label=label)

    def add_switch(
        self,
        x: float,
        y: float,
        label: str = "",
        closed: bool = False,
    ) -> Component:
        """Places an SPST interactive switch (`TInteractiveSwitch`, pins `t1`, `t2`)."""
        return self._add_configured_device(
            "SWITCH",
            x,
            y,
            label=label,
            properties={"switch_mode": 0, "switch_state": bool(closed)},
        )

    def add_led(
        self,
        x: float,
        y: float,
        label: str = "",
        color: int = CL_RED,
    ) -> Component:
        """
        Places a logic probe / LED indicator on the canvas.

        Anchor: (x, y), Pin: 'in' at (x, y), Delphi Class: 'TLEDDevice'.
        """
        return self._add_configured_device(
            "LED",
            x,
            y,
            label=label,
            properties={"led_color": int(color)},
        )

    def add_seven_segment(
        self,
        x: float,
        y: float,
        label: str = "",
        color: int = CL_RED,
        active_high: bool = True,
    ) -> Component:
        """
        Places a 7-segment LED display (`TLEDSegmentDevice`, pins `a`..`g`).

        A segment lights when its pin is 1, or when it is 0 if active_high=False.
        """
        return self._add_configured_device(
            "SEVEN_SEG",
            x,
            y,
            label=label,
            properties={"led_color": int(color), "active_high": bool(active_high)},
        )

    def add_numeric_display(
        self,
        x: float,
        y: float,
        label: str = "",
        color: int = CL_YELLOW,
        bg_color: int = CL_GRAY,
    ) -> Component:
        """Places a 4-bit hex/decimal display (`TNumericDevice`, pins `d0`..`d3`)."""
        return self._add_configured_device(
            "NUMERIC",
            x,
            y,
            label=label,
            properties={
                "led_color": int(color),
                "bit_width": 4,
                "font_size": 18,
                "display_mode": 0,
                "bg_color": int(bg_color),
                "signed_mode": False,
            },
        )

    def add_text(
        self,
        x: float,
        y: float,
        text: str,
        font_size: int = 7,
    ) -> TextAnnotation:
        """Places a standalone text annotation (`TGraphicText`) on the schematic canvas."""
        ann = TextAnnotation(x=x, y=y, text=text, font_size=font_size)
        self.texts.append(ann)
        return ann

    def add_gate(
        self,
        gate_type: str,
        x: float,
        y: float,
        label: str = "",
        inputs: Optional[int] = None,
    ) -> Component:
        """
        Places a logic gate (or DFF / TRISTATE) on the schematic canvas.

        Supported gate types (case-insensitive):
          - 1-input: 'NOT'
          - 2-input: 'AND', 'OR', 'NAND', 'NOR', 'XOR', 'XNOR'
          - 3-input: 'AND3', 'OR3', 'NAND3', 'NOR3' (or pass inputs=3)
          - 4-input: 'AND4', 'OR4', 'NAND4', 'NOR4' (or pass inputs=4)
          - Special: 'DFF', 'TRISTATE'
        """
        if not isinstance(gate_type, str):
            raise TypeError(
                f"gate_type must be a string, got {type(gate_type).__name__}"
            )

        norm_type = gate_type.strip().upper()
        if inputs is not None:
            if not isinstance(inputs, int) or inputs < 1:
                raise ValueError(f"inputs must be a positive integer, got {inputs!r}")
            if inputs in (3, 4) and norm_type in ("AND", "OR", "NAND", "NOR"):
                norm_type = f"{norm_type}{inputs}"
            elif inputs == 2 and norm_type in ("AND", "OR", "NAND", "NOR", "XOR", "XNOR"):
                pass
            elif inputs == 1 and norm_type == "NOT":
                pass
            else:
                raise ValueError(
                    f"Gate type {gate_type!r} does not support {inputs} native inputs"
                )

        if norm_type not in GATE_CONFIGS:
            raise ValueError(
                f"Invalid gate type: {gate_type!r}. Supported types: {list(GATE_CONFIGS.keys())}"
            )

        cfg = GATE_CONFIGS[norm_type]
        comp = Component(
            comp_type=norm_type,
            x=float(x),
            y=float(y),
            label=label,
            delphi_class=cfg["delphi_class"],
        )
        for name, ptype, dx, dy in cfg["pins"]:
            comp.add_pin(name, ptype, dx, dy)
        self.components.append(comp)
        return comp

    def connect(
        self,
        source_pin: Pin,
        dest_pin: Pin,
        route_type: Optional[str] = None,
        waypoints: Optional[Sequence[Tuple[float, float]]] = None,
    ) -> Wire:
        """
        Connects two component pins via strictly orthogonal Manhattan routing.

        Enforces all 5 fundamental Manhattan invariants:
          INV-1: Endpoint Pinning (points[0] == src, points[-1] == dst)
          INV-2: Strict Orthogonality (dx == 0 or dy == 0 for every segment)
          INV-3: Non-Degeneracy (zero-length segments avoided)
          INV-4: Right-Angle Turns (90-degree bends only, dot product == 0)
          INV-5: Minimal Manhattan Distance Bound (total length >= minimal distance)

        Raises:
            ValueError: If source_pin and dest_pin are identical (self-connection).
        """
        if source_pin is dest_pin:
            raise ValueError("Cannot connect a pin to itself")

        x1, y1 = float(source_pin.x), float(source_pin.y)
        x2, y2 = float(dest_pin.x), float(dest_pin.y)

        if waypoints is not None:
            pts = [(x1, y1)] + [(float(px), float(py)) for px, py in waypoints] + [(x2, y2)]
            points = _dedup_orthogonal_points(pts)
            if len(points) == 1:
                points = [(x1, y1), (x2, y2)]
        else:
            # Snap intermediate Z-channel midpoint to the 5 px grid whenever
            # both endpoints are on-grid and separated by at least 10 px.
            snap_mid = (
                abs(x2 - x1) >= 10.0
                and abs(x1 - round(x1 / 5.0) * 5.0) < 1e-9
                and abs(x2 - round(x2 / 5.0) * 5.0) < 1e-9
            )
            points = _route_orthogonal(x1, y1, x2, y2, route_type=route_type, snap_mid=snap_mid)

        wire = Wire(source_pin=source_pin, dest_pin=dest_pin, points=points)
        self.wires.append(wire)

        if source_pin.connected_wire is None:
            source_pin.connected_wire = wire
        if dest_pin.connected_wire is None:
            dest_pin.connected_wire = wire

        return wire

    def validate(self) -> List[str]:
        """
        Runs electrical and geometric Design Rule Checks (DRC) on the circuit.

        Returns a list of human-readable warning/error messages (empty if clean).
        """
        issues: List[str] = [f"Not loaded from file: {loss}" for loss in self.load_losses]

        # 1. Coordinate validity & 5 px grid alignment
        seen_anchors: Dict[Tuple[float, float], Component] = {}
        for comp in self.components:
            if not (math.isfinite(comp.x) and math.isfinite(comp.y)):
                issues.append(f"Non-finite anchor on {comp}")
                continue
            if comp.x < 0 or comp.y < 0:
                issues.append(
                    f"Negative anchor ({comp.x}, {comp.y}) on {comp} (clipped in Digital Works)"
                )
            if comp.x % 5.0 != 0.0 or comp.y % 5.0 != 0.0:
                issues.append(
                    f"Off-grid anchor ({comp.x}, {comp.y}) on {comp} (expected multiple of 5.0)"
                )
            key = (comp.x, comp.y)
            if key in seen_anchors:
                issues.append(f"Overlapping components at {key}: {seen_anchors[key]} and {comp}")
            else:
                seen_anchors[key] = comp

        # 2. Wire geometry & electrical rules
        input_drivers: Dict[int, List[Wire]] = {}
        connected_pins: set[int] = set()

        for idx, w in enumerate(self.wires):
            if isinstance(w.source_pin, Pin) and isinstance(w.dest_pin, Pin):
                sp, dp = w.source_pin, w.dest_pin
                connected_pins.add(id(sp))
                connected_pins.add(id(dp))

                if sp.pin_type == "output" and dp.pin_type == "output":
                    issues.append(
                        f"Wire #{idx}: output-to-output short circuit ({sp} -> {dp})"
                    )
                if sp.pin_type == "input" and dp.pin_type == "input":
                    issues.append(
                        f"Wire #{idx}: input-to-input undriven connection ({sp} -> {dp})"
                    )
                if dp.pin_type == "input":
                    input_drivers.setdefault(id(dp), []).append(w)
                elif sp.pin_type == "input":
                    input_drivers.setdefault(id(sp), []).append(w)

            pts = w.points
            if len(pts) < 2:
                issues.append(f"Wire #{idx}: fewer than 2 vertices")
                continue
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                if x1 == x2 and y1 == y2:
                    issues.append(f"Wire #{idx}: degenerate zero-length segment at ({x1}, {y1})")
                elif x1 != x2 and y1 != y2:
                    issues.append(
                        f"Wire #{idx}: diagonal segment ({x1}, {y1}) -> ({x2}, {y2})"
                    )
                if (x1 % 5.0 != 0.0 or y1 % 5.0 != 0.0) or (
                    x2 % 5.0 != 0.0 or y2 % 5.0 != 0.0
                ):
                    issues.append(f"Wire #{idx}: off-grid vertex ({x1}, {y1}) -> ({x2}, {y2})")

        for pid, drivers in input_drivers.items():
            if len(drivers) > 1:
                pin_obj = (
                    drivers[0].dest_pin
                    if id(drivers[0].dest_pin) == pid
                    else drivers[0].source_pin
                )
                issues.append(
                    f"Multi-driver contention: {len(drivers)} wires drive input pin {pin_obj}"
                )

        # 3. Floating required inputs on gates and LEDs
        for comp in self.components:
            if comp.comp_type in ("DFF",):
                required = ("d", "clk")
            else:
                required = tuple(
                    p.name for p in comp.pins.values() if p.pin_type == "input"
                )
            for pname in required:
                pin = comp.pins.get(pname)
                if pin is not None and id(pin) not in connected_pins:
                    issues.append(f"Floating input pin: {pin}")

        return issues

    def _compile_netlist_with_solders(
        self,
    ) -> Tuple[List[Wire], List[SolderJoint], Dict[int, Wire]]:
        """
        Decomposes multi-drop fan-out nets (where one pin drives >= 2 wires)
        into authentic Digital Works 2-pin TWire segments joined by 3-way TSolder
        junction dots, without mutating `self.wires` or `Pin.connected_wire`.

        Returns:
            (compiled_wires, compiled_solders, pin_wire_overrides)
        """
        # Group outgoing wires by source pin identity
        by_source: Dict[int, List[Wire]] = {}
        order_keys: List[int] = []
        for w in self.wires:
            sid = id(w.source_pin)
            if sid not in by_source:
                by_source[sid] = []
                order_keys.append(sid)
            by_source[sid].append(w)

        compiled_wires: List[Wire] = []
        compiled_solders: List[SolderJoint] = []
        pin_wire_map: Dict[int, Wire] = {}

        for sid in order_keys:
            group = by_source[sid]
            if len(group) == 1:
                w = group[0]
                compiled_wires.append(w)
                pin_wire_map.setdefault(id(w.source_pin), w)
                pin_wire_map.setdefault(id(w.dest_pin), w)
                continue

            # Fan-out >= 2: keep the drawn geometry when it already forms a tree
            src_pin = group[0].source_pin
            branches = _split_net_tree([w.points for w in group])
            if branches is not None:
                ends: Dict[Tuple[float, float], Union[Pin, SolderJoint]] = {
                    w.points[-1]: w.dest_pin for w in group
                }
                ends[group[0].points[0]] = src_pin
                for pts in branches:
                    if pts[-1] not in ends:
                        joint = SolderJoint(*pts[-1])
                        ends[pts[-1]] = joint
                        compiled_solders.append(joint)
                    wire = Wire(ends[pts[0]], ends[pts[-1]], pts)
                    compiled_wires.append(wire)
                    for end in (wire.source_pin, wire.dest_pin):
                        if isinstance(end, Pin):
                            pin_wire_map.setdefault(id(end), wire)
                        elif end.wire1 is None:
                            end.wire1 = wire
                        elif end.wire2 is None:
                            end.wire2 = wire
                        else:
                            end.wire3 = wire
                continue

            # Otherwise decompose into (k - 1) chained 3-way TSolder joints
            sx, sy = float(src_pin.x), float(src_pin.y)

            # Determine a clean shared trunk X coordinate on the 5 px grid
            candidate_xs: List[float] = []
            for w in group:
                if len(w.points) >= 3 and w.points[1][0] != sx:
                    candidate_xs.append(w.points[1][0])
                elif w.dest_pin.x != sx:
                    candidate_xs.append((sx + float(w.dest_pin.x)) / 2.0)

            if candidate_xs:
                # Choose the closest trunk X to src_pin so branches extend forward cleanly
                best_x = min(candidate_xs, key=lambda cx: abs(cx - sx))
                trunk_x = snap_to_grid(best_x)
                if trunk_x == sx:
                    direction = 1.0 if best_x >= sx else -1.0
                    trunk_x = snap_to_grid(sx + direction * 15.0)
            else:
                trunk_x = snap_to_grid(sx + 15.0)

            # Sort branches vertically by destination Y so trunk flows cleanly
            sorted_group = sorted(
                group, key=lambda w: (float(w.dest_pin.y), float(w.dest_pin.x))
            )
            k = len(sorted_group)

            # Assign distinct 5 px-snapped Y coordinates for each of the (k - 1) solder dots
            solder_ys: List[float] = []
            used_ys: set[float] = set()
            for i in range(k - 1):
                if i == 0:
                    target_y = sy
                else:
                    target_y = snap_to_grid(float(sorted_group[i].dest_pin.y))
                # Ensure no two solder dots share identical (trunk_x, y)
                while target_y in used_ys:
                    target_y += 10.0
                used_ys.add(target_y)
                solder_ys.append(target_y)

            # Create TSolder instances
            solders = [SolderJoint(trunk_x, y_pos) for y_pos in solder_ys]

            # Trunk wire from source_pin -> solders[0]
            trunk_pts = _route_orthogonal(sx, sy, trunk_x, solders[0].y, route_type="HV")
            trunk_wire = Wire(source_pin=src_pin, dest_pin=solders[0], points=trunk_pts)
            compiled_wires.append(trunk_wire)
            pin_wire_map[id(src_pin)] = trunk_wire

            incoming = trunk_wire
            for i, solder in enumerate(solders):
                compiled_solders.append(solder)
                if i < len(solders) - 1:
                    # Continuation wire to next solder dot
                    next_solder = solders[i + 1]
                    cont_pts = _route_orthogonal(
                        solder.x, solder.y, next_solder.x, next_solder.y, route_type="VH"
                    )
                    cont_wire = Wire(
                        source_pin=solder, dest_pin=next_solder, points=cont_pts
                    )

                    # Branch wire to sorted_group[i].dest_pin
                    dst = sorted_group[i].dest_pin
                    b_pts = _route_orthogonal(
                        solder.x, solder.y, float(dst.x), float(dst.y), route_type="VH"
                    )
                    branch_wire = Wire(source_pin=solder, dest_pin=dst, points=b_pts)

                    solder.wire1 = incoming
                    solder.wire2 = cont_wire
                    solder.wire3 = branch_wire

                    compiled_wires.append(cont_wire)
                    compiled_wires.append(branch_wire)
                    pin_wire_map.setdefault(id(dst), branch_wire)
                    incoming = cont_wire
                else:
                    # Final solder dot feeds the last two destinations
                    dst_a = sorted_group[k - 2].dest_pin
                    dst_b = sorted_group[k - 1].dest_pin

                    pts_a = _route_orthogonal(
                        solder.x, solder.y, float(dst_a.x), float(dst_a.y), route_type="VH"
                    )
                    pts_b = _route_orthogonal(
                        solder.x, solder.y, float(dst_b.x), float(dst_b.y), route_type="VH"
                    )
                    wire_a = Wire(source_pin=solder, dest_pin=dst_a, points=pts_a)
                    wire_b = Wire(source_pin=solder, dest_pin=dst_b, points=pts_b)

                    solder.wire1 = incoming
                    solder.wire2 = wire_a
                    solder.wire3 = wire_b

                    compiled_wires.append(wire_a)
                    compiled_wires.append(wire_b)
                    pin_wire_map.setdefault(id(dst_a), wire_a)
                    pin_wire_map.setdefault(id(dst_b), wire_b)

        return compiled_wires, compiled_solders, pin_wire_map

    def preview(self) -> str:
        """
        Renders an ASCII terminal representation of the schematic layout.
        Displays component boxes, wire tracks (-, |, +), and an inventory manifest.
        """
        if not self.components:
            return f"=== Circuit: {self.title} (Empty) ===\n(No components placed)\n"

        xs = [float(c.x) for c in self.components] + [
            float(pt[0]) for w in self.wires for pt in w.points
        ]
        ys = [float(c.y) for c in self.components] + [
            float(pt[1]) for w in self.wires for pt in w.points
        ]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(max_x - min_x, 1.0)
        span_y = max(max_y - min_y, 1.0)

        cols = max(60, min(100, int(span_x / 8) + 30))
        rows = max(15, min(35, int(span_y / 15) + 10))
        grid = [[" " for _ in range(cols)] for _ in range(rows)]

        def to_col(x: float) -> int:
            if max_x == min_x:
                return cols // 2
            return 4 + int(round(((x - min_x) / span_x) * (cols - 20)))

        def to_row(y: float) -> int:
            if max_y == min_y:
                return rows // 2
            return 2 + int(round(((y - min_y) / span_y) * (rows - 6)))

        for w in self.wires:
            pts = w.points
            for i in range(len(pts) - 1):
                x_a, y_a = pts[i]
                x_b, y_b = pts[i + 1]
                c1, r1 = to_col(x_a), to_row(y_a)
                c2, r2 = to_col(x_b), to_row(y_b)

                if r1 == r2 and c1 == c2:
                    if 0 <= r1 < rows and 0 <= c1 < cols:
                        grid[r1][c1] = "+" if grid[r1][c1] in ("-", "|", "+") else "-"
                elif r1 == r2:
                    c_start, c_end = min(c1, c2), max(c1, c2)
                    for c in range(c_start, c_end + 1):
                        if 0 <= r1 < rows and 0 <= c < cols:
                            grid[r1][c] = "+" if grid[r1][c] in ("|", "+") else "-"
                elif c1 == c2:
                    r_start, r_end = min(r1, r2), max(r1, r2)
                    for r in range(r_start, r_end + 1):
                        if 0 <= r < rows and 0 <= c1 < cols:
                            grid[r][c1] = "+" if grid[r][c1] in ("-", "+") else "|"

        occupied = set()
        for c in self.components:
            tag = f"[{c.comp_type}:{c.label}]" if c.label else f"[{c.comp_type}]"
            cr, cc = to_row(c.y), to_col(c.x)

            while (
                any((cr, cc + i) in occupied for i in range(len(tag)))
                and cc + len(tag) < cols - 2
            ):
                cc += 1

            for i, ch in enumerate(tag):
                col_idx = cc + i
                if 0 <= cr < rows and 0 <= col_idx < cols:
                    grid[cr][col_idx] = ch
                    occupied.add((cr, col_idx))

        grid_lines = ["".join(r).rstrip() for r in grid]
        while len(grid_lines) > 3 and not grid_lines[0].strip():
            grid_lines.pop(0)
        while len(grid_lines) > 3 and not grid_lines[-1].strip():
            grid_lines.pop()

        header = (
            f"=== Circuit: {self.title} "
            f"({len(self.components)} components, {len(self.wires)} wires) ==="
        )
        footer = "Components:\n" + "\n".join(
            f"  [{i + 1}] {c.comp_type}"
            + (f" '{c.label}'" if c.label else "")
            + f" at ({c.x}, {c.y})"
            for i, c in enumerate(self.components)
        )

        return header + "\n" + "\n".join(grid_lines) + "\n" + footer + "\n"

    def to_bytes(self, allow_lossy: bool = False) -> bytes:
        """
        Serializes the entire circuit into Borland Delphi VCL component stream bytes (.dwm).

        Automatically routes components into Digital Works' authentic 6 canvas sub-lists
        and decomposes multi-drop fan-out nets into 3-way TSolder joints.

        Raises:
            ValueError: If the circuit was loaded incompletely (see `load_losses`),
                unless allow_lossy=True.
        """
        if self.load_losses and not allow_lossy:
            raise ValueError(
                f"Refusing to write an incompletely loaded circuit "
                f"({self._describe_losses()}); pass allow_lossy=True to write it anyway"
            )
        compiled_wires, compiled_solders, pin_wire_map = (
            self._compile_netlist_with_solders()
        )
        writer = _DelphiVCLWriter(pin_wire_overrides=pin_wire_map)

        # 1. Exact 5-Byte Magic Header
        writer.write_raw(MAGIC_HEADER)

        # 2. Canonical 35-Byte Preamble Property List
        writer.write_list_begin()
        writer.write_integer(1)
        writer.write_integer(0x64)
        writer.write_string(self.title)

        writer.write_integer(1)
        writer.write_integer(0x65)
        writer.write_string("")

        writer.write_integer(1)
        writer.write_integer(0x66)
        writer.write_string("0")

        writer.write_integer(2)
        writer.write_integer(0x00CA)
        writer.write_integer(0)

        writer.write_integer(2)
        writer.write_integer(0x00C8)
        writer.write_integer(1)
        writer.write_list_end()

        # 3. Partition components into Digital Works' 6 canonical canvas sub-lists:
        #    sublist 0: Logic gates, flip-flops, switches, tristates, canvas text labels
        #    sublist 1: TTagDevice (macro port tags)
        #    sublist 2: Input / source devices (TInteractiveInput, TClockDevice, TSupply, TGround)
        #    sublist 3: Output / display devices (TLEDDevice, TLEDSegmentDevice, TNumericDevice)
        #    sublist 4: TSolder multi-drop junctions
        #    sublist 5: TWire netlist segments
        logic_items: List[Any] = []
        input_items: List[Any] = []
        output_items: List[Any] = []

        for comp in self.components:
            cls = comp.delphi_class
            if cls in _INPUT_SUBLIST_CLASSES:
                input_items.append(comp)
            elif cls in _OUTPUT_SUBLIST_CLASSES:
                output_items.append(comp)
            else:
                logic_items.append(comp)
                # Non-TTextDevice gates don't carry HasLabel; emit a canvas TGraphicText above them
                if comp.label and cls not in _TEXT_DEVICE_CLASSES:
                    box = _make_label_box(comp.label, comp.x, comp.y, side="above")
                    logic_items.append(_VCLGraphicText(box, text=comp.label))

        for ann in self.texts:
            logic_items.append(ann.to_vcl_object())

        macro = _VCLMacro(
            title=self.title,
            logic_items=logic_items,
            tag_items=[],
            input_items=input_items,
            output_items=output_items,
            solder_items=compiled_solders,
            wire_items=compiled_wires,
        )
        writer.write_object(macro)

        return writer.get_bytes()

    def _describe_losses(self) -> str:
        shown = "; ".join(self.load_losses[:3])
        extra = len(self.load_losses) - 3
        return f"{shown}; and {extra} more" if extra > 0 else shown

    def save(self, file_path: str, allow_lossy: bool = False) -> None:
        """
        Compiles the circuit and writes the binary .dwm file to disk.

        An incompletely loaded circuit is refused unless allow_lossy=True.
        """
        data = self.to_bytes(allow_lossy=allow_lossy)
        with open(file_path, "wb") as f:
            f.write(data)

    @classmethod
    def from_bytes(cls, data: bytes) -> DWMBuilder:
        """
        Parses a .dwm binary stream (via dwm_reader) back into an editable DWMBuilder.
        Resolves TSolder multi-drop trees back into source-to-destination connections.

        Parts and nets the builder cannot represent (macros, tags, rotated gates,
        multi-driver nets, ...) are listed in `load_losses` and raise a UserWarning.
        validate() reports them; saving and simulating then refuse to run.
        """
        from dwm_reader import read_dwm

        doc = read_dwm(data)
        builder = cls(title=doc.title or "Circuit")

        pin_id_to_pin: Dict[int, Pin] = {}
        for pc in doc.components:
            comp_type = _DELPHI_TO_COMP_TYPE.get(pc.delphi_class)
            if comp_type is None or pc.x is None or pc.y is None:
                reason = (
                    "unsupported part"
                    if comp_type is None
                    else "custom or rotated graphic"
                )
                name = f"{pc.delphi_class} {pc.label!r}" if pc.label else pc.delphi_class
                builder.load_losses.append(f"{name} (object {pc.obj_id}, {reason})")
                continue

            if comp_type in GATE_CONFIGS:
                comp = builder.add_gate(comp_type, pc.x, pc.y, label=pc.label)
            else:
                comp = builder._add_configured_device(
                    comp_type, pc.x, pc.y, label=pc.label, properties=pc.properties
                )

            ordered = comp.ordered_pins()
            for parsed_pin, built_pin in zip(pc.pins, ordered):
                pin_id_to_pin[parsed_pin.obj_id] = built_pin

        # Build adjacency graph over wires + solder joints to reconstruct net endpoints
        solder_ids = {s.obj_id for s in doc.solders}
        wire_by_id = {w.obj_id: w for w in doc.wires}
        adj: Dict[int, List[Tuple[int, int]]] = {}  # node_id -> [(neighbor_id, wire_id)]
        for w in doc.wires:
            if w.start_ref_id is not None and w.end_ref_id is not None:
                adj.setdefault(w.start_ref_id, []).append((w.end_ref_id, w.obj_id))
                adj.setdefault(w.end_ref_id, []).append((w.start_ref_id, w.obj_id))

        # Direct pin-to-pin wires
        seen_pairs: set[Tuple[int, int]] = set()
        for w in doc.wires:
            sid, eid = w.start_ref_id, w.end_ref_id
            if sid in pin_id_to_pin and eid in pin_id_to_pin:
                sp, dp = pin_id_to_pin[sid], pin_id_to_pin[eid]
                if sp.pin_type == "input" and dp.pin_type == "output":
                    sp, dp = dp, sp
                pair = (id(sp), id(dp))
                if pair not in seen_pairs and sp is not dp:
                    seen_pairs.add(pair)
                    builder.connect(sp, dp, waypoints=w.points[1:-1] if len(w.points) > 2 else None)

        # Multi-drop solder connected components
        visited_solders: set[int] = set()
        for s_id in solder_ids:
            if s_id in visited_solders:
                continue
            stack = [s_id]
            net_pins: List[Pin] = []
            while stack:
                cur = stack.pop()
                if cur in visited_solders:
                    continue
                visited_solders.add(cur)
                for nb, _wid in adj.get(cur, []):
                    if nb in pin_id_to_pin:
                        p = pin_id_to_pin[nb]
                        if p not in net_pins:
                            net_pins.append(p)
                    elif nb in solder_ids and nb not in visited_solders:
                        stack.append(nb)

            outputs = [p for p in net_pins if p.pin_type == "output"]
            if not outputs:
                # Tri-state bus or switch net: any bidirectional pin can anchor the tree
                outputs = [p for p in net_pins if p.pin_type == "bidirectional"][:1]
            inputs = [p for p in net_pins if p.pin_type != "output" and p not in outputs]
            if len(net_pins) > 1 and (len(outputs) != 1 or not inputs):
                builder.load_losses.append(
                    f"net at solder {s_id} ({len(outputs)} drivers, "
                    f"{len(inputs)} other pins; exactly one driver is supported)"
                )
            if outputs and inputs:
                src = outputs[0]
                routes = _trace_routes(src, pin_id_to_pin, wire_by_id, adj)
                for dst in inputs:
                    pair = (id(src), id(dst))
                    if pair not in seen_pairs and src is not dst:
                        seen_pairs.add(pair)
                        builder.connect(src, dst, waypoints=routes.get(id(dst)))

        for t in doc.texts:
            if t.points:
                xs = [pt[0] for pt in t.points]
                ys = [pt[1] for pt in t.points]
                builder.add_text(min(xs), min(ys), t.text, font_size=t.font_size)

        if builder.load_losses:
            warnings.warn(
                f"Circuit loaded incompletely: {builder._describe_losses()}",
                stacklevel=2,
            )
        return builder

    @classmethod
    def load(cls, file_path: str) -> DWMBuilder:
        """Loads a .dwm file from disk into a DWMBuilder instance."""
        with open(file_path, "rb") as f:
            return cls.from_bytes(f.read())

    @classmethod
    def from_equations(
        cls,
        equations: Union[str, Sequence[str]],
        title: str = "Synthesized Circuit",
        **kwargs: Any,
    ) -> DWMBuilder:
        """Compiles Boolean equations directly into an auto-laid-out DWMBuilder."""
        from dwm_synth import compile_equations

        return compile_equations(equations, title=title, **kwargs)

    @classmethod
    def from_truth_table(
        cls,
        inputs: Sequence[str],
        outputs: Dict[str, Sequence[Optional[int]]],
        title: str = "Truth Table Circuit",
        **kwargs: Any,
    ) -> DWMBuilder:
        """Synthesizes a minimized circuit from a truth table via Quine-McCluskey."""
        from dwm_synth import compile_truth_table

        return compile_truth_table(inputs, outputs, title=title, **kwargs)

    def simulate(self, input_values: Dict[str, int]) -> Dict[str, int]:
        """Simulates this combinational circuit for one input assignment."""
        from dwm_synth import simulate_circuit

        return simulate_circuit(self, input_values)

    def truth_table(self) -> Tuple[List[str], List[str], List[Dict[str, int]]]:
        """Evaluates and returns (input_names, output_names, rows) across all input combinations."""
        from dwm_synth import evaluate_truth_table

        return evaluate_truth_table(self)


# ============================================================================
# Delphi VCL Binary Serialization Internal Primitives
# ============================================================================


class _DelphiVCLWriter:
    """
    Borland Delphi VCL Component Stream Serializer (TWriter / TSerializeWriter).
    Handles dynamic integer compaction, typed value tokens, and object graph deduplication.
    """

    def __init__(
        self,
        pin_wire_overrides: Optional[Dict[int, Any]] = None,
    ) -> None:
        self.buf = bytearray()
        self.classes: List[str] = []
        self.class_map: Dict[str, int] = {}
        self.objects: List[Any] = []
        self.obj_map: Dict[int, int] = {}
        self.pin_wire_overrides: Optional[Dict[int, Any]] = pin_wire_overrides

    def write_raw(self, data: bytes) -> None:
        self.buf.extend(data)

    def write_byte(self, val: int) -> None:
        self.buf.append(val & 0xFF)

    def write_integer(self, val: int) -> None:
        """Dynamic integer compaction according to Delphi TWriter.WriteInteger."""
        if -128 <= val <= 127:
            self.buf.append(0x02)  # vaInt8
            self.buf.extend(struct.pack("<b", val))
        elif -32768 <= val <= 32767:
            self.buf.append(0x03)  # vaInt16
            self.buf.extend(struct.pack("<h", val))
        elif -2147483648 <= val <= 2147483647:
            self.buf.append(0x04)  # vaInt32
            self.buf.extend(struct.pack("<i", val))
        else:
            self.buf.append(0x13)  # vaInt64
            self.buf.extend(struct.pack("<q", val))

    def write_string(self, s: str) -> None:
        """Delphi ShortString (vaString 0x06) or LongString (vaLString 0x0C)."""
        encoded = s.encode("utf-8")
        if len(encoded) <= 255:
            self.buf.append(0x06)  # vaString
            self.buf.append(len(encoded))
            self.buf.extend(encoded)
        else:
            self.buf.append(0x0C)  # vaLString
            self.buf.extend(struct.pack("<I", len(encoded)))
            self.buf.extend(encoded)

    def write_boolean(self, val: bool) -> None:
        """Delphi vaFalse (0x08) or vaTrue (0x09)."""
        self.buf.append(0x09 if val else 0x08)

    def write_list_begin(self) -> None:
        self.buf.append(0x01)  # vaList

    def write_list_end(self) -> None:
        self.buf.append(0x00)  # vaNull

    def write_object(self, obj: Any) -> None:
        """
        Cycle-free object graph walk (TSerializeWriter.WriteObject).
        Markers:
          0 (0x02 0x00): New Class Definition + Instance
          1 (0x02 0x01): Known Class Reference + Instance
          2 (0x02 0x02): Previously Serialized Object Reference
          15 (0x02 0x0F): Nil Reference
        """
        if obj is None:
            self.buf.append(0x02)
            self.buf.append(0x0F)  # Marker 15 (Nil)
            return

        obj_id = id(obj)
        if obj_id in self.obj_map:
            self.buf.append(0x02)
            self.buf.append(0x02)
            self.write_integer(self.obj_map[obj_id])
            return

        cls_name = getattr(obj, "delphi_class", obj.__class__.__name__)
        cid = self.class_map.get(cls_name)
        if cid is not None:
            self.buf.append(0x02)
            self.buf.append(0x01)
            self.write_integer(cid)
        else:
            self.buf.append(0x02)
            self.buf.append(0x00)
            self.write_string(cls_name)
            self.class_map[cls_name] = len(self.classes)
            self.classes.append(cls_name)

        assigned_id = len(self.objects)
        self.obj_map[obj_id] = assigned_id
        self.objects.append(obj)

        if isinstance(obj, Pin) and self.pin_wire_overrides is not None:
            obj.serialize_vcl(
                self,
                wire_override=self.pin_wire_overrides.get(obj_id),
                use_override=True,
            )
        else:
            obj.serialize_vcl(self)

    def get_bytes(self) -> bytes:
        return bytes(self.buf)


class _VCLFloatPoint:
    delphi_class = "TFloatPoint"

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = float(x), float(y)

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_raw(struct.pack("<ff", self.x, self.y))


class _VCLSerializeList:
    delphi_class = "TSerializeList"

    def __init__(self, items: Optional[List[Any]] = None) -> None:
        self.items = list(items or [])

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_list_begin()
        for item in self.items:
            w.write_object(item)
        w.write_list_end()


class _VCLGraphicList:
    delphi_class = "TGraphicList"

    def __init__(self, items: Optional[List[Any]] = None) -> None:
        self.inner = _VCLSerializeList(items)

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_object(self.inner)


class _VCLPolygon:
    delphi_class = "TPolygon"

    def __init__(
        self,
        pts: List[Tuple[float, float]],
        brush: int = CL_WHITE,
    ) -> None:
        self.points = _VCLSerializeList([_VCLFloatPoint(x, y) for x, y in pts])
        self.brush = brush

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_integer(0)  # Pen Color: clBlack
        w.write_integer(1)  # Pen Width: 1px
        w.write_object(self.points)
        w.write_integer(self.brush)


class _VCLGraphicText:
    delphi_class = "TGraphicText"

    def __init__(
        self,
        pts: List[Tuple[float, float]],
        text: str = "macro",
        font_size: int = 7,
    ) -> None:
        self.points = _VCLSerializeList([_VCLFloatPoint(x, y) for x, y in pts])
        self.text = text
        self.font_size = font_size

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_integer(0)  # Pen Color: clBlack
        w.write_integer(1)  # Pen Width: 1px
        w.write_object(self.points)
        w.write_integer(CL_WHITE)  # Brush White
        w.write_integer(self.font_size)  # Font Size
        w.write_integer(0)  # Font Style
        w.write_boolean(False)  # Font Underline
        w.write_integer(400)  # Font Weight
        w.write_raw(b"\x00\x00\x00\x00")  # Font Angle (0.0)
        w.write_string(self.text)
        w.write_boolean(True)
        w.write_boolean(False)


class _VCLMacro:
    delphi_class = "TMacro"

    def __init__(
        self,
        title: str,
        logic_items: List[Any],
        tag_items: List[Any],
        input_items: List[Any],
        output_items: List[Any],
        solder_items: List[Any],
        wire_items: List[Any],
    ) -> None:
        self.title = title
        box = _VCLPolygon(
            [(-20.0, -10.0), (20.0, -10.0), (20.0, 10.0), (-20.0, 10.0)]
        )
        txt = _VCLGraphicText(
            [(-13.0, -6.0), (-13.0, 6.0), (13.0, 6.0), (13.0, -6.0)],
            text=title or "macro",
        )
        self.graphic_list = _VCLSerializeList([box, txt])
        self.macro_pins = _VCLGraphicList([])
        self.logic_list = _VCLGraphicList(logic_items)
        self.tags_list = _VCLGraphicList(tag_items)
        self.inputs_list = _VCLGraphicList(input_items)
        self.outputs_list = _VCLGraphicList(output_items)
        self.solders_list = _VCLGraphicList(solder_items)
        self.wires_list = _VCLGraphicList(wire_items)

    def serialize_vcl(self, w: _DelphiVCLWriter) -> None:
        w.write_boolean(True)  # HasGraphicList
        w.write_object(self.graphic_list)
        w.write_boolean(False)  # IsSelected
        w.write_boolean(True)  # DeviceFlag
        w.write_object(self.macro_pins)
        w.write_string("")  # DocLink
        w.write_integer(0)  # Zero
        w.write_boolean(False)  # Flag1
        w.write_boolean(False)  # Flag2
        # Six Authentic Digital Works Canvas Sub-Lists
        w.write_object(self.logic_list)    # Sub-List 0: Gates, Flip-Flops, Switches, Texts
        w.write_object(self.tags_list)     # Sub-List 1: Macro Tags (TTagDevice)
        w.write_object(self.inputs_list)   # Sub-List 2: Input / Source Devices
        w.write_object(self.outputs_list)  # Sub-List 3: Output / Display Devices
        w.write_object(self.solders_list)  # Sub-List 4: Multi-Drop Solder Joints (TSolder)
        w.write_object(self.wires_list)    # Sub-List 5: Netlist Wires (TWire)
