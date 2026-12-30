// Three figures of the article "How to Simulate an Earthquake with Femora": the fault, how it breaks, and the motion at a place.
// Lengths are in km, times in s. The last two show the same earthquake: a choice in one changes the other.
import {shape, choices, load, playControls, Player} from "./figure-tools.js";

const LARGEST_SLIP = 5; // m, the dark end of the colour scale

function slider(name, text, min, max, step, value, unit) {
  return `<label><span>${text}</span><output data-of="${name}"></output>
    <input type="range" name="${name}" min="${min}" max="${max}" step="${step}" value="${value}" data-unit="${unit}"></label>`;
}

// The fault as a wall in a round piece of the crust. The rim of the piece is a compass, and the half between the wall and
// the reader is taken out. x is east, y is north, z is up.
const RIM = 42, FLOOR = 22, BASE = 25, SIDES = 120;
const ROCK = [[0, "#dcc9a0"], [1, "#cda877"], [3, "#b98f62"], [5, "#8f6246"], [FLOOR, "#5f4033"]]; // depth of its top, color
const LIGHT = [-0.52, -0.42, 0.74]; // seen from the reader: from the left, the front and above
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const mix = (a, b, s) => a.map((value, i) => value + s * (b[i] - value));

// The part of a flat, convex shape where dot(n, p) >= c.
function cut(points, n, c) {
  const kept = [];
  points.forEach((p, i) => {
    const q = points[(i + 1) % points.length], here = dot(n, p) - c, next = dot(n, q) - c;
    if (here >= 0) kept.push(p);
    if (here * next < 0) kept.push(mix(p, q, here / (here - next)));
  });
  return kept;
}

class EarthquakeFault extends HTMLElement {
  connectedCallback() {
    if (this.ready) return;
    this.ready = true;
    this.type = "reverse";
    this.turn = 176; // degrees from north to the reader, seen from the middle
    this.innerHTML = `
      <svg viewBox="0 0 720 404" role="img" tabindex="0" aria-label="A round piece of the crust, cut open along the fault. The arrow keys turn it."></svg>
      <div class="eq-controls">
        ${slider("dip", "dip", 40, 90, 1, 60, "°")}
        ${slider("direction", "direction", 0, 355, 1, 144, "°")}
        ${slider("length", "length", 10, 80, 1, 54, "km")}
        ${slider("top", "top", 0, 8, 1, 3, "km")}
        ${slider("bottom", "bottom", 10, 20, 1, 15, "km")}
      </div>
      ${choices("type", "type", ["right-lateral", "left-lateral", "reverse", "normal"].map(t => [t, t]), this.type)}
      <p class="fig-say" aria-live="polite"></p>
      <pre class="eq-code"><code></code></pre>`;
    this.svg = this.querySelector("svg");
    this.addEventListener("input", () => this.draw());
    this.addEventListener("click", event => {
      const button = event.target.closest("[data-type]");
      if (!button) return;
      this.type = button.dataset.type;
      this.querySelectorAll("[data-type]").forEach(b => b.setAttribute("aria-pressed", b === button));
      this.draw();
    });
    this.svg.addEventListener("pointerdown", event => this.svg.setPointerCapture(event.pointerId));
    this.svg.addEventListener("pointermove", event => {
      if (this.svg.hasPointerCapture(event.pointerId)) this.turnBy(event.movementX * 0.4);
    });
    this.svg.addEventListener("keydown", event => {
      const step = {ArrowLeft: -5, ArrowRight: 5}[event.key];
      if (!step) return;
      event.preventDefault();
      this.turnBy(step);
    });
    this.draw();
  }

  turnBy(degrees) {
    this.turn = (this.turn + degrees + 360) % 360;
    this.draw();
  }

  // Points of the crust on the screen, for a reader who looks down at 27 degrees.
  look() {
    const a = this.turn * Math.PI / 180, up = 27 * Math.PI / 180, far = 300;
    const toReader = [Math.sin(a) * Math.cos(up), Math.cos(a) * Math.cos(up), Math.sin(up)];
    const right = [-Math.cos(a), Math.sin(a), 0];
    const above = [-Math.sin(a) * Math.sin(up), -Math.cos(a) * Math.sin(up), Math.cos(up)];
    this.right = right;
    this.reader = toReader.map(value => value * far);
    this.at = p => {
      const scale = 5.7 * far / (far - dot(p, toReader));
      return [360 + scale * dot(p, right), 148 - scale * dot(p, above)];
    };
    const flat = [Math.sin(a), Math.cos(a), 0];
    this.light = [0, 1, 2].map(i => LIGHT[0] * right[i] - LIGHT[1] * flat[i] + (i === 2 ? LIGHT[2] : 0));
  }

