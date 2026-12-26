# How to make a 3-way traffic light with 4 D flip-flops in Digital Works

[Versi Bahasa Indonesia](tutorial-lampu-lalu-lintas.md)

This circuit controls a three-way junction. One road at a time gets green for
three clock ticks, then yellow for one, while the other two stay red.

The finished circuit is [`examples/traffic_light_3way.dwm`](../examples/traffic_light_3way.dwm).
Download it, open it in Digital Works 3.04, and press Run.

## 1. Count the states

Three roads times four ticks is 12 states, so we need a counter from 0 to 11.
That takes 4 flip-flops, `Q3 Q2 Q1 Q0`:

- `Q3 Q2` selects the road: `00` road 1, `01` road 2, `10` road 3.
- `Q1 Q0` is the timer: `00`, `01`, `10` green, `11` yellow.

| State | Q3 Q2 Q1 Q0 | Road 1 | Road 2 | Road 3 |
| --- | --- | --- | --- | --- |
| 0-2 | 00 00 to 00 10 | green | red | red |
| 3 | 00 11 | yellow | red | red |
| 4-6 | 01 00 to 01 10 | red | green | red |
| 7 | 01 11 | red | yellow | red |
| 8-10 | 10 00 to 10 10 | red | red | green |
| 11 | 10 11 | red | red | yellow |

## 2. Next-state logic

With `Y = Q1 & Q0` (last tick) and `G = ~Y`:

```text
D0 = ~Q0
D1 = Q1 ^ Q0
D2 = ~Q3 & (Q2 ^ Y)
D3 = (Q3 & G) | (Q2 & Y)
```

## 3. Lamp logic

```text
R1 = ~(Q3 | Q2)
road 1:  red = Q3 | Q2   yellow = R1 & Y   green = R1 & G
road 2:  red = ~Q2       yellow = Q2 & Y   green = Q2 & G
road 3:  red = ~Q3       yellow = Q3 & Y   green = Q3 & G
```

## 4. Check the logic before drawing it

Treat the flip-flop outputs as inputs, and the tool prints the whole table:

```bash
dwm-compile expr "Y = Q1 & Q0; G = ~Y; D0 = ~Q0; D1 = Q1 ^ Q0; D2 = ~Q3 & (Q2 ^ Y); D3 = (Q3 & G) | (Q2 & Y)" -o next_state.dwm --truth-table
```

Then add four D flip-flops and one clock. [`examples/counter_2bit.py`](../examples/counter_2bit.py)
shows how to place and wire flip-flops from Python.

---

If this saved you time on a circuit, a ⭐ [on GitHub](https://github.com/lunizura/digital-works-compiler) helps other students find it.
