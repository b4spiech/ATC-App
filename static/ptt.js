// Push-to-talk: hold the button (or the SPACE BAR), talk, let go.
//
// Two ways to turn speech into text:
//  - "server":  record audio here and send it to the server (OpenAI gpt-transcribe).
//  - "browser": the browser's own speech recognition (Chrome/Edge). Free, less accurate.
//
// People start talking the instant they press, and let go on their last word. So:
//  - server mode keeps the mic open and holds the last PREROLL_MS of audio in memory (in
//    this page only; nothing is sent until you press). A transmission starts that far
//    BEFORE the press and runs TAIL_MS after the release.
//  - browser mode can't do that (the browser's recognizer only hears audio after it
//    starts, which takes up to a second). It tells you when it's listening (the mic click),
//    keeps going TAIL_MS after the release, and restarts itself if it stops mid-call.

const MIN_MS = 300;       // shorter presses are a "key click", ignored
const MAX_MS = 30000;     // hard cap: a stuck mic blocks the frequency in real life too
const PREROLL_MS = 600;   // audio kept from before the press (server mode)
const TAIL_MS = 400;      // keep listening this long after the release
const OUT_RATE = 16000;   // what we send to speech-to-text: 16 kHz mono 16-bit WAV

export function browserRecognitionAvailable() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

// Runs in the audio thread: passes mic samples to the page in small batches.
const TAP_WORKLET = `
class Tap extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(1024); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) for (let i = 0; i < ch.length; i++) {
      this.buf[this.n++] = ch[i];
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice(0)); this.n = 0; }
    }
    return true;
  }
}
registerProcessor("ptt-tap", Tap);`;

export function createPTT({ button, getMode, canTransmit, onStart, onReady, onStop, onAudio,
                            onText, onError }) {
  let stream = null, micCtx = null, ring = [], ringLen = 0, recording = false;
  let active = false, startedAt = 0, capTimer = null, recog = null;

  // ---------- microphone + rolling buffer (server mode) ----------
  async function ensureMic() {
    if (micCtx) { if (micCtx.state === "suspended") await micCtx.resume(); return; }
    stream = stream || await navigator.mediaDevices.getUserMedia({
      // Noise suppression can swallow the start of soft words; speech-to-text copes with noise.
      audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: true },
    });
    micCtx = new (window.AudioContext || window.webkitAudioContext)();
    const url = URL.createObjectURL(new Blob([TAP_WORKLET], { type: "text/javascript" }));
    await micCtx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const tap = new AudioWorkletNode(micCtx, "ptt-tap");
    tap.port.onmessage = (e) => keep(e.data);
    const mute = micCtx.createGain();
    mute.gain.value = 0;                           // keeps the graph running, makes no sound
    micCtx.createMediaStreamSource(stream).connect(tap).connect(mute).connect(micCtx.destination);
  }

  function keep(chunk) {
    ring.push(chunk);
    ringLen += chunk.length;
    const max = recording ? (MAX_MS + PREROLL_MS + TAIL_MS) / 1000 * micCtx.sampleRate
                          : PREROLL_MS / 1000 * micCtx.sampleRate;
    while (ring.length > 1 && ringLen - ring[0].length >= max) ringLen -= ring.shift().length;
  }

  function takeWav() {
    const all = new Float32Array(ringLen);
    let o = 0;
    for (const c of ring) { all.set(c, o); o += c.length; }
    ring = []; ringLen = 0;
    return encodeWav(downsample(all, micCtx.sampleRate, OUT_RATE), OUT_RATE);
  }

  // ---------- one press ----------
  async function start() {
    if (active || !canTransmit()) return;
    active = true;
    startedAt = performance.now();
    button.classList.add("on");
    onStart();
    capTimer = setTimeout(stop, MAX_MS);
    try {
      if (getMode() === "browser") startRecognition();
      else {
        await ensureMic();
        if (!active) return;            // released while the permission prompt was open
        recording = true;               // the ring already holds the pre-roll
        onReady();
      }
    } catch (e) {
      active = false; recording = false; button.classList.remove("on"); clearTimeout(capTimer);
      onStop();
      onError(e.name === "NotAllowedError"
        ? "Microphone blocked. Allow the mic for this site (the lock icon in the address bar)."
        : "Couldn't start the microphone: " + e.message);
    }
  }

  function stop() {
    if (!active) return;
    active = false;
    clearTimeout(capTimer);
    button.classList.remove("on");
    onStop();
    const held = performance.now() - startedAt;
    if (recog) { stopRecognition(held); return; }
    if (recording) {
      setTimeout(() => {                // catch the last word
        recording = false;
        const wav = takeWav();
        if (held >= MIN_MS) onAudio(wav, "audio/wav");
      }, TAIL_MS);
    }
  }

  // ---------- browser speech recognition ----------
  function startRecognition() {
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    const r = new R();
    const s = { finals: "", interim: "", done: false, stopping: false };
    r.lang = "en-US"; r.continuous = true; r.interimResults = true; r.maxAlternatives = 1;
    r.onaudiostart = () => { if (active && !s.ready) { s.ready = true; onReady(); } };
    r.onresult = (e) => {
      s.interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) s.finals += " " + t; else s.interim += " " + t;
      }
    };
    r.onerror = (e) => {
      if (!["no-speech", "aborted", "network"].includes(e.error)) onError("Speech recognition: " + e.error);
    };
    r.onend = () => {
      if (!s.stopping && active) {     // Chrome stopped on its own mid-call: keep listening
        if (s.interim) { s.finals += " " + s.interim; s.interim = ""; }
        try { r.start(); return; } catch { /* fall through and finish */ }
      }
      finish();
    };
    const finish = () => {
      if (s.done) return;
      s.done = true;
      if (s.held >= MIN_MS) onText((s.finals + " " + s.interim).replace(/\s+/g, " ").trim());
    };
    s.finish = finish;
    r.start();
    recog = { r, s };
  }

  function stopRecognition(held) {
    const { r, s } = recog;
    recog = null;
    s.held = held;
    setTimeout(() => {
      s.stopping = true;
      try { r.stop(); } catch { s.finish(); }
      setTimeout(s.finish, 2500);       // never hang if the browser doesn't report the end
    }, TAIL_MS);
  }

  // Ask for the mic early (on "Start flight"), so the first press isn't lost to the
  // permission prompt and server mode has its pre-roll ready.
  async function warmUp() {
    try {
      if (getMode() === "server") await ensureMic();
      else if (!stream) {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        s.getTracks().forEach((t) => t.stop());   // permission only; recognition uses its own
      }
    } catch { /* the press will report it */ }
  }

  // On-screen button
  button.addEventListener("pointerdown", (e) => { e.preventDefault(); start(); });
  for (const ev of ["pointerup", "pointercancel", "pointerleave"]) button.addEventListener(ev, stop);
  // Never leave the mic stuck on
  window.addEventListener("blur", stop);
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });

  // Space bar (not while typing in a box)
  const typing = (t) => t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
  window.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || typing(e.target)) return;
    e.preventDefault();
    if (!e.repeat) start();
  });
  window.addEventListener("keyup", (e) => {
    if (e.code !== "Space" || typing(e.target)) return;
    e.preventDefault();
    stop();
  });

  return { stop, warmUp };
}

// ---------- audio helpers ----------
export function downsample(input, fromRate, toRate) {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    // Average the input samples that fall in this output sample (a simple low-pass).
    const a = Math.floor(i * ratio), b = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = a; j < b; j++) sum += input[j];
    out[i] = sum / Math.max(1, b - a);
  }
  return out;
}

export function encodeWav(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE");
  str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true);
  v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}
