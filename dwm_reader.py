"""
dwm_reader.py — Borland Delphi VCL Binary Reader for Digital Works (.dwm) Files

Parses authentic Digital Works 2.0 (0x14), 3.0 (0x1E), and 3.04/3.4 (0x22)
binary circuit files into structured Python objects with full object-graph
pointer resolution and zero external dependencies.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "DWMFormatError",
    "DWMReader",
    "DWMDocument",
    "ParsedPin",
    "ParsedComponent",
    "ParsedWire",
    "ParsedSolder",
    "ParsedText",
    "read_dwm",
    "read_dwm_file",
]

SIGNATURE_LOW_WORD = 0xC4DD

# Classes that inherit directly from TDevice with no subclass-specific trailing fields
_PLAIN_DEVICE_CLASSES = frozenset(
    {
        "TNotGate",
        "T2AndGate",
        "T3AndGate",
        "T4AndGate",
        "T2NandGate",
        "T3NandGate",
        "T4NandGate",
        "T2OrGate",
        "T3OrGate",
        "T4OrGate",
        "T2NorGate",
        "T3NorGate",
        "T4NorGate",
        "T2XorGate",
        "T2XnorGate",
        "TTriState",
        "TDFlipFlop",
        "TJKFlipFlop",
        "TRSFlipFlop",
        "TTFlipFlop",
    }
)


class DWMFormatError(ValueError):
    """Raised when a .dwm binary stream is malformed or unsupported."""


@dataclass
class ParsedPin:
    obj_id: int
    delphi_class: str
    x: float
    y: float
    direction: int  # 0=macro, 1=input, 2=output, 3=bidirectional
    wire_id: Optional[int]
    box_size: Tuple[float, float] = (8.0, 8.0)


@dataclass
class ParsedComponent:
    obj_id: int
    delphi_class: str
    sublist_index: int
    x: Optional[float]
    y: Optional[float]
    label: str = ""
    pins: List[ParsedPin] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedWire:
    obj_id: int
    points: List[Tuple[float, float]]
    start_ref_id: Optional[int]
    start_ref_class: Optional[str]
    end_ref_id: Optional[int]
    end_ref_class: Optional[str]
    state: int = 0


@dataclass
class ParsedSolder:
    obj_id: int
    x: float
    y: float
    wire_ids: List[Optional[int]] = field(default_factory=list)


@dataclass
class ParsedText:
    obj_id: int
    text: str
    points: List[Tuple[float, float]]
    font_size: int = 7


def _term_safe(s: str) -> str:
    """Strip terminal control/escape chars from file-derived text."""
    return "".join(c if (0x20 <= ord(c) != 0x7F) or c in "\n\t" else "?" for c in (s or ""))


@dataclass
class DWMDocument:
    """High-level decoded representation of a Digital Works (.dwm) document."""

    version: int
    title: str
    doc_link: str
    revision: str
    preamble: Dict[int, Any]
    classes: List[str]
    components: List[ParsedComponent]
    wires: List[ParsedWire]
    solders: List[ParsedSolder]
    texts: List[ParsedText]
    object_count: int
    byte_length: int
    raw_root: Dict[str, Any] = field(repr=False)
    raw_objects: List[Dict[str, Any]] = field(repr=False)

    def summary(self) -> str:
        """Returns a human-readable diagnostic summary of the parsed circuit."""
        comp_counts: Dict[str, int] = {}
        for c in self.components:
            comp_counts[c.delphi_class] = comp_counts.get(c.delphi_class, 0) + 1
        lines = [
            f"DWM Document (v0x{self.version:02X}, {self.byte_length} bytes)",
            f"  Title      : {_term_safe(self.title) or '(untitled)'}",
            f"  Objects    : {self.object_count} ({len(self.classes)} classes)",
            f"  Components : {len(self.components)}",
            f"  Wires      : {len(self.wires)}",
            f"  Solders    : {len(self.solders)}",
            f"  Text Notes : {len(self.texts)}",
        ]
        if comp_counts:
            breakdown = ", ".join(
                f"{cls}={cnt}" for cls, cnt in sorted(comp_counts.items())
            )
            lines.append(f"  Breakdown  : {breakdown}")
        return "\n".join(lines)


class DWMReader:
    """
    Exact Borland Delphi VCL TSerializeReader for Digital Works .dwm files.

    Tracks the dynamic `Classes` and `Objects` registries identically to
    DigitalWorks.exe and validates stream boundaries through EOF.
    """

    def __init__(self, data: bytes) -> None:
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError(f"Expected bytes-like object, got {type(data).__name__}")
        self.data = bytes(data)
        self.pos = 0
        self.version = 0
        self.classes: List[str] = []
        self.objects: List[Dict[str, Any]] = []

    def _read_raw(self, n: int) -> bytes:
        end = self.pos + n
        if end > len(self.data):
            raise DWMFormatError(
                f"Unexpected EOF at 0x{self.pos:x}: needed {n} bytes, "
                f"only {len(self.data) - self.pos} left"
            )
        chunk = self.data[self.pos : end]
        self.pos = end
        return chunk

    def _read_byte(self) -> int:
        if self.pos >= len(self.data):
            raise DWMFormatError(f"Unexpected EOF at 0x{self.pos:x}")
        val = self.data[self.pos]
        self.pos += 1
        return val

    def _peek_byte(self) -> int:
        if self.pos >= len(self.data):
            raise DWMFormatError(f"Unexpected EOF at 0x{self.pos:x}")
        return self.data[self.pos]

    def _read_float(self) -> float:
        return struct.unpack("<f", self._read_raw(4))[0]

    def _read_integer(self) -> int:
        tok = self._read_byte()
        if tok == 0x02:
            return struct.unpack("<b", self._read_raw(1))[0]
        if tok == 0x03:
            return struct.unpack("<h", self._read_raw(2))[0]
        if tok == 0x04:
            return struct.unpack("<i", self._read_raw(4))[0]
        if tok == 0x13:
            return struct.unpack("<q", self._read_raw(8))[0]
        raise DWMFormatError(
            f"Expected VCL integer token at 0x{self.pos - 1:x}, got 0x{tok:02x}"
        )

    def _read_boolean(self) -> bool:
        tok = self._read_byte()
        if tok == 0x08:
            return False
        if tok == 0x09:
            return True
        raise DWMFormatError(
            f"Expected VCL boolean token at 0x{self.pos - 1:x}, got 0x{tok:02x}"
        )

    def _read_string(self) -> str:
        tok = self._read_byte()
        if tok == 0x06:
            ln = self._read_byte()
            raw = self._read_raw(ln)
        elif tok == 0x0C:
            ln = struct.unpack("<I", self._read_raw(4))[0]
            raw = self._read_raw(ln)
        else:
            raise DWMFormatError(
                f"Expected VCL string token at 0x{self.pos - 1:x}, got 0x{tok:02x}"
            )
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1252", errors="replace")

    def _read_list_begin(self) -> None:
        tok = self._read_byte()
        if tok != 0x01:
            raise DWMFormatError(
                f"Expected vaList (0x01) at 0x{self.pos - 1:x}, got 0x{tok:02x}"
            )

    def _read_object_list(self) -> List[Any]:
        self._read_list_begin()
        items: List[Any] = []
        while self._peek_byte() != 0x00:
            items.append(self._read_object())
        self._read_byte()  # consume vaNull
        return items

    def _read_object(self) -> Optional[Dict[str, Any]]:
        self._depth = getattr(self, '_depth', 0) + 1
        try:
            if self._depth > 200 or len(self.objects) > 1_000_000:
                raise DWMFormatError('Object nesting/count cap exceeded (hostile .dwm?)')
            return self._read_object_inner()
        finally:
            self._depth -= 1

    def _read_object_inner(self) -> Optional[Dict[str, Any]]:
        marker = self._read_integer()
        if marker == 15:
            return None
        if marker == 2:
            oid = self._read_integer()
            if oid < 0 or oid >= len(self.objects):
                raise DWMFormatError(
                    f"Invalid ObjectID reference {oid} (registry size {len(self.objects)})"
                )
            return {"$ref": oid, "$class": self.objects[oid]["$class"]}
        if marker == 0:
            cls_name = self._read_string()
            self.classes.append(cls_name)
        elif marker == 1:
            cid = self._read_integer()
            if cid < 0 or cid >= len(self.classes):
                raise DWMFormatError(
                    f"Invalid ClassID reference {cid} (registry size {len(self.classes)})"
                )
            cls_name = self.classes[cid]
        else:
            raise DWMFormatError(
                f"Unknown TSerializeWriter marker {marker} at 0x{self.pos:x}"
            )

        oid = len(self.objects)
        obj: Dict[str, Any] = {"$id": oid, "$class": cls_name}
        self.objects.append(obj)
        self._read_body(cls_name, obj)
        return obj

    def _read_device_base(self, obj: Dict[str, Any]) -> None:
        obj["has_graphic_list"] = self._read_boolean()
        if obj["has_graphic_list"]:
            obj["graphic_list"] = self._read_object()
        obj["is_selected"] = self._read_boolean()
        obj["device_flag"] = self._read_boolean()
        obj["pins"] = self._read_object()
        if not obj["has_graphic_list"]:
            obj["x"] = self._read_float()
            obj["y"] = self._read_float()

    def _read_text_device(self, obj: Dict[str, Any]) -> None:
        self._read_device_base(obj)
        obj["has_label"] = self._read_boolean()
        if obj["has_label"]:
            obj["label_align"] = self._read_integer()
            obj["label_obj"] = self._read_object()

    def _read_body(self, cls: str, obj: Dict[str, Any]) -> None:
        if cls == "TFloatPoint":
            obj["x"] = self._read_float()
            obj["y"] = self._read_float()
        elif cls == "TSerializeList":
            obj["items"] = self._read_object_list()
        elif cls == "TGraphicList":
            obj["inner"] = self._read_object()
        elif cls == "TPolygon":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
            obj["brush"] = self._read_integer()
        elif cls == "TPolyline":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
        elif cls == "TGraphicText":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
            obj["brush"] = self._read_integer()
            obj["font_size"] = self._read_integer()
            obj["font_style"] = self._read_integer()
            obj["font_underline"] = self._read_boolean()
            obj["font_weight"] = self._read_integer()
            obj["font_angle"] = self._read_float()
            obj["text"] = self._read_string()
            obj["flag_a"] = self._read_boolean()
            obj["flag_b"] = self._read_boolean()
            if obj["flag_b"]:
                obj["sub_obj"] = self._read_object()
        elif cls == "TPin":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
            obj["brush"] = self._read_integer()
            obj["dir"] = self._read_integer()
            obj["wire"] = self._read_object()
        elif cls == "TMacroPin":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
            obj["brush"] = self._read_integer()
            obj["dir"] = self._read_integer()
            obj["wire"] = self._read_object()
            obj["ext_pin"] = self._read_object()
        elif cls == "TWire":
            obj["pen_color"] = self._read_integer()
            obj["pen_width"] = self._read_integer()
            obj["points"] = self._read_object()
            obj["state"] = self._read_integer()
            obj["start_pin"] = self._read_object()
            obj["end_pin"] = self._read_object()
        elif cls == "TSolder":
            obj["x"] = self._read_float()
            obj["y"] = self._read_float()
            obj["wire1"] = self._read_object()
            obj["wire2"] = self._read_object()
            obj["wire3"] = self._read_object()
        elif cls == "TMacro":
            self._read_device_base(obj)
            obj["doc_link"] = self._read_string()
            obj["zero"] = self._read_integer()
            obj["tflag1"] = self._read_boolean()
            obj["tflag2"] = self._read_boolean()
            obj["sublists"] = [self._read_object() for _ in range(6)]
        elif cls == "TTagDevice":
            self._read_device_base(obj)
            obj["tag_mode"] = self._read_integer()
            obj["tag_align"] = self._read_integer()
            obj["tag_macro_pin"] = self._read_object()
        elif cls in _PLAIN_DEVICE_CLASSES:
            self._read_device_base(obj)
        elif cls in ("TSupply", "TGround"):
            self._read_text_device(obj)
            obj["history_enabled"] = self._read_boolean()
        elif cls == "TInteractiveInput":
            self._read_text_device(obj)
            obj["history_enabled"] = self._read_boolean()
            obj["switch_state"] = self._read_boolean()
            obj["input_mode"] = self._read_integer()
        elif cls == "TInteractiveSwitch":
            self._read_text_device(obj)
            obj["switch_mode"] = self._read_integer()
            obj["switch_state"] = self._read_boolean()
        elif cls in ("TLEDDevice", "TLEDSegmentDevice"):
            self._read_text_device(obj)
            obj["history_enabled"] = self._read_boolean()
            obj["led_color"] = self._read_integer()
            # TLEDSegmentDevice.Read (VA 0x45fee8) reads one more Boolean for v0x1E / v0x22
            if cls == "TLEDSegmentDevice" and self.version in (0x1E, 0x22):
                obj["segment_flag"] = self._read_boolean()
        elif cls == "TClockDevice":
            self._read_text_device(obj)
            obj["history_enabled"] = self._read_boolean()
            obj["sequence"] = self._read_string()
            obj["frequency"] = self._read_integer()
        elif cls == "TNumericDevice":
            self._read_text_device(obj)
            obj["history_enabled"] = self._read_boolean()
            obj["led_color"] = self._read_integer()
            obj["bit_width"] = self._read_integer()
            obj["font_size"] = self._read_integer()
            obj["display_mode"] = self._read_integer()
            obj["bg_color"] = self._read_integer()
            obj["signed_mode"] = self._read_boolean()
        else:
            raise DWMFormatError(
                f"Unsupported Digital Works class {cls!r} at 0x{self.pos:x}"
            )

    def _resolve(self, node: Any) -> Any:
        if isinstance(node, dict) and "$ref" in node:
            return self.objects[node["$ref"]]
        return node

    def _extract_points(self, pts_list_node: Any) -> List[Tuple[float, float]]:
        pts_list = self._resolve(pts_list_node)
        if not pts_list:
            return []
        out: List[Tuple[float, float]] = []
        for item in pts_list.get("items", []):
            pt = self._resolve(item)
            if pt:
                out.append((float(pt["x"]), float(pt["y"])))
        return out

    def _extract_pin(self, pin_node: Any) -> Optional[ParsedPin]:
        pin = self._resolve(pin_node)
        if not pin:
            return None
        pts = self._extract_points(pin.get("points"))
        if pts:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            cx = (min(xs) + max(xs)) / 2.0
            cy = (min(ys) + max(ys)) / 2.0
            box = (max(xs) - min(xs), max(ys) - min(ys))
        else:
            cx, cy, box = 0.0, 0.0, (0.0, 0.0)
        wire_node = pin.get("wire")
        wire_id = None
        if isinstance(wire_node, dict):
            wire_id = wire_node.get("$ref", wire_node.get("$id"))
        return ParsedPin(
            obj_id=pin["$id"],
            delphi_class=pin["$class"],
            x=cx,
            y=cy,
            direction=int(pin.get("dir", 0)),
            wire_id=wire_id,
            box_size=box,
        )

    def _extract_sublist_items(self, sublist_node: Any) -> List[Dict[str, Any]]:
        sl = self._resolve(sublist_node)
        if not sl:
            return []
        inner = self._resolve(sl.get("inner"))
        if not inner:
            return []
        return [self._resolve(item) for item in inner.get("items", []) if item is not None]

    def parse(self, strict_eof: bool = True) -> DWMDocument:
        """Parses the complete binary stream into a DWMDocument."""
        self.pos = 0
        self.classes = []
        self.objects = []

        header = self._read_integer()
        low_word = header & 0xFFFF
        version = (header >> 16) & 0xFF
        self.version = version
        if low_word != SIGNATURE_LOW_WORD:
            raise DWMFormatError(
                f"Invalid Digital Works magic constant: 0x{low_word:04x} (expected 0x{SIGNATURE_LOW_WORD:04x})"
            )

        preamble: Dict[int, Any] = {}
        title = ""
        doc_link = ""
        revision = "0"

        if version == 0x22:
            self._read_list_begin()
            while self._peek_byte() != 0x00:
                ptype = self._read_integer()
                tag = self._read_integer()
                if ptype == 1:
                    val: Any = self._read_string()
                elif ptype == 2:
                    val = self._read_integer()
                elif ptype == 3:
                    val = self._read_boolean()
                else:
                    raise DWMFormatError(f"Unknown preamble property type {ptype}")
                preamble[tag] = val
            self._read_byte()  # vaNull
            title = str(preamble.get(0x64, ""))
            doc_link = str(preamble.get(0x65, ""))
            revision = str(preamble.get(0x66, "0"))
        elif version == 0x1E:
            _flag = self._read_boolean()
            title = self._read_string()
            doc_link = self._read_string()
            _zero = self._read_integer()
        elif version == 0x14:
            pass
        else:
            raise DWMFormatError(f"Unsupported Digital Works version: 0x{version:02x}")

        root = self._read_object()
        if not root or root.get("$class") != "TMacro":
            raise DWMFormatError("Root object must be TMacro")

        if strict_eof and self.pos != len(self.data):
            raise DWMFormatError(
                f"Trailing bytes after root TMacro: parsed {self.pos}/{len(self.data)} bytes"
            )

        components: List[ParsedComponent] = []
        wires: List[ParsedWire] = []
        solders: List[ParsedSolder] = []
        texts: List[ParsedText] = []

        sublists = root.get("sublists", [])
        for idx, sl_node in enumerate(sublists):
            for item in self._extract_sublist_items(sl_node):
                cls = item["$class"]
                if cls == "TGraphicText":
                    texts.append(
                        ParsedText(
                            obj_id=item["$id"],
                            text=str(item.get("text", "")),
                            points=self._extract_points(item.get("points")),
                            font_size=int(item.get("font_size", 7)),
                        )
                    )
                elif cls == "TWire":
                    sp = item.get("start_pin")
                    ep = item.get("end_pin")
                    wires.append(
                        ParsedWire(
                            obj_id=item["$id"],
                            points=self._extract_points(item.get("points")),
                            start_ref_id=(
                                sp.get("$ref", sp.get("$id"))
                                if isinstance(sp, dict)
                                else None
                            ),
                            start_ref_class=(
                                sp.get("$class") if isinstance(sp, dict) else None
                            ),
                            end_ref_id=(
                                ep.get("$ref", ep.get("$id"))
                                if isinstance(ep, dict)
                                else None
                            ),
                            end_ref_class=(
                                ep.get("$class") if isinstance(ep, dict) else None
                            ),
                            state=int(item.get("state", 0)),
                        )
                    )
                elif cls == "TSolder":
                    wids: List[Optional[int]] = []
                    for wk in ("wire1", "wire2", "wire3"):
                        wn = item.get(wk)
                        wids.append(
                            wn.get("$ref", wn.get("$id"))
                            if isinstance(wn, dict)
                            else None
                        )
                    solders.append(
                        ParsedSolder(
                            obj_id=item["$id"],
                            x=float(item["x"]),
                            y=float(item["y"]),
                            wire_ids=wids,
                        )
                    )
                else:
                    pins: List[ParsedPin] = []
                    pins_container = self._resolve(item.get("pins"))
                    if pins_container:
                        inner = self._resolve(pins_container.get("inner"))
                        if inner:
                            for pnode in inner.get("items", []):
                                epin = self._extract_pin(pnode)
                                if epin:
                                    pins.append(epin)
                    label = ""
                    if item.get("has_label") and item.get("label_obj"):
                        lobj = self._resolve(item["label_obj"])
                        if lobj:
                            label = str(lobj.get("text", ""))
                    props = {
                        k: v
                        for k, v in item.items()
                        if k
                        not in (
                            "$id",
                            "$class",
                            "pins",
                            "graphic_list",
                            "label_obj",
                            "sublists",
                            "x",
                            "y",
                        )
                    }
                    components.append(
                        ParsedComponent(
                            obj_id=item["$id"],
                            delphi_class=cls,
                            sublist_index=idx,
                            x=item.get("x"),
                            y=item.get("y"),
                            label=label,
                            pins=pins,
                            properties=props,
                        )
                    )

        return DWMDocument(
            version=version,
            title=title,
            doc_link=doc_link,
            revision=revision,
            preamble=preamble,
            classes=list(self.classes),
            components=components,
            wires=wires,
            solders=solders,
            texts=texts,
            object_count=len(self.objects),
            byte_length=len(self.data),
            raw_root=root,
            raw_objects=self.objects,
        )


def read_dwm(data: bytes, strict_eof: bool = True) -> DWMDocument:
    """Convenience helper to parse raw .dwm bytes into a DWMDocument."""
    return DWMReader(data).parse(strict_eof=strict_eof)


def read_dwm_file(file_path: str, strict_eof: bool = True) -> DWMDocument:
    """Convenience helper to read and parse a .dwm file from disk."""
    import os
    if os.path.getsize(file_path) > 64 * 1024 * 1024:
        raise DWMFormatError("File exceeds 64 MiB cap")
    with open(file_path, "rb") as f:
        return read_dwm(f.read(), strict_eof=strict_eof)
