// Airport map: draws any airport from the server's map data (app/airport.py `diagram`)
// and moves the airplane to match the flight phase. North is up; headings: 0 = north,
// 90 = east. Positions are given for Runway 27; for runways listed in `mirror_x_for` the
// AIRPLANE's positions and route flip left-right (e.g. Runway 9 in Level 1: taxi to the
// west end instead). The airport drawing itself never flips.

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
function activity(state, rwy) {
  const crossed = state.crossings_done?.length ? state.crossings_done[0].split("/")[0] : "";
  const cross = (state.crossing_runway || "").split("/")[0];
  const A = {
    PARKED: "Parked at Bad Brad Aviation",
    TAXI_REQUESTED: "Parked — read back your taxi clearance",
    TAXIING: crossed ? `Crossed Runway ${crossed} — taxiing to Runway ${rwy}`
                     : `Taxiing on Alpha toward Runway ${rwy}`,
    HOLDING_SHORT_CROSSING: `Holding short Runway ${cross || "?"} on Alpha`,
    RUNUP: `Engine run-up, Runway ${rwy}`,
    HOLDING_SHORT: `Holding short Runway ${rwy}`,
    LINE_UP_AND_WAIT: `Lined up on Runway ${rwy}, waiting`,
    CLEARED_FOR_TAKEOFF: `Cleared for takeoff, Runway ${rwy}`,
    DEPARTING: "Airborne! Climbing out on the upwind leg",
    CLOSED_TRAFFIC: "Crosswind leg, climbing to pattern altitude",
    DOWNWIND: "Midfield left downwind, 1,700 ft",
    BASE: "Left base",
    FINAL: `Final, Runway ${rwy}`,
    LANDED_ROLLOUT: `Rolling out on Runway ${rwy}`,
    EXITED_RUNWAY: "Clear of the runway on Alpha",
  };
  if (state.cleared_to_land && ["CLOSED_TRAFFIC", "DOWNWIND", "BASE", "FINAL"].includes(state.phase)) {
    return A[state.phase] + " — cleared to land";
  }
  return A[state.phase] || state.position_text;
}

