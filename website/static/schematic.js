// Draws a compiled circuit as SVG and keeps its wires, switches and LEDs live.
const NS = "http://www.w3.org/2000/svg";

function el(name, attributes = {}, parent = null) {
  const node = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  parent?.append(node);
  return node;
}

const GATES = {
  AND: (v) => v.every(Boolean),
  OR: (v) => v.some(Boolean),
  XOR: (v) => v.filter(Boolean).length % 2 === 1,
  NAND: (v) => !v.every(Boolean),
  NOR: (v) => !v.some(Boolean),
  XNOR: (v) => v.filter(Boolean).length % 2 === 0,
  NOT: (v) => !v[0],
};

const kind = (part) => part.type.replace(/\d$/, "");

// Value of every output pin for the given switch positions (part index -> boolean).
export function evaluate(drawing, switches) {
  const driver = new Map(drawing.wires.map((w) => [w.to, w.from]));
  const values = new Map();
  const read = (ref) => {
    if (!values.has(ref)) {
      const index = Number(ref.split(".")[0]);
      const part = drawing.parts[index];
      let value;
      if (part.type === "INPUT") value = Boolean(switches.get(index));
      else if (part.type === "SUPPLY") value = true;
      else if (part.type === "GROUND") value = false;
      else {
        const inputs = Object.keys(part.pins).filter((name) => name !== "out");
        value = GATES[kind(part)](inputs.map((name) => read(driver.get(`${index}.${name}`))));
      }
      values.set(ref, value);
    }
    return values.get(ref);
  };
  drawing.wires.forEach((w) => read(w.from));
  return (ref) => read(driver.get(ref) ?? ref);
}

function drawGate(group, part, lead) {
  const type = kind(part);
  const inputs = Object.entries(part.pins).filter(([name]) => name !== "out");
  const inverted = ["NOT", "NAND", "NOR", "XNOR"].includes(type);
  const h = Math.max(14, ...inputs.map(([, [, dy]]) => Math.abs(dy) + 4));
  const tip = type === "NOT" ? 14 : 16;

  for (const [name, [dx, dy]] of inputs) lead(name, dx, dy, type === "NOT" ? -9 : -12, dy);
  lead("out", 30, 0, inverted ? tip + 8 : tip, 0);

  const round = `M-18 ${-h} Q4 ${-h} 16 0 Q4 ${h} -18 ${h} Q-8 0 -18 ${-h} Z`;
  const flat = `M-16 ${-h} H${16 - h} A${h} ${h} 0 0 1 ${16 - h} ${h} H-16 Z`;
  const body = { NOT: "M-10 -11 L14 0 L-10 11 Z", AND: flat, NAND: flat }[type] ?? round;
  el("path", { class: "body", d: body }, group);
  if (type === "XOR" || type === "XNOR") {
    el("path", { class: "outline", d: `M-23 ${-h} Q-13 0 -23 ${h}` }, group);
  }
  if (inverted) el("circle", { class: "body", cx: tip + 4, cy: 0, r: 4 }, group);
}

// Returns { svg, setRow } where setRow(bits) moves the switches in table order.
export function createSchematic(drawing, title, onChange) {
  const { parts, wires, dots } = drawing;
  const switches = new Map();
  const updates = [];
  const live = (node, ref) => updates.push((value) => node.classList.toggle("on", value(ref)));

  const text = (label) => label.length * 9 + 24;
  const xs = [...parts.map((p) => p.x), ...wires.flatMap((w) => w.points.map(([x]) => x))];
  const ys = [...parts.map((p) => p.y), ...wires.flatMap((w) => w.points.map(([, y]) => y))];
  const left = Math.min(...xs) - Math.max(24, ...parts.filter((p) => p.type === "INPUT").map((p) => text(p.label)));
  const right = Math.max(...xs) + Math.max(24, ...parts.filter((p) => p.type === "LED").map((p) => text(p.label)));
  const top = Math.min(...ys) - 34;
  const width = right - left;
  const height = Math.max(...ys) + 34 - top;

  const svg = el("svg", { viewBox: `${left} ${top} ${width} ${height}`, role: "group", "aria-label": `Schematic: ${title}` });
  svg.style.minWidth = `${Math.round(width * 0.7)}px`;
  svg.style.maxWidth = `${Math.round(width * 1.5)}px`;

  for (const wire of wires) {
    live(el("polyline", { class: "wire", points: wire.points.join(" ") }, svg), wire.from);
  }
  for (const dot of dots) {
    live(el("circle", { class: "dot", cx: dot.at[0], cy: dot.at[1], r: 3 }, svg), dot.from);
  }

  const refresh = () => {
    const value = evaluate(drawing, switches);
    updates.forEach((update) => update(value));
    onChange(parts.flatMap((p, i) => (p.type === "INPUT" ? [Number(switches.get(i) ?? false)] : [])));
  };

  parts.forEach((part, index) => {
    const group = el("g", { transform: `translate(${part.x} ${part.y})` }, svg);
    if (part.type === "INPUT") {
      const toggle = () => {
        switches.set(index, !switches.get(index));
        refresh();
      };
      group.classList.add("switch");
      for (const [key, value] of Object.entries({ role: "switch", tabindex: 0, "aria-label": part.label })) {
        group.setAttribute(key, value);
      }
      el("rect", { class: "hit", x: -text(part.label), y: -24, width: text(part.label) + 24, height: 48 }, group);
      el("rect", { class: "key", x: -10, y: -10, width: 20, height: 20, rx: 3 }, group);
      const digit = el("text", { class: "digit", y: 5 }, group);
      el("text", { class: "label", x: -17, y: 5, "text-anchor": "end" }, group).textContent = part.label;
      updates.push((value) => {
        const on = value(`${index}.out`);
        group.classList.toggle("on", on);
        group.setAttribute("aria-checked", on);
        digit.textContent = Number(on);
      });
      group.addEventListener("click", toggle);
      group.addEventListener("keydown", (event) => {
        if (event.key !== " " && event.key !== "Enter") return;
        event.preventDefault();
        toggle();
      });
    } else if (part.type === "LED") {
      live(el("circle", { class: "led", r: 9 }, group), `${index}.in`);
      el("text", { class: "label", x: 17, y: 5 }, group).textContent = part.label;
    } else if (part.type === "SUPPLY" || part.type === "GROUND") {
      el("rect", { class: "body", x: -9, y: -9, width: 18, height: 18 }, group);
      el("text", { class: "digit", y: 5 }, group).textContent = part.type === "SUPPLY" ? "1" : "0";
    } else {
      const lead = (pin, x1, y1, x2, y2) =>
        live(el("line", { class: "wire", x1, y1, x2, y2 }, group), `${index}.${pin}`);
      drawGate(group, part, lead);
    }
  });

  const setRow = (bits) => {
    parts.map((p, i) => i).filter((i) => parts[i].type === "INPUT").forEach((i, n) => switches.set(i, Boolean(bits[n])));
    refresh();
  };
  refresh();
  return { svg, setRow };
}
