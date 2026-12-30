// Figures of the article "How to Simulate an Earthquake with Femora" on slip and waves: the slip of one point over
// time, a ray and a pulse in a layered crust, the plane waves that the program adds up, and the parts of a fault. All
// but the last are computed here, in the browser.
import {shape, load} from "./figure-tools.js";

// Femora's crust of the San Francisco Bay Area: thickness (km), shear wave speed (km/s), density (t/m³)
const CRUST = [[0.05, 0.5, 1.9], [0.05, 0.8, 2.0], [0.9, 1.5, 2.28], [2, 2.4, 2.28], [1, 2.78, 2.58], [1, 3.18, 2.58],
  [12, 3.4, 2.68], [8, 3.98, 3.0], [99, 4.52, 3.26]];

const input = (name, text, min, max, step, value, unit) => `<label><span>${text}</span><output data-of="${name}"></output>
  <input type="range" name="${name}" min="${min}" max="${max}" step="${step}" value="${value}" data-unit="${unit}"></label>`;

class SliderFigure extends HTMLElement {
  connectedCallback() {
    if (this.ready) return;
    this.ready = true;
    this.build();
    this.addEventListener("input", () => this.refresh());
    this.refresh();
  }

  refresh() {
    const v = {};
    for (const node of this.querySelectorAll("input[name]")) {
      v[node.name] = Number(node.value);
      this.querySelector(`[data-of=${node.name}]`).textContent = `${node.value} ${node.dataset.unit}`;
    }
    this.querySelectorAll("svg").forEach(svg => svg.replaceChildren());
    this.draw(v);
  }

  say(text) { this.querySelector(".fig-say").textContent = text; }
}

// Axes of a small plot; returns how values become places. A `log` axis goes in powers of ten.
function plot(svg, {x, y, xTicks, yTicks, xText, yText, xLog, yLog, w = 380, h = 220}) {
  const left = 52, right = w - 8, top = 26, bottom = h - 42;
  const along = (range, log) => v => log ? Math.log(v / range[0]) / Math.log(range[1] / range[0]) : (v - range[0]) / (range[1] - range[0]);
  const fx = along(x, xLog), fy = along(y, yLog), px = v => left + fx(v) * (right - left), py = v => bottom - fy(v) * (bottom - top);
  for (const t of xTicks) {
    shape(svg, "line", {class: "fig-grid", x1: px(t), x2: px(t), y1: top, y2: bottom});
    shape(svg, "text", {x: px(t), y: bottom + 17, "text-anchor": "middle"}, String(t).replace("-", "−"));
  }
  for (const t of yTicks) {
    shape(svg, "line", {class: "fig-grid", x1: left, x2: right, y1: py(t), y2: py(t)});
    shape(svg, "text", {x: left - 6, y: py(t) + 5, "text-anchor": "end"}, String(t).replace("-", "−"));
  }
  shape(svg, "path", {class: "fig-axis", d: `M${left} ${top}V${bottom}H${right}`});
  shape(svg, "text", {x: left, y: 14}, yText);
  shape(svg, "text", {x: (left + right) / 2, y: h - 5, "text-anchor": "middle"}, xText);
  return {px, py, curve: (points, cls) => shape(svg, "polyline", {class: cls,
    points: points.map(([a, b]) => `${px(a).toFixed(1)},${Math.min(bottom, Math.max(top, py(b))).toFixed(1)}`).join(" ")})};
}

// Speed of the slip over time after Liu, Archuleta and Hartzell (2006), as in femora.waves; its area is 1.
function slipRate(t, rise) {
  const a = 0.13 * rise, b = rise - a, c = Math.PI / (1.4 * Math.PI * a + 1.2 * a + 0.3 * Math.PI * b), {cos, sin, PI} = Math;
  if (t < 0 || t > rise) return 0;
  if (t < a) return c * (0.7 - 0.7 * cos(PI * t / a) + 0.6 * sin(PI * t / a / 2));
  if (t < 2 * a) return c * (1 - 0.7 * cos(PI * t / a) + 0.3 * cos(PI * (t - a) / b));
  return c * (0.3 + 0.3 * cos(PI * (t - a) / b));
}

class SlipFigure extends SliderFigure {
  build() {
    this.innerHTML = `<div class="eq-pair even"><svg viewBox="0 0 380 220" role="img" aria-label="Speed of the slip over time"></svg>
      <svg viewBox="0 0 380 220" role="img" aria-label="Spectrum of the speed of the slip"></svg></div>
      <div class="eq-controls">${input("rise", "rise time", 0.3, 4, 0.1, 0.9, "s")}</div><p class="fig-say"></p>`;
  }

