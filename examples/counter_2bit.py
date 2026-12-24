"""Builds counter_2bit.dwm: a clocked 2-bit counter placed and wired by hand."""

from dwm_builder import CL_GREEN, DWMBuilder


def build() -> DWMBuilder:
    c = DWMBuilder("2-bit counter")
    clk = c.add_clock(100, 190, label="CLK")
    ff0 = c.add_gate("DFF", 260, 100)
    ff1 = c.add_gate("DFF", 560, 100)
    xor = c.add_gate("XOR", 440, 90)
    led0 = c.add_led(700, 220, label="Q0", color=CL_GREEN)
    led1 = c.add_led(700, 90, label="Q1", color=CL_GREEN)

    # One clock line feeds both flip-flops
    c.connect(clk.pins["out"], ff0.pins["clk"], waypoints=[(180, 190), (180, 100)])
    c.connect(clk.pins["out"], ff1.pins["clk"], waypoints=[(500, 190), (500, 100)])
    # D0 = not Q0
    c.connect(
        ff0.pins["q_bar"],
        ff0.pins["d"],
        waypoints=[(305, 110), (305, 150), (205, 150), (205, 90)],
    )
    # D1 = Q0 xor Q1
    c.connect(ff0.pins["q"], xor.pins["in2"], waypoints=[(340, 90), (340, 100)])
    c.connect(
        ff1.pins["q"],
        xor.pins["in1"],
        waypoints=[(620, 90), (620, 40), (390, 40), (390, 80)],
    )
    c.connect(xor.pins["out"], ff1.pins["d"])
    # Outputs
    c.connect(ff0.pins["q"], led0.pins["in"], waypoints=[(340, 90), (340, 220)])
    c.connect(ff1.pins["q"], led1.pins["in"])
    return c


if __name__ == "__main__":
    circuit = build()
    problems = circuit.validate()
    if problems:
        raise SystemExit("\n".join(problems))
    circuit.save("counter_2bit.dwm")
    print("Wrote counter_2bit.dwm")
