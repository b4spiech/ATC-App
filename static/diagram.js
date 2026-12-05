// Airport map: draws the airport from the server's coordinates and moves the airplane
// to match the flight phase. North is up; headings: 0 = north, 90 = east.

const NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

function text(parent, x, y, str, attrs = {}) {
  const t = el("text", { x, y, ...attrs }, parent);
  t.textContent = str;
  return t;
}

// What the airplane is doing, in plain words.
const ACTIVITY = {
  PARKED: "Parked at Bad Brad Aviation",
  TAXI_REQUESTED: "Parked — read back your taxi clearance",
  TAXIING: "Taxiing on Alpha to Runway {rwy}",
  RUNUP: "Engine run-up, Runway {rwy}",
  HOLDING_SHORT: "Holding short Runway {rwy}",
  LINE_UP_AND_WAIT: "Lined up on Runway {rwy}, waiting",
  CLEARED_FOR_TAKEOFF: "Cleared for takeoff, Runway {rwy}",
  DEPARTING: "Airborne! Climbing out",
};

export function createDiagram(svg) {
  let d = null, rwy = "27", pose = null, shownPhase = null, anim = null, plane = null, routeLine = null;
  let activityEl = null, rwyLabels = {}, windGroup = null;

  // Mirror the layout for Runway 9 departures (everything happens at the west end).
  const mx = (x) => (rwy === "9" ? d.viewBox[2] - x : x);
  const mh = (h) => (rwy === "9" ? (360 - h) % 360 : h);
  const P = (x, y, h) => ({ x: mx(x), y, h: mh(h) });

  // Poses for each phase, written for Runway 27 (east end); mirrored for Runway 9.
  function poses() {
    const t = d.taxiway, r = d.runway, ramp = d.ramp;
    const rampSpot = P(ramp.connector_x, ramp.y + ramp.h / 2, 180);
    const end = t.connectors.east;
    const [rux, ruy] = d.runup.east;
    const hold = P(end, d.hold_short_y - 8, 180);
    const lineup = P(r.x2 - 18, r.y, 270);
    return {
      PARKED: { to: rampSpot },
      TAXI_REQUESTED: { to: rampSpot },
      TAXIING: { path: [rampSpot, P(ramp.connector_x, t.y, 90), P(rux - 30, t.y, 90)], secs: 5 },
      RUNUP: { path: [P(rux - 30, t.y, 90), P(rux, ruy, 45)], secs: 1.5 },
      HOLDING_SHORT: { path: [P(rux, ruy, 90), P(end, t.y, 135), hold], secs: 2 },
      LINE_UP_AND_WAIT: { path: [hold, P(end, r.y, 225), lineup], secs: 2 },
      CLEARED_FOR_TAKEOFF: { to: lineup },
      DEPARTING: { path: [lineup, P(r.x1 + 140, r.y, 270), P(r.x1 - 10, r.y - 70, 270)],
                   secs: 4, climb: true },
    };
  }

  function draw(diagram) {
    d = diagram;
    svg.innerHTML = "";
    svg.setAttribute("viewBox", d.viewBox.join(" "));
    const [, , W, H] = d.viewBox;
    el("rect", { x: 0, y: 0, width: W, height: H, fill: "#18221a" }, svg);

    // FBO ramp + building
    const ramp = d.ramp, b = d.fbo_building, t = d.taxiway, r = d.runway;
    el("rect", { x: ramp.x, y: ramp.y, width: ramp.w, height: ramp.h, rx: 4, fill: "#3a3f44" }, svg);
    el("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 2, fill: "#5a6a7a" }, svg);
    text(svg, b.x + b.w / 2, b.y - 8, ramp.label, { class: "map-label", "text-anchor": "middle" });
    el("line", { x1: ramp.connector_x, y1: ramp.y + ramp.h, x2: ramp.connector_x, y2: t.y,
                 stroke: "#3a3f44", "stroke-width": 14 }, svg);

    // Run-up pads
    for (const [x, y] of Object.values(d.runup)) {
      el("rect", { x: x - 22, y: y - 12, width: 44, height: 24, rx: 4, fill: "#3a3f44" }, svg);
    }
    text(svg, d.runup.west[0], d.runup.west[1] - 18, "run-up", { class: "map-small", "text-anchor": "middle" });
    text(svg, d.runup.east[0], d.runup.east[1] - 18, "run-up", { class: "map-small", "text-anchor": "middle" });

    // Taxiway Alpha + connectors to both runway ends
    el("line", { x1: t.x1, y1: t.y, x2: t.x2, y2: t.y, stroke: "#3a3f44", "stroke-width": 16,
                 "stroke-linecap": "round" }, svg);
    for (const x of Object.values(t.connectors)) {
      el("line", { x1: x, y1: t.y, x2: x, y2: r.y - r.width / 2, stroke: "#3a3f44", "stroke-width": 16 }, svg);
    }
    el("line", { x1: t.x1, y1: t.y, x2: t.x2, y2: t.y, stroke: "#e8c33a", "stroke-width": 1.2 }, svg);
    for (const x of Object.values(t.connectors)) {
      el("line", { x1: x, y1: t.y, x2: x, y2: r.y - r.width / 2, stroke: "#e8c33a", "stroke-width": 1.2 }, svg);
      // Hold-short markings: two solid + two dashed yellow lines across the connector
      for (const [dy, dash] of [[-4, ""], [-1, ""], [2, "3 2"], [5, "3 2"]]) {
        el("line", { x1: x - 8, y1: d.hold_short_y + dy, x2: x + 8, y2: d.hold_short_y + dy,
                     stroke: "#f2c200", "stroke-width": 1.4, "stroke-dasharray": dash }, svg);
      }
    }
    // Taxiway signs
    for (const x of [(t.x1 + t.x2) / 2 - 90, (t.x1 + t.x2) / 2 + 90]) {
      el("rect", { x: x - 9, y: t.y - 26, width: 18, height: 14, fill: "#111", stroke: "#f2c200" }, svg);
      text(svg, x, t.y - 15, t.name, { class: "map-sign", "text-anchor": "middle" });
    }

    // Route highlight (drawn under the airplane)
    routeLine = el("polyline", { points: "", fill: "none", stroke: "#39d98a", "stroke-width": 4,
                                 "stroke-opacity": 0.7, "stroke-dasharray": "8 5",
                                 "stroke-linejoin": "round" }, svg);

    // Runway
    el("rect", { x: r.x1, y: r.y - r.width / 2, width: r.x2 - r.x1, height: r.width,
                 fill: "#2b2f33", stroke: "#cfd6db", "stroke-width": 1 }, svg);
    el("line", { x1: r.x1 + 40, y1: r.y, x2: r.x2 - 40, y2: r.y, stroke: "#fff",
                 "stroke-width": 1.5, "stroke-dasharray": "14 10" }, svg);
    // Runway numbers just outside each end, upright so they're easy to read.
    rwyLabels["9"] = text(svg, r.x1 - 20, r.y + 5, "9", { class: "map-rwy", "text-anchor": "middle" });
    rwyLabels["27"] = text(svg, r.x2 + 22, r.y + 5, "27", { class: "map-rwy", "text-anchor": "middle" });
    text(svg, (r.x1 + r.x2) / 2, r.y + r.width / 2 + 16, "RUNWAY 9 – 27 · 5,000 ft",
         { class: "map-small", "text-anchor": "middle" });

    // North arrow
    const n = el("g", { transform: "translate(28 34)" }, svg);
    el("path", { d: "M0 -16 L7 6 L0 1 L-7 6 Z", fill: "#dfe6ea" }, n);
    text(n, 0, 20, "N", { class: "map-small", "text-anchor": "middle" });

    // Wind arrow (filled in by update)
    windGroup = el("g", { transform: `translate(${W - 50} 40)` }, svg);

    // Airplane (drawn pointing north; rotated by heading)
    plane = el("g", {}, svg);
    el("path", {
      d: "M0 -13 L2 -6 L2 -2 L12 3 L12 6 L2 3 L1.5 9 L5 12 L5 14 L0 12.5 L-5 14 L-5 12 L-1.5 9 L-2 3 L-12 6 L-12 3 L-2 -2 L-2 -6 Z",
      fill: "#ffb547", stroke: "#1a1a1a", "stroke-width": 0.8,
    }, plane);

    activityEl = text(svg, W / 2, H - 14, "", { class: "map-activity", "text-anchor": "middle" });
    pose = null;
    shownPhase = null;
  }

  function place(p, scale = 1) {
    plane.setAttribute("transform", `translate(${p.x} ${p.y}) rotate(${p.h}) scale(${scale})`);
  }

  function animate(path, secs, climb) {
    if (anim) cancelAnimationFrame(anim);
    // Start from where the airplane is now if it's close to the path start.
    const pts = path.slice();
    const segs = [];
    let total = 0;
    for (let i = 1; i < pts.length; i++) {
      const len = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
      segs.push(len); total += len;
    }
    const t0 = performance.now();
    const step = (now) => {
      let f = Math.min(1, (now - t0) / (secs * 1000));
      if (climb) f = f * f;  // accelerate on the takeoff roll
      let dist = f * total, i = 0;
      while (i < segs.length - 1 && dist > segs[i]) { dist -= segs[i]; i++; }
      const a = pts[i], b = pts[i + 1], k = segs[i] ? dist / segs[i] : 1;
      const h = (Math.atan2(b.x - a.x, -(b.y - a.y)) * 180) / Math.PI;
      const scale = climb && i === segs.length - 1 ? 1 + 0.5 * k : 1;
      pose = { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, h };
      place(pose, scale);
      if (f < 1) anim = requestAnimationFrame(step);
      else if (!climb) { pose = { ...pts[pts.length - 1] }; place(pose); }
    };
    anim = requestAnimationFrame(step);
  }

  function drawWind(atis) {
    windGroup.innerHTML = "";
    el("circle", { r: 20, fill: "none", stroke: "#4a555e" }, windGroup);
    if (atis.wind_kt < 3) {
      text(windGroup, 0, 4, "CALM", { class: "map-small", "text-anchor": "middle" });
    } else {
      // Arrow points the way the wind is blowing (from wind_dir toward the opposite side).
      const g = el("g", { transform: `rotate(${(atis.wind_dir + 180) % 360})` }, windGroup);
      el("path", { d: "M0 -16 L6 -4 L2 -4 L2 14 L-2 14 L-2 -4 L-6 -4 Z", fill: "#6cb6ff" }, g);
    }
    const label = atis.wind_kt < 3 ? "wind calm"
      : `${String(atis.wind_dir).padStart(3, "0")}° @ ${atis.wind_kt}${atis.gust_kt ? "G" + atis.gust_kt : ""}`;
    text(windGroup, 0, 34, label, { class: "map-small", "text-anchor": "middle" });
  }

  function update(state, diagram) {
    const newRwy = state.atis.active_runway;
    if (!d || diagram !== d || newRwy !== rwy) { rwy = newRwy; draw(diagram); }
    for (const [end, lbl] of Object.entries(rwyLabels)) {
      lbl.setAttribute("class", end === rwy ? "map-rwy active" : "map-rwy");
    }
    drawWind(state.atis);
    activityEl.textContent = (ACTIVITY[state.phase] || state.position_text).replace("{rwy}", rwy);

    // Show the cleared taxi route while it's in use.
    const P0 = poses();
    if (["TAXI_REQUESTED", "TAXIING", "RUNUP"].includes(state.phase)) {
      const route = [...P0.TAXIING.path, ...P0.HOLDING_SHORT.path.slice(1)];
      routeLine.setAttribute("points", route.map((p) => `${p.x},${p.y}`).join(" "));
    } else {
      routeLine.setAttribute("points", "");
    }

    const target = P0[state.phase];
    if (!target) return;
    if (state.phase === shownPhase) return;   // already there (or on the way)
    const first = shownPhase === null;
    shownPhase = state.phase;
    plane.setAttribute("opacity", "1");
    if (target.path && !first) animate(target.path, target.secs, target.climb);
    else {
      if (anim) cancelAnimationFrame(anim);
      pose = { ...(target.to || target.path[target.path.length - 1]) };
      place(pose, target.climb ? 1.5 : 1);
    }
  }

  return { update };
}
