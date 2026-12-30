// Figures of the article "Verification of the Earthquake Simulations in Femora": records of others with
// the records of Femora over them, and the fault of 1906 as it breaks.
import {shape, choices, load, playControls, Player} from "./figure-tools.js";

const short = value => String(Number(value.toPrecision(2)));

// <record-figure src="records.json" case-name="earthquake" place-name="distance">
// The file has cases, each with places; a place holds the records of others and, last, the one of Femora
// as whole numbers, where 1000 is the largest value. A file with a line has a map to choose the place on.
class RecordFigure extends HTMLElement {
  async connectedCallback() {
    if (this.data) return;
    try {
      this.data = await load(this.getAttribute("src"));
    } catch (error) {
      console.error("Cannot display the records", error);
      return; // the text inside the element stays
    }
    this.chosen = {case: 0, place: Number(this.getAttribute("place")) || 0};
    this.addEventListener("click", event => this.choose(event));
    this.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") this.choose(event);
    });
    new ResizeObserver(([entry]) => {
      if (Math.abs(entry.contentRect.width - this.width) > 1) this.draw();
    }).observe(this);
    this.draw();
  }

  choose(event) {
    const node = event.target.closest("[data-case], [data-place]");
    if (!node || (event.type === "keydown" && node.localName === "button")) return;
    event.preventDefault();
    const part = node.dataset.case === undefined ? "place" : "case", value = node.dataset[part];
    this.chosen[part] = Number(value);
    if (part === "case") this.chosen.place = 0;
    this.draw();
    this.querySelector(`[data-${part}="${value}"]`).focus({preventScroll: true});
  }

  draw() {
    const {cases, line} = this.data, now = cases[this.chosen.case], place = now.places[this.chosen.place];
    const buttons = (part, list) => choices(part, this.getAttribute(part + "-name") || part,
      list.map((item, i) => [String(i), item.label]), String(this.chosen[part]));
    this.width = this.clientWidth;
    this.innerHTML = `
      ${cases.length > 1 ? buttons("case", cases) : ""}
      ${line || now.places.length < 2 ? "" : buttons("place", now.places)}
      <div class="fig-legend"><span>${now.by}</span><span>Femora</span></div>
      <div class="${line ? "record-with-map" : ""}">
        ${line ? '<svg class="fig-map" role="group" aria-label="Map of the places"></svg>' : ""}
        <svg class="fig-records" role="img" aria-label="Records of ${now.by} and of Femora, ${place.label}"></svg>
      </div>
      <p class="fig-say" aria-live="polite">${place.say || now.say || ""}</p>`;
    if (line) this.map(this.querySelector(".fig-map"), now.places);
    this.records(this.querySelector(".fig-records"), now, place);
  }

  // Three records below each other, all drawn to the same scale.
  records(svg, now, {rows, t0, dt, peak}) {
    const w = svg.clientWidth, h = this.data.line ? 112 : 96, left = 52, n = rows[0][0].length, span = (n - 1) * dt;
    svg.setAttribute("viewBox", `0 0 ${w} ${3 * h + 40}`);
    const x = t => left + (w - left - 4) * (t - t0) / span;
    const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find(s => span / s <= (w < 420 ? 5 : 8));
    now.parts.forEach((part, k) => {
      const mid = (k + 0.5) * h + 8, scale = (h - 26) / 2000;
      for (const v of [-1, 0, 1]) {
        const y = mid - v * 1000 * scale;
        shape(svg, "line", {class: "fig-grid", x1: left, x2: w - 4, y1: y, y2: y});
        shape(svg, "text", {x: left - 6, y: y + 5, "text-anchor": "end"}, v ? short(v * peak).replace("-", "−") : 0);
      }
      rows.forEach((row, i) => shape(svg, "polyline", {
        class: i === rows.length - 1 ? "fig-ours" : rows.length > 2 ? "fig-team" : "fig-other",
        points: row[k].map((v, j) => `${x(t0 + j * dt).toFixed(1)},${(mid - v * scale).toFixed(1)}`).join(" ")}));
      shape(svg, "text", {x: w - 6, y: mid - 1000 * scale + 13, "text-anchor": "end"}, `${part} (${now.unit})`);
    });
    for (let t = Math.ceil(t0 / step) * step; t <= t0 + span + 1e-6; t += step) {
      shape(svg, "text", {x: x(t), y: 3 * h + 18, "text-anchor": "middle"}, t);
    }
    shape(svg, "text", {x: (left + w) / 2, y: 3 * h + 37, "text-anchor": "middle"}, "Time (s)");
  }

  // Lengths in km, north is up.
  map(svg, places) {
    const w = svg.clientWidth, h = Math.max(300, Math.min(376, 1.2 * w)), {line, coast = [], names} = this.data;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    const xs = places.map(p => p.x), ys = places.map(p => p.y), size = Math.max(Math.max(...xs) - Math.min(...xs), 1);
    const k = Math.min((w - (names ? 90 : 40)) / size, (h - 70) / (Math.max(...ys) - Math.min(...ys)));
    const mx = (Math.max(...xs) + Math.min(...xs)) / 2 + (names ? 28 / k : 0), my = (Math.max(...ys) + Math.min(...ys)) / 2;
    const x = v => w / 2 + k * (v - mx), y = v => h / 2 - 8 - k * (v - my);
    const id = "clip" + Math.random().toString(36).slice(2), inside = shape(svg, "g", {"clip-path": `url(#${id})`});
    shape(shape(svg, "clipPath", {id}), "rect", {width: w, height: h});
    const path = list => list.map(p => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
    for (const part of coast) shape(inside, "polyline", {class: "fig-coast", points: path(part)});
    shape(inside, "polyline", {class: "fig-fault", points: path(line)});
    places.forEach((p, i) => {
      const g = shape(svg, "g", {class: "fig-place", "data-place": i, tabindex: 0, role: "button",
        "aria-pressed": i === this.chosen.place, "aria-label": p.label, transform: `translate(${x(p.x)} ${y(p.y)})`});
      shape(g, "circle", {r: 13, class: "fig-hit"});
      shape(g, "circle", {r: 6, class: "fig-dot"});
      if (names) shape(g, "text", {x: 11, y: 5}, p.name);
    });
    shape(svg, "path", {class: "fig-axis", d: `M6 ${h - 22}v5h${10 * k}v-5`});
    shape(svg, "text", {x: 6, y: h - 27}, "10 km");
  }
}