  area(points, cls, fill, shade = 0) {
    if (points.length < 3) return;
    const at = points.map(p => this.at(p).map(n => n.toFixed(1)).join()).join(" ");
    const color = shade ? `color-mix(in srgb, ${fill}, ${shade > 0 ? "#fff" : "#1d0f08"} ${Math.round(Math.abs(shade) * 100)}%)` : fill;
    shape(this.svg, "polygon", {class: cls, points: at, ...(fill && {style: `fill:${color};stroke:${color}`})});
  }

  line(points, cls) {
    return shape(this.svg, "polyline", {class: cls, points: points.map(p => this.at(p).map(n => n.toFixed(1)).join()).join(" ")});
  }

  // A flat arrow with its middle at p; it points along `way` and is as wide as `across`.
  arrow(p, way, across, half, cls) {
    const outline = [[-1, 0.22], [0.15, 0.22], [0.15, 0.55], [1, 0], [0.15, -0.55], [0.15, -0.22], [-1, -0.22]];
    this.area(outline.map(([a, b]) => p.map((value, i) => value + half * (a * way[i] + b * across[i]))), cls);
  }

  label(p, text, dx = 0, dy = 0, anchor = "middle") {
    const [x, y] = this.at(p);
    shape(this.svg, "text", {x: x + dx, y: y + dy + 5, "text-anchor": anchor, class: "eq-label"}, text);
  }

  // One side of the crust, in the colors of its layers. n is its normal.
  face(points, n) {
    if (points.length < 3 || dot(n, this.reader) <= dot(n, points[0])) return;
    const shade = 0.5 * dot(n, this.light) - 0.3;
    ROCK.forEach(([top, color], i) => {
      const end = i + 1 < ROCK.length ? ROCK[i + 1][0] : BASE;
      this.area(cut(cut(points, [0, 0, -1], top), [0, 0, 1], -end), "eq-rock", color, shade);
    });
  }

  // The crust between two depths, on the side of the cut where dot(n, p) >= c.
  body(top, bottom, n, c) {
    for (let i = 0; i < SIDES; i++) {
      const [a, b] = [this.rim[i], this.rim[(i + 1) % SIDES]], out = [a[0] + b[0], a[1] + b[1], 0];
      const size = Math.hypot(...out);
      const side = [[a[0], a[1], -top], [b[0], b[1], -top], [b[0], b[1], -bottom], [a[0], a[1], -bottom]];
      this.face(cut(side, n, c), out.map(v => v / size));
    }
  }