  draw({rise}) {
    const [left, right] = this.querySelectorAll("svg"), n = 400, dt = rise / n, times = Array.from({length: n + 1}, (_, i) => i * dt);
    const rate = times.map(t => slipRate(t, rise)), top = Math.max(...rate);
    const high = [0.5, 1, 2, 4, 8, 16].find(v => v >= top);
    plot(left, {x: [0, 4], y: [0, high], xTicks: [0, 1, 2, 3, 4], yTicks: [0, high / 2, high], xText: "Time since the break arrived (s)",
      yText: "Speed of the slip (m/s)"}).curve([...times.map((t, i) => [t, rate[i]]), [4, 0]], "fig-ours");
    const line = [];
    for (let k = 0; k <= 120; k++) {
      const f = 0.05 * 200 ** (k / 120);
      let re = 0, im = 0;
      rate.forEach((r, i) => { const p = 2 * Math.PI * f * times[i]; re += r * Math.cos(p) * dt; im += r * Math.sin(p) * dt; });
      line.push([f, Math.max(1e-3, Math.hypot(re, im))]);
    }
    plot(right, {x: [0.05, 10], y: [0.001, 1.6], xLog: 1, yLog: 1, xTicks: [0.1, 1, 10], yTicks: [0.001, 0.01, 0.1, 1],
      xText: "Frequency (Hz)", yText: "Fourier amplitude (m)"}).curve(line, "fig-ours");
    const half = line.find(([, a]) => a < 0.5);
    this.say(`The slip of 1 m takes ${rise.toFixed(1)} s. The largest speed is ${top.toFixed(1)} m/s, and waves faster than ` +
      `${half[0].toPrecision(1)} Hz lose more than half of their strength.`);
  }
}

class RayFigure extends SliderFigure {
  build() {
    this.innerHTML = `<svg viewBox="0 0 720 290" role="img" aria-label="Path of a ray from the fault to the ground"></svg>
      <div class="eq-controls">${input("angle", "angle at the fault", 0, 80, 1, 55, "°")}</div><p class="fig-say"></p>`;
  }

  draw({angle}) {
    const svg = this.querySelector("svg"), k = 21, x0 = 150, top = 22, y = z => top + k * z, source = 11;
    let z = 0;
    CRUST.forEach(([h, v], i) => {
      const end = Math.min(12, z + h);
      if (z < 12) shape(svg, "rect", {class: "eq-layer", x: 60, y: y(z), width: 652, height: k * (end - z), "fill-opacity": 0.05 + 0.045 * i});
      if (z < 12 && h > 0.5) shape(svg, "text", {x: 704, y: y((z + end) / 2) + 5, "text-anchor": "end"}, `${v.toFixed(2)} km/s`);
      z += h;
    });
    for (const d of [0, 5, 10]) shape(svg, "text", {x: 52, y: y(d) + 5, "text-anchor": "end"}, d + " km");
    // Snell's law from the source up: sin(angle) / speed stays the same
    const ends = CRUST.map(([h], i) => CRUST.slice(0, i + 1).reduce((s, l) => s + l[0], 0));
    const p = Math.sin(angle * Math.PI / 180) / 3.4, points = [[x0, y(source)]];
    let x = 0, depth = source, time = 0;
    for (let i = ends.findIndex(e => e > source); i >= 0; i--) {
      const above = i ? ends[i - 1] : 0, s = p * CRUST[i][1], c = Math.sqrt(1 - s * s);
      x += (depth - above) * s / c;
      time += (depth - above) / c / CRUST[i][1];
      depth = above;
      points.push([x0 + k * x, y(depth)]);
    }
    const id = "ray-clip";
    shape(shape(svg, "clipPath", {id}), "rect", {x: 60, y: 0, width: 652, height: 290});
    shape(svg, "polyline", {class: "fig-ours", "clip-path": `url(#${id})`, points: points.map(q => q.join()).join(" ")});
    shape(svg, "line", {class: "eq-back", "stroke-dasharray": "4 4", x1: x0, x2: x0, y1: y(source), y2: y(0)});
    shape(svg, "path", {class: "fig-star", transform: `translate(${x0} ${y(source)})`, d: "M0-10 2.8-3.3 10-3 4.4 1.5 6.3 8.8 0 4.6-6.3 8.8-4.4 1.5-10-3-2.8-3.3z"});
    const last = Math.asin(p * CRUST[0][1]) * 180 / Math.PI;
    this.say(`The wave leaves at ${angle}° from the vertical, reaches the ground ${x.toFixed(1)} km away after ${time.toFixed(1)} s, ` +
      `and arrives there at ${last.toFixed(1)}° from the vertical.`);
  }
}