// <rupture-figure src="rupture.json">: the San Andreas Fault seen from the side while it breaks in 1906.
class RuptureFigure extends HTMLElement {
  async connectedCallback() {
    if (this.data) return;
    try {
      this.data = await load(this.getAttribute("src"));
    } catch (error) {
      console.error("Cannot display the fault", error);
      return;
    }
    this.innerHTML = `
      <svg viewBox="0 0 860 158" role="img" aria-label="The fault seen from the side, coloured by its slip"></svg>
      ${playControls}<p class="fig-say"></p>`;
    const {slip, start, cell, depth, places, hypocenter, most} = this.data, columns = slip[0].length;
    const svg = this.querySelector("svg"), left = 46, k = (860 - left) / columns, high = 74 / slip.length, top = 26;
    this.times = start.flat();
    this.cells = slip.flatMap((row, i) => row.map((value, j) => shape(svg, "rect", {
      x: (left + j * k).toFixed(2), y: (top + i * high).toFixed(2), width: (k + 0.3).toFixed(2), height: (high + 0.3).toFixed(2),
      style: `--slip:${Math.round(100 * Math.min(1, value / most))}%`})));
    this.state = [];
    for (const [name, km, anchor] of places) {
      shape(svg, "line", {class: "fig-axis", x1: left + km / cell * k, x2: left + km / cell * k, y1: top - 8, y2: top});
      shape(svg, "text", {x: left + km / cell * k, y: top - 12, "text-anchor": anchor}, name);
    }
    shape(svg, "text", {x: left - 6, y: top + 11, "text-anchor": "end"}, "0 km");
    shape(svg, "text", {x: left - 6, y: top + 74, "text-anchor": "end"}, depth + " km");
    shape(svg, "path", {class: "fig-star", d: "M0-8 2.2-2.6 8-2.4 3.5 1.2 5 7 0 3.7-5 7-3.5 1.2-8-2.4-2.2-2.6z",
      transform: `translate(${left + hypocenter[0] / cell * k} ${top + 74 * hypocenter[1] / depth})`});
    const bar = shape(shape(svg, "defs", {}), "linearGradient", {id: "rupture-scale"});
    for (const p of [0, 50, 100]) shape(bar, "stop", {offset: p + "%", class: "fig-stop", style: `--slip:${p}%`});
    shape(svg, "rect", {x: 360, y: 128, width: 180, height: 9, class: "fig-bar", fill: "url(#rupture-scale)"});
    shape(svg, "text", {x: 352, y: 137, "text-anchor": "end"}, "slip 0");
    shape(svg, "text", {x: 548, y: 137}, most + " m or more");
    const end = Math.ceil(Math.max(...this.times));
    this.player = new Player(this, time => this.paint(time), 10);
    this.player.show(end, end);
  }

  paint(time) {
    const {slip, length} = this.data, columns = slip[0].length, broken = new Set();
    this.cells.forEach((node, i) => {
      const since = time - this.times[i];
      if (since >= 0) broken.add(i % columns);
      const state = since < 0 ? "fig-whole" : since < 2 && time < this.player.end ? "fig-now" : "fig-slip";
      if (state !== this.state[i]) node.setAttribute("class", this.state[i] = state);
    });
    this.querySelector(".fig-say").textContent =
      `After ${Math.round(time)} s, the break is ${Math.round(broken.size / columns * length)} km long.`;
  }
}

customElements.define("record-figure", RecordFigure);
customElements.define("rupture-figure", RuptureFigure);
