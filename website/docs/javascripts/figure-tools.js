// What the figures of the articles share: SVG shapes, buttons, data files and the Play button.
export function shape(parent, tag, attrs, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

export function choices(name, text, options, chosen) {
  const buttons = options.map(([value, label]) =>
    `<button type="button" data-${name}="${value}" aria-pressed="${value === chosen}">${label}</button>`);
  return `<div class="fig-choices" role="group" aria-label="${text}"><span>${text}</span>${buttons.join("")}</div>`;
}

const files = new Map();

export function load(path, read = "json") {
  const url = new URL(path, document.baseURI);
  if (url.origin !== location.origin) throw Error("Expected local data");
  if (!files.has(url.href)) {
    files.set(url.href, fetch(url).then(answer => {
      if (!answer.ok) throw Error(answer.statusText);
      return answer[read]();
    }));
  }
  return files.get(url.href);
}

export const playControls = `<div class="fig-play"><button type="button">Play</button>
  <input type="range" min="0" max="1" step="0.1" aria-label="Seconds since the break began"></div>`;

// The Play button and its slider: calls paint(seconds), `speed` times faster than the earthquake.
export class Player {
  constructor(host, paint, speed) {
    this.button = host.querySelector(".fig-play button");
    this.slider = host.querySelector(".fig-play input");
    this.paint = paint;
    this.speed = speed;
    this.slider.addEventListener("input", () => { this.stop(); paint(this.time); });
    this.button.addEventListener("click", () => this.timer ? this.stop() : this.play());
  }

  get time() { return Number(this.slider.value); }
  get end() { return Number(this.slider.max); }

  show(time, end = this.end) {
    this.slider.max = end;
    this.slider.value = time;
    this.paint(this.time);
  }

  stop() {
    cancelAnimationFrame(this.timer);
    this.timer = null;
    this.button.textContent = "Play";
  }

  play() {
    const begin = performance.now(), from = this.time >= this.end ? 0 : this.time;
    this.button.textContent = "Stop";
    const step = now => {
      const time = from + (now - begin) / 1000 * this.speed;
      this.show(Math.min(time, this.end));
      if (time < this.end) this.timer = requestAnimationFrame(step);
      else this.stop();
    };
    this.timer = requestAnimationFrame(step);
  }
}