// A pulse that comes up from below through a soft layer on rock, by central differences in depth and time.
class PulseFigure extends SliderFigure {
  build() {
    this.innerHTML = `<div class="eq-pair even"><svg viewBox="0 0 380 250" role="img" aria-label="Motion of the ground at every depth"></svg>
      <svg viewBox="0 0 380 250" role="img" aria-label="Motion of the surface over time"></svg></div>
      <div class="eq-controls">${input("speed", "speed in the layer", 200, 2000, 50, 400, "m/s")}
        ${input("thick", "thickness", 50, 400, 10, 150, "m")}${input("time", "time", 0, 4, 0.02, 0.9, "s")}</div><p class="fig-say"></p>`;
  }

  // rock of 2000 m/s below; the wave comes in at 1200 m depth, and what returns leaves there without an echo
  run(speed, thick) {
    const dz = 5, n = 240, dt = 0.0024, steps = 1668, rock = 2000;
    const rate = t => -2 * (t - 0.35) / 0.01 * Math.exp(-(((t - 0.35) / 0.1) ** 2));
    const g = Array.from({length: n}, (_, i) => ((i + 0.5) * dz < thick ? speed : rock) ** 2);
    const edge = g.map((s, i) => i ? 2 * s * g[i - 1] / (s + g[i - 1]) * (dt / dz) ** 2 : 0), c = rock * dt / 2 / dz, all = [];
    let u = new Float64Array(n), old = new Float64Array(n);
    for (let k = 0; k < steps; k++) {
      const next = new Float64Array(n);
      for (let i = 0; i < n - 1; i++) next[i] = 2 * u[i] - old[i] + (i ? edge[i] * (u[i - 1] - u[i]) : 0) + edge[i + 1] * (u[i + 1] - u[i]);
      const i = n - 1;
      next[i] = (2 * u[i] - (1 - c) * old[i] + edge[i] * (u[i - 1] - u[i]) + 4 * c * dt * rate(k * dt)) / (1 + c);
      [old, u] = [u, next];
      all.push(u);
    }
    return {all, dt, dz, n};
  }

  draw({speed, thick, time}) {
    const key = speed + "|" + thick;
    if (this.key !== key) [this.key, this.wave] = [key, this.run(speed, thick)];
    this.rock ??= this.run(2000, thick);
    const [left, right] = this.querySelectorAll("svg"), {all, dt, dz, n} = this.wave, at = Math.min(all.length - 1, Math.round(time / dt));
    const a = plot(left, {x: [-4, 4], y: [-1200, 0], xTicks: [-4, -2, 0, 2, 4], yTicks: [-1200, -800, -400, 0], xText: "Motion (incoming wave = 1)", yText: "Depth (m)", h: 250});
    const layer = shape(left, "rect", {class: "eq-layer", "fill-opacity": 0.25, x: a.px(-4), y: a.py(0), width: a.px(4) - a.px(-4), height: a.py(-thick) - a.py(0)});
    left.prepend(layer);
    a.curve(Array.from({length: n}, (_, i) => [all[at][i], -(i + 0.5) * dz]), "fig-ours");
    const b = plot(right, {x: [0, 4], y: [-4, 4], xTicks: [0, 1, 2, 3, 4], yTicks: [-4, -2, 0, 2, 4], xText: "Time (s)", yText: "Motion of the surface", h: 250});
    const surface = wave => wave.all.filter((_, i) => i % 6 === 0).map((u, i) => [i * 6 * dt, u[0]]);
    b.curve(surface(this.rock), "eq-more");
    b.curve(surface(this.wave), "fig-ours");
    shape(right, "line", {class: "eq-drop", x1: b.px(time), x2: b.px(time), y1: b.py(-4), y2: b.py(4)});
    const largest = Math.max(...all.map(u => Math.abs(u[0])));
    this.say(`At the surface the motion reaches ${largest.toFixed(1)} times the incoming wave. On rock alone it is 2.0 times.`);
  }
}

