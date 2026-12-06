// Radio sound: makes controller audio sound like it came over a VHF aircraft radio.
// Chain: highpass 300 Hz -> lowpass 3 kHz -> light distortion -> compressor -> volume,
// plus band-limited static while receiving and a squelch "tail" at the end.
// All sounds are synthesized here; no audio files.

let ctx = null;

// Browsers only allow audio after the user clicks something; call this from a click.
export function unlockAudio() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
  if (ctx.state === "suspended") ctx.resume();
  return ctx;
}

function noiseBuffer(seconds) {
  const buf = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * seconds), ctx.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  return buf;
}

// A short burst of filtered noise: the click of a mic key or the squelch tail.
function burst(when, seconds, level) {
  const src = ctx.createBufferSource();
  src.buffer = noiseBuffer(seconds);
  const bp = ctx.createBiquadFilter();
  bp.type = "bandpass"; bp.frequency.value = 1800; bp.Q.value = 0.7;
  const g = ctx.createGain();
  g.gain.setValueAtTime(level, when);
  g.gain.exponentialRampToValueAtTime(0.001, when + seconds);
  src.connect(bp).connect(g).connect(ctx.destination);
  src.start(when);
  src.stop(when + seconds);
}

export function micClick() {
  unlockAudio();
  burst(ctx.currentTime, 0.04, 0.25);
}

function distortionCurve(amount) {
  const n = 1024, curve = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const x = (i * 2) / n - 1;
    curve[i] = ((1 + amount) * x) / (1 + amount * Math.abs(x));
  }
  return curve;
}

function b64ToArrayBuffer(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes.buffer;
}

let current = null;   // what's playing now, so it can be stopped

// The carrier (static) comes on this long before the voice, like a real radio keying up.
// It also gives a sleeping Bluetooth headset time to wake up, so the first word isn't lost.
const KEY_UP_S = 0.35;
const UNKEY_S = 0.15;    // silence after the last word, before the squelch tail

// Bluetooth headsets go to sleep when nothing plays and miss the start of the next sound.
// A constant, inaudible signal (about -80 dB) keeps them awake.
let keepAwakeNode = null;
export function keepAwake(on) {
  unlockAudio();
  if (on && !keepAwakeNode) {
    const src = ctx.createBufferSource();
    src.buffer = noiseBuffer(1); src.loop = true;
    const g = ctx.createGain(); g.gain.value = 0.0001;
    src.connect(g).connect(ctx.destination);
    src.start();
    keepAwakeNode = src;
  } else if (!on && keepAwakeNode) {
    keepAwakeNode.stop(); keepAwakeNode = null;
  }
}

export function stopAudio() {
  if (current) { try { current(); } catch {} current = null; }
  if (window.speechSynthesis) window.speechSynthesis.cancel();
}

// Play WAV audio (base64 or ArrayBuffer). staticLevel 0 = clean audio, 1 = lots of static.
// Resolves when the transmission (including the squelch tail) is over.
export async function playRadio(wav, { staticLevel = 0.3, volume = 1 } = {}) {
  unlockAudio();
  stopAudio();
  const data = typeof wav === "string" ? b64ToArrayBuffer(wav) : wav;
  const audio = await ctx.decodeAudioData(data.slice(0));
  const t0 = ctx.currentTime + 0.02;          // carrier on
  const t = t0 + KEY_UP_S;                   // voice starts

  const src = ctx.createBufferSource();
  src.buffer = audio;
  const out = ctx.createGain();
  out.gain.value = volume;
  out.connect(ctx.destination);

  let noise = null;
  if (staticLevel > 0) {
    const hp = ctx.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = 300;
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 3000;
    const shaper = ctx.createWaveShaper(); shaper.curve = distortionCurve(2 + staticLevel * 8);
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -24; comp.ratio.value = 6;
    src.connect(hp).connect(lp).connect(shaper).connect(comp).connect(out);

    noise = ctx.createBufferSource();
    noise.buffer = noiseBuffer(2); noise.loop = true;
    const nbp = ctx.createBiquadFilter(); nbp.type = "bandpass"; nbp.frequency.value = 1500; nbp.Q.value = 0.5;
    const ng = ctx.createGain(); ng.gain.value = 0.12 * staticLevel;
    noise.connect(nbp).connect(ng).connect(ctx.destination);
    noise.start(t0);
    burst(t0, 0.05, 0.3 * staticLevel + 0.05);                 // carrier comes on
  } else {
    src.connect(out);
  }

  src.start(t);
  const end = t + audio.duration + UNKEY_S;
  if (noise) noise.stop(end + 0.02);
  if (staticLevel > 0) burst(end, 0.18, 0.35 * staticLevel + 0.05);   // squelch tail

  return new Promise((resolve) => {
    let done = false;
    const finish = () => { if (!done) { done = true; current = null; resolve(); } };
    current = () => { try { src.stop(); noise?.stop(); } catch {} finish(); };
    src.onended = () => setTimeout(finish, (UNKEY_S + 0.2) * 1000);
  });
}