  draw() {
    const v = {};
    for (const input of this.querySelectorAll("input")) {
      v[input.name] = Number(input.value);
      this.querySelector(`[data-of=${input.name}]`).textContent = input.value + " " + input.dataset.unit;
    }
    this.look();
    this.svg.replaceChildren();
    this.rim = [...Array(SIDES).keys()].map(i => [RIM * Math.sin(2 * Math.PI * i / SIDES), RIM * Math.cos(2 * Math.PI * i / SIDES), 0]);
    const d = v.direction * Math.PI / 180, dip = v.dip * Math.PI / 180, slope = v.dip === 90 ? 0 : 1 / Math.tan(dip);
    const along = [Math.sin(d), Math.cos(d), 0], falls = [Math.cos(d), -Math.sin(d), 0]; // the wall falls to the right of the line
    const on = (s, depth) => { // a point of the wall, or of the cut straight above it
      const out = Math.max(depth - v.top, 0) * slope;
      return [s * along[0] + out * falls[0], s * along[1] + out * falls[1], -depth];
    };
    // the reader looks at the wall from the side to which it falls, or from the other one
    const above = [falls[0] * Math.sin(dip), falls[1] * Math.sin(dip), Math.cos(dip)];
    const front = dot(above, this.reader) > dot(above, on(0, v.top)) ? 1 : -1;
    const slab = [above.map(n => -front * n), -front * dot(above, on(0, v.top))];
    const upright = [falls.map(n => -front * n), 0];

    const wide = 2 * RIM, inside = points => this.rim.reduce((left, p, i) => {
      const n = p.map((value, k) => -value - this.rim[(i + 1) % SIDES][k]);
      return cut(left, n, dot(n, p));
    }, points);

    // the floor, what is left of the crust, and the wall
    const down = this.rim.map(p => [p[0], p[1], -FLOOR]);
    this.body(FLOOR, BASE, [0, 0, 0], 0);
    this.area(down, "eq-rock", ROCK.at(-1)[1], -0.12);
    const foot = s => on(s, FLOOR); // the floor is darker next to the cut
    for (const w of [2, 4.5, 8]) {
      const beside = s => foot(s).map((value, i) => value + front * w * falls[i]);
      this.area(inside([foot(-wide), foot(wide), beside(wide), beside(-wide)]), "eq-shade");
    }
    this.body(v.top, FLOOR, ...slab);
    this.face(inside([on(-wide, v.top), on(wide, v.top), on(wide, FLOOR), on(-wide, FLOOR)]), above.map(n => front * n));
    const l = v.length / 2;
    const wallShade = 0.4 * dot(above.map(n => front * n), this.light) - 0.16;
    this.area([on(-l, v.top), on(l, v.top), on(l, v.bottom), on(-l, v.bottom)], "eq-wall", "#cf5b34", wallShade);
    for (let s = -Math.floor(l / 5) * 5; s <= l; s += 5) this.line([on(s, v.top), on(s, v.bottom)], "eq-mesh");
    for (let depth = v.top + 3; depth < v.bottom; depth += 3) this.line([on(-l, depth), on(l, depth)], "eq-mesh");
    this.body(0, v.top, ...upright);
    this.face(inside([on(-wide, 0), on(wide, 0), on(wide, v.top), on(-wide, v.top)]), falls.map(n => front * n));
    this.area(cut(this.rim, ...upright), "eq-rock", "#e6d8b8", 0.4 * this.light[2] - 0.22);
    this.line([...this.rim, this.rim[0]], "eq-rim");

    // the compass on the rim, the line on the map and the angle between north and the line
    const ground = (angle, far) => [far * Math.sin(angle), far * Math.cos(angle), 0];
    const sector = (from, to, point) => [...Array(25).keys()].map(i => point(from + (to - from) * i / 24));
    for (let i = 0; i < 12; i++) this.line([ground(i * Math.PI / 6, RIM), ground(i * Math.PI / 6, RIM + (i % 3 ? 1.5 : 3))], "eq-tick");
    ["N", "E", "S", "W"].forEach((name, i) => this.label(ground(i * Math.PI / 2, RIM + 6.5), name));
    this.area([[0, 0, 0], ...sector(0, d, angle => ground(angle, 11))], "eq-angle eq-flat");
    this.line([[0, 0, 0], ground(0, RIM)], "eq-north");
    this.line([on(-l, 0), on(l, 0)], "eq-trace");
    this.arrow(on(l + 1.5, 0), along, falls, 5, "eq-head");

    // the dip: the angle between the horizontal and the wall, at the end of the wall next to the reader
    const end = dot(along, this.reader) > 0 ? 1 : -1, corner = on(end * l, v.top);
    const fan = far => angle => corner.map((value, i) => value + far * (Math.cos(angle) * falls[i] - (i === 2 ? Math.sin(angle) : 0)));
    this.area([corner, ...sector(0, dip, fan(12))], "eq-angle");
    this.line([corner, fan(17)(0)], "eq-level");

    // how the half that was taken out moves, on the wall, and how the other half moves, on the ground
    const sinks = falls.map((value, i) => value * Math.cos(dip) - (i === 2 ? Math.sin(dip) : 0));
    const slides = {"right-lateral": along.map(n => -n), "left-lateral": along, reverse: sinks.map(n => -n), normal: sinks};
    const way = slides[this.type].map(n => front * n);
    const lateral = this.type.endsWith("lateral"), beside = falls.map(n => -front * 17 * n);
    const half = lateral ? 9 : 0.36 * (v.bottom - v.top) / Math.sin(dip); // half the length of the arrow
    this.arrow(on(0, (v.top + v.bottom) / 2), way, lateral ? sinks : along, half, "eq-move");
    if (lateral) this.arrow(beside, way.map(n => -n), falls, 9, "eq-move");
    else this.arrow([beside[0], beside[1], 7], [0, 0, -Math.sign(way[2])], this.right, 5, "eq-move");

    const other = on(-end * l, v.top), left = this.at(other)[0] < this.at(on(0, v.top))[0];
    this.label(other, v.top + " km", left ? -7 : 7, 3, left ? "end" : "start");
    this.label(on(-end * l, v.bottom), v.bottom + " km", left ? -7 : 7, 0, left ? "end" : "start");
    this.label(fan(17)(dip / 2), v.dip + "°");
    this.label(ground(d / 2, 16), v.direction + "°");

    const size = v.length * (v.bottom - v.top) / Math.sin(dip);
    this.querySelector(".fig-say").textContent =
      `This wall has an area of ${Math.round(size)} km². An earthquake that breaks all of it has a magnitude of about ${(3.99 + Math.log10(size)).toFixed(1)}.`;
    this.querySelector("code").textContent =
      `fault = waves.Fault.straight(\n    center=(37.67, -122.07),\n    direction=${v.direction},\n    length=${v.length}e3,\n` +
      `    top=${v.top * 1000},\n    bottom=${v.bottom * 1000},\n    dip=${v.dip},\n    type="${this.type}",\n)`;
  }
}