// How strongly one plane wave (one frequency, one speed along the ground) shakes the ground: sideways waves (SH)
// from a source at a given depth in the layers of the Bay Area.
const C = {
  mul: (a, b) => [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]],
  add: (a, b) => [a[0] + b[0], a[1] + b[1]],
  div: (a, b) => { const d = b[0] * b[0] + b[1] * b[1]; return [(a[0] * b[0] + a[1] * b[1]) / d, (a[1] * b[0] - a[0] * b[1]) / d]; },
  sqrt: a => { const r = Math.hypot(...a), s = Math.sqrt((r + a[0]) / 2) || 0; return [s, Math.sqrt(Math.max(0, (r - a[0]) / 2)) * (a[1] < 0 ? -1 : 1)]; },
  exp: a => { const e = Math.exp(a[0]); return [e * Math.cos(a[1]), e * Math.sin(a[1])]; },
};

// The layers with one more border at the depth of the source, and the number of the layer below that border.
export function cutAt(depth) {
  const layers = [];
  let z = 0, source = 0;
  for (const [h, v, rho] of CRUST) {
    const above = depth - z, below = z + h - depth;
    if (Math.abs(above) < 1e-9) source = layers.length;
    if (above > 1e-9 && below > 1e-9) {
      source = layers.length + 1;
      layers.push([above, v, rho], [below, v, rho]);
    } else layers.push([h, v, rho]);
    z += h;
  }
  return {layers, source};
}

export function groundResponse(frequency, speed, layers, source) {
  const w = [2 * Math.PI * frequency, -0.06], k = w[0] / speed, k2 = [k * k, 0];
  const of = layers.map(([h, v, rho]) => {
    const s = C.div(w, [v, 0]), nu = C.sqrt(C.add(k2, C.mul([-1, 0], C.mul(s, s)))), z = C.mul([rho * v * v, 0], nu);
    const e = C.exp(C.mul([-2 * h, 0], nu)), t = C.div(C.add([1, 0], [-e[0], -e[1]]), C.add([1, 0], e));
    return {z, t, half: C.exp(C.mul([-h, 0], nu)), e};
  });
  // from below: the stiffness that the rock under the source has against the wave
  let y = of.at(-1).z;
  for (let i = layers.length - 2; i >= source; i--) {
    const {z, t} = of[i];
    y = C.mul(z, C.div(C.add(y, C.mul(z, t)), C.add(z, C.mul(y, t))));
  }
  // from the ground down to the source; what fades is kept apart, so nothing grows without end
  let ratio = [0, 0], fade = [1, 0];
  for (let i = 0; i < source; i++) {
    const {z, t, half, e} = of[i], a = C.add([1, 0], C.mul(C.div(ratio, z), t)); // motion at the lower end per motion at the upper
    fade = C.mul(fade, C.div(C.mul([2, 0], half), C.mul(C.add([1, 0], e), a)));
    ratio = C.div(C.add(ratio, C.mul(z, t)), a);
  }
  return Math.hypot(...C.div(fade, C.add(y, ratio)));
}

class PlaneWaveFigure extends SliderFigure {
  build() {
    this.innerHTML = `<div class="eq-field"><canvas></canvas><svg viewBox="0 0 720 330" role="img"
      aria-label="Strength of the plane waves for every frequency and every speed along the ground"></svg></div>
      <div class="eq-controls">${input("depth", "depth of the source", 0.2, 10, 0.2, 1, "km")}</div><p class="fig-say"></p>`;
    this.svg = this.querySelector("svg");
    this.svg.addEventListener("pointermove", event => {
      const box = this.svg.getBoundingClientRect(), f = 0.02 + ((event.clientX - box.left) / box.width * 720 - 52) / 660 * 1.98;
      const c = 5 - ((event.clientY - box.top) / box.height * 330 - 26) / 262 * 4.6;
      if (f > 0.02 && f < 2 && c > 0.4 && c < 5) this.say(`${f.toFixed(2)} Hz, ${c.toFixed(1)} km/s along the ground: wave length ${(c / f).toFixed(1)} km.`);
    });
    this.svg.addEventListener("pointerleave", () => this.say(this.text));
  }

