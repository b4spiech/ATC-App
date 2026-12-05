// Push-to-talk: hold the button (or the SPACE BAR), talk, let go.
//
// Two ways to turn speech into text:
//  - "server":  record audio with MediaRecorder and send it to the server (OpenAI gpt-transcribe).
//  - "browser": the browser's own speech recognition (Chrome/Edge). Free, less accurate.

const MIN_MS = 300;       // shorter presses are a "key click", ignored
const MAX_MS = 30000;     // hard cap: a stuck mic blocks the frequency in real life too

export function browserRecognitionAvailable() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export function createPTT({ button, getMode, canTransmit, onStart, onStop, onAudio, onText, onError }) {
  let stream = null, recorder = null, chunks = [], recog = null, recogText = "";
  let active = false, startedAt = 0, capTimer = null, mime = "";

  async function ensureStream() {
    if (stream) return stream;
    // Ask once, then keep the mic open so the first word of each call isn't clipped.
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
    return stream;
  }

  function pickMime() {
    for (const m of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported(m)) return m;
    }
    return "";
  }

  async function start() {
    if (active) return;
    if (!canTransmit()) return;
    active = true;
    startedAt = performance.now();
    button.classList.add("on");
    onStart();
    capTimer = setTimeout(stop, MAX_MS);
    const mode = getMode();
    try {
      if (mode === "browser") {
        const R = window.SpeechRecognition || window.webkitSpeechRecognition;
        recog = new R();
        recog.lang = "en-US"; recog.continuous = true; recog.interimResults = false;
        recogText = "";
        recog.onresult = (e) => {
          for (let i = e.resultIndex; i < e.results.length; i++) {
            if (e.results[i].isFinal) recogText += " " + e.results[i][0].transcript;
          }
        };
        recog.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") onError("Speech recognition: " + e.error); };
        recog.start();
      } else {
        await ensureStream();
        if (!active) return;            // released while the permission prompt was open
        mime = pickMime();
        chunks = [];
        recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
        recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
        recorder.start();
      }
    } catch (e) {
      active = false; button.classList.remove("on"); clearTimeout(capTimer);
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
    if (recog) {
      const r = recog; recog = null;
      r.onend = () => { if (held >= MIN_MS) onText(recogText.trim()); };
      r.stop();
      return;
    }
    if (recorder) {
      const rec = recorder; recorder = null;
      rec.onstop = () => {
        if (held < MIN_MS) return;
        const type = rec.mimeType || mime || "audio/webm";
        onAudio(new Blob(chunks, { type }), type);
      };
      rec.stop();
    }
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

  return { stop };
}
