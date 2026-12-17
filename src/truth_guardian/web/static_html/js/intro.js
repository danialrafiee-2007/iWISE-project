// The opening (D-239). Circuit traces start on all four edges of the screen and grow toward the middle on a grid
// whose step is the gap between traces: each goes straight on or turns 45 degrees, whichever leads best toward the
// guard, never onto a cell another trace holds, across another's diagonal, or through the name and the hint, so no two
// traces cross. A spark of electricity rides each growing head. The long traces all reach the
// middle at the same moment (JOIN) and sink under it, as into a dark hole there; the others end on the way in a pad,
// a dot or a ring. From JOIN the lightning weaves the guard as a basket is woven: on every outline two strands of
// lightning run in opposite directions, each swinging from one side of the line to the other, so they cross again and
// again (round the ring's outer and inner edges, round each of the eight tabs, down both sides of the shield plate and
// round the logo); short bolts are drawn across the plate from side to side, top to bottom, as the weft, and others
// leap between the parts; each part takes shape as its strands close round it (a canvas over the guard, .intro-forge;
// the parts' timings are in intro.css). Afterwards current keeps crawling along the traces as lightning
// on a wire: a white-hot head with a long trail of crackling arcs that stray a little from the wire and change every
// frame, now and then a short fork; a pad flashes as its spark arrives, and a trace under the guard carries its spark
// into it. The sparks are painted on a canvas (.intro-circuits-lit), only those running at that moment.
// The electricity looks as in the owner's second film (D-245): white-gold flares with their glow, golden filaments and
// orange-red embers thrown off them; while the guard is built a network of points and thin lines surrounds it, its
// lines lighting up gold near each flare.
//
// The way in: the first click, scroll (wheel), touch or key opens the site. Only one of them counts; the opening stops
// listening at once, so the same gesture never reaches the site underneath. The logo leaves the middle of the guard for
// the rail's shield at the top left with a comet's tail behind it (D-241), a white-gold flare on the logo, golden
// filaments and embers as in the owner's second film (D-246), which fades once it lands; a pale disc lights under it, and the site opens from that spot as a growing circle.
//
// Sound (D-244), made in the page with no sound file: electricity crackles and hums while the traces grow and the
// guard is woven, louder while it is woven, and dies away once it stands; then a soft voice, the computer's own
// English voice, says "Truth Guardian". The click that opens the site sends a soft sweep of electricity that rises
// with the logo's flight and fades as it lands. Browsers keep a page silent until it is first clicked, except the
// window TruthGuardian.bat opens (web/browser.py lets it play); elsewhere only the click's sound is heard.