  draw({depth}) {
    const {layers, source} = cutAt(depth);
    const {px, py} = plot(this.svg, {x: [0.02, 2], y: [0.4, 5], xTicks: [0.5, 1, 1.5, 2], yTicks: [1, 2, 3, 4, 5], xText: "Frequency (Hz)",
      yText: "Speed along the ground (km/s)", w: 720, h: 330});
    const canvas = this.querySelector("canvas"), W = canvas.width = 330, H = canvas.height = 190;
    const box = {left: px(0.02) / 7.2, top: py(5) / 3.3, width: (px(2) - px(0.02)) / 7.2, height: (py(0.4) - py(5)) / 3.3};
    for (const [side, value] of Object.entries(box)) canvas.style[side] = value + "%";
    const brush = canvas.getContext("2d"), image = brush.createImageData(W, H), hue = getComputedStyle(this).getPropertyValue("--fig-line").trim();
    const color = [1, 3, 5].map(i => parseInt(hue.slice(i, i + 2), 16));
    for (let i = 0; i < W; i++) {
      const f = 0.02 + 1.98 * (i + 0.5) / W, column = new Float64Array(H);
      for (let j = 0; j < H; j++) column[j] = groundResponse(f, 5 - 4.6 * (j + 0.5) / H, layers, source);
      const top = Math.max(...column);
      column.forEach((a, j) => {
        const q = 4 * (j * W + i);
        image.data.set([...color, 255 * Math.max(0, 1 + Math.log10(a / top) / 2)], q);
      });
    }
    brush.putImageData(image, 0, 0);
    this.text = depth < 2
      ? "The source is shallow. The narrow curves are surface waves, which travel slowly along the soft upper layers."
      : "The source is deep. Slow waves fade on their way up, and the fast, steep waves from the hard rock remain.";
    this.say(this.text);
  }
}

// The motion at one place as the sum of the motions from the parts of the fault, in the order in which they break.
class SumFigure extends SliderFigure {
  async connectedCallback() {
    if (this.data) return;
    try {
      this.data = await load(this.getAttribute("src"));
    } catch (error) {
      console.error("Cannot display the parts of the fault", error);
      return; // the text inside the element stays
    }
    super.connectedCallback();
  }

  build() {
    const n = this.data.parts.length;
    this.innerHTML = `<svg viewBox="0 0 720 92" role="img" aria-label="The parts of the fault, seen from the side"></svg>
      <svg viewBox="0 0 720 250" role="img" aria-label="Velocity from the chosen parts and their sum"></svg>
      <div class="eq-controls">${input("parts", "parts of the fault", 1, n, 1, n, "")}</div><p class="fig-say"></p>`;
    this.order = this.data.starts.map((t, i) => [t, i]).sort((a, b) => a[0] - b[0]).map(([, i]) => i);
  }

  draw({parts}) {
    const {starts, step, size, peak, parts: all} = this.data, [strip, field] = this.querySelectorAll("svg"), chosen = this.order.slice(0, parts);
    const width = 60, left = 360 - all.length * width / 2, last = chosen.at(-1);
    starts.forEach((t, i) => {
      shape(strip, "rect", {class: `fig-part ${i === last ? "last" : chosen.includes(i) ? "on" : ""}`, x: left + i * width, y: 24, width, height: 36});
      shape(strip, "text", {x: left + (i + 0.5) * width, y: 47, "text-anchor": "middle"}, `${t.toFixed(1)} s`);
    });
    shape(strip, "text", {x: left, y: 15}, "Northwest, 10 km from the place");
    shape(strip, "text", {x: left + all.length * width, y: 15, "text-anchor": "end"}, "Southeast");
    shape(strip, "text", {x: 360, y: 80, "text-anchor": "middle"}, `The fault, ${size * all.length} km long, and the time when each part begins to break`);
    const {curve} = plot(field, {x: [0, 40], y: [-30, 30], xTicks: [0, 10, 20, 30, 40], yTicks: [-30, -15, 0, 15, 30],
      xText: "Time since the break began (s)", yText: "Velocity (cm/s)", w: 720, h: 250});
    const sum = new Array(all[0].length).fill(0);
    for (const i of chosen) {
      all[i].forEach((v, k) => { sum[k] += v * peak / 1000; });
      curve(all[i].map((v, k) => [k * step, v * peak / 1000]), "eq-more");
    }
    curve(sum.map((v, k) => [k * step, v]), "fig-ours");
    const most = list => Math.max(...list.map(Math.abs)), alone = Math.max(...chosen.map(i => most(all[i]) * peak / 1000));
    this.say(`${parts === 1 ? "One part gives" : `The ${parts} parts together give`} a largest velocity of ${most(sum).toFixed(0)} cm/s. ` +
      `The strongest of them alone gives ${alone.toFixed(0)} cm/s.`);
  }
}

customElements.define("slip-figure", SlipFigure);
customElements.define("ray-figure", RayFigure);
customElements.define("pulse-figure", PulseFigure);
customElements.define("plane-wave-figure", PlaneWaveFigure);
customElements.define("sum-figure", SumFigure);