// What the figures of the break and of the motion share.
const quake = {magnitude: "6.8", seed: "1", listeners: new Set()};
quake.key = () => quake.magnitude + "-" + quake.seed;
quake.choose = (part, value) => {
  quake[part] = value;
  quake.listeners.forEach(redraw => redraw());
};
const quakeChoices = () =>
  choices("magnitude", "magnitude", [["6.5", "6.5"], ["6.8", "6.8"], ["7.1", "7.1"]], quake.magnitude) +
  choices("seed", "seed", [["1", "1"], ["2", "2"], ["3", "3"]], quake.seed);

class EarthquakeFigure extends HTMLElement {
  async connectedCallback() {
    if (this.data) return;
    try {
      this.data = await load(this.getAttribute("src") + "earthquakes.json");
    } catch (error) {
      console.error("Cannot display the earthquake", error);
      return; // the text inside the element stays
    }
    this.build();
    this.addEventListener("click", event => {
      const button = event.target.closest("[data-magnitude], [data-seed]");
      if (button) quake.choose(button.dataset.magnitude ? "magnitude" : "seed", button.dataset.magnitude || button.dataset.seed);
    });
    quake.listeners.add(() => this.refresh());
    this.refresh();
  }

  refresh() {
    for (const part of ["magnitude", "seed"]) {
      this.querySelectorAll(`[data-${part}]`).forEach(b => b.setAttribute("aria-pressed", b.dataset[part] === quake[part]));
    }
    this.draw(this.data.runs[quake.key()]);
  }
}

class EarthquakeBreak extends EarthquakeFigure {
  build() {
    this.innerHTML = `
      ${quakeChoices()}
      <svg viewBox="0 0 720 142" role="img" aria-label="The wall of the fault seen from the side, coloured by its slip"></svg>
      ${playControls}
      <p class="fig-say"></p>
      <pre class="eq-code"><code></code></pre>`;
    this.player = new Player(this, time => this.paint(time), 2.5);
  }