// Fallback: the browser's own voice. It can't go through the radio filter,
// so we just play squelch clicks around it.
export function speakBrowser(text, { rate = 1.1, staticLevel = 0.3 } = {}) {
  unlockAudio();
  stopAudio();
  return new Promise((resolve) => {
    if (!window.speechSynthesis) return resolve();
    if (staticLevel > 0) burst(ctx.currentTime, 0.05, 0.2);
    const u = new SpeechSynthesisUtterance(text);
    // (The browser voice can't be delayed precisely; "keep headset awake" covers Bluetooth.)
    u.rate = rate; u.lang = "en-US";
    u.onend = u.onerror = () => {
      if (staticLevel > 0) burst(ctx.currentTime, 0.18, 0.3);
      resolve();
    };
    current = () => { window.speechSynthesis.cancel(); resolve(); };
    window.speechSynthesis.speak(u);
  });
}

// ---------- Takeoff: a small propeller airplane going to full power ----------
// Synthesized (no audio files). A 4-cylinder engine at ~2,500 RPM fires ~83 times a second
// and a 2-blade prop passes at the same rate: that low buzz is the sound of a Cessna.
// Timeline (matches the map): power up 0-1.5 s, takeoff roll, liftoff ~2.5 s, then it
// climbs away: quieter and duller (less treble), pitch dropping a little (Doppler).
export function takeoffSound({ volume = 0.6 } = {}) {
  unlockAudio();
  const t = ctx.currentTime + 0.05, END = 6.5;
  const out = ctx.createGain();
  out.gain.setValueAtTime(0.0001, t);
  out.gain.exponentialRampToValueAtTime(0.35 * volume, t + 0.6);   // throttle in
  out.gain.linearRampToValueAtTime(0.6 * volume, t + 1.8);         // full power
  out.gain.setValueAtTime(0.6 * volume, t + 3.2);
  out.gain.exponentialRampToValueAtTime(0.0001, t + END);          // climbing away
  const tone = ctx.createBiquadFilter();                           // "far away" = less treble
  tone.type = "lowpass"; tone.Q.value = 0.7;
  tone.frequency.setValueAtTime(1400, t);
  tone.frequency.setValueAtTime(1400, t + 3);
  tone.frequency.exponentialRampToValueAtTime(260, t + END);
  tone.connect(out).connect(ctx.destination);

  // Engine: firing pulses (sawtooth) + the crankshaft half-order (square), slightly rough.
  const rpm = (o, mult) => {
    o.frequency.setValueAtTime(30 * mult, t);                        // idle
    o.frequency.exponentialRampToValueAtTime(83 * mult, t + 1.6);    // full power
    o.frequency.setValueAtTime(83 * mult, t + 3.2);
    o.frequency.linearRampToValueAtTime(76 * mult, t + END);         // Doppler as it leaves
  };
  const engine = ctx.createGain(); engine.gain.value = 0.5;
  const shaper = ctx.createWaveShaper(); shaper.curve = distortionCurve(4);
  engine.connect(shaper).connect(tone);
  const oscs = [];
  for (const [type, mult, level] of [["sawtooth", 1, 0.5], ["sawtooth", 1.007, 0.35],
                                       ["square", 0.5, 0.25], ["sawtooth", 2, 0.12]]) {
    const o = ctx.createOscillator(); o.type = type; rpm(o, mult);
    const g = ctx.createGain(); g.gain.value = level;
    o.connect(g).connect(engine); oscs.push(o);
  }
  // A little roughness: the firing isn't perfectly even.
  const lfo = ctx.createOscillator(); lfo.frequency.value = 7;
  const lfoDepth = ctx.createGain(); lfoDepth.gain.value = 0.12;
  lfo.connect(lfoDepth).connect(engine.gain); oscs.push(lfo);

  // Prop wash and wind: filtered noise that grows with speed.
  const wind = ctx.createBufferSource(); wind.buffer = noiseBuffer(2); wind.loop = true;
  const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.Q.value = 0.6;
  bp.frequency.setValueAtTime(500, t); bp.frequency.linearRampToValueAtTime(1100, t + 2.8);
  const wg = ctx.createGain();
  wg.gain.setValueAtTime(0.02, t); wg.gain.linearRampToValueAtTime(0.22, t + 2.6);
  wind.connect(bp).connect(wg).connect(tone);

  for (const o of oscs) { o.start(t); o.stop(t + END + 0.1); }
  wind.start(t); wind.stop(t + END + 0.1);
  return new Promise((resolve) => setTimeout(resolve, (END + 0.2) * 1000));
}