export function createDiagram(svg) {
  let d = null, rwy = "27", mirror = false, pose = null, shownKey = null, anim = null, scale = 1;
  let plane = null, routeLine = null, activityEl = null, rwyLabels = [], windGroup = null;

  const mx = (x) => (mirror ? d.viewBox[2] - x : x);
  const mh = (h) => (mirror ? (360 - h) % 360 : h);
  const pt = ([x, y, h = 0]) => ({ x: mx(x), y, h: mh(h) });

  function draw(diagram) {
    d = diagram;
    // The airport is drawn as it really is, never mirrored: only the airplane's positions
    // and route (pt) flip for the other runway. (Flipping the airport once put the "27"
    // label on the Runway 9 end.)
    const mx = (x) => x;
    svg.innerHTML = "";
    svg.setAttribute("viewBox", d.viewBox.join(" "));
    const [, , w, h] = d.viewBox;
    el("rect", { x: 0, y: 0, width: w, height: h, fill: "#18221a" }, svg);

    // FBO ramp + building
    const ramp = d.ramp, b = d.fbo_building;
    el("rect", { x: ramp.x, y: ramp.y, width: ramp.w, height: ramp.h,
                 rx: 4, fill: "#3a3f44" }, svg);
    el("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 2,
                 fill: "#5a6a7a" }, svg);
    text(svg, mx(b.x + b.w / 2), b.y - 8, ramp.label, { class: "map-label", "text-anchor": "middle" });

    // Run-up pads
    for (const [x, y] of d.runups) {
      el("rect", { x: mx(x) - 22, y: y - 12, width: 44, height: 24, rx: 4, fill: "#3a3f44" }, svg);
      text(svg, mx(x), y - 18, "run-up", { class: "map-small", "text-anchor": "middle" });
    }

    // Taxiways (gray pavement, then yellow centerlines on top)
    const line = (pts) => pts.map(([x, y]) => `${mx(x)},${y}`).join(" ");
    for (const t of d.taxiways) {
      el("polyline", { points: line(t.points), fill: "none", stroke: "#3a3f44", "stroke-width": 16,
                       "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    }
    for (const t of d.taxiways) {
      el("polyline", { points: line(t.points), fill: "none", stroke: "#e8c33a", "stroke-width": 1.2 }, svg);
    }
    for (const sgn of d.taxiway_signs) {
      el("rect", { x: mx(sgn.x) - 9, y: sgn.y - 11, width: 18, height: 14, fill: "#111", stroke: "#f2c200" }, svg);
      text(svg, mx(sgn.x), sgn.y, sgn.text, { class: "map-sign", "text-anchor": "middle" });
    }

    // Traffic pattern (Level 3): dashed track with the leg names
    if (d.pattern) {
      const P = d.pattern;
      el("polyline", { points: P.points.map(([x, y]) => `${mx(x)},${y}`).join(" "), fill: "none",
                       stroke: "#6cb6ff", "stroke-width": 1.5, "stroke-dasharray": "6 6",
                       "stroke-opacity": 0.7, "stroke-linejoin": "round" }, svg);
      for (const l of P.labels) text(svg, mx(l.x), l.y, l.text, { class: "map-small", "text-anchor": "middle", style: "fill:#6cb6ff" });
      for (const m of P.marks || []) {
        el("line", { x1: mx(m.x), y1: m.y - 6, x2: mx(m.x), y2: m.y + 6, stroke: "#6cb6ff", "stroke-width": 2 }, svg);
        text(svg, mx(m.x), m.y - 10, m.text, { class: "map-small", "text-anchor": "middle", style: "fill:#6cb6ff" });
      }
      if (P.note) text(svg, w / 2, 240, P.note, { class: "map-small", "text-anchor": "middle" });
    }

    // Route highlight (under the runways and the airplane)
    routeLine = el("polyline", { points: "", fill: "none", stroke: "#39d98a", "stroke-width": 4,
                                 "stroke-opacity": 0.7, "stroke-dasharray": "8 5",
                                 "stroke-linejoin": "round" }, svg);

    // Runways: edge, surface, centerline
    for (const r of d.runways) {
      const x1 = mx(r.x1), x2 = mx(r.x2);
      el("line", { x1, y1: r.y1, x2, y2: r.y2, stroke: "#cfd6db", "stroke-width": r.width + 2 }, svg);
    }
    for (const r of d.runways) {
      const x1 = mx(r.x1), x2 = mx(r.x2);
      el("line", { x1, y1: r.y1, x2, y2: r.y2, stroke: "#2b2f33", "stroke-width": r.width }, svg);
      const len = Math.hypot(x2 - x1, r.y2 - r.y1), ux = (x2 - x1) / len, uy = (r.y2 - r.y1) / len;
      el("line", { x1: x1 + ux * 30, y1: r.y1 + uy * 30, x2: x2 - ux * 30, y2: r.y2 - uy * 30,
                   stroke: "#fff", "stroke-width": 1.5, "stroke-dasharray": "14 10" }, svg);
      if (r.caption) {
        text(svg, w / 2 - 40, r.y1 + r.width / 2 + 16, r.caption, { class: "map-small", "text-anchor": "middle" });
      }
    }
    rwyLabels = d.runway_labels.map((l) => {
      const t = text(svg, mx(l.x), l.y, l.end, { class: "map-rwy", "text-anchor": "middle" });
      t.dataset.end = l.end;
      return t;
    });

    // Hold-short markings: two solid lines on the taxiway side, two dashed on the runway side
    for (const hs of d.hold_shorts) {
      const toward = hs.toward;
      const x = mx(hs.x), y = hs.y;
      const sign = toward === "s" || toward === "e" ? 1 : -1;
      for (const [k, dash] of [[-4, ""], [-1, ""], [2, "3 2"], [5, "3 2"]]) {
        const o = k * sign;
        const a = toward === "s" || toward === "n"
          ? { x1: x - 8, y1: y + o, x2: x + 8, y2: y + o }
          : { x1: x + o, y1: y - 8, x2: x + o, y2: y + 8 };
        el("line", { ...a, stroke: "#f2c200", "stroke-width": 1.4, "stroke-dasharray": dash }, svg);
      }
    }

    // North arrow
    const n = el("g", { transform: "translate(28 34)" }, svg);
    el("path", { d: "M0 -16 L7 6 L0 1 L-7 6 Z", fill: "#dfe6ea" }, n);
    text(n, 0, 20, "N", { class: "map-small", "text-anchor": "middle" });

    windGroup = el("g", { transform: `translate(${w - 50} 40)` }, svg);

    // Airplane (drawn pointing north; rotated by heading)
    plane = el("g", {}, svg);
    el("path", {
      d: "M0 -13 L2 -6 L2 -2 L12 3 L12 6 L2 3 L1.5 9 L5 12 L5 14 L0 12.5 L-5 14 L-5 12 L-1.5 9 L-2 3 L-12 6 L-12 3 L-2 -2 L-2 -6 Z",
      fill: "#ffb547", stroke: "#1a1a1a", "stroke-width": 0.8,
    }, plane);

    activityEl = text(svg, w / 2, h - 12, "", { class: "map-activity", "text-anchor": "middle" });
    pose = null;
    shownKey = null;
    scale = 1;
  }

  function place(p, s = scale) {
    scale = s;
    plane.setAttribute("transform", `translate(${p.x} ${p.y}) rotate(${p.h}) scale(${s})`);
  }

  // Bigger airplane = higher up. Climb speeds up (takeoff roll); "out" slows down (rollout).
  function animate(pts, secs, { climb = false, ease = "", to = 1 } = {}) {
    const from = scale;
    if (anim) cancelAnimationFrame(anim);
    const segs = [];
    let total = 0;
    for (let i = 1; i < pts.length; i++) {
      const len = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
      segs.push(len); total += len;
    }
    const t0 = performance.now();
    const step = (now) => {
      const lin = Math.min(1, (now - t0) / (secs * 1000));
      let f = lin;
      if (climb || ease === "in") f = f * f;            // speed up on the takeoff roll
      else if (ease === "out") f = 1 - (1 - f) * (1 - f);   // slow down after touchdown
      let dist = f * total, i = 0;
      while (i < segs.length - 1 && dist > segs[i]) { dist -= segs[i]; i++; }
      const a = pts[i], b = pts[i + 1], k = segs[i] ? dist / segs[i] : 1;
      const h = (Math.atan2(b.x - a.x, -(b.y - a.y)) * 180) / Math.PI;
      pose = { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, h };
      place(pose, from + (to - from) * lin);
      if (lin < 1) anim = requestAnimationFrame(step);
      else if (!climb) { pose = { ...pts[pts.length - 1] }; place(pose, to); }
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
    if (!d || diagram !== d || newRwy !== rwy) {
      rwy = newRwy;
      mirror = (diagram.mirror_x_for || []).includes(rwy);
      draw(diagram);
    }
    for (const lbl of rwyLabels) lbl.setAttribute("class", lbl.dataset.end === rwy ? "map-rwy active" : "map-rwy");
    drawWind(state.atis);
    activityEl.textContent = activity(state, rwy);

    // Show the cleared taxi route while it's in use.
    const taxiing = ["TAXI_REQUESTED", "TAXIING", "HOLDING_SHORT_CROSSING", "RUNUP"].includes(state.phase);
    routeLine.setAttribute("points", taxiing
      ? d.route.map((p) => { const q = pt(p); return `${q.x},${q.y}`; }).join(" ") : "");

    let key = state.phase;
    if (key === "TAXIING" && state.crossings_done?.length && d.poses.TAXIING_AFTER_CROSSING) {
      key = "TAXIING_AFTER_CROSSING";
    }
    const target = d.poses[key];
    if (!target || key === shownKey) return;   // already there (or on the way)
    const first = shownKey === null;
    shownKey = key;
    const size = target.scale ?? (target.climb ? 1.5 : 1);
    const end = pt(target.to || target.path[target.path.length - 1]);
    // Already there (e.g. "line up and wait", then "cleared for takeoff" on the same spot)?
    const there = pose && Math.hypot(pose.x - end.x, pose.y - end.y) < 3;
    if (target.path && !first && !there) {
      animate(target.path.map(pt), target.secs, { climb: target.climb, ease: target.ease, to: size });
    } else {
      if (anim) cancelAnimationFrame(anim);
      pose = end;
      place(pose, size);
    }
  }

  return { update };
}