  draw(run) {
    this.player.stop();
    const svg = this.querySelector("svg"), k = 6.2, columns = run.length, left = 360 - columns * k / 2, top = 22;
    svg.replaceChildren();
    this.cells = run.slip.map((slip, i) => shape(svg, "rect", {
      x: (left + (i % columns) * k).toFixed(1), y: (top + Math.floor(i / columns) * k).toFixed(1), width: k, height: k,
      style: `--slip:${Math.round(100 * Math.min(1, slip / LARGEST_SLIP))}%`}));
    shape(svg, "path", {class: "fig-star", transform: `translate(${left + run.start[0] * k} ${top + (run.start[1] - 3) * k})`,
      d: "M0-8 2.2-2.6 8-2.4 3.5 1.2 5 7 0 3.7-5 7-3.5 1.2-8-2.4-2.2-2.6z"});
    shape(svg, "text", {x: left - 6, y: top + 9, "text-anchor": "end"}, "3 km");
    shape(svg, "text", {x: left - 6, y: top + 12 * k, "text-anchor": "end"}, "15 km");
    shape(svg, "text", {x: 360, y: 14, "text-anchor": "middle"}, columns + " km");
    const bar = shape(shape(svg, "defs", {}), "linearGradient", {id: "eq-scale"});
    for (const p of [0, 50, 100]) shape(bar, "stop", {offset: p + "%", class: "fig-stop", style: `--slip:${p}%`});
    shape(svg, "rect", {x: 270, y: 114, width: 180, height: 9, class: "fig-bar", fill: "url(#eq-scale)"});
    shape(svg, "text", {x: 262, y: 123, "text-anchor": "end"}, "slip 0");
    shape(svg, "text", {x: 458, y: 123}, LARGEST_SLIP + " m");
    this.run = run;
    const end = Math.ceil(Math.max(...run.times));
    this.player.show(end, end);
    this.querySelector("code").textContent =
      `slip = waves.RandomSlip(magnitude=${quake.magnitude}, seed=${quake.seed})\nquake = waves.Earthquake(fault, slip)`;
  }

  paint(t) {
    const run = this.run;
    let broken = 0;
    this.cells.forEach((cell, i) => {
      const done = run.times[i] <= t;
      broken += done;
      cell.setAttribute("class", !done ? "fig-whole" : t - run.times[i] < 1 && t < this.player.end ? "fig-now" : "fig-slip");
    });
    const mean = run.slip.reduce((a, b) => a + b) / run.slip.length;
    this.querySelector(".fig-say").textContent =
      `After ${t.toFixed(1)} s, ${Math.round(100 * broken / run.times.length)} % of the fault has broken. ` +
      `The slip is ${mean.toFixed(1)} m on average. The star marks the hypocenter, where the break starts.`;
  }
}

class EarthquakeMotion extends EarthquakeFigure {
  build() {
    this.place = this.data.along.length * this.data.across.length; // the place in Alameda is the last one
    this.innerHTML = `
      ${quakeChoices()}
      <svg class="eq-places" viewBox="0 0 720 268" role="group" aria-label="Map of the places beside the fault"></svg>
      <div class="eq-pair">
        <svg class="eq-record" viewBox="0 0 400 220" role="img" aria-label="Velocity of the ground over time"></svg>
        <svg class="eq-spectrum" viewBox="0 0 300 220" role="img" aria-label="Response spectrum"></svg>
      </div>
      <p class="fig-say" aria-live="polite"></p>`;
    const pick = event => {
      const node = event.target.closest("[data-place]");
      if (!node || (event.type === "keydown" && event.key !== "Enter" && event.key !== " ")) return;
      event.preventDefault();
      this.place = Number(node.dataset.place);
      this.refresh();
      this.querySelector(`[data-place="${this.place}"]`).focus({preventScroll: true});
    };
    this.addEventListener("click", pick);
    this.addEventListener("keydown", pick);
  }

  where(i) {
    const n = this.data.along.length;
    return i === n * this.data.across.length ? this.data.site : [this.data.along[i % n], this.data.across[Math.floor(i / n)]];
  }

  // the shortest way to the fault, which ends where the break ends
  distance(i, run) {
    const [s, d] = this.where(i);
    return Math.round(10 * Math.hypot(Math.max(0, Math.abs(s) - run.length / 2), d)) / 10;
  }

