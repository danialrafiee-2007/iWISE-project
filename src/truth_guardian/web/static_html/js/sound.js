// Click sounds (D-243), asked by the owner. Choosing one of the site's main parts (the rail: its pages, the logo, the
// tour and the language) rings a bright beep; opening a part inside a page (a tab, a graph and its nodes, a code
// button, a person's card, a menu, a claim, the activity log, the full report) rings a soft, low note. Both are made
// here by the browser's Web Audio from a few sine waves that fade like a struck bell: no sound file, nothing from the
// internet. Only a person's own click sounds: clicks the site makes itself (the tour opening a graph) stay silent.

(() => {
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtx) return;

  // Which clicks ring which sound; a main part is looked for first.
  const MAIN = ".rail-btn:not(.rail-lamp), .rail-logo";
  const OPEN = [
    '[role="tab"]', "[aria-haspopup]", "[aria-expanded]", '[role^="menuitem"]', "summary",
    ".ag-tabs [data-graph]", ".ag-node", ".ch-item", ".ch-part-open", ".ch-map", ".person-card", ".person-feature", ".log-fab", ".check-btn",
    ".claim-map [data-claim]", ".ex-go",
  ].join(", ");

  let context = null;
  function audio() {
    if (!context) context = new AudioCtx();
    if (context.state === "suspended") context.resume();
    return context;
  }

  // A struck bell: sine partials at the given ratios of the pitch (with their loudness), rising in `attack` seconds
  // and fading together over `decay`, through a low-pass filter that sets how bright it rings.
  function ring(pitch, partials, attack, decay, level, brightness) {
    const a = audio();
    const t = a.currentTime + 0.005;
    const out = a.createGain();
    out.gain.setValueAtTime(0.0001, t);
    out.gain.exponentialRampToValueAtTime(level, t + attack);
    out.gain.exponentialRampToValueAtTime(0.0001, t + attack + decay);
    const tone = a.createBiquadFilter();
    tone.type = "lowpass";
    tone.frequency.value = brightness;
    out.connect(tone).connect(a.destination);
    for (const [ratio, loudness] of partials) {
      const osc = a.createOscillator();
      const gain = a.createGain();
      osc.type = "sine";
      osc.frequency.value = pitch * ratio;
      gain.gain.value = loudness;
      osc.connect(gain).connect(out);
      osc.start(t);
      osc.stop(t + attack + decay + 0.05);
    }
  }

  const SOUNDS = {
    // A bright beep that rings on: E6 with its octave and two faint upper partials, struck at once, about half a second.
    main: () => ring(1318.5, [[1, 1], [2, 0.3], [3.01, 0.1], [4.2, 0.04]], 0.004, 0.55, 0.12, 9000),
    // A soft, low ringing note: A3 with a bell's inharmonic partials, a gentle start and a long, dark fade.
    open: () => ring(220, [[1, 1], [2.01, 0.3], [2.76, 0.16], [5.4, 0.04]], 0.02, 1.1, 0.16, 1500),
  };

  function kindOf(target) {
    if (!target?.closest) return null;
    if (target.closest(MAIN)) return "main";
    if (target.closest(OPEN)) return "open";
    return null;
  }

  // Heard first (the capture phase), so a part that stops its click from going further still rings.
  document.addEventListener("click", (e) => {
    if (!e.isTrusted) return;
    const kind = kindOf(e.target);
    if (kind) SOUNDS[kind]();
  }, true);

  window.TGSound = { play: (kind) => SOUNDS[kind]?.(), kindOf };
})();
