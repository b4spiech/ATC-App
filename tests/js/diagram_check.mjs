// Runs static/diagram.js against a tiny fake DOM and prints where things end up.
// Used by tests/test_diagram_js.py.  Usage: node diagram_check.mjs <diagram.json> <runway> <phase>
import fs from "fs";
class El {
  constructor(t) { this.tag = t; this.attrs = {}; this.children = []; this.dataset = {}; this.textContent = ""; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  appendChild(c) { this.children.push(c); return c; }
  set innerHTML(v) { this.children = []; }
}
globalThis.document = { createElementNS: (_, t) => new El(t) };
let clock = 0, frames = [];
globalThis.performance = { now: () => clock };
globalThis.requestAnimationFrame = (f) => { frames.push(f); return 1; };
globalThis.cancelAnimationFrame = () => {};
const { createDiagram } = await import(new URL("../../static/diagram.js", import.meta.url));
const [file, rwy, phase] = process.argv.slice(2);
const diagram = JSON.parse(fs.readFileSync(file));
const svg = new El("svg");
const map = createDiagram(svg);
map.update({ phase, atis: { active_runway: rwy, wind_dir: 90, wind_kt: 8 }, position_text: "" }, diagram);
clock += 60000; let n = 0; while (frames.length && n++ < 100) frames.shift()(clock);
const plane = svg.children.filter((c) => c.tag === "g" && c.children[0]?.tag === "path").pop();
const m = plane.attrs.transform.match(/translate\(([-\d.]+) ([-\d.]+)\)/);
const labels = Object.fromEntries(svg.children.filter((c) => c.tag === "text" && c.dataset.end)
  .map((c) => [c.textContent, { x: +c.attrs.x, active: c.attrs.class.includes("active") }]));
console.log(JSON.stringify({ plane: { x: +m[1], y: +m[2] }, labels }));