  async draw(run) {
    const map = this.querySelector(".eq-places"), k = 5.4, x = s => 360 + k * s, y = d => 30 + k * d;
    map.replaceChildren();
    shape(map, "line", {class: "fig-fault", x1: x(-run.length / 2), x2: x(run.length / 2), y1: y(0), y2: y(0)});
    shape(map, "text", {x: 360, y: 18, "text-anchor": "middle"}, `the fault, ${run.length} km`);
    for (const d of this.data.across) shape(map, "text", {x: 60, y: y(d) + 5, "text-anchor": "end"}, d + " km");
    const largest = Math.max(...run.peaks);
    run.peaks.forEach((peak, i) => {
      const [s, d] = this.where(i), named = i === run.peaks.length - 1;
      const g = shape(map, "g", {class: "fig-place", "data-place": i, tabindex: 0, role: "button", "aria-pressed": i === this.place,
        "aria-label": `${named ? "Alameda, " : ""}${this.distance(i, run)} km from the fault, ${Math.round(peak)} cm/s`,
        transform: `translate(${x(s)} ${y(d)})`});
      shape(g, "circle", {r: 14, class: "fig-hit"});
      const size = 3.5 + 9 * Math.sqrt(peak / largest);
      if (named) shape(g, "rect", {x: -size, y: -size, width: 2 * size, height: 2 * size, class: "fig-dot"});
      else shape(g, "circle", {r: size, class: "fig-dot"});
      if (named) shape(g, "text", {y: size + 17, "text-anchor": "middle"}, "Alameda");
    });

    const peak = run.peaks[this.place];
    this.querySelector(".fig-say").textContent =
      `${this.place === run.peaks.length - 1 ? "The place in Alameda lies" : "This place lies"} ${this.distance(this.place, run)} km from the fault. ` +
      `The ground moves at most ${Math.round(peak)} cm/s across the direction of the fault. ` +
      "Thin lines are the other two earthquakes of the same magnitude.";
    this.spectrum(run);
    const key = quake.key();
    const file = await load(this.getAttribute("src") + `velocity-${key}.bin`, "arrayBuffer");
    if (key === quake.key()) this.record(new Int16Array(file), peak, run.peaks.length);
  }

  axes(svg, w, h, title, below) {
    svg.replaceChildren();
    shape(svg, "text", {x: 40, y: 13}, title);
    shape(svg, "text", {x: (40 + w) / 2, y: h + 34, "text-anchor": "middle"}, below);
    shape(svg, "path", {class: "fig-axis", d: `M40 24V${h}H${w}`});
  }

  record(values, peak, places) {
    const svg = this.querySelector(".eq-record"), n = values.length / places, w = 392, h = 182;
    this.axes(svg, w, h, "Velocity of the ground (cm/s)", "Time since the break began (s)");
    const round = [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200].find(v => v >= peak) || 500, mid = 103, scale = 76 / round;
    for (const v of [-round, 0, round]) {
      shape(svg, "text", {x: 35, y: mid - v * scale + 5, "text-anchor": "end"}, v);
      shape(svg, "line", {class: "fig-grid", x1: 40, x2: w, y1: mid - v * scale, y2: mid - v * scale});
    }
    const last = (n - 1) * this.data.step, x = t => 40 + (w - 40) * t / last;
    for (let t = 0; t <= last; t += 20) shape(svg, "text", {x: x(t), y: h + 17, "text-anchor": "middle"}, t);
    const points = [];
    for (let i = 0; i < n; i++) {
      points.push(`${x(i * this.data.step).toFixed(1)},${(mid - values[this.place * n + i] / 32000 * peak * scale).toFixed(1)}`);
    }
    shape(svg, "polyline", {class: "eq-curve", points: points.join(" ")});
  }

  spectrum(run) {
    const svg = this.querySelector(".eq-spectrum"), T = this.data.periods, w = 292, h = 182;
    this.axes(svg, w, h, "Spectral acceleration (m/s²)", "Period of the building (s)");
    const all = ["1", "2", "3"].map(seed => this.data.runs[quake.magnitude + "-" + seed].spectra[this.place]);
    const top = Math.max(...all.flat()), round = [1, 2, 5, 10, 20, 50].find(v => v >= top) || 100;
    const x = t => 40 + (w - 44) * Math.log(t / T[0]) / Math.log(T.at(-1) / T[0]), y = v => h - (h - 27) * v / round;
    for (const v of [0, round / 2, round]) {
      shape(svg, "text", {x: 35, y: y(v) + 5, "text-anchor": "end"}, v);
      shape(svg, "line", {class: "fig-grid", x1: 40, x2: w, y1: y(v), y2: y(v)});
    }
    for (const t of [0.5, 1, 2, 4, 8]) shape(svg, "text", {x: x(t), y: h + 17, "text-anchor": "middle"}, t);
    const curve = (values, cls) => shape(svg, "polyline", {class: cls, points: values.map((v, i) => `${x(T[i]).toFixed(1)},${y(v).toFixed(1)}`).join(" ")});
    all.forEach(values => curve(values, "eq-more"));
    curve(run.spectra[this.place], "eq-curve");
  }
}

customElements.define("earthquake-fault", EarthquakeFault);
customElements.define("earthquake-break", EarthquakeBreak);
customElements.define("earthquake-motion", EarthquakeMotion);