(() => {
  const intro = document.getElementById("intro");
  const logo = intro && intro.querySelector(".intro-logo-box");
  const root = document.documentElement;
  const body = document.body;
  if (!intro || !logo) return;

  const KEYS = new Set(["Enter", " ", "Spacebar", "ArrowDown", "PageDown", "Escape"]);
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // D-450: screen pixels per CSS pixel as the opening is really shown (the live site's frame draws it at 0.8): its
  // canvases are made as fine as that and no finer, so nothing is drawn only to be shrunk away.
  const sharp = () => window.TG?.sharp?.() || window.devicePixelRatio || 1;
  const DOCK = 44; // without the rail: the centre of the spot the logo flies to, from the top left
  const DOCK_SIZE = 34; // and its height there
  const OPENED = 1900; // the logo's flight (0.7 s), then the circle from 0.65 s for 1.1 s, in ms
  const FLIGHT = 820; // ms until the logo lands (intro.css: its transition, 0.7 s after 0.08 s)
  const COMET_LIFE = 340; // ms a point of the comet's tail lives, so the tail is about that long behind the logo
  const GROW_SPEED = 520; // px per second a trace grows, its spark at its head
  const JOIN = 2300; // ms: the long traces reach the guard together, and the lightning starts building it (intro.css)
  const DIRS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]]; // the eight ways, 45 degrees apart
  const CURRENT_SPEED = 300; // px per second a spark crawls along its trace, slowly enough to follow by eye
  const TAIL = 170; // px of crackling trail behind a spark's head
  const FLASH = 420; // ms a pad shines after its spark arrives
  const SAMPLE = 5; // px between the points of a crackling arc
  const CRACKLE = 2.6; // px the arc strays from the wire at most, near the head
  // The electricity's colours, as in the owner's second film (D-245): a white-gold heart, an amber and orange glow and
  // golden filaments, now and then a hotter orange-red one; the comet on the way in too (D-246).
  const PALETTES = {
    green: { glow: "125, 255, 190", core: "236, 255, 245", arc: "160, 255, 210", head: "246, 255, 250" },
    red: { glow: "255, 84, 98", core: "255, 236, 236", arc: "255, 150, 158", head: "255, 246, 246" },
    gold: { glow: "255, 158, 48", core: "255, 238, 205", arc: "255, 198, 112", head: "255, 251, 238" },
    ember: { glow: "255, 96, 36", core: "255, 218, 176", arc: "255, 146, 70", head: "255, 240, 214" },
  };
  const EMBER = 0.35; // the share of hotter, orange-red sparks
  const palette = () => (Math.random() < EMBER ? PALETTES.ember : PALETTES.gold);
  // One clock for the lightning and the CSS animations: the time since the opening's animations began, read from the
  // name's light (it starts with no delay and never ends), so a slow first frame cannot put the bolts out of step with
  // the parts they build; null until the animations have begun.
  // D-313: the animation is found once and kept; asking the page for its animations on every frame of two paint loops
  // cost a walk of every running animation each time.
  let lightAnim = null;
  const clock = () => {
    if (!lightAnim || lightAnim.playState === "idle") lightAnim = intro.querySelector(".intro-name-glow")?.getAnimations()[0] || null;
    const a = lightAnim;
    return a && a.currentTime !== null ? Number(a.currentTime) : null;
  };
  let gone = false;
  let board = []; // the traces of this screen, for the current: points, lengths along them, pad
  let frame = 0;

  // A small seeded generator, so the board looks the same on every start at the same size.
  function seeded(seed) {
    let s = seed >>> 0;
    return () => {
      s = (s + 0x6d2b79f5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function shuffle(list, random) {
    for (let i = list.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [list[i], list[j]] = [list[j], list[i]];
    }
    return list;
  }

  // The traces of this screen. centre: the guard's middle; sink: how near it a trace goes under the guard; keepOut:
  // the boxes no trace may enter (the name, the hint).
  function layout(random, width, height, step, centre, sink, keepOut) {
    const cols = Math.floor(width / step) + 2;
    const rows = Math.floor(height / step) + 2;
    const ox = (width - (cols - 1) * step) / 2;
    const oy = (height - (rows - 1) * step) / 2;
    const used = new Set();
    const crossed = new Set();
    const key = (c, r) => c * 8192 + r;
    const xy = (c, r) => [ox + c * step, oy + r * step];
    const blocked = (c, r) => {
      const [x, y] = xy(c, r);
      return keepOut.some(([l, t, rr, b]) => x > l && x < rr && y > t && y < b);
    };
    const starts = [];
    for (let c = 0; c < cols; c++) starts.push([c, 0, 2], [c, rows - 1, 6]);
    for (let r = 1; r < rows - 1; r++) starts.push([0, r, 0], [cols - 1, r, 4]);
    const traces = [];
    for (const [c0, r0, d0] of shuffle(starts, random)) {
      if (random() > 0.8 || used.has(key(c0, r0)) || blocked(c0, r0)) continue;
      let c = c0;
      let r = r0;
      let dir = d0;
      let straight = 3;
      let sunk = false;
      const cells = [[c, r]];
      used.add(key(c, r));
      const [sx, sy] = xy(c, r);
      const reach = Math.hypot(centre[0] - sx, centre[1] - sy) / step;
      const limit = random() < 0.6 ? Infinity : Math.max(4, Math.round(reach * (0.2 + 0.65 * random())));
      while (cells.length < limit) {
        const [x, y] = xy(c, r);
        const dist = Math.hypot(centre[0] - x, centre[1] - y) || 1;
        const tx = (centre[0] - x) / dist;
        const ty = (centre[1] - y) / dist;
        let best = null;
        let bestScore = -Infinity;
        for (const turn of [0, -1, 1]) {
          const d = (dir + turn + 8) % 8;
          const [dc, dr] = DIRS[d];
          const nc = c + dc;
          const nr = r + dr;
          if (nc < 0 || nr < 0 || nc >= cols || nr >= rows || used.has(key(nc, nr)) || blocked(nc, nr)) continue;
          if (dc && dr && crossed.has(key(Math.min(c, nc), Math.min(r, nr)))) continue;
          const toward = (dc * tx + dr * ty) / (dc && dr ? Math.SQRT2 : 1);
          if (toward < 0.35) continue;
          // toward the guard, a little chance, long straight runs as on a board, no zigzag
          const score = toward + random() * 0.3 + (turn === 0 ? 0.12 : straight < 2 ? -0.35 : 0);
          if (score > bestScore) {
            bestScore = score;
            best = [d, nc, nr, dc && dr];
          }
        }
        if (!best) break;
        const [d, nc, nr, diagonal] = best;
        if (diagonal) crossed.add(key(Math.min(c, nc), Math.min(r, nr)));
        straight = d === dir ? straight + 1 : 0;
        dir = d;
        c = nc;
        r = nr;
        used.add(key(c, r));
        cells.push([c, r]);
        const [px, py] = xy(c, r);
        if (Math.hypot(centre[0] - px, centre[1] - py) < sink) {
          sunk = true;
          break;
        }
      }
      if (cells.length < 3) continue;
      // Corners only: a point where the direction changes, and the two ends; the first starts just off the screen.
      const points = cells.filter((cell, i) => {
        if (i === 0 || i === cells.length - 1) return true;
        const before = [cell[0] - cells[i - 1][0], cell[1] - cells[i - 1][1]];
        const after = [cells[i + 1][0] - cell[0], cells[i + 1][1] - cell[1]];
        return before[0] !== after[0] || before[1] !== after[1];
      }).map(([cc, rr]) => xy(cc, rr));
      const [dc0, dr0] = DIRS[d0];
      points[0] = [points[0][0] - dc0 * 8, points[0][1] - dr0 * 8];
      traces.push({ points, sunk });
    }
    return traces;
  }

  function drawCircuits(settled) {
    const svg = intro.querySelector(".intro-circuits");
    const guard = intro.querySelector(".intro-guard");
    const brand = intro.querySelector(".intro-brand");
    if (!svg || !guard || !brand) return;
    const width = window.innerWidth;
    const height = window.innerHeight;
    const g = guard.getBoundingClientRect();
    const b = brand.getBoundingClientRect();
    const hint = intro.querySelector(".intro-hint")?.getBoundingClientRect();
    const centre = [g.left + g.width / 2, g.top + g.height / 2];
    const sink = g.width * 0.34; // well inside the ring (its radius is 0.42 of the guard's width)
    const keepOut = [[b.left - 14, b.top - 8, b.right + 14, b.bottom + 10]];
    if (hint && hint.width) keepOut.push([hint.left - 10, hint.top - 8, hint.right + 10, hint.bottom + 8]);
    const step = width < 560 ? 11 : 13; // the gap between traces: a dense board
    const random = seeded(20261201 + Math.round(width / 50) * 7 + Math.round(height / 50));
    const traces = [];
    const pads = [];
    const now = settled ? clock() ?? 0 : 0; // on the opening's clock (above)
    board = [];
    for (const t of layout(random, width, height, step, centre, sink, keepOut)) {
      const along = [0];
      for (let i = 1; i < t.points.length; i++) {
        along.push(along[i - 1] + Math.hypot(t.points[i][0] - t.points[i - 1][0], t.points[i][1] - t.points[i - 1][1]));
      }
      const px = along[along.length - 1];
      const d = t.points.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
      // The long traces end together at JOIN; the others somewhat before it.
      let grow = Math.min(JOIN, (px / GROW_SPEED) * 1000);
      const delay = t.sunk ? JOIN - grow : random() * Math.max(0, JOIN * 0.85 - grow);
      traces.push(`<path class="trace" pathLength="1" style="--t:${(grow / 1000).toFixed(2)}s;--d:${(delay / 1000).toFixed(2)}s" d="${d}"/>`);
      const [ex, ey] = t.points[t.points.length - 1];
      if (!t.sunk) {
        const kind = random() < 0.58 ? "dot" : "ring";
        pads.push(`<circle class="pad ${kind}" r="${kind === "dot" ? 2.9 : 3.3}" cx="${ex.toFixed(1)}" cy="${ey.toFixed(1)}" style="--d:${((delay + grow) / 1000 - 0.04).toFixed(2)}s"/>`);
      }
      if (settled) grow = 0;
      const growStart = settled ? -Infinity : delay;
      board.push({
        points: t.points, along, px, pad: t.sunk ? null : [ex, ey], rest: random, pal: palette(),
        growStart, grow, run: Math.max(240, (px / CURRENT_SPEED) * 1000),
        next: (settled ? now + 300 : delay + grow + 900) + random() * 3000,
      });
    }
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.classList.toggle("settled", Boolean(settled));
    svg.innerHTML = traces.join("") + pads.join("");
    if (reduced) {
      board = [];
      return;
    }
    startCurrent(width, height);
    if (!settled) forge();
  }

  // The point at distance s along a trace.
  function pointAt(t, s) {
    const { points, along } = t;
    let i = 1;
    while (i < along.length - 1 && along[i] < s) i++;
    const span = along[i] - along[i - 1] || 1;
    const k = Math.min(1, Math.max(0, (s - along[i - 1]) / span));
    return [points[i - 1][0] + (points[i][0] - points[i - 1][0]) * k, points[i - 1][1] + (points[i][1] - points[i - 1][1]) * k];
  }

  // The stretch of a trace from distance a to b, corners included.
  function stretch(ctx, t, a, b) {
    const [x0, y0] = pointAt(t, a);
    ctx.moveTo(x0, y0);
    for (let i = 1; i < t.along.length - 1; i++) {
      if (t.along[i] > a && t.along[i] < b) ctx.lineTo(t.points[i][0], t.points[i][1]);
    }
    const [x1, y1] = pointAt(t, b);
    ctx.lineTo(x1, y1);
  }

  // Points every SAMPLE px from a to b, each with the wire's normal there and how near the head it is (0 to 1).
  function samples(t, a, b) {
    const out = [];
    const n = Math.max(2, Math.ceil((b - a) / SAMPLE));
    for (let i = 0; i <= n; i++) {
      const s = a + ((b - a) * i) / n;
      const [x, y] = pointAt(t, s);
      const [x0, y0] = pointAt(t, Math.max(0, s - 1.5));
      const [x1, y1] = pointAt(t, Math.min(t.px, s + 1.5));
      const len = Math.hypot(x1 - x0, y1 - y0) || 1;
      out.push([x, y, -(y1 - y0) / len, (x1 - x0) / len, i / n]);
    }
    return out;
  }

  // A crackling arc along the wire: it strays a little to either side, more near the head, and changes every frame,
  // as electricity crawling on the surface of a wire.
  function arc(ctx, pts, stray) {
    ctx.beginPath();
    pts.forEach(([x, y, nx, ny, near], i) => {
      const off = i === 0 || i === pts.length - 1 ? 0 : (Math.random() * 2 - 1) * stray * (0.25 + 0.75 * near);
      if (i) ctx.lineTo(x + nx * off, y + ny * off);
      else ctx.moveTo(x + nx * off, y + ny * off);
    });
  }

  // A short branch of lightning jumping off the wire near the head.
  function fork(ctx, pts, light, pal) {
    const from = pts[Math.floor(pts.length * (0.6 + Math.random() * 0.35))];
    if (!from) return;
    const [x, y, nx, ny] = from;
    const side = Math.random() < 0.5 ? -1 : 1;
    let px = x;
    let py = y;
    ctx.beginPath();
    ctx.moveTo(px, py);
    for (let k = 0; k < 3; k++) {
      const reach = 4 + Math.random() * 5;
      px += nx * side * reach + (Math.random() * 2 - 1) * 3;
      py += ny * side * reach + (Math.random() * 2 - 1) * 3;
      ctx.lineTo(px, py);
    }
    ctx.strokeStyle = `rgba(${pal.glow}, ${(0.6 * light).toFixed(3)})`;
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // One spark at distance front along a trace: the wire lit behind it over trail px, two crackling arcs on the wire's
  // surface, now and then a fork, and the white-hot head while it is still on the trace.
  function spark(ctx, t, front, trail, light, pal, sparks) {
    if (front - trail < t.px) {
      const head = Math.min(front, t.px);
      const tail = Math.max(0, front - trail);
      const [hx, hy] = pointAt(t, head);
      const [tx, ty] = pointAt(t, tail);
      const fading = (alpha, rgb) => {
        const grad = ctx.createLinearGradient(tx, ty, hx, hy);
        grad.addColorStop(0, `rgba(${rgb}, 0)`);
        grad.addColorStop(0.65, `rgba(${rgb}, ${(alpha * 0.45 * light).toFixed(3)})`);
        grad.addColorStop(1, `rgba(${rgb}, ${(alpha * light).toFixed(3)})`);
        return grad;
      };
      // the wire itself lit where the current passes: a wide soft bloom and a narrower glow, fading toward the back
      ctx.beginPath();
      stretch(ctx, t, tail, head);
      ctx.strokeStyle = fading(0.16, pal.glow);
      ctx.lineWidth = 9;
      ctx.stroke();
      ctx.strokeStyle = fading(0.42, pal.glow);
      ctx.lineWidth = 4;
      ctx.stroke();
      // two crackling arcs on the wire's surface, redrawn every frame
      const pts = samples(t, tail, head);
      arc(ctx, pts, CRACKLE);
      ctx.strokeStyle = fading(0.9, pal.core);
      ctx.lineWidth = 1.3;
      ctx.stroke();
      arc(ctx, pts, CRACKLE * 0.7);
      ctx.strokeStyle = fading(0.6, pal.arc);
      ctx.lineWidth = 0.9;
      ctx.stroke();
      if (Math.random() < 0.3) fork(ctx, pts, light, pal);
      if (front < t.px) {
        // the head: a white-gold flare whose glow spreads round it, throwing off embers
        flare(ctx, hx, hy, 15 + Math.random() * 7, light, pal);
        if (sparks && Math.random() < 0.8) emit(sparks, hx, hy, 1 + Math.floor(Math.random() * 2), 1);
      }
    }
  }

  // A flare: the white-gold heart of the energy and its glow, added to what is under it as light.
  function flare(ctx, x, y, radius, light, pal) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
    glow.addColorStop(0, `rgba(${pal.head}, ${(0.95 * light).toFixed(3)})`);
    glow.addColorStop(0.16, `rgba(${pal.arc}, ${(0.75 * light).toFixed(3)})`);
    glow.addColorStop(0.42, `rgba(${pal.glow}, ${(0.3 * light).toFixed(3)})`);
    glow.addColorStop(1, `rgba(${pal.glow}, 0)`);
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Embers: sparks thrown off a flare, golden to orange-red, drifting outward, slowing, sinking a little and dimming.
  function emit(list, x, y, count, spread) {
    for (let i = 0; i < count && list.length < 500; i++) {
      const a = Math.random() * Math.PI * 2;
      const v = (0.02 + Math.random() * 0.09) * spread; // px per ms
      list.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 0.012, life: 0, max: 380 + Math.random() * 640,
        size: 0.6 + Math.random() * 1.5, heat: Math.random() });
    }
  }
  function embers(ctx, list, dt) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (let i = list.length - 1; i >= 0; i--) {
      const e = list[i];
      e.life += dt;
      if (e.life > e.max) {
        list.splice(i, 1);
        continue;
      }
      e.x += e.vx * dt;
      e.y += e.vy * dt;
      e.vx *= 0.985;
      e.vy = e.vy * 0.985 + 0.00012 * dt;
      const k = 1 - e.life / e.max;
      ctx.fillStyle = `rgba(255, ${Math.round(96 + 130 * e.heat * k)}, ${Math.round(28 + 70 * e.heat * k)}, ${(0.9 * k).toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(e.x, e.y, e.size * (0.6 + 0.4 * k), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  function startCurrent(width, height) {
    const canvas = intro.querySelector(".intro-circuits-lit");
    if (!canvas || !canvas.getContext) return;
    // The whole screen's sparks at no more than 1.5 pixels a point (D-313): at 2, a 1920 by 1080 screen at 200% was a
    // 3840 by 2160 canvas cleared and lit again every frame; the glowing sparks look the same a little softer.
    const ratio = Math.min(1.5, sharp());
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    cancelAnimationFrame(frame);
    const sparks = [];
    let last = null;
    const paint = () => {
      if (gone) return;
      const now = clock();
      if (now === null) {
        frame = requestAnimationFrame(paint);
        return;
      }
      const dt = last === null ? 16 : Math.min(50, Math.max(0, now - last));
      last = now;
      ctx.clearRect(0, 0, width, height);
      for (const t of board) {
        const growing = now - t.growStart;
        if (growing >= 0 && growing <= t.grow + FLASH) {
          const light = 0.75 + Math.random() * 0.25;
          if (growing <= t.grow) spark(ctx, t, (t.px * growing) / t.grow, TAIL * 0.55, light, t.pal, sparks);
          else if (t.pad) flashPad(ctx, t.pad, 1 - (growing - t.grow) / FLASH, light, t.pal, sparks);
          continue;
        }
        const since = now - t.next;
        if (since < 0) continue;
        if (since > t.run + FLASH) {
          t.next = now + 900 + t.rest() * 3200; // rest before the next spark, in a colour of its own
          t.pal = palette();
          continue;
        }
        const front = (since / t.run) * (t.px + TAIL);
        const light = 0.72 + Math.random() * 0.28; // the whole spark flickers
        spark(ctx, t, front, TAIL, light, t.pal, sparks);
        if (t.pad && since >= t.run * (t.px / (t.px + TAIL))) {
          flashPad(ctx, t.pad, Math.max(0, 1 - (since - t.run * (t.px / (t.px + TAIL))) / FLASH), light, t.pal, sparks);
        }
      }
      embers(ctx, sparks, dt);
      frame = requestAnimationFrame(paint);
    };
    frame = requestAnimationFrame(paint);
  }

  // A pad as its spark arrives: it flashes, throws a few sparks, then dims (k from 1 to 0).
  function flashPad(ctx, pad, k, light, pal, sparks) {
    const [px, py] = pad;
    if (sparks && k > 0.93) emit(sparks, px, py, 3, 1.3); // the pad bursts as the spark arrives
    ctx.beginPath();
    ctx.fillStyle = `rgba(${pal.glow}, ${(0.5 * k * light).toFixed(3)})`;
    ctx.arc(px, py, 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.fillStyle = `rgba(${pal.head}, ${(0.95 * k).toFixed(3)})`;
    ctx.arc(px, py, 3.3, 0, Math.PI * 2);
    ctx.fill();
    if (k > 0.55) {
      ctx.beginPath();
      for (let r = 0; r < 4; r++) {
        const angle = Math.random() * Math.PI * 2;
        const reach = 6 + Math.random() * 6;
        ctx.moveTo(px + Math.cos(angle) * 4, py + Math.sin(angle) * 4);
        ctx.lineTo(px + Math.cos(angle) * reach, py + Math.sin(angle) * reach);
      }
      ctx.strokeStyle = `rgba(${pal.core}, ${(0.8 * k).toFixed(3)})`;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }

  // ---- The guard built by lightning (JOIN onward), on a canvas over the guard, in the guard's own drawing (viewBox 240) ----

  const RING = Array.from({ length: 49 }, (_, i) => {
    const a = -Math.PI / 2 + (i / 48) * Math.PI * 2;
    return [120 + 101 * Math.cos(a), 120 + 101 * Math.sin(a)];
  });
  const TAB = [[95, 18], [100, 13], [140, 13], [145, 18], [145, 30], [140, 35], [100, 35], [95, 30], [95, 18]];
  const PLATE = [[120, 40], [182, 55], [188, 58], [190, 65], [190, 114], [187, 140], [178, 163], [163, 183], [143, 201],
    [120, 213], [97, 201], [77, 183], [62, 163], [53, 140], [50, 114], [50, 65], [52, 58], [58, 55], [120, 40]];
  // the logo's outline (its own drawing, viewBox "3 1.5 19 21.5"), placed as .intro-logo-box: 40% of the guard, centred
  const LOGO = [[12, 3], [19, 6], [19, 11], [18.2, 14.3], [16, 17.6], [12, 21], [8, 17.6], [5.8, 14.3], [5, 11], [5, 6], [12, 3]]
    .map(([x, y]) => [((x - 3) / 19) * 96 + 72, ((y - 1.5) / 21.5) * 108.6 + 65.7]);
  const turned = ([x, y], degrees) => {
    const a = (degrees * Math.PI) / 180;
    return [120 + (x - 120) * Math.cos(a) - (y - 120) * Math.sin(a), 120 + (x - 120) * Math.sin(a) + (y - 120) * Math.cos(a)];
  };
  const outline = (points) => {
    const along = [0];
    for (let i = 1; i < points.length; i++) along.push(along[i - 1] + Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]));
    return { points, along, px: along[along.length - 1] };
  };
  // A strand woven along an outline: it swings amp units to either side of the line, a full swing every wave units;
  // two strands in opposite phase cross at every half swing, as the strands of a basket.
  function strand(points, amp, wave, phase) {
    const base = outline(points);
    const n = Math.max(2, Math.ceil(base.px / 4));
    const out = [];
    for (let i = 0; i <= n; i++) {
      const at = (base.px * i) / n;
      const [x, y] = pointAt(base, at);
      const [x0, y0] = pointAt(base, Math.max(0, at - 1));
      const [x1, y1] = pointAt(base, Math.min(base.px, at + 1));
      const len = Math.hypot(x1 - x0, y1 - y0) || 1;
      const off = amp * Math.sin((2 * Math.PI * at) / wave + phase) * Math.min(1, i / 3, (n - i) / 3); // the ends on the line
      out.push([x - ((y1 - y0) / len) * off, y + ((x1 - x0) / len) * off]);
    }
    return out;
  }
  const circle = (r) => Array.from({ length: 97 }, (_, i) => {
    const a = -Math.PI / 2 + (i / 48) * Math.PI * 2; // two turns, so a half turn can start anywhere
    return [120 + r * Math.cos(a), 120 + r * Math.sin(a)];
  });
  const scaled = (points, k, [cx, cy]) => points.map(([x, y]) => [cx + (x - cx) * k, cy + (y - cy) * k]);

  // when each part's strands run (ms from the start), matching intro.css: ring 2.3, tabs 2.8, plate 3.2, logo 3.75
  function bolts() {
    const list = [];
    const add = (points, start, dur) => list.push({ ...outline(points), start, dur, pal: palette() });
    const pair = (points, amp, wave, start, dur) => {
      add(strand(points, amp, wave, 0), start, dur); // one way...
      add(strand(points, amp, wave, Math.PI).reverse(), start + 60, dur); // ...and the other, crossing it
    };
    const outer = circle(101);
    const inner = circle(80);
    for (let q = 0; q < 4; q++) {
      pair(outer.slice(q * 12, q * 12 + 25), 7, 26, JOIN, 720); // round the ring from four sides, half a turn each
      if (q % 2 === 0) pair(inner.slice(q * 12, q * 12 + 25), 5, 22, JOIN + 260, 640); // and round its inner edge
    }
    for (let i = 0; i < 8; i++) {
      const tab = TAB.map((p) => turned(p, i * 45));
      add(tab, JOIN + 500 + i * 75, 340); // round each tab, both ways
      add([...tab].reverse(), JOIN + 530 + i * 75, 340);
    }
    const right = PLATE.slice(0, 10);
    const left = PLATE.slice(9).reverse();
    pair(right, 5, 30, JOIN + 900, 620); // down both sides of the plate, woven, meeting at the point
    pair(left, 5, 30, JOIN + 900, 620);
    add(scaled(right, 0.87, [120, 125]), JOIN + 1000, 560); // and down the face's lit line
    add(scaled(left, 0.87, [120, 125]), JOIN + 1000, 560);
    pair(LOGO.slice(0, 6), 2.6, 14, JOIN + 1450, 520); // round the logo, woven
    pair(LOGO.slice(5).reverse(), 2.6, 14, JOIN + 1450, 520);
    return list;
  }
  // The weft: bolts drawn across the plate from side to side, top to bottom, while its strands come down.
  function wefts() {
    const list = [];
    for (let k = 0; k < 10; k++) {
      const y = 62 + k * 14;
      const side = (points) => {
        const o = outline(points);
        let best = points[0];
        for (let i = 0; i <= 40; i++) {
          const p = pointAt(o, (o.px * i) / 40);
          if (Math.abs(p[1] - y) < Math.abs(best[1] - y)) best = p;
        }
        return best;
      };
      const ends = [side(PLATE.slice(9)), side(PLATE.slice(0, 10))];
      list.push({ ends: k % 2 ? ends.reverse() : ends, start: JOIN + 950 + k * 55, dur: 240, pal: palette() });
    }
    return list;
  }
  // a short bolt leaping between two points, jagged, a new shape every frame
  function leap(ctx, [x0, y0], [x1, y1], pal, alpha) {
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    const steps = 6;
    for (let k = 1; k < steps; k++) {
      ctx.lineTo(x0 + ((x1 - x0) * k) / steps + (Math.random() * 2 - 1) * 7, y0 + ((y1 - y0) * k) / steps + (Math.random() * 2 - 1) * 7);
    }
    ctx.lineTo(x1, y1);
    ctx.strokeStyle = `rgba(${pal.glow}, ${(alpha * 0.45).toFixed(3)})`;
    ctx.lineWidth = 3.2;
    ctx.stroke();
    ctx.strokeStyle = `rgba(${pal.core}, ${alpha.toFixed(3)})`;
    ctx.lineWidth = 1.1;
    ctx.stroke();
  }
  const onPart = (part) => part.points[Math.floor(Math.random() * part.points.length)];

  // The network the energy runs through while the guard is built, as in the owner's second film: points on and about
  // the guard's outlines and some between them, each joined to its nearest neighbours by a thin line.
  function plexus() {
    const random = seeded(240);
    const nodes = [];
    const scatter = (points, every, jitter) => points.forEach((p, i) => {
      if (i % every === 0) nodes.push([p[0] + (random() * 2 - 1) * jitter, p[1] + (random() * 2 - 1) * jitter]);
    });
    scatter(circle(103).slice(0, 48), 1, 7);
    scatter(circle(84).slice(0, 48), 2, 6);
    for (let i = 0; i < 8; i++) scatter(TAB.slice(0, 8).map((p) => turned(p, i * 45)), 2, 2);
    scatter(PLATE, 1, 4);
    scatter(LOGO, 1, 3);
    for (let k = 0; k < 44; k++) {
      const a = random() * Math.PI * 2;
      const r = 18 + random() * 100;
      nodes.push([120 + r * Math.cos(a), 120 + r * Math.sin(a)]);
    }
    const edges = [];
    nodes.forEach((a, i) => {
      nodes.map((b, k) => [Math.hypot(b[0] - a[0], b[1] - a[1]), k])
        .filter(([d, k]) => k > i && d < 40)
        .sort((x, y) => x[0] - y[0])
        .slice(0, 3)
        .forEach(([, k]) => edges.push([i, k]));
    });
    return { nodes, edges };
  }

  function forge() {
    const canvas = intro.querySelector(".intro-forge");
    const guard = intro.querySelector(".intro-guard");
    if (!canvas || !canvas.getContext || !guard) return;
    const size = guard.offsetWidth;
    const margin = size * 0.15; // the canvas reaches past the guard on every side (intro.css: inset -15%)
    const ratio = Math.min(2, sharp());
    canvas.width = Math.round((size + 2 * margin) * ratio);
    canvas.height = canvas.width;
    const ctx = canvas.getContext("2d");
    const scale = size / 240;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    const list = bolts();
    const weft = wefts();
    const parts = [outline(RING), outline(PLATE), outline(LOGO)];
    const mesh = plexus();
    const sparks = [];
    let last = null;
    const end = JOIN + 2600;
    const paint = () => {
      const now = clock();
      if (now === null && !gone) {
        requestAnimationFrame(paint);
        return;
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (gone || now > end) return; // done: the guard stands on its own
      ctx.setTransform(ratio * scale, 0, 0, ratio * scale, ratio * margin, ratio * margin);
      const dt = last === null ? 16 : Math.min(50, Math.max(0, now - last));
      last = now;
      // the network: faint while the guard is built, its lines lit gold near each flare, gone once the guard stands
      const heads = [];
      for (const b of list) {
        const p = (now - b.start) / b.dur;
        if (p >= 0 && p <= 1) heads.push(pointAt(b, p * b.px));
      }
      const net = now < JOIN ? 0 : now < JOIN + 300 ? (now - JOIN) / 300 : now < JOIN + 1800 ? 1 : Math.max(0, 1 - (now - JOIN - 1800) / 500);
      if (net > 0) {
        ctx.beginPath();
        for (const [a, b] of mesh.edges) {
          ctx.moveTo(mesh.nodes[a][0], mesh.nodes[a][1]);
          ctx.lineTo(mesh.nodes[b][0], mesh.nodes[b][1]);
        }
        ctx.strokeStyle = `rgba(255, 214, 160, ${(0.16 * net).toFixed(3)})`;
        ctx.lineWidth = 0.6;
        ctx.stroke();
        ctx.save();
        ctx.globalCompositeOperation = "lighter";
        for (const [a, b] of mesh.edges) {
          const [x0, y0] = mesh.nodes[a];
          const [x1, y1] = mesh.nodes[b];
          const mx = (x0 + x1) / 2;
          const my = (y0 + y1) / 2;
          let near = Infinity;
          for (const [hx, hy] of heads) near = Math.min(near, Math.hypot(hx - mx, hy - my));
          if (near >= 46) continue;
          const k = 1 - near / 46;
          ctx.beginPath();
          ctx.moveTo(x0, y0);
          ctx.lineTo(x1, y1);
          ctx.strokeStyle = `rgba(255, ${Math.round(150 + 90 * k)}, ${Math.round(60 + 110 * k)}, ${(0.85 * k * net).toFixed(3)})`;
          ctx.lineWidth = 0.7 + 1.1 * k;
          ctx.stroke();
        }
        ctx.fillStyle = `rgba(255, 220, 170, ${(0.35 * net).toFixed(3)})`;
        for (const [x, y] of mesh.nodes) ctx.fillRect(x - 0.7, y - 0.7, 1.4, 1.4);
        ctx.restore();
      }
      for (const b of list) {
        const p = (now - b.start) / b.dur;
        if (p < 0 || p > 1.6) continue;
        const light = 0.75 + Math.random() * 0.25;
        // the stretch the bolt has crossed stays lit a moment, welded, then fades as the part takes its place
        const welded = Math.min(1, p) * b.px;
        const fade = p <= 1 ? 1 : 1 - (p - 1) / 0.6; // the woven strands linger a moment
        ctx.beginPath();
        stretch(ctx, b, 0, welded);
        ctx.strokeStyle = `rgba(${b.pal.glow}, ${(0.5 * fade * light).toFixed(3)})`;
        ctx.lineWidth = 2.4;
        ctx.stroke();
        if (p <= 1) spark(ctx, b, welded, 60, light, b.pal, sparks);
      }
      // the weft across the plate, each thread drawn from one side to the other
      for (const w of weft) {
        const p = (now - w.start) / w.dur;
        if (p < 0 || p > 1) continue;
        const [[x0, y0], [x1, y1]] = w.ends;
        const reach = Math.min(1, p * 1.6);
        leap(ctx, [x0, y0], [x0 + (x1 - x0) * reach, y0 + (y1 - y0) * reach], w.pal, 0.85 * (1 - Math.max(0, p - 0.6) / 0.4));
      }
      // while the guard takes shape, short bolts leap between its parts, tangling them together
      if (now > JOIN && now < JOIN + 1900) {
        for (let n = 0; n < 4; n++) {
          if (Math.random() < 0.55) {
            const from = parts[Math.floor(Math.random() * 2)];
            const to = parts[1 + Math.floor(Math.random() * 2)];
            leap(ctx, onPart(from), onPart(to), palette(), 0.55 + Math.random() * 0.4);
          }
        }
      }
      embers(ctx, sparks, dt);
      requestAnimationFrame(paint);
    };
    requestAnimationFrame(paint);
  }

  // ---- Sound (D-244) ----

  const audio = (() => {
    if (reduced) return null;
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) return null;
    try {
      const ctx = new Context();
      const master = ctx.createGain();
      master.gain.value = 0.5; // soft
      master.connect(ctx.destination);
      const noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); // a second of white noise, the stuff of sparks
      const data = noise.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
      ctx.resume().catch(() => {});
      return { ctx, master, noise };
    } catch {
      return null;
    }
  })();
  const playing = () => audio && audio.ctx.state === "running";

  // One crack of electricity: a few milliseconds of noise through a narrow band, high and random, cut off sharply.
  function crack(level) {
    if (!playing()) return;
    const { ctx, master, noise } = audio;
    const t = ctx.currentTime;
    const length = 0.012 + Math.random() * 0.05;
    const source = ctx.createBufferSource();
    source.buffer = noise;
    const band = ctx.createBiquadFilter();
    band.type = "bandpass";
    band.frequency.value = 1600 + Math.random() * 4800;
    band.Q.value = 0.8 + Math.random() * 2.2;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.linearRampToValueAtTime(level * (0.4 + Math.random() * 0.6), t + 0.003);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
    source.connect(band).connect(gain).connect(master);
    source.start(t, Math.random() * 0.9, length + 0.02);
  }

  // The voice: the computer's own English voice (one on the computer before one online), slow and quiet.
  function speak(text) {
    const synth = window.speechSynthesis;
    if (!synth || typeof SpeechSynthesisUtterance === "undefined") return;
    const english = synth.getVoices().filter((v) => /^en([-_]|$)/i.test(v.lang));
    const soft = (list) => list.find((v) => /zira|aria|jenny|hazel|susan|libby|sonia|female/i.test(v.name)) || list[0];
    const voice = soft(english.filter((v) => v.localService)) || soft(english);
    const words = new SpeechSynthesisUtterance(text);
    if (voice) words.voice = voice;
    words.lang = voice ? voice.lang : "en-US";
    words.rate = 0.8;
    words.pitch = 0.95;
    words.volume = 0.7;
    synth.cancel();
    synth.speak(words);
  }
  if (!reduced && window.speechSynthesis) window.speechSynthesis.getVoices(); // the voices load in the background

  // While the board and the guard are built: a low hum and cracks, more of them while the guard is woven, dying away
  // once it stands; then the name, once. On the opening's clock, as the pictures. It stops at the click.
  function soundtrack() {
    if (!audio) return;
    const { ctx, master } = audio;
    const low = ctx.createBiquadFilter();
    low.type = "lowpass";
    low.frequency.value = 480;
    const hum = ctx.createGain();
    hum.gain.value = 0;
    const tones = [["sawtooth", 98], ["square", 196.4]].map(([type, hz]) => {
      const osc = ctx.createOscillator();
      osc.type = type;
      osc.frequency.value = hz;
      osc.connect(low);
      osc.start();
      return osc;
    });
    low.connect(hum).connect(master);
    const quiet = () => {
      hum.gain.setTargetAtTime(0, ctx.currentTime, 0.12);
      setTimeout(() => tones.forEach((osc) => osc.stop()), 900);
    };
    let spoken = false;
    const DONE = JOIN + 2000; // the guard stands, the logo is solid (intro.css: 4.25 s)
    const tick = () => {
      if (gone) return quiet();
      const t = clock();
      if (t !== null) {
        const level = t < 150 ? 0 : t < JOIN ? 0.4 : t < DONE ? 0.9 : Math.max(0, 0.9 * (1 - (t - DONE) / 700));
        hum.gain.setTargetAtTime(level * 0.045, ctx.currentTime, 0.1);
        if (Math.random() < level * 0.55) crack(level * 0.2);
        if (!spoken && t >= DONE + 450) {
          spoken = true;
          speak("Truth Guardian");
        }
        if (spoken && t > DONE + 900) return quiet();
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  // The click: a soft sweep of electricity rising with the logo's flight, cracks along the way, fading as it lands.
  function sweep() {
    if (!audio) return;
    const { ctx, master, noise } = audio;
    ctx.resume().then(() => {
      const t = ctx.currentTime;
      const flight = FLIGHT / 1000;
      const source = ctx.createBufferSource();
      source.buffer = noise;
      source.loop = true;
      const band = ctx.createBiquadFilter();
      band.type = "bandpass";
      band.Q.value = 1.3;
      band.frequency.setValueAtTime(300, t);
      band.frequency.exponentialRampToValueAtTime(2600, t + flight);
      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.3, t + 0.08);
      gain.gain.setValueAtTime(0.26, t + flight * 0.7);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + flight + 0.15);
      source.connect(band).connect(gain).connect(master);
      source.start(t);
      source.stop(t + flight + 0.2);
      const tone = ctx.createOscillator();
      tone.type = "triangle";
      tone.frequency.setValueAtTime(140, t);
      tone.frequency.exponentialRampToValueAtTime(440, t + flight);
      const toneGain = ctx.createGain();
      toneGain.gain.setValueAtTime(0.0001, t);
      toneGain.gain.exponentialRampToValueAtTime(0.05, t + 0.1);
      toneGain.gain.exponentialRampToValueAtTime(0.0001, t + flight + 0.12);
      tone.connect(toneGain).connect(master);
      tone.start(t);
      tone.stop(t + flight + 0.2);
      for (let k = 0; k < 18; k++) setTimeout(() => crack(0.16), Math.random() * FLIGHT);
    }).catch(() => {});
  }

  drawCircuits(false);
  soundtrack();
  // D-450: index.html holds the opening at its first picture (body.intro-hold, intro.css) while the page's start work runs:
  // the scripts after this one and the metal's shapes of the guard (js/metal.js says "tg:opening-ready" when they are
  // made, or cannot be). Then the opening is let go on a frame of its own; it waits HOLD ms at most after the page is read.
  const HOLD = 1500;
  const go = () => { if (body.classList.contains("intro-hold")) requestAnimationFrame(() => body.classList.remove("intro-hold")); };
  const read = () => {
    if (!root.classList.contains("metal") || window.TGMetal?.ready) return go();
    document.addEventListener("tg:opening-ready", go, { once: true });
    setTimeout(go, HOLD);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", read, { once: true });
  else read();
  let resizing = 0;
  window.addEventListener("resize", () => {
    if (gone) return;
    clearTimeout(resizing);
    resizing = setTimeout(() => drawCircuits(true), 150);
  });

  // The comet (D-241), in the look of the owner's second film (D-246): while the logo flies to the rail, a white-gold
  // flare rides on it, three filaments, gold, orange and gold, trail behind it, and embers fall from the flare and the
  // tail. Each frame the logo's place is added to the tail and points older than COMET_LIFE fall off its end; the
  // filaments crackle about the path, widening and fading toward the tail, with now and then a fork, all added as light.
  // As the logo lands it throws a last burst of embers; no point is added any more, so the tail draws itself into the
  // logo, the flare dims, the embers die out, and then the canvas goes.
  function comet() {
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    Object.assign(canvas.style, { position: "absolute", inset: "0", width: "100%", height: "100%", pointerEvents: "none", zIndex: "1" });
    intro.insertBefore(canvas, intro.querySelector(".intro-mark"));
    const width = window.innerWidth;
    const height = window.innerHeight;
    const ratio = Math.min(2, sharp());
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    const strands = [
      { pal: PALETTES.gold, width: 2.6, stray: 1 },
      { pal: PALETTES.ember, width: 1.9, stray: 1.4 },
      { pal: PALETTES.gold, width: 1.2, stray: 1.9 },
    ];
    const tail = [];
    const sparks = [];
    let head = null;
    let landed = false;
    let last = null;
    const started = performance.now();
    const paint = (now) => {
      const flying = now - started < FLIGHT;
      const dt = last === null ? 16 : Math.min(50, now - last);
      last = now;
      if (flying) {
        const box = logo.getBoundingClientRect();
        head = { x: box.left + box.width / 2, y: box.top + box.height / 2 };
        tail.push({ ...head, t: now });
        emit(sparks, head.x, head.y, 2 + Math.floor(Math.random() * 2), 1.4); // embers off the flare
        const behind = tail[Math.floor(Math.random() * tail.length)];
        if (behind && Math.random() < 0.6) emit(sparks, behind.x, behind.y, 1, 0.8); // and off the tail
      } else if (!landed && head) {
        landed = true;
        emit(sparks, head.x, head.y, 16, 1.8); // a last burst as it lands
      }
      while (tail.length && now - tail[0].t > COMET_LIFE) tail.shift();
      ctx.clearRect(0, 0, width, height);
      ctx.save();
      ctx.globalCompositeOperation = "lighter"; // the filaments add up as light, as in the film
      if (tail.length > 1) {
        for (const { pal, width: w, stray } of strands) {
          // the strand's points: on the path, strayed across it, more toward the tail
          const pts = tail.map((p, i) => {
            const q = tail[Math.min(tail.length - 1, i + 1)];
            const o = tail[Math.max(0, i - 1)];
            const dx = q.x - o.x;
            const dy = q.y - o.y;
            const len = Math.hypot(dx, dy) || 1;
            const life = Math.max(0, 1 - (now - p.t) / COMET_LIFE); // 1 at the head, 0 at the end of the tail
            const off = i === tail.length - 1 ? 0 : (Math.random() * 2 - 1) * stray * (1.5 + 9 * (1 - life));
            return [p.x - (dy / len) * off, p.y + (dx / len) * off, life];
          });
          for (let i = 1; i < pts.length; i++) {
            const [x0, y0] = pts[i - 1];
            const [x1, y1, life] = pts[i];
            ctx.beginPath();
            ctx.moveTo(x0, y0);
            ctx.lineTo(x1, y1);
            ctx.strokeStyle = `rgba(${pal.glow}, ${(0.32 * life).toFixed(3)})`;
            ctx.lineWidth = (w * 2.8) * life + 0.5;
            ctx.stroke();
            ctx.strokeStyle = `rgba(${pal.core}, ${(0.95 * life).toFixed(3)})`;
            ctx.lineWidth = w * life + 0.3;
            ctx.stroke();
          }
          if (Math.random() < 0.35) {
            // a fork off the front half of the tail
            const [fx, fy, life] = pts[Math.floor(pts.length * (0.5 + Math.random() * 0.45))] || pts[pts.length - 1];
            ctx.beginPath();
            ctx.moveTo(fx, fy);
            let x = fx;
            let y = fy;
            for (let k = 0; k < 3; k++) {
              x += (Math.random() * 2 - 1) * 9;
              y += (Math.random() * 2 - 1) * 9;
              ctx.lineTo(x, y);
            }
            ctx.strokeStyle = `rgba(${pal.core}, ${(0.7 * life).toFixed(3)})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }
      }
      ctx.restore();
      // the flare on the logo: bright in flight, flickering, dimming once it lands
      const glow = flying ? 0.85 + Math.random() * 0.15 : Math.max(0, 1 - (now - started - FLIGHT) / (COMET_LIFE * 1.4));
      if (head && glow > 0) flare(ctx, head.x, head.y, 30 + Math.random() * 8, glow, PALETTES.gold);
      embers(ctx, sparks, dt);
      if (flying || tail.length || sparks.length || glow > 0) requestAnimationFrame(paint);
      else canvas.remove();
    };
    requestAnimationFrame(paint);
  }

  function enter(event) {
    if (gone) return;
    if (event.type === "keydown" && !KEYS.has(event.key)) return;
    if (event.cancelable) event.preventDefault();
    gone = true;
    stop();
    body.classList.remove("intro-hold"); // a click before the opening was let go: the way in runs at once

    // Where the logo stands now, and where and how small it lands: on the rail's own shield, so when the opening
    // fades the rail's shield is already there in its place. Without the rail, the top left corner. Its size is taken
    // without the growing (offsetHeight), since leaving shows it at full size at once.
    const box = logo.getBoundingClientRect();
    const target = document.querySelector(".rail-logo svg");
    const spot = target ? target.getBoundingClientRect() : null;
    const dockX = spot ? spot.left + spot.width / 2 : DOCK;
    const dockY = spot ? spot.top + spot.height / 2 : DOCK;
    const size = spot ? spot.height : DOCK_SIZE;
    root.style.setProperty("--dock-x", `${dockX}px`);
    root.style.setProperty("--dock-y", `${dockY}px`);
    logo.style.setProperty("--fly-x", `${dockX - (box.left + box.width / 2)}px`);
    logo.style.setProperty("--fly-y", `${dockY - (box.top + box.height / 2)}px`);
    logo.style.setProperty("--fly-s", `${size / (logo.offsetHeight || box.height)}`);

    body.classList.add("entering");
    if (!reduced) comet();
    sweep();
    document.dispatchEvent(new Event("tg:entering")); // the page's layers come in behind the circle (pages.js)
    const finish = () => {
      body.classList.remove("intro-on", "entering");
      body.classList.add("entered");
      cancelAnimationFrame(frame); // nothing keeps running behind the site
      board = [];
      intro.querySelector(".intro-circuits")?.replaceChildren();
    };
    if (reduced) finish();
    else setTimeout(finish, OPENED);
  }

  const options = { passive: false };
  function stop() {
    intro.removeEventListener("click", enter);
    window.removeEventListener("wheel", enter, options);
    window.removeEventListener("touchstart", enter, options);
    window.removeEventListener("keydown", enter);
  }

  intro.addEventListener("click", enter);
  window.addEventListener("wheel", enter, options);
  window.addEventListener("touchstart", enter, options);
  window.addEventListener("keydown", enter);
  intro.tabIndex = 0;
  intro.focus({ preventScroll: true });
})();
