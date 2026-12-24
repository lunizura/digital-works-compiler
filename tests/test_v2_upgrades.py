"""
tests/test_v2_upgrades.py — Comprehensive Verification Suite for v0.2 Compiler Upgrades

Covers:
  1. DWMReader strict-EOF parsing of all 20 authentic Digital Works reference seeds
  2. TNotGate asymmetric geometry (-20, +30) parity with gate_not.dwm
  3. Authentic TSolder multi-drop fan-out decomposition & 6-sublist partitioning
  4. Native label serialization (HasLabel + TGraphicText) & binary round-trip
  5. Full 20+ component catalog (XNOR, 3/4-input gates, DFF, TRISTATE, CLOCK,
     SUPPLY, GROUND, SWITCH, SEVEN_SEG, NUMERIC, TextAnnotation)
  6. Electrical & geometric DRC validation
  7. Boolean equation compiler with CSE sharing & native multi-input folding
  8. Exact Quine-McCluskey truth-table minimizer (including don't-cares)
  9. Built-in combinational simulator & truth-table verification
 10. End-to-end dwm-compile CLI commands
"""

from __future__ import annotations

import itertools
from pathlib import Path
import pytest

from dwm_builder import (
    CL_GREEN,
    CL_RED,
    DWMBuilder,
    snap_to_grid,
)
from dwm_cli import main as cli_main
from dwm_reader import DWMFormatError, read_dwm, read_dwm_file
from dwm_synth import (
    compile_equations,
    compile_truth_table,
    format_truth_table,
    minimize_truth_table,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SEEDS_DIR = REPO_ROOT / "reference_seeds"
ALL_SEEDS = sorted(SEEDS_DIR.glob("*.dwm"))


class TestDWMReaderReferenceSeeds:
    """Validates exact byte-level parsing across every authentic reference seed."""

    @pytest.mark.parametrize("seed_path", ALL_SEEDS, ids=[p.name for p in ALL_SEEDS])
    def test_parse_all_20_reference_seeds_strict_eof(self, seed_path: Path) -> None:
        doc = read_dwm_file(str(seed_path), strict_eof=True)
        assert doc.byte_length == seed_path.stat().st_size
        assert doc.version in (0x14, 0x1E, 0x22)
        assert doc.object_count > 0
        assert "TMacro" in doc.classes
        assert doc.summary()

    def test_not_gate_matches_reference_seed_geometry(self) -> None:
        seed_doc = read_dwm_file(str(SEEDS_DIR / "gate_not.dwm"))
        seed_not = [c for c in seed_doc.components if c.delphi_class == "TNotGate"][0]
        assert seed_not.x is not None and seed_not.y is not None
        seed_offsets = [
            (round(p.x - seed_not.x, 2), round(p.y - seed_not.y, 2), p.direction)
            for p in seed_not.pins
        ]

        b = DWMBuilder("NotParity")
        b.add_gate("NOT", 200.0, 150.0)
        built_doc = read_dwm(b.to_bytes())
        built_not = [c for c in built_doc.components if c.delphi_class == "TNotGate"][0]
        assert built_not.x == 200.0 and built_not.y == 150.0
        built_offsets = [
            (round(p.x - built_not.x, 2), round(p.y - built_not.y, 2), p.direction)
            for p in built_not.pins
        ]

        assert built_offsets == seed_offsets == [(30.0, 0.0, 2), (-20.0, 0.0, 1)]

    def test_reader_rejects_corrupt_magic(self) -> None:
        with pytest.raises(DWMFormatError):
            read_dwm(b"\x04\x00\x00\x00\x00")


class TestSolderFanOutAndSublists:
    """Verifies authentic TSolder decomposition, 6-sublist placement, and labels."""

    @pytest.mark.parametrize("fanout", [2, 3, 5, 12])
    def test_multidrop_fanout_emits_valid_tsolder_tree(self, fanout: int) -> None:
        b = DWMBuilder(f"Fanout_{fanout}")
        src = b.add_input(60.0, 100.0, label="SRC")
        leds = [b.add_led(240.0, 60.0 + i * 30.0, label=f"L{i}") for i in range(fanout)]
        for led in leds:
            b.connect(src.pins["out"], led.pins["in"])

        raw = b.to_bytes()
        doc = read_dwm(raw, strict_eof=True)

        assert len(doc.solders) == fanout - 1
        # Total wires in a binary 3-way solder tree with k leaves is 2k - 1
        assert len(doc.wires) == 2 * fanout - 1
        for s in doc.solders:
            assert s.x % 5.0 == 0.0 and s.y % 5.0 == 0.0
            assert len(s.wire_ids) == 3
            assert all(wid is not None for wid in s.wire_ids)

        # Round-trip back into DWMBuilder and simulate!
        reloaded = DWMBuilder.from_bytes(raw)
        assert reloaded.simulate({"SRC": 0}) == {f"L{i}": 0 for i in range(fanout)}
        assert reloaded.simulate({"SRC": 1}) == {f"L{i}": 1 for i in range(fanout)}

    def test_canonical_six_sublist_partitioning_and_labels(self) -> None:
        b = DWMBuilder("SublistCheck")
        a = b.add_input(80.0, 100.0, label="A")
        clk = b.add_clock(80.0, 160.0, label="CLK", frequency=100)
        g = b.add_gate("AND", 220.0, 120.0, label="U1")
        led = b.add_led(360.0, 120.0, label="OUT", color=CL_GREEN)
        b.add_text(100.0, 40.0, "Header Note")
        b.connect(a.pins["out"], g.pins["in1"])
        b.connect(clk.pins["out"], g.pins["in2"])
        b.connect(g.pins["out"], led.pins["in"])

        doc = read_dwm(b.to_bytes(), strict_eof=True)
        by_cls = {c.delphi_class: c for c in doc.components}

        assert by_cls["T2AndGate"].sublist_index == 0
        assert by_cls["TInteractiveInput"].sublist_index == 2
        assert by_cls["TClockDevice"].sublist_index == 2
        assert by_cls["TLEDDevice"].sublist_index == 3

        assert by_cls["TInteractiveInput"].label == "A"
        assert by_cls["TClockDevice"].label == "CLK"
        assert by_cls["TLEDDevice"].label == "OUT"
        assert by_cls["TLEDDevice"].properties["led_color"] == CL_GREEN

        text_strings = [t.text for t in doc.texts]
        assert "U1" in text_strings
        assert "Header Note" in text_strings

    def test_expanded_component_catalog_serialization(self) -> None:
        b = DWMBuilder("AllComponents")
        b.add_input(80.0, 80.0, label="IN1", switch_state=True, push_button=True)
        b.add_clock(80.0, 140.0, label="CLK", frequency=500, sequence="01")
        b.add_supply(80.0, 200.0, label="VCC")
        b.add_ground(80.0, 260.0, label="GND")
        b.add_switch(80.0, 320.0, label="SW1", closed=True)
        b.add_gate("XNOR", 220.0, 80.0)
        b.add_gate("AND", 220.0, 140.0, inputs=3)
        b.add_gate("OR", 220.0, 200.0, inputs=4)
        b.add_gate("NAND4", 220.0, 260.0)
        b.add_gate("NOR3", 220.0, 320.0)
        b.add_gate("DFF", 360.0, 120.0)
        b.add_gate("TRISTATE", 360.0, 220.0)
        b.add_led(500.0, 80.0, label="L1", color=CL_RED)
        b.add_seven_segment(500.0, 180.0, label="SEG")
        b.add_numeric_display(500.0, 300.0, label="HEX")

        doc = read_dwm(b.to_bytes(), strict_eof=True)
        for cls_name in [
            "TInteractiveInput",
            "TClockDevice",
            "TSupply",
            "TGround",
            "TInteractiveSwitch",
            "T2XnorGate",
            "T3AndGate",
            "T4OrGate",
            "T4NandGate",
            "T3NorGate",
            "TDFlipFlop",
            "TTriState",
            "TLEDDevice",
            "TLEDSegmentDevice",
            "TNumericDevice",
        ]:
            assert cls_name in doc.classes

        seg = [c for c in doc.components if c.delphi_class == "TLEDSegmentDevice"][0]
        assert len(seg.pins) == 7
        assert all(p.box_size == (4.0, 4.0) for p in seg.pins)


class TestDRCValidation:
    """Verifies Design Rule Checks catch real electrical and geometric errors."""

    def test_drc_detects_short_circuit_and_contention_and_floating(self) -> None:
        b = DWMBuilder("BadCircuit")
        a = b.add_input(50.0, 100.0, label="A")
        c = b.add_input(50.0, 150.0, label="B")
        g = b.add_gate("AND", 180.0, 125.0)
        b.connect(a.pins["out"], c.pins["out"])  # output-to-output short
        b.connect(a.pins["out"], g.pins["in1"])
        b.connect(c.pins["out"], g.pins["in1"])  # dual driver on in1, in2 floating

        issues = b.validate()
        joined = "\n".join(issues)
        assert "short circuit" in joined
        assert "Multi-driver contention" in joined
        assert "Floating input pin" in joined

    def test_z_route_snaps_midpoint_to_5px_grid(self) -> None:
        b = DWMBuilder("GridSnap")
        a = b.add_input(50.0, 100.0)
        led = b.add_led(105.0, 160.0)
        w = b.connect(a.pins["out"], led.pins["in"])
        for px, py in w.points:
            assert px == snap_to_grid(px)
            assert py == snap_to_grid(py)
        assert b.validate() == []


class TestSynthesizerAndSimulator:
    """Verifies Boolean synthesis, Quine-McCluskey minimization, and simulation."""

    def test_compile_full_adder_equations_with_cse_and_roundtrip(self) -> None:
        circuit = compile_equations(
            """
            # Full Adder using shared (A ^ B) subexpression
            SUM  = A ^ B ^ CIN
            COUT = (A & B) | (CIN & (A ^ B))
            """,
            title="Full Adder",
        )
        assert circuit.validate() == []

        # CSE should share (A ^ B), yielding 2 XOR, 2 AND, 1 OR = 5 gates
        gate_count = sum(
            1 for c in circuit.components if c.comp_type not in ("INPUT", "LED")
        )
        assert gate_count == 5

        in_names, out_names, rows = circuit.truth_table()
        assert in_names == ["A", "B", "CIN"]
        assert out_names == ["SUM", "COUT"]
        assert len(rows) == 8
        for r in rows:
            total = r["A"] + r["B"] + r["CIN"]
            assert r["SUM"] == (total & 1)
            assert r["COUT"] == ((total >> 1) & 1)

        # Binary round-trip through DWMReader -> DWMBuilder must preserve exact logic!
        raw = circuit.to_bytes()
        doc = read_dwm(raw, strict_eof=True)
        assert len(doc.solders) >= 3  # A, B, CIN, and XOR1 all fan out

        reloaded = DWMBuilder.from_bytes(raw)
        _, _, rt_rows = reloaded.truth_table()
        assert rt_rows == rows

    def test_postfix_prime_and_intermediate_wires(self) -> None:
        circuit = DWMBuilder.from_equations(
            """
            _sel_n = S'
            Y = (D0 & _sel_n) | (D1 & S)
            """,
            title="2x1 MUX",
        )
        assert circuit.validate() == []
        _, out_names, rows = circuit.truth_table()
        assert out_names == ["Y"]
        for r in rows:
            expected = r["D1"] if r["S"] else r["D0"]
            assert r["Y"] == expected

    def test_quine_mccluskey_minimizer_with_dont_cares(self) -> None:
        # 3-var majority function + don't-care minimization check
        expr_xor = minimize_truth_table(["A", "B"], [0, 1, 1, 0])
        assert "~A" in expr_xor and "~B" in expr_xor

        # 4-var function with don't-cares: F(A,B,C,D) = A when B=X,C=X,D=X
        bits = [0, 0, 0, 0, 0, None, 0, None, 1, 1, None, 1, 1, 1, 1, None]
        assert minimize_truth_table(["A", "B", "C", "D"], bits) == "A"

        # Synthesize full 3-input majority + parity circuit from truth table
        maj_bits = [0, 0, 0, 1, 0, 1, 1, 1]
        odd_bits = [0, 1, 1, 0, 1, 0, 0, 1]
        circuit = compile_truth_table(
            ["A", "B", "C"],
            {"MAJ": maj_bits, "ODD": odd_bits},
            title="MajAndParity",
        )
        assert circuit.validate() == []
        _, _, rows = circuit.truth_table()
        for idx, r in enumerate(rows):
            assert r["MAJ"] == maj_bits[idx]
            assert r["ODD"] == odd_bits[idx]

    def test_format_truth_table_output(self) -> None:
        circuit = DWMBuilder.from_equations("Y = A ~^ B", title="XNOR")
        table = format_truth_table(circuit)
        assert "| A | B || Y |" in table
        assert "| 0 | 0 || 1 |" in table
        assert "| 0 | 1 || 0 |" in table
        assert "| 1 | 1 || 1 |" in table


class TestCLI:
    """Verifies end-to-end dwm-compile CLI subcommands."""

    def test_cli_expr_inspect_simulate_validate(self, tmp_path: Path, capsys) -> None:
        out_file = tmp_path / "half_adder.dwm"
        rc = cli_main(
            [
                "expr",
                "SUM = A ^ B; CARRY = A & B",
                "-o",
                str(out_file),
                "-t",
                "Half Adder",
                "--preview",
                "--truth-table",
            ]
        )
        assert rc == 0
        assert out_file.exists()
        out = capsys.readouterr().out
        assert "Half Adder" in out
        assert "| A | B || SUM | CARRY |" in out

        assert cli_main(["inspect", str(out_file), "-v"]) == 0
        insp_out = capsys.readouterr().out
        assert "Solders    : 2" in insp_out

        assert cli_main(["simulate", str(out_file)]) == 0
        sim_out = capsys.readouterr().out
        assert "| 1 | 1 ||   0 |     1 |" in sim_out

        assert cli_main(["validate", str(out_file)]) == 0
        val_out = capsys.readouterr().out
        assert "DRC: PASS" in val_out


class TestSevenSegmentFormat:
    """TLEDSegmentDevice carries one Boolean after LEDColor (exe VA 0x45fecc)."""

    @pytest.mark.parametrize("flag", [False, True])
    def test_trailing_boolean_is_written_and_round_trips(self, flag: bool) -> None:
        b = DWMBuilder("Seg")
        seg = b.add_seven_segment(100.0, 100.0, color=CL_GREEN)
        seg.properties["segment_flag"] = flag
        raw = b.to_bytes()

        # HasLabel, HistoryEnabled, vaInt32 clGreen, then the extra Boolean
        tail = b"\x08\x08\x04\x00\xff\x00\x00" + (b"\x09" if flag else b"\x08")
        assert raw.count(tail) == 1

        comp = read_dwm(raw, strict_eof=True).components[0]
        assert comp.properties["segment_flag"] is flag
        assert DWMBuilder.from_bytes(raw).to_bytes() == raw


class TestLossyLoad:
    """Parts that cannot be loaded must never disappear silently."""

    SEED = SEEDS_DIR / "circuit_half_adder.dwm"  # contains 4 TTagDevice parts

    def test_losses_are_reported_and_block_save_and_simulate(self, tmp_path: Path) -> None:
        with pytest.warns(UserWarning, match="loaded incompletely"):
            b = DWMBuilder.load(str(self.SEED))
        assert len([m for m in b.load_losses if "TTagDevice" in m]) == 4
        assert any("TTagDevice" in m for m in b.validate())

        out = tmp_path / "out.dwm"
        with pytest.raises(ValueError, match="allow_lossy"):
            b.save(str(out))
        assert not out.exists()
        with pytest.raises(ValueError, match="incompletely loaded"):
            b.truth_table()

        b.save(str(out), allow_lossy=True)
        read_dwm(out.read_bytes(), strict_eof=True)

    def test_net_with_two_outputs_is_reported(self) -> None:
        b = DWMBuilder("Short")
        a1, a2 = b.add_input(60.0, 60.0), b.add_input(60.0, 140.0)
        led = b.add_led(240.0, 100.0)
        for dst in (led, b.add_led(240.0, 180.0)):
            b.connect(a1.pins["out"], dst.pins["in"])
        b.connect(a1.pins["out"], a2.pins["out"])
        with pytest.warns(UserWarning):
            reloaded = DWMBuilder.from_bytes(b.to_bytes())
        assert any("2 drivers" in m for m in reloaded.load_losses)

    def test_tristate_bus_round_trips_but_is_not_simulated(self) -> None:
        b = DWMBuilder("Bus")
        t1, t2 = (b.add_gate("TRISTATE", 100.0, y) for y in (60.0, 140.0))
        led = b.add_led(240.0, 100.0)
        b.connect(t1.pins["out"], t2.pins["out"], waypoints=[(180.0, 60.0), (180.0, 140.0)])
        b.connect(t1.pins["out"], led.pins["in"], waypoints=[(180.0, 60.0), (180.0, 100.0)])
        reloaded = DWMBuilder.from_bytes(b.to_bytes())
        assert reloaded.load_losses == [] and len(reloaded.wires) == 2
        with pytest.raises(ValueError, match="bus shared"):
            reloaded.simulate({})

    def test_complete_load_has_no_losses(self) -> None:
        b = DWMBuilder.load(str(SEEDS_DIR / "circuit_xor_equality.dwm"))
        assert b.load_losses == []
        b.to_bytes()

    def test_cli_reports_losses(self, capsys) -> None:
        assert cli_main(["validate", str(self.SEED)]) == 1
        assert "TTagDevice" in capsys.readouterr().out
        assert cli_main(["simulate", str(self.SEED)]) == 1
        assert "Cannot simulate" in capsys.readouterr().err


class TestEquationOrder:
    """Equations describe wiring, so the order they are written in must not matter."""

    def test_use_before_definition(self) -> None:
        eqs = ["Y = T & A", "T = _u | C", "_u = B"]
        for perm in itertools.permutations(eqs):
            names, outs, rows = DWMBuilder.from_equations(list(perm)).truth_table()
            assert sorted(names) == ["A", "B", "C"]
            assert sorted(outs) == ["T", "Y"]
            for r in rows:
                assert r["T"] == r["B"] | r["C"]
                assert r["Y"] == r["T"] & r["A"]

    @pytest.mark.parametrize("eqs", ["Y = Y & A", "P = Q & A; Q = P | B"])
    def test_circular_definition_is_rejected(self, eqs: str) -> None:
        with pytest.raises(ValueError, match="Circular definition"):
            DWMBuilder.from_equations(eqs)

    def test_duplicate_definition_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="more than once"):
            DWMBuilder.from_equations("Y = A; Y = B")

    def test_output_sharing_a_declared_input_name(self) -> None:
        c = compile_truth_table(["A", "B"], {"A": [1, 1, 0, 0], "Z": [0, 0, 1, 1]})
        assert c.simulate({"A": 1, "B": 0}) == {"A": 0, "Z": 1}


def test_dff_reset_and_set_pins_match_digital_works_parts() -> None:
    """Digital Works' own 74HC175 and 4-bit register wire reset to the dx=-20 pin."""
    dff = DWMBuilder().add_gate("DFF", 100.0, 100.0)
    assert (dff.pins["reset"].x, dff.pins["reset"].y) == (80.0, 120.0)
    assert (dff.pins["set"].x, dff.pins["set"].y) == (90.0, 120.0)
