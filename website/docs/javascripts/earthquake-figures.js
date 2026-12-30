// Three figures of the article on earthquakes: the fault, how it breaks, and the motion at a place.
// Lengths are in km, times in s. The last two show the same earthquake: a choice in one changes the other.
const SVG = "http://www.w3.org/2000/svg";
const LARGEST_SLIP = 5; // m, the dark end of the colour scale

function shape(parent, tag, attrs, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

function slider(name, text, min, max, step, value, unit) {
  return `<label><span>${text}</span><output data-of="${name}"></output>
    <input type="range" name="${name}" min="${min}" max="${max}" step="${step}" value="${value}" data-unit="${unit}"></label>`;
}

function choices(name, text, options, chosen) {
  const buttons = options.map(([value, label]) =>
    `<button type="button" data-${name}="${value}" aria-pressed="${value === chosen}">${label}</button>`);
  return `<div class="eq-choices" role="group" aria-label="${text}"><span>${text}</span>${buttons.join("")}</div>`;
}

class EarthquakeFault extends HTMLElement {
  connectedCallback() {
    if (this.ready) return;
    this.ready = true;
    this.type = "right-lateral";
    this.innerHTML = `
      <svg viewBox="0 0 700 300" role="img" aria-label="A block of the crust with the fault as a wall inside it"></svg>
      <div class="eq-controls">
        ${slider("length", "length", 10, 80, 1, 54, "km")}
        ${slider("top", "top", 0, 8, 1, 3, "km")}
        ${slider("bottom", "bottom", 10, 20, 1, 15, "km")}
        ${slider("dip", "dip", 40, 90, 5, 90, "°")}
        ${slider("direction", "direction", 0, 355, 1, 144, "°")}
      </div>
      ${choices("type", "type", ["right-lateral", "left-lateral", "reverse", "normal"].map(t => [t, t]), this.type)}
      <p class="eq-say" aria-live="polite"></p>
      <pre class="eq-code"><code></code></pre>`;
    this.addEventListener("input", () => this.draw());
    this.addEventListener("click", event => {
      const button = event.target.closest("[data-type]");
      if (!button) return;
      this.type = button.dataset.type;
      this.querySelectorAll("[data-type]").forEach(b => b.setAttribute("aria-pressed", b === button));
      this.draw();
    });
    this.draw();
  }

  draw() {
    const v = {};
    for (const input of this.querySelectorAll("input")) {
      v[input.name] = Number(input.value);
      this.querySelector(`[data-of=${input.name}]`).textContent = input.value + " " + input.dataset.unit;
    }
    const svg = this.querySelector("svg");
    svg.replaceChildren();
    const k = 5.6, half = 45, near = -26, far = 14, deep = 22; // the block
    const at = (x, y, z) => [310 + k * (x + 0.42 * y), 104 - k * 0.34 * y + k * z].map(n => n.toFixed(1));
    const area = (points, cls) => shape(svg, "polygon", {class: cls, points: points.map(p => at(...p).join()).join(" ")});
    const line = (a, b, cls) => {
      const [p, q] = [at(...a), at(...b)];
      return shape(svg, "line", {class: cls, x1: p[0], y1: p[1], x2: q[0], y2: q[1]});
    };
    const label = (p, text, dx, dy, anchor) => {
      const [x, y] = at(...p);
      shape(svg, "text", {x: Number(x) + dx, y: Number(y) + dy, "text-anchor": anchor}, text);
    };
    const l = v.length / 2, lean = (v.bottom - v.top) / Math.tan(v.dip * Math.PI / 180);
    area([[-half, far, 0], [half, far, 0], [half, far, deep], [-half, far, deep]], "eq-back");
    area([[-half, near, 0], [-half, far, 0], [-half, far, deep], [-half, near, deep]], "eq-back");
    area([[-l, 0, v.top], [l, 0, v.top], [l, -lean, v.bottom], [-l, -lean, v.bottom]], "eq-wall");
    area([[-half, near, 0], [half, near, 0], [half, far, 0], [-half, far, 0]], "eq-ground");
    area([[half, near, 0], [half, far, 0], [half, far, deep], [half, near, deep]], "eq-side");
    area([[-half, near, 0], [half, near, 0], [half, near, deep], [-half, near, deep]], "eq-side");
    line([-l, 0, 0], [l, 0, 0], "eq-trace");
    if (v.top > 0) for (const x of [-l, l]) line([x, 0, 0], [x, 0, v.top], "eq-drop");
    label([-l, 0, v.top], v.top + " km", -7, 6, "end");
    label([-l, -lean, v.bottom], v.bottom + " km", -7, 4, "end");
    // how the two sides move: the side near the reader lies above a sloping wall
    const arrow = (from, to) => line(from, to, "eq-arrow").setAttribute("marker-end", "url(#eq-tip)");
    const defs = shape(svg, "defs", {});
    const tip = shape(defs, "marker", {id: "eq-tip", viewBox: "0 0 8 8", refX: 6, refY: 4, markerWidth: 5, markerHeight: 5, orient: "auto"});
    shape(tip, "path", {d: "M0 0 8 4 0 8z", class: "eq-tip"});
    if (this.type.endsWith("lateral")) {
      const s = this.type === "right-lateral" ? 1 : -1;
      arrow([-6 * s, 8, 0], [6 * s, 8, 0]);
      arrow([6 * s, -13, 0], [-6 * s, -13, 0]);
    } else {
      const s = this.type === "reverse" ? 1 : -1;
      arrow([0, -13, 4 * s], [0, -13, -4 * s]);
      arrow([0, 8, -4 * s], [0, 8, 4 * s]);
    }
    // the map: north is up, the short stroke shows the side to which the wall falls
    const map = shape(svg, "g", {transform: "translate(646 68)"});
    shape(map, "circle", {r: 38, class: "eq-map"});
    shape(map, "text", {y: -44, "text-anchor": "middle"}, "N");
    const turned = shape(map, "g", {transform: `rotate(${v.direction})`});
    shape(turned, "line", {y1: 28, y2: -24, class: "eq-trace-map", "marker-end": "url(#eq-tip)"});
    if (v.dip < 90) shape(turned, "line", {x2: 11, class: "eq-trace-map"});

    const size = v.length * (v.bottom - v.top) / Math.sin(v.dip * Math.PI / 180);
    this.querySelector(".eq-say").textContent =
      `This wall has an area of ${Math.round(size)} km². An earthquake that breaks all of it has a magnitude of about ${(4 + Math.log10(size)).toFixed(1)}.`;
    this.querySelector("code").textContent =
      `fault = waves.Fault.straight(\n    center=(37.67, -122.07),\n    direction=${v.direction},\n    length=${v.length}e3,\n    top=${v.top * 1000},\n` +
      `    bottom=${v.bottom * 1000},\n    dip=${v.dip},\n    type="${this.type}",\n)`;
  }
}

// What the figures of the break and of the motion share.
const quake = {magnitude: "6.8", seed: "1", listeners: new Set(), files: new Map()};
quake.key = () => quake.magnitude + "-" + quake.seed;
quake.choose = (part, value) => {
  quake[part] = value;
  quake.listeners.forEach(redraw => redraw());
};
quake.load = (folder, name, read) => {
  const url = new URL(folder + name, document.baseURI);
  if (url.origin !== location.origin) throw Error("Expected local data");
  if (!quake.files.has(url.href)) {
    quake.files.set(url.href, fetch(url).then(answer => {
      if (!answer.ok) throw Error(answer.statusText);
      return answer[read]();
    }));
  }
  return quake.files.get(url.href);
};
const quakeChoices = () =>
  choices("magnitude", "magnitude", [["6.5", "6.5"], ["6.8", "6.8"], ["7.1", "7.1"]], quake.magnitude) +
  choices("seed", "seed", [["1", "1"], ["2", "2"], ["3", "3"]], quake.seed);

class EarthquakeFigure extends HTMLElement {
  async connectedCallback() {
    if (this.data) return;
    try {
      this.data = await quake.load(this.getAttribute("src"), "earthquakes.json", "json");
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
      <div class="eq-play"><button type="button" data-play>Play</button>
        <input type="range" name="time" min="0" max="1" step="0.1" aria-label="Seconds since the break began"></div>
      <p class="eq-say"></p>
      <pre class="eq-code"><code></code></pre>`;
    this.time = this.querySelector("[name=time]");
    this.time.addEventListener("input", () => { this.stop(); this.paint(); });
    this.querySelector("[data-play]").addEventListener("click", () => this.timer ? this.stop() : this.play());
  }

  stop() {
    cancelAnimationFrame(this.timer);
    this.timer = null;
    this.querySelector("[data-play]").textContent = "Play";
  }

  play() {
    const begin = performance.now(), from = Number(this.time.value) >= Number(this.time.max) ? 0 : Number(this.time.value);
    this.querySelector("[data-play]").textContent = "Stop";
    const step = now => {
      const t = from + (now - begin) / 400; // 2.5 times faster than the earthquake
      this.time.value = Math.min(t, Number(this.time.max));
      this.paint();
      if (t < Number(this.time.max)) this.timer = requestAnimationFrame(step);
      else this.stop();
    };
    this.timer = requestAnimationFrame(step);
  }

  draw(run) {
    this.stop();
    const svg = this.querySelector("svg"), k = 6.2, columns = run.length, left = 360 - columns * k / 2, top = 22;
    svg.replaceChildren();
    this.cells = run.slip.map((slip, i) => shape(svg, "rect", {
      x: (left + (i % columns) * k).toFixed(1), y: (top + Math.floor(i / columns) * k).toFixed(1), width: k, height: k,
      style: `--slip:${Math.round(100 * Math.min(1, slip / LARGEST_SLIP))}%`}));
    shape(svg, "path", {class: "eq-star", transform: `translate(${left + run.start[0] * k} ${top + (run.start[1] - 3) * k})`,
      d: "M0-8 2.2-2.6 8-2.4 3.5 1.2 5 7 0 3.7-5 7-3.5 1.2-8-2.4-2.2-2.6z"});
    shape(svg, "text", {x: left - 6, y: top + 9, "text-anchor": "end"}, "3 km");
    shape(svg, "text", {x: left - 6, y: top + 12 * k, "text-anchor": "end"}, "15 km");
    shape(svg, "text", {x: 360, y: 14, "text-anchor": "middle"}, columns + " km");
    const bar = shape(shape(svg, "defs", {}), "linearGradient", {id: "eq-scale"});
    for (const p of [0, 50, 100]) shape(bar, "stop", {offset: p + "%", class: "eq-stop", style: `--slip:${p}%`});
    shape(svg, "rect", {x: 270, y: 114, width: 180, height: 9, class: "eq-bar"});
    shape(svg, "text", {x: 262, y: 123, "text-anchor": "end"}, "slip 0");
    shape(svg, "text", {x: 458, y: 123}, LARGEST_SLIP + " m");
    this.run = run;
    this.time.max = Math.ceil(Math.max(...run.times));
    this.time.value = this.time.max;
    this.paint();
    this.querySelector("code").textContent =
      `slip = waves.RandomSlip(magnitude=${quake.magnitude}, seed=${quake.seed})\nquake = waves.Earthquake(fault, slip)`;
  }

  paint() {
    const t = Number(this.time.value), run = this.run;
    let broken = 0;
    this.cells.forEach((cell, i) => {
      const done = run.times[i] <= t;
      broken += done;
      cell.setAttribute("class", !done ? "eq-whole" : t - run.times[i] < 1 && t < this.time.max ? "eq-now" : "eq-slip");
    });
    const mean = run.slip.reduce((a, b) => a + b) / run.slip.length;
    this.querySelector(".eq-say").textContent =
      `After ${t.toFixed(1)} s, ${Math.round(100 * broken / run.times.length)} % of the fault has broken. ` +
      `The slip is ${mean.toFixed(1)} m on average. The star marks the hypocenter, where the break starts.`;
  }
}

class EarthquakeMotion extends EarthquakeFigure {
  build() {
    this.place = this.data.along.length * this.data.across.length; // the site is the last one
    this.innerHTML = `
      ${quakeChoices()}
      <svg class="eq-places" viewBox="0 0 720 268" role="group" aria-label="Map of the places beside the fault"></svg>
      <div class="eq-pair">
        <svg class="eq-record" viewBox="0 0 400 220" role="img" aria-label="Velocity of the ground over time"></svg>
        <svg class="eq-spectrum" viewBox="0 0 300 220" role="img" aria-label="Response spectrum"></svg>
      </div>
      <p class="eq-say" aria-live="polite"></p>`;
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
    shape(map, "line", {class: "eq-line", x1: x(-run.length / 2), x2: x(run.length / 2), y1: y(0), y2: y(0)});
    shape(map, "text", {x: 360, y: 18, "text-anchor": "middle"}, `the fault, ${run.length} km`);
    for (const d of this.data.across) shape(map, "text", {x: 60, y: y(d) + 5, "text-anchor": "end"}, d + " km");
    const largest = Math.max(...run.peaks);
    run.peaks.forEach((peak, i) => {
      const [s, d] = this.where(i), site = i === run.peaks.length - 1;
      const g = shape(map, "g", {class: "eq-place", "data-place": i, tabindex: 0, role: "button", "aria-pressed": i === this.place,
        "aria-label": `${site ? "Our site, " : ""}${this.distance(i, run)} km from the fault, ${Math.round(peak)} cm/s`,
        transform: `translate(${x(s)} ${y(d)})`});
      shape(g, "circle", {r: 14, class: "eq-hit"});
      const size = 3.5 + 9 * Math.sqrt(peak / largest);
      if (site) shape(g, "rect", {x: -size, y: -size, width: 2 * size, height: 2 * size, class: "eq-dot"});
      else shape(g, "circle", {r: size, class: "eq-dot"});
      if (site) shape(g, "text", {y: size + 17, "text-anchor": "middle"}, "our site");
    });

    const peak = run.peaks[this.place];
    this.querySelector(".eq-say").textContent =
      `${this.place === run.peaks.length - 1 ? "Our site lies" : "This place lies"} ${this.distance(this.place, run)} km from the fault. ` +
      `The ground moves at most ${Math.round(peak)} cm/s across the direction of the fault. ` +
      "Thin lines are the other two earthquakes of the same magnitude.";
    this.spectrum(run);
    const key = quake.key();
    const file = await quake.load(this.getAttribute("src"), `velocity-${key}.bin`, "arrayBuffer");
    if (key === quake.key()) this.record(new Int16Array(file), peak, run.peaks.length);
  }

  axes(svg, w, h, title, below) {
    svg.replaceChildren();
    shape(svg, "text", {x: 40, y: 13}, title);
    shape(svg, "text", {x: (40 + w) / 2, y: h + 34, "text-anchor": "middle"}, below);
    shape(svg, "path", {class: "eq-axis", d: `M40 24V${h}H${w}`});
  }

  record(values, peak, places) {
    const svg = this.querySelector(".eq-record"), n = values.length / places, w = 392, h = 182;
    this.axes(svg, w, h, "Velocity of the ground (cm/s)", "Time since the break began (s)");
    const round = [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200].find(v => v >= peak) || 500, mid = 103, scale = 76 / round;
    for (const v of [-round, 0, round]) {
      shape(svg, "text", {x: 35, y: mid - v * scale + 5, "text-anchor": "end"}, v);
      shape(svg, "line", {class: "eq-grid", x1: 40, x2: w, y1: mid - v * scale, y2: mid - v * scale});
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
      shape(svg, "line", {class: "eq-grid", x1: 40, x2: w, y1: y(v), y2: y(v)});
    }
    for (const t of [0.5, 1, 2, 4, 8]) shape(svg, "text", {x: x(t), y: h + 17, "text-anchor": "middle"}, t);
    const curve = (values, cls) => shape(svg, "polyline", {class: cls, points: values.map((v, i) => `${x(T[i]).toFixed(1)},${y(v).toFixed(1)}`).join(" ")});
    all.forEach(values => curve(values, "eq-other"));
    curve(run.spectra[this.place], "eq-curve");
  }
}

customElements.define("earthquake-fault", EarthquakeFault);
customElements.define("earthquake-break", EarthquakeBreak);
customElements.define("earthquake-motion", EarthquakeMotion);
