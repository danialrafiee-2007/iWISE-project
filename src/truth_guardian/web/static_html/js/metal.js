// The site in real reflecting metal, in the project's own colours: emerald steel (the banners, the rail), pearl plates (the
// panels and cards), emerald running into copper (their cover strips), copper and emerald buttons, mint pills, silver rings.
//
// Three canvases (WebGL2) lie behind the HTML: the rail's, the pages' (as tall as the window and a little more, it goes along
// as the page scrolls) and the open window's. Every word, button and field stays real HTML above them: read aloud, chosen,
// focused and translated as before. A surface has a bevelled edge and a slow liquid swell and mirrors one painted room of the
// site's emerald, mint and peach; a press sends a wave through all that is in sight. ROLES below says which piece is of which
// metal; new pieces (a report, an answer) are found as they come. What the canvases cannot follow, because it scrolls or
// turns by itself (lists, the tour's card, the decks), wears pictures of the same metals, drawn once by the same shader.
//
// Without WebGL2, on a computer that would draw it by software, in a high-contrast theme or when the graphics card gives up,
// the site keeps the glass it has today: style.css is untouched and metal.css works only under :root.metal, which is set here
// once all is ready. With "reduce motion" the metal stands still. It draws only while it is seen, at half rate when nothing
// moves, comes to rest when nobody has touched the site for a while, and takes fewer points on a slow computer.

(() => {
  const root = document.documentElement;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (window.matchMedia("(forced-colors: active)").matches) return;
  const force = new URLSearchParams(location.search).has("metal"); // for a test on a computer without a graphics card
  // D-450: screen pixels per CSS pixel as the site is really shown (the live site's frame draws it at 0.8, js/ui.js).
  const sharp = () => window.TG?.sharp?.() || window.devicePixelRatio || 1;
  const WAVES = 4, MARKS = 12;
  const MARGIN = 14; // px a canvas reaches past its host, for a card lifted under the pointer
  const OVER = 220; // px the pages' canvas reaches past the window above and below, for the next scroll
  const REST = 30000; // ms without a touch after which the swell comes to rest

  // ---- The metals: three tones each, from what they mirror in the dark to what they mirror in the light. `rest` is the tone
  // a wide surface settles on and `calm` how close it stays to it, so the words on it can always be read. ----
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  const METALS = {
    steel: { tones: ["#03120f", "#11352b", "#6fb09b"], stain: 0.22, rest: 0.3, calm: 0.6, bevel: 11, dome: 0.05, swell: 1 },
    slab: { tones: ["#03120f", "#0f332a", "#5f9c88"], stain: 0.12, rest: 0.34, calm: 0.9, bevel: 11, dome: 0.02, swell: 0.8, gloss: 0.2 },
    // A leaf is a small dark panel of words, with clearer folds than a slab (D-440).
    leaf: { tones: ["#03120f", "#12392e", "#79b8a1"], stain: 0.16, rest: 0.34, calm: 0.66, bevel: 11, dome: 0.04, swell: 1, gloss: 0.4 },
    column: { tones: ["#030f0d", "#12342d", "#86c7b0"], stain: 0.14, rest: 0.36, calm: 0.6, bevel: 9, dome: 0.55, swell: 0.65, gloss: 0.4 },
    smoke: { tones: ["#08201b", "#23483e", "#a9d8c7"], stain: 0.06, rest: 0.34, calm: 0.94, bevel: 5, dome: 0.3, swell: 0.6, soft: 4, gloss: 0.25 },
    pearl: { tones: ["#8fb5a6", "#e4eeea", "#ffffff"], stain: 0.18, rest: 0.52, calm: 0.58, bevel: 11, dome: 0.05, swell: 0.9 },
    sheet: { tones: ["#9dc2b3", "#edf5f1", "#ffffff"], stain: 0.1, rest: 0.6, calm: 0.9, bevel: 11, dome: 0.03, swell: 0.8, gloss: 0.4 },
    plate: { tones: ["#8fbaa9", "#e9f3ee", "#ffffff"], stain: 0.1, rest: 0.66, calm: 0.9, bevel: 8, dome: 0.03, swell: 0.8, gloss: 0.4 },
    cover: { tones: ["#051a16", "#2d6b56", "#b9ecd9"], to: ["#7d4021", "#e0a582", "#fff3ea"], stain: 0.3, rest: 0.45, calm: 0.12, bevel: 11, dome: 0.5, swell: 1.2 },
    // no swell and no wave: the Ask panel
    still: { tones: ["#a3c7b9", "#eef6f2", "#ffffff"], stain: 0, rest: 0.62, calm: 1.28, bevel: 11, dome: 0, swell: 0, gloss: 0.4 },
    mint: { tones: ["#5d9d89", "#b4e0d2", "#f4fffb"], stain: 0.12, rest: 0.62, calm: 0.8, bevel: 6, dome: 0.5, swell: 0.6, soft: 4 },
    drop: { tones: ["#2c7a63", "#9fe0c9", "#f6fffb"], stain: 0.14, rest: 0.6, calm: 0.45, bevel: 12, dome: 0.5, swell: 0.5, soft: 3 },
    lens: { tones: ["#4f9a84", "#b0e2d1", "#f8fffc"], stain: 0.12, rest: 0.56, calm: 0.72, bevel: 9, dome: 0.5, swell: 0.6, soft: 3 },
    white: { tones: ["#93b5a7", "#e9f2ee", "#ffffff"], stain: 0.1, rest: 0.6, calm: 0.75, bevel: 6, dome: 0.5, swell: 0.6, soft: 4 },
    copper: { tones: ["#a4562d", "#eba47c", "#fff0e4"], stain: 0.12, rest: 0.6, calm: 0.75, bevel: 8, dome: 0.5, swell: 0.7, soft: 4 },
    emerald: { tones: ["#07291e", "#1f6b52", "#bdf0db"], stain: 0.12, rest: 0.42, calm: 0.75, bevel: 8, dome: 0.5, swell: 0.7, soft: 4 },
    wine: { tones: ["#2f0b13", "#7a2a3a", "#f3b9c2"], stain: 0.05, rest: 0.4, calm: 0.9, bevel: 6, dome: 0.4, swell: 0.7, soft: 4, gloss: 0.4 },
    gold: { tones: ["#9a6a12", "#f0cd86", "#fffaf0"], stain: 0.08, rest: 0.62, calm: 0.8, bevel: 6, dome: 0.5, swell: 0.6, soft: 4 },
    sky: { tones: ["#4b6f9e", "#c3daf7", "#ffffff"], stain: 0.06, rest: 0.62, calm: 0.8, bevel: 6, dome: 0.5, swell: 0.6, soft: 4 },
    rose: { tones: ["#a04a4a", "#f2b8b4", "#fff3f1"], stain: 0.06, rest: 0.62, calm: 0.8, bevel: 6, dome: 0.5, swell: 0.6, soft: 4 },
    silver: { tones: ["#3c5a50", "#c9dad3", "#ffffff"], stain: 0.16, rest: 0.6, calm: 0, bevel: 5, dome: 0.7, swell: 0.4 },
    // the opening's guard and name, and the logo there and on the rail (D-438)
    armour: { tones: ["#03120f", "#1c4a3c", "#a5dcc8"], stain: 0.2, rest: 0.42, calm: 0.1, bevel: 9, dome: 0.5, swell: 0.9 },
    shadow: { tones: ["#010806", "#072019", "#2f6b57"], stain: 0.08, rest: 0.3, calm: 0.6, bevel: 9, dome: 0.1, swell: 0.8, gloss: 0.35 },
    clasp: { tones: ["#16352b", "#7fb3a1", "#f2fffa"], stain: 0.16, rest: 0.5, calm: 0.1, bevel: 6, dome: 0.6, swell: 0.5 },
    lip: { tones: ["#4a7a69", "#a9d6c6", "#f6fffb"], stain: 0.08, rest: 0.55, calm: 0, bevel: 3, dome: 0.5, swell: 0.3, soft: 5, gloss: 0.4 },
    jade: { tones: ["#07402b", "#33a578", "#d2f8e6"], stain: 0.08, rest: 0.54, calm: 0.55, bevel: 9, dome: 0.4, swell: 0.7 },
    frost: { tones: ["#a9d3c1", "#fbfffd", "#ffffff"], stain: 0.04, rest: 0.8, calm: 0.75, bevel: 4, dome: 0.3, swell: 0.3 },
    letters: { tones: ["#8a4522", "#eba47c", "#fff6ef"], stain: 0.1, rest: 0.56, calm: 0.3, bevel: 5, dome: 0.6, swell: 0.8, soft: 2.4 },
  };
  for (const m of Object.values(METALS)) { m.a = new Float32Array(m.tones.flatMap(hex)); m.b = new Float32Array((m.to || m.tones).flatMap(hex)); }
  const FLAT = new Set(["steel", "slab", "pearl", "sheet", "plate", "still"]); // as a picture these are a plate, the others a pill

  // ---- Which piece is of which metal: the first line that fits. `strip` adds a cover strip along the top, as high as the
  // piece's own ::before; `ring` and `frame` are only a rim, round or square, with the piece's own paint inside; `of` draws
  // the piece in the shape of the card it belongs to; `words` and `marks` keep the metal calm under them; `copper` is where a
  // strip begins to run into copper, and `turn` runs it the other way in a language written from the right. `under` is the flat
  // colour that lies beneath a dark piece with pale words: a very fast scroll can be a picture or two ahead of the canvas. ----
  const ROLES = [
    [".chat, .chat .composer, .chat .msg.assistant .msg-body", "still"], // the owner's word: no waves behind a conversation
    ['.page[data-page="models"] .tab-panel, .tgd-card, .out-dialog .rp-claim', "still"], // nor behind a report and a diagram (D-434)
    [".banner", "steel", { words: ".banner-text, .title-text", under: "#0c2a22" }],
    [".arch-chain", "slab", { under: "#0b2821" }],
    [".imp-rail", "steel", { words: ".imp-rail-name, .imp-rail-count" }],
    [".imp-rail-lens, .tab-glass", "lens"],
    [".person-feature, .person-card", "pearl", { words: ".person-name, .person-role" }],
    [".person-cover", "cover", { of: ".card" }],
    [".imp-head", "cover", { of: ".card", words: "h3", copper: 0.62, turn: true }],
    [".avatar", "silver", { ring: true }],
    [".stage.opens", "plate", { strip: true }],
    ['.page[data-page="models"] :is(.ck-form-card, .fool-answer, .ex-deck, .tk-stage), #panel-agent .tab-body > .rp-card', "plate", { strip: true }],
    [".tgd-node.is-active", "copper", { shape: "plate" }], // the boxes of a diagram, in the colour of what they say
    [".tgd-node:is(.is-done, .tone-good)", "mint", { shape: "plate" }],
    [".tgd-node.tone-bad", "rose", { shape: "plate" }],
    [".tgd-node.tone-warn", "gold", { shape: "plate" }],
    [".tgd-node.tone-odd", "sky", { shape: "plate" }],
    [".tgd-node.tgd-round, .tgd-node.cm-src", "copper", { shape: "plate" }],
    [".tgd-node", "plate"],
    [".ch-group .ch-item.kind-trained", "gold", { shape: "plate" }], // what runs in each part, drawn as a diagram (D-439)
    [".ch-group .ch-item.kind-online", "sky", { shape: "plate" }],
    [".ch-group .ch-item.kind-code", "mint", { shape: "plate" }],
    [".ch-group :is(.ch-item, .ch-take, .ch-out, .ch-part), .pa-in, .pa-shown", "plate"],
    [".pa-when", "copper", { shape: "plate" }], // how each input goes through, drawn as the list above it (D-441)
    [".pa-go", "smoke"],
    [".rp-card, .rp-claim, .score, .composer, .fool-apply-row, .imp-item, .msg.assistant .msg-body", "plate"],
    [".msg.user .msg-body", "steel"],
    [".card", "sheet"],
    [".ag-graph", "steel", { frame: 10 }],
    [".pg-term", "steel", { frame: 8 }],
    [".pa-tab:not([aria-selected='true'], [aria-pressed='true'], [aria-checked='true']), .status-chip", "smoke"],
    [".lamp, .arch-key-dot", "silver", { ring: true, grow: 4 }],
    [':is(.btn-primary, .btn-ghost, .ex-arrow, .chip:not([aria-pressed="true"], [aria-checked="true"], [aria-selected="true"])):disabled, .btn-ghost[data-do="delete"]:not(.bad), .chip.off', "white"], // not to be pressed, or not lightly (D-419)
    [".liar-btn, .tool-btn.recording", "wine"],
    [".send-btn, .tool-btn", "emerald"],
    [':is(.chip, .btn-ghost):is([aria-pressed="false"], [aria-checked="false"], [aria-selected="false"]), .imp-chip:not(.imp-chip-mint, .imp-chip-peach, .imp-chip-red)', "white"],
    ['.btn-accent, .check-btn, .stage-more, .page[data-page="models"] .btn-primary, .tour-card .btn-primary, .imp-chip-peach', "copper"],
    [".btn-primary", "emerald"],
    [":is(.ch-more .stage, .stage.beyond) > .stage-no, .ch-dialog.gold .ch-dialog-tag", "gold"],
    [".run-mode.online > .stage-no", "sky"],
    [".ag-guide-mod", "gold", { shape: "plate" }], // in the card beside the architecture's map (D-440)
    [".ag-guide-x", "smoke"],
    [".ag-guide-back", "mint"],
    [".imp-chip-red, .btn-ghost.bad", "rose"],
    [".chip-rank, .stage-no, .ch-dialog-tag, .imp-count, .imp-chip-mint, .check-offline, .pg-live, .btn-ghost, .chip, .ex-arrow, .pa-tab, .tour-count, .tgd-btn", "mint"],
  ];
  const ALL = ROLES.map((r) => r[0]).join(", ");
  const NEVER = "dialog, .ex-card, .tk-face, .pop"; // nothing of the page's canvas under these
  const BUSY = ".ag-graph, .pg-term, .ex-deck, .tk-stage, .ch-group, .arch-paths .ch-lines, .pa-tip"; // these move by themselves all the time: nothing to look for in them
  const SCROLLS = ".chat-log, .imp-list, .tgd-view, .ch-group, .pa-edge, .ag-guide"; // lists that scroll as soon as they are long, or have a hundred pieces: these wear pictures from the start
  // The pieces outside the pages whose paint is a picture: [selector, metal, shape].
  const PICTURES = [
    [".log-fab, .tour-x", "smoke", "pill"],
    [".tour-card", "plate", "plate"],
    [".pop-lang", "slab", "plate"],
    [".ag-side, .ag-guide, .ch-tip", "leaf", "plate"], // the words beside the architecture's map and at the pointer
  ];

  const VERTEX = `#version 300 es
in vec2 corner; uniform vec2 view, origin; uniform vec4 box; uniform float reach; out vec2 at;
void main() { at = box.xy - reach + corner * (box.zw + 2.0 * reach); vec2 c = (at - origin) / view * 2.0 - 1.0; gl_Position = vec4(c.x, -c.y, 0.0, 1.0); }`;

  // The room the metal mirrors, painted once: folds of emerald satin with mint light, white lamps and a ribbon of peach.
  const ROOM = `#version 300 es
precision highp float; in vec2 at; out vec4 color;
vec3 tone(float f) {
  vec3 c = mix(vec3(.016,.082,.07), vec3(.067,.208,.169), smoothstep(.0,.22,f));
  c = mix(c, vec3(.176,.42,.337), smoothstep(.2,.4,f));
  c = mix(c, vec3(.624,.878,.788), smoothstep(.4,.55,f));
  c = mix(c, vec3(1.), smoothstep(.55,.64,f));
  c = mix(c, vec3(.95,.72,.57), smoothstep(.66,.75,f));
  c = mix(c, vec3(.902,.596,.427), smoothstep(.75,.83,f));
  return mix(c, vec3(.05,.16,.14), smoothstep(.86,1.,f));
}
void main() {
  vec2 p = at * vec2(3.4, 2.6);
  p += .55 * vec2(sin(p.y * 1.9 + .6), cos(p.x * 1.4 + 1.1));
  p += .28 * vec2(sin(p.y * 3.3 + 2.), cos(p.x * 2.6 + .4));
  vec3 c = tone(.5 + .5 * sin(p.x * 1.15 + p.y * 2.1));
  vec2 lamp = abs(at - vec2(.3, .22)) - vec2(.17, .035);
  c = mix(c, vec3(1.), .9 * (1. - smoothstep(0., .05, max(lamp.x, lamp.y))));
  lamp = abs(at - vec2(.78, .7)) - vec2(.1, .02);
  c = mix(c, vec3(1., .93, .87), .8 * (1. - smoothstep(0., .05, max(lamp.x, lamp.y))));
  color = vec4(c, 1.);
}`;

  const METAL = `#version 300 es
precision highp float; in vec2 at; out vec4 color;
uniform vec4 box, words, frame; uniform float formed, fine, line, radius, hole, cut, bevel, dome, swell, stain, soft, gloss, rest, calm, alpha, lit, time, px, marks;
uniform vec3 a[3], b[3], spot; uniform vec2 run, hand, turn, thrown, mark[${MARKS}]; uniform vec4 wave[${WAVES}]; uniform sampler2D room, form;

float height(vec2 p) {
  p *= .0125;
  return .6 * sin(p.x * 1.1 + 1.5 * sin(p.y * 1.6 + time * .31) + time * .23) + .4 * sin(p.y * 2.2 + 1.3 * sin(p.x * .8 - time * .27) - time * .19);
}
vec3 tones(vec3 t[3], float v) { return v < .5 ? mix(t[0], t[1], v * 2.) : mix(t[1], t[2], v * 2. - 1.); }

void main() {
  // The shape: how far inside its edge this point lies, and which way the edge is.
  vec2 half_ = box.zw * .5, p = at - box.xy - half_, out_;
  float r = min(radius, min(half_.x, half_.y)), d, edge, wide = bevel;
  if (formed > 0.) { // a shape of its own (a shield, a letter): read from its picture, turned back by as much as it has turned
    vec2 f = (vec2(turn.x * p.x + turn.y * p.y, turn.x * p.y - turn.y * p.x) + half_ - frame.xy) / frame.zw;
    if (f != clamp(f, 0., 1.)) discard;
    vec3 s = textureLod(form, f, 0.).xyz;
    d = -s.z * frame.z;
    out_ = vec2(turn.x * s.x - turn.y * s.y, turn.y * s.x + turn.x * s.y);
  } else {
    vec2 q = abs(p) - half_ + r;
    d = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
    out_ = (q.x > 0. && q.y > 0. ? normalize(q) : q.x > q.y ? vec2(1., 0.) : vec2(0., 1.)) * sign(p);
  }
  edge = -d;
  if (hole > 0.) { // a ring: round from its outer edge to the hole
    float in_ = length(p) - hole;
    if (in_ < edge) { edge = in_; out_ = -normalize(p + 1e-4); }
    wide = (half_.x - hole) * .5;
    d = -edge;
  }
  if (hole < 0.) { // a frame: the same, round a rectangle -hole px inside
    vec2 h = half_ + hole; float hr = max(r + hole, 4.);
    vec2 k = abs(p) - h + hr; float in_ = length(max(k, 0.)) + min(max(k.x, k.y), 0.) - hr;
    if (in_ < edge) { edge = in_; out_ = -(k.x > 0. && k.y > 0. ? normalize(k) : k.x > k.y ? vec2(1., 0.) : vec2(0., 1.)) * sign(p); }
    wide = -hole * .5;
    d = -edge;
  }
  if (cut > 0.) { // a strip that ends inside the card it lies on
    float foot = box.y + cut - at.y;
    if (foot < edge * .6) { edge = foot / .6; out_ = vec2(0., 1.); }
    wide = min(wide, cut * .45);
    d = max(d, -foot);
  }
  if (thrown.y > 0.) { // only the shadow it throws
    float dark = thrown.y * alpha * (1. - smoothstep(-.4 * thrown.x, thrown.x, d));
    color = vec4(vec3(.004, .035, .026) * dark, dark);
    return;
  }
  float cover = clamp(.5 - d / px, 0., 1.) * alpha;
  if (cover <= 0.) discard;

  // The surface's lean here: the round edge, a fine inner lip, the swell, the whole piece's dome and the waves passing.
  float t = clamp(edge / wide, 0., 1.), lip = (edge - wide) / 1.5;
  float slope = pow(1. - t, 1.7) * 1.9 - (hole == 0. ? .42 * (formed > 0. ? smoothstep(4., 9., wide) : smoothstep(40., 110., min(box.z, box.w))) * exp(-lip * lip) : 0.); // a small pill has no lip
  vec2 n = out_ * slope;
  vec2 see = fine > 0. ? (at - box.xy) * fine / box.z : at; // a small piece stands as a large one in the room, the same at any size
  float h0 = height(see);
  n += swell * 14. * vec2(height(see + vec2(2., 0.)) - h0, height(see + vec2(0., 2.)) - h0) * .5; // the swell 30 % calmer than D-432 (owner, 2026-12-19)
  bool column = box.w > box.z * 3.; // a long column is round across, mirrors more of the room in its narrow face, and is lit from its left
  if (column) n.x += dome * p.x / half_.x; else n.y += dome * p.y / half_.y;
  float stir = 0.;
  for (int i = 0; i < ${WAVES}; i++) {
    if (wave[i].w <= 0. || swell == 0.) continue;
    vec2 v = at - wave[i].xy; float far = length(v) + 1e-3, x = (far - wave[i].z * 430.) / 52.;
    float s = wave[i].w * exp(-x * x * .5) * exp(-wave[i].z * 1.5);
    n += v / far * s * sin(x * 2.6) * .6; stir += s; // a press's wave 30 % lower (owner, 2026-12-19)
  }
  vec3 N = normalize(vec3(n, 1.));
  vec2 R = 2. * N.z * N.xy;

  // What it mirrors; toward the edge the colours part a little, as in thick polished metal.
  vec2 uv = (column ? at / vec2(900., 820.) + vec2(.1, .34) : see / vec2(1500., 980.)) + R * .36 + hand * .035;
  float part = (.012 + .05 * min(abs(slope), 1.)) * (column ? .4 : min(gloss, 1.));
  vec3 c = vec3(textureLod(room, uv + R * part, soft).r, textureLod(room, uv, soft).g, textureLod(room, uv - R * part, soft).b);
  float v = dot(c, vec3(.3, .59, .11));
  vec2 w = abs(at - words.xy - words.zw * .5) - words.zw * .5;
  float under = words.z > 0. ? 1. - smoothstep(0., 70., length(max(w, 0.))) : 0.;
  for (int i = 0; i < int(marks); i++) under = max(under, 1. - smoothstep(9., 36., length(at - mark[i])));
  float quiet = max(calm * (1. - min(stir * .7, .6)), .93 * under * (1. - min(stir * .4, .3))) * t;
  float tone = mix(v, rest + (v - rest) * mix(.22, .08, under), quiet);
  if (hole > 0.) tone = mix(tone, .5 + .5 * cos(atan(p.y, p.x) * 4. + 1.1), .45); // turned on a lathe
  float along = (at.x - box.x) / box.z;
  along = smoothstep(run.x, .95, run.y > 0. ? 1. - along : along);
  vec3 m = mix(tones(a, tone), tones(b, tone), along);
  m += (c - v) * stain * (1. - quiet * .7);

  // The lamps on it: one from the upper left that leans to the pointer, one warm from below.
  vec3 L = normalize(vec3(-.5 + hand.x * .5, -.85 + hand.y * .35, .75));
  float shine = gloss * (1. - .92 * under * t);
  m += shine * pow(max(dot(N, normalize(L + vec3(0., 0., 1.))), 0.), 70.) * .75;
  m += vec3(.96, .68, .5) * shine * pow(max(dot(N, normalize(vec3(.35, .95, .55) + vec3(0., 0., 1.))), 0.), 34.) * .42;
  vec2 near = at - spot.xy; m += vec3(.62, .88, .79) * spot.z * .22 * exp(-dot(near, near) / 4200.);
  m *= 1. + lit * .06;
  m = mix(m, vec3(1.), .5 * (1. - smoothstep(0., line, edge)) * (.35 + .65 * max(-out_.y, column ? -out_.x * .8 : 0.)));
  color = vec4(clamp(m, 0., 1.) * cover, cover);
}`;

  // ---- A shape of its own (the shield, its check, the name's letters): drawn once on a small canvas and kept as a picture of
  // which way its nearest edge lies and how far it is, so the shader gives it the same round edge and light as any piece. ----
  function along(f, at, step, n, v, z, g) { // the squared distances of one row or column (Felzenszwalb and Huttenlocher)
    for (let q = 0; q < n; q++) g[q] = f[at + q * step];
    v[0] = 0; z[0] = -1e20; z[1] = 1e20;
    for (let q = 1, k = 0, s = 0; q < n; q++) {
      do { const r = v[k]; s = (g[q] - g[r] + q * q - r * r) / (q - r) / 2; } while (s <= z[k] && --k > -1);
      v[++k] = q; z[k] = s; z[k + 1] = 1e20;
    }
    for (let q = 0, k = 0; q < n; q++) { while (z[k + 1] < q) k++; const r = v[k]; f[at + q * step] = g[r] + (q - r) * (q - r); }
  }
  function carve(w, h, points, soften, draw) {
    const W = Math.round(w * points), H = Math.round(h * points), n = W * H, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.scale(points, points);
    draw(x);
    const ink = x.getImageData(0, 0, W, H).data, outer = new Float64Array(n), inner = new Float64Array(n), most = Math.max(W, H);
    for (let i = 0; i < n; i++) {
      const a = ink[i * 4 + 3] / 255;
      outer[i] = a === 1 ? 0 : a === 0 ? 1e20 : Math.max(0, 0.5 - a) ** 2;
      inner[i] = a === 1 ? 1e20 : a === 0 ? 0 : Math.max(0, a - 0.5) ** 2;
    }
    const v = new Uint16Array(most), z = new Float64Array(most + 1), g = new Float64Array(most);
    for (const f of [outer, inner]) { for (let i = 0; i < W; i++) along(f, i, W, H, v, z, g); for (let j = 0; j < H; j++) along(f, j * W, 1, W, v, z, g); }
    const far = new Float32Array(n);
    for (let i = 0; i < n; i++) far[i] = Math.sqrt(inner[i]) - Math.sqrt(outer[i]);
    // The direction is taken from a softened copy: where two edges meet in the middle of a letter the metal is round, not creased.
    let soft = far, r = Math.max(1, Math.round(soften * points));
    for (const [step, count, jump, lines] of [[1, W, W, H], [W, H, 1, W], [1, W, W, H], [W, H, 1, W]]) {
      const to = new Float32Array(n);
      for (let l = 0; l < lines; l++) {
        const at = l * jump, pick = (q) => soft[at + Math.min(count - 1, Math.max(0, q)) * step];
        let sum = 0;
        for (let q = -r; q <= r; q++) sum += pick(q);
        for (let q = 0; q < count; q++) { to[at + q * step] = sum / (2 * r + 1); sum += pick(q + r + 1) - pick(q - r); }
      }
      soft = to;
    }
    const data = new Float32Array(n * 4);
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
      const k = j * W + i, l = i ? k - 1 : k, e = i < W - 1 ? k + 1 : k, u = j ? k - W : k, o = j < H - 1 ? k + W : k;
      data[k * 4] = (soft[l] - soft[e]) / (e - l); data[k * 4 + 1] = (soft[u] - soft[o]) / ((o - u) / W); data[k * 4 + 2] = far[k] / W; data[k * 4 + 3] = 1;
    }
    return { W, H, data };
  }
  const OUTLINE = "M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z", CHECK = "M8.5 12l2.5 2.5 4.5-5", BOX = [3, 1.5, 19, 21.5]; // as drawn in index.html
  const PLATE = "M120 40L182 55Q190 57 190 65V114C190 160 160 192 120 213C80 192 50 160 50 114V65Q50 57 58 55Z", TAB = "M95 18L100 13H140L145 18V30L140 35H100L95 30Z";
  const SHAPES = {
    shield: () => carve(BOX[2], BOX[3], 13, 0.35, (x) => { x.translate(-BOX[0], -BOX[1]); x.lineWidth = 0.7; x.lineJoin = "round"; const p = new Path2D(OUTLINE); x.fill(p); x.stroke(p); }),
    check: () => carve(BOX[2], BOX[3], 13, 0.2, (x) => { x.translate(-BOX[0], -BOX[1]); x.lineWidth = 2.3; x.lineCap = x.lineJoin = "round"; x.stroke(new Path2D(CHECK)); }),
    plate: () => carve(240, 240, 1.6, 2, (x) => x.fill(new Path2D(PLATE))),
    tab: () => carve(62, 34, 6, 0.8, (x) => { x.translate(-89, -7); x.fill(new Path2D(TAB)); }),
  };
  const carved = {};
  const shape = (name) => (carved[name] ||= SHAPES[name]());

  // The logo in a box of its own proportions: a thick shield with a polished rim, an emerald face and a raised white check.
  // The opening and the rail both draw it from here, at the same moment of the same swell, so the one lands on the other.
  function logo(x, y, w, h, alpha = 1, check = 1) {
    const u = w / BOX[2], inner = 0.83;
    const part = (metal, form, more) => ({ metal: METALS[metal], form: shape(form), x, y, w, h, alpha, fine: 620, line: Math.min(1.3, u * 0.5), soft: u < 3 ? 4.5 : 0, ...more }); // small, as on the rail, its thin rims mirror a softer room
    const face = { x: x + 9 * u * (1 - inner), y: y + 9.9 * u * (1 - inner), w: w * inner, h: h * inner };
    return [
      part("shadow", "shield", { y: y + 1.5 * u, cast: [1.6 * u, 0.5] }),
      part("emerald", "shield", { x: x + 0.8 * u, y: y + 1.05 * u, bevel: 1.2 * u }),
      part("clasp", "shield", { bevel: 0.95 * u }),
      part("jade", "shield", { ...face, bevel: 1.3 * u }),
      part("shadow", "check", { y: y + 0.6 * u, cast: [0.8 * u, 0.5], alpha: alpha * check }),
      part("frost", "check", { bevel: 0.95 * u, alpha: alpha * check }),
    ];
  }
  // The guard round it, 240 units a side as in index.html: the ring, its eight tabs turned by `turn` (radians), the shield plate.
  // Its lamps and its lit line stay in the page's own drawing above.
  function guard(x, y, side, { ring = 1, tabs = [], turn = 0, plate = 1 }) {
    const u = side / 240, out = [];
    const round = (metal, outer, inner, more) => ({ metal: METALS[metal], x: x + (120 - outer) * u, y: y + (120 - outer) * u, w: 2 * outer * u, h: 2 * outer * u, round: outer * u, hole: inner * u, fine: 900, alpha: ring, ...more });
    const part = (metal, form, frame, more) => ({ metal: METALS[metal], form: shape(form), x, y, w: side, h: side, frame: frame.map((v) => v * u), fine: 900, ...more });
    if (ring > 0.01) out.push(round("shadow", 103, 0, { y: y + 20 * u, cast: [7 * u, 0.55] }), round("shadow", 84, 0, { bevel: 10 * u }), round("armour", 103, 82, {}), round("lip", 103.5, 100, {}), round("lip", 85, 81.5, {}));
    tabs.forEach((alpha, k) => {
      if (alpha < 0.01) return;
      const a = turn + (k * Math.PI) / 4, where = { turn: [Math.cos(a), Math.sin(a)], alpha };
      out.push(part("shadow", "tab", [89, 7, 62, 34], { ...where, y: y + 2.4 * u, cast: [4 * u, 0.6] }), part("clasp", "tab", [89, 7, 62, 34], { ...where, bevel: 4.5 * u }));
    });
    if (plate > 0.01) {
      const s = 0.87, inner = [120 - 120 * s, 125 - 125 * s, 240 * s, 240 * s];
      out.push(part("shadow", "plate", [0, 0, 240, 240], { y: y + 4 * u, cast: [8 * u, 0.6], alpha: plate }), part("clasp", "plate", [0, 0, 240, 240], { bevel: 6 * u, alpha: plate }), part("armour", "plate", inner, { bevel: 9 * u, alpha: plate, metal: METALS.shadow }));
    }
    return out;
  }

  // ---- The painter: one canvas, its programs and the room. `paint` draws a list of pieces; all places are px of the host. ----
  function painter() {
    const canvas = document.createElement("canvas");
    canvas.className = "metal-canvas";
    canvas.setAttribute("aria-hidden", "true");
    const forms = new Map(); // the shapes this canvas has been given
    const gl = canvas.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power", failIfMajorPerformanceCaveat: !force });
    if (!gl) return null;
    let use;
    const program = (vertex, fragment) => {
      const made = gl.createProgram();
      for (const [kind, code] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const s = gl.createShader(kind);
        gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(made, s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "no shader");
      }
      gl.bindAttribLocation(made, 0, "corner");
      gl.linkProgram(made);
      if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(made) || "no program");
      const at = new Map();
      return [made, (name) => { if (!at.has(name)) at.set(name, gl.getUniformLocation(made, name)); return at.get(name); }];
    };
    function build() {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      // The room, 512 points a side, with its blurred copies for the softness of the polish.
      const SIDE = 512, room = gl.createTexture(), target = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, room);
      gl.texStorage2D(gl.TEXTURE_2D, 10, gl.RGBA8, SIDE, SIDE);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, room, 0);
      const [paintRoom, at] = program(VERTEX, ROOM);
      gl.useProgram(paintRoom);
      gl.viewport(0, 0, SIDE, SIDE);
      gl.uniform2f(at("view"), 1, 1);
      gl.uniform4f(at("box"), 1.5, 1.5, -2, -2);
      gl.uniform1f(at("reach"), 1.5);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.deleteFramebuffer(target);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT);
      const [metal, at2] = program(VERTEX, METAL);
      use = at2;
      gl.useProgram(metal);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform1i(use("form"), 1);
      forms.clear();
      wear({ W: 1, H: 1, data: new Float32Array(4) });
    }
    function wear(form) { // the picture of a shape, on the second place for pictures
      gl.activeTexture(gl.TEXTURE1);
      const had = forms.get(form);
      if (had) gl.bindTexture(gl.TEXTURE_2D, had);
      else {
        forms.set(form, gl.createTexture());
        gl.bindTexture(gl.TEXTURE_2D, forms.get(form));
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, form.W, form.H, 0, gl.RGBA, gl.FLOAT, form.data);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      }
      gl.activeTexture(gl.TEXTURE0);
    }
    const waving = new Float32Array(WAVES * 4);
    function paint(pieces, { wide, high, x = 0, y = 0, time = 4, hand = [0, 0], spot = [0, 0, 0], waves = [] }) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(use("view"), wide, high);
      gl.uniform2f(use("origin"), x, y);
      gl.uniform1f(use("time"), time);
      gl.uniform1f(use("px"), wide / canvas.width);
      gl.uniform2f(use("hand"), hand[0], hand[1]);
      gl.uniform3f(use("spot"), spot[0], spot[1], spot[2]);
      waving.fill(0);
      waves.slice(-WAVES).forEach((v, i) => waving.set(v, i * 4));
      gl.uniform4fv(use("wave"), waving);
      let last = null;
      for (const i of pieces) {
        const m = i.metal, w = i.words;
        gl.uniform4f(use("box"), i.x, i.y, i.w, i.h);
        if (w) gl.uniform4f(use("words"), w[0], w[1], w[2], w[3]); else gl.uniform4f(use("words"), 0, 0, 0, 0);
        gl.uniform1f(use("marks"), i.marks ? i.marks.length / 2 : 0);
        if (i.marks?.length) gl.uniform2fv(use("mark"), i.marks);
        gl.uniform1f(use("formed"), i.form ? 1 : 0);
        if (i.form) {
          const f = i.frame || [0, 0, i.w, i.h], turn = i.turn || [1, 0];
          wear(i.form);
          gl.uniform4f(use("frame"), f[0], f[1], f[2], f[3]);
          gl.uniform2f(use("turn"), turn[0], turn[1]);
        }
        gl.uniform1f(use("reach"), Math.max(1.5, i.cast?.[0] || 0));
        gl.uniform2f(use("thrown"), i.cast?.[0] || 0, i.cast?.[1] || 0);
        gl.uniform1f(use("fine"), i.fine || 0);
        gl.uniform1f(use("line"), i.line || 1.3);
        gl.uniform1f(use("soft"), i.soft || m.soft || 1.6);
        gl.uniform1f(use("radius"), i.round || 0);
        gl.uniform1f(use("hole"), i.hole || 0);
        gl.uniform1f(use("cut"), i.cut || 0);
        gl.uniform1f(use("bevel"), i.bevel || Math.min(m.bevel, i.h * 0.24));
        gl.uniform2f(use("run"), i.how?.copper || 0.42, i.how?.turn && root.dir === "rtl" ? 1 : 0);
        gl.uniform1f(use("alpha"), i.alpha ?? 1);
        gl.uniform1f(use("lit"), i.lit || 0);
        if (m !== last) {
          last = m;
          for (const name of ["dome", "swell", "stain", "rest", "calm"]) gl.uniform1f(use(name), m[name]);
          gl.uniform1f(use("gloss"), m.gloss || 1);
          gl.uniform3fv(use("a"), m.a);
          gl.uniform3fv(use("b"), m.b);
        }
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
    }
    build();
    return { canvas, gl, build, paint };
  }

  // ---- What a piece is, read from its style once and kept until its class or state or the window's size changes ----
  let looks = new WeakMap();
  const roleOf = (el) => ROLES.find((r) => el.matches(r[0]));
  function scrolls(el, stop) { // does it lie in something that scrolls by itself?
    for (let e = el.parentElement; e && e !== stop; e = e.parentElement) {
      if (e.matches(SCROLLS)) return true;
      if (e.scrollHeight <= e.clientHeight + 1 && e.scrollWidth <= e.clientWidth + 1) continue;
      const c = getComputedStyle(e);
      if (/auto|scroll/.test(c.overflowX + c.overflowY)) return true;
    }
    return false;
  }
  function look(el, shape, how) {
    let l = looks.get(el);
    if (l) return l;
    const css = getComputedStyle(shape);
    l = { half: css.borderTopLeftRadius.endsWith("%"), round: parseFloat(css.borderTopLeftRadius) || 0, border: parseFloat(css.borderTopWidth) || 0, strip: how.band || 0 };
    if (how.strip) { const b = getComputedStyle(el, "::before"); l.strip = b.content === "none" ? 0 : parseFloat(b.height) || 0; }
    looks.set(el, l);
    return l;
  }

  const layers = new Set();
  let touched = performance.now(); // when somebody last touched the site
  let clock = 4, clockAt = 0, pace = 1; // the swell's own time: it slows to a stop at rest, so it never jumps
  function advance(now) {
    if (still.matches || now <= clockAt) return;
    pace += ((now - touched > REST ? 0 : 1) - pace) * 0.03;
    clock += (Math.min(now - clockAt, 60) / 1000) * pace; clockAt = now;
  }
  const asleep = (now) => now - touched > REST && pace < 0.02;

  // ---- One layer: a canvas behind a host's HTML and the pieces on it ----
  // D-450: a host the page does not draw (the site under the opening, until it shows through its glass at 5.2 s) is not
  // drawn on its canvas either, however much changes in it; the site's coming in wakes it.
  const unseen = (el) => !!el.checkVisibility && !el.checkVisibility({ visibilityProperty: true });
  function layer({ host, scan, resting, seen = () => true, spotted = false, tall = false }) {
    const brush = painter();
    if (!brush) return null;
    const { canvas, gl } = brush;
    let pieces = [], share = 1, sized = "", frame = 0, hot = 0, last = 0, drawn = 0, slow = [], heavy = 0, first = 0, lost = false, glides = false, moved = true, parent = null, top = -MARGIN, high = 0, wide = 0;
    const unders = new Map(), waves = [], hand = { x: 0, y: 0, tx: 0, ty: 0 }, spot = { x: 0, y: 0, now: 0, to: 0 };
    const stats = { frames: 0, ms: 0, drawn: 0 };
    const sizes = new ResizeObserver(() => { if (!lost && seen()) render(performance.now()); }); // in the same frame, before it is shown

    function find() {
      const before = new Map(pieces.map((i) => [i.el, i]));
      const now = parent ? scan(parent) : [];
      for (const i of now) {
        const old = before.get(i.el);
        i.lit = old?.lit || 0; i.alpha = old?.alpha ?? 1; i.fresh = !old;
        if (old) before.delete(i.el); else sizes.observe(i.el);
      }
      for (const el of before.keys()) if (el !== parent) sizes.unobserve(el);
      pieces = now;
      for (const [el, under] of unders) if (!now.some((i) => i.el === el)) { under.remove(); unders.delete(el); }
      glides = tall && now.some((i) => i.el.matches(".composer, .imp-rail") && getComputedStyle(i.el).position === "sticky");
      wake(400);
    }
    function settle(to) { // the canvas goes to its host (the open window is another each time)
      if (parent === to) return;
      if (parent) sizes.unobserve(parent);
      parent = to;
      to.prepend(canvas);
      to.classList.add("metal-host");
      sizes.observe(to);
      sized = "";
      find();
    }

    // The part of a long page the canvas covers: it stays where it is until the page has scrolled some way.
    function reach(at, hHost) {
      const want = Math.min(hHost + 2 * MARGIN, window.innerHeight + 2 * OVER), end = hHost + MARGIN - want;
      const to = Math.max(-MARGIN, Math.min(Math.round(-at) - OVER, end));
      return want !== high || Math.abs(to - top) > OVER * 0.4 || to === -MARGIN || to === end ? [to, want] : [top, high];
    }

    // Where each piece lies in its host now, and how far it has faded in.
    function measure(moving) {
      const home = parent.getBoundingClientRect(), zoom = home.width / (parent.offsetWidth || 1) || 1; // the tour can enlarge the host itself
      const hHost = parent.offsetHeight;
      wide = parent.offsetWidth + 2 * MARGIN;
      [top, high] = tall ? reach(home.top, hHost) : [-MARGIN, hHost + 2 * MARGIN];
      const ratio = sharp(), size = `${wide}x${high}@${ratio}@${share}`; // another screen can be a sharper one
      if (size !== sized) {
        sized = size;
        const points = Math.min(2, ratio, Math.sqrt(6e6 / Math.max(1, wide * high))) * share;
        canvas.style.width = `${wide}px`; canvas.style.height = `${high}px`;
        canvas.width = Math.max(1, Math.round(wide * points));
        canvas.height = Math.max(1, Math.round(high * points));
        canvas.dataset.points = points.toFixed(2);
      }
      if (canvas.dataset.top !== String(top)) { canvas.dataset.top = top; canvas.style.top = `${top}px`; }
      const known = new Map();
      const opacity = (el) => {
        if (!el || el === parent) return 1;
        if (!known.has(el)) known.set(el, +getComputedStyle(el).opacity * opacity(el.parentElement));
        return known.get(el);
      };
      const out = [];
      for (const i of pieces) {
        const how = i.how, shape = how.of ? i.el.closest(how.of) : i.el, r = shape.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) { i.fresh = true; continue; } // hidden, as in a closed tab: its style is read when it is shown
        const l = look(i.el, shape, how);
        const grow = how.grow || (how.frame ? how.frame - l.border : 0);
        i.x = (r.left - home.left) / zoom - grow; i.y = (r.top - home.top) / zoom - grow;
        i.w = r.width / zoom + 2 * grow; i.h = r.height / zoom + 2 * grow;
        const away = i.y > top + high + 4 || i.y + i.h < top - 4;
        if (away) i.fresh = true; // how far it has faded in is read anew when it comes back
        else if (moving || i.fresh) { i.alpha = opacity(i.el); i.fresh = false; }
        if (tall && how.under) beneath(i, how.under, l.round, away ? 1 : i.alpha);
        if (away) continue;
        if (i.alpha < 0.01) continue;
        if (how.logo) { out.push(...logo(i.x, i.y, i.w, i.h, i.alpha)); continue; }
        i.round = (l.half ? r.width / zoom / 2 : l.round) + grow;
        i.hole = how.ring ? r.width / zoom / 2 - (how.grow ? 0.5 : l.border) : how.frame ? -how.frame : how.hole || 0;
        i.cut = how.of ? (i.el.getBoundingClientRect().bottom - r.top) / zoom : 0;
        i.words = how.words ? wordsIn(i.el, how.words, home, zoom) : null;
        i.marks = how.marks ? [...i.el.querySelectorAll(how.marks)].slice(0, MARKS).flatMap((m) => { const q = m.getBoundingClientRect(); return [(q.left + q.width / 2 - home.left) / zoom, (q.top + q.height / 2 - home.top) / zoom]; }) : null;
        i.lit += ((i.hover?.matches(":hover, :focus-visible") ? 1 : 0) - i.lit) * 0.14;
        out.push(i);
        if (l.strip > 1) out.push({ ...i, metal: METALS.cover, cut: l.strip + l.border, words: null, marks: null });
      }
      return out;
    }
    function beneath(i, colour, round, alpha) {
      let under = unders.get(i.el);
      if (!under) {
        under = document.createElement("div"); under.className = "metal-under"; under.setAttribute("aria-hidden", "true");
        unders.set(i.el, under); canvas.after(under);
      }
      const css = `left: ${i.x + 2}px; top: ${i.y + 2}px; width: ${i.w - 4}px; height: ${i.h - 4}px; border-radius: ${Math.max(0, round - 2)}px; background: ${colour}; opacity: ${alpha.toFixed(2)};`;
      if (under.dataset.css !== css) { under.dataset.css = css; under.style.cssText = css; }
    }
    // The box round the words themselves, not round their wider element.
    function wordsIn(el, which, home, zoom) {
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (const w of el.querySelectorAll(which)) {
        const range = document.createRange(); range.selectNodeContents(w);
        const r = range.getBoundingClientRect();
        if (r.width) { x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); }
      }
      return x1 > x0 ? [(x0 - home.left) / zoom, (y0 - home.top) / zoom, (x1 - x0) / zoom, (y1 - y0) / zoom] : null;
    }

    function render(now) {
      if (!parent || !parent.isConnected) return;
      const t0 = performance.now(), moving = hot > now, list = measure(moving || moved);
      moved = moving; // once more after the last move, where everything has come to
      advance(now);
      hand.x += (hand.tx - hand.x) * 0.08; hand.y += (hand.ty - hand.y) * 0.08;
      spot.now += (spot.to - spot.now) * 0.12;
      for (let i = waves.length - 1; i >= 0; i--) if (now - waves[i].at > 3200) waves.splice(i, 1);
      brush.paint(list, { wide, high, x: -MARGIN, y: top, time: clock, hand: [hand.x, hand.y], spot: [spot.x, spot.y, spot.now], waves: waves.map((v) => [v.x, v.y, (now - v.at) / 1000, 1]) });
      drawn = performance.now();
      stats.frames += 1; stats.ms += drawn - t0; stats.drawn = list.length;
    }

    function tick(now) {
      frame = 0;
      if (lost || !parent || !seen() || document.hidden || unseen(parent)) return;
      const moving = hot > now || waves.length > 0;
      if (!moving && (still.matches || resting() || asleep(now))) return; // a still picture until something changes
      frame = requestAnimationFrame(tick);
      const gap = now - last;
      if ((!moving && gap < 31) || drawn >= now) return; // at rest half as often is enough for so slow a swell; never twice in a frame
      last = now;
      render(now);
      // On a slow computer: fewer points, in two steps; the picture stays the same, a little softer. Not while the page or the
      // site comes in: then everything on it moves, and the metal is not what is slow. Where fewer points bring nothing,
      // something else is slow (or the browser saves power): the metal gets them all back, once and for all.
      if (moving && gap < 400 && !document.body.classList.contains("entering") && !document.querySelector(".entering-page")) slow.push(gap);
      if (slow.length >= 60) {
        const middle = slow.sort((x, y) => x - y)[30];
        slow = [];
        heavy = middle > 24 ? heavy + 1 : 0;
        if (heavy >= 2 && first >= 0) {
          heavy = 0;
          if (share === 1) { first = middle; share = 0.7; } else if (share === 0.7) share = 0.5; else { if (middle > first * 0.85) share = 1; first = -1; }
        }
      }
    }
    function wake(ms = 700) {
      if (lost) return;
      hot = Math.max(hot, performance.now() + ms);
      if (!frame) frame = requestAnimationFrame(tick);
    }

    const place = (e) => { const home = parent.getBoundingClientRect(), zoom = home.width / (parent.offsetWidth || 1) || 1; return [(e.clientX - home.left) / zoom, (e.clientY - home.top) / zoom]; };
    const self = {
      canvas, gl, stats, waves, wake, find, settle,
      get state() { return { pieces: pieces.length, drawn: stats.drawn, points: canvas.dataset.points, running: !!frame }; },
      press(e) { // a press sends its wave through every metal in sight, as one sheet of water
        if (lost || still.matches || !parent || !seen() || resting()) return;
        const [x, y] = place(e);
        waves.push({ x, y, at: performance.now() });
        wake(3300);
      },
      point(e) {
        if (!parent) return;
        hand.tx = (e.clientX / window.innerWidth) * 2 - 1; hand.ty = (e.clientY / window.innerHeight) * 2 - 1;
        const on = parent.contains(e.target);
        if (spotted && e.pointerType === "mouse") { if (on) [spot.x, spot.y] = place(e); spot.to = on ? 1 : 0; }
        if (on || spot.now > 0.02) wake(spotted || still.matches ? 900 : 0); // the light leans to the pointer slowly: half rate does
      },
      // The canvas scrolls with the page: it is drawn at once only where it has to move on, or where a piece stays in its place.
      scrolled() {
        if (!tall || lost || !parent) return;
        if (glides || reach(parent.getBoundingClientRect().top, parent.offsetHeight)[0] !== top) render(performance.now());
        else if (!frame) wake(0);
      },
    };
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); lost = true; root.classList.remove("metal"); });
    canvas.addEventListener("webglcontextrestored", () => {
      try { brush.build(); } catch { return; } // the glass stays
      lost = false; sized = "";
      if ([...layers].every((l) => !l.gl.isContextLost())) { root.classList.add("metal"); for (const l of layers) l.wake(); }
    });
    layers.add(self);
    if (host) settle(host);
    return self;
  }

  // ---- The same metals as pictures, for what scrolls or turns by itself: nine-part border images of a pill and of a plate ----
  async function pictures() {
    const brush = painter();
    if (!brush) return;
    const { canvas } = brush, style = [], urls = [];
    const draw = async (name, metal, w, h, round) => {
      canvas.width = w * 2; canvas.height = h * 2;
      brush.paint([{ metal: METALS[metal], x: 0.5, y: 0.5, w: w - 1, h: h - 1, round }], { wide: w, high: h });
      const blob = await new Promise((done) => { canvas.toBlob(done); });
      const url = URL.createObjectURL(blob);
      urls.push(url); style.push(`--metal-${name}: url("${url}");`);
      await new Promise((done) => { (window.requestIdleCallback || setTimeout)(done); }); // one at a time, between other work
    };
    for (const metal of ["copper", "emerald", "mint", "lens", "white", "wine", "gold", "sky", "rose", "smoke"]) await draw(`pill-${metal}`, metal, 120, 40, 20);
    for (const metal of ["plate", "slab", "steel", "sheet", "still", "leaf"]) await draw(`plate-${metal}`, metal, 320, 240, 22);
    for (const metal of ["mint", "rose", "gold", "sky", "copper"]) await draw(`plate-${metal}`, metal, 200, 60, 14); // a diagram's boxes
    await draw("tall", "leaf", 290, 640, 22); // the words beside the architecture's map
    await draw("swirl", "steel", 420, 300, 0);
    await draw("strip", "cover", 640, 90, 0);
    const sheet = document.createElement("style");
    sheet.textContent = `:root.metal { ${style.join(" ")} }`;
    document.head.append(sheet);
    await Promise.all(urls.map((u) => { const i = new Image(); i.src = u; return i.decode().catch(() => {}); }));
    root.classList.add("metal-pictures");
    brush.gl.getExtension("WEBGL_lose_context")?.loseContext();
  }

  // ---- The opening (js/intro.js) in the same metals (D-438): the guard, the logo in it and the name. Each part comes in as the
  // page's own drawing of it does, whose times are in intro.css; the tabs turn with it, under a light that stays where it is.
  // One canvas paints all three and each place wears its copy: the logo leaves by itself for the rail. It ends with the opening. ----
  let standing = () => {};
  const stands = new Promise((done) => { standing = done; }); // the opening's guard stands whole, or the opening is over
  async function opening() {
    const find = (s) => document.querySelector(`#intro ${s}`), body = document.body.classList;
    const hosts = [".intro-guard", ".intro-shield", ".intro-brand"].map(find), name = find(".intro-name");
    if (hosts.includes(null) || !name || !body.contains("intro-on")) return;
    const css = getComputedStyle(name), font = `${css.fontWeight} ${css.fontSize} ${css.fontFamily}`;
    await document.fonts.load(font).catch(() => {});
    const brush = body.contains("intro-on") && painter();
    if (!brush) return;
    const M = 14, copies = hosts.map(() => document.createElement("canvas")), parts = ["ring", "plate"].map((n) => find(`.g-${n}-part`));
    const tabs = [...document.querySelectorAll("#intro .g-tabs-turn > g")], wheel = find(".g-tabs-turn"), check = find(".intro-shield .check");
    let rows = [], wide = 0, high = 0, points = 2, letters = null, whole = false, over = false, frames = 0, ms = 0;
    copies.forEach((c, n) => { c.className = "intro-metal"; c.setAttribute("aria-hidden", "true"); hosts[n].append(c); });

    // The name's letters, each where the page has set it.
    function engrave() {
      const now = getComputedStyle(name), home = name.getBoundingClientRect(), w = name.offsetWidth + 2 * M, h = name.offsetHeight + 2 * M;
      return carve(w, h, 4, parseFloat(now.fontSize) * 0.012, (x) => {
        x.font = `${now.fontWeight} ${now.fontSize} ${now.fontFamily}`;
        x.lineWidth = parseFloat(now.fontSize) * 0.02; x.lineJoin = "round";
        const { fontBoundingBoxAscent: up, fontBoundingBoxDescent: down } = x.measureText("T"), line = M + (name.offsetHeight - up - down) / 2 + up;
        const text = [...name.childNodes].find((n) => n.nodeType === Node.TEXT_NODE), range = document.createRange();
        for (let i = 0; i < text.length; i++) {
          range.setStart(text, i); range.setEnd(text, i + 1);
          const at = M + range.getBoundingClientRect().left - home.left;
          x.fillText(text.data[i], at, line); x.strokeText(text.data[i], at, line);
        }
      });
    }
    function fit() {
      const sizes = [[hosts[0].offsetWidth, hosts[0].offsetHeight], [hosts[1].offsetWidth, hosts[1].offsetHeight], [name.offsetWidth, name.offsetHeight]];
      const was = JSON.stringify([rows.map((r) => [r.w, r.h]), points]);
      points = Math.min(3, 2 * Math.max(1, sharp())); // finer than the screen: the thin rims stay smooth
      rows = []; wide = 0; high = 0;
      for (const [w, h] of sizes) { rows.push({ w, h, y: high }); wide = Math.max(wide, w + 2 * M); high += h + 2 * M; }
      if (JSON.stringify([rows.map((r) => [r.w, r.h]), points]) === was) return;
      letters = engrave();
      brush.canvas.width = Math.ceil(wide * points); brush.canvas.height = Math.ceil(high * points);
      copies.forEach((c, n) => {
        const { w, h } = rows[n], on = n === 2 ? name : null;
        c.width = Math.round((w + 2 * M) * points); c.height = Math.round((h + 2 * M) * points);
        c.style.cssText = `left: ${(on?.offsetLeft || 0) - M}px; top: ${(on?.offsetTop || 0) - M}px; width: ${w + 2 * M}px; height: ${h + 2 * M}px;`;
      });
    }
    const seen = (el) => (whole ? 1 : +getComputedStyle(el).opacity);
    function draw(now) {
      const t0 = performance.now(), spin = new DOMMatrixReadOnly(getComputedStyle(wheel).transform);
      advance(now);
      const [ring, plate] = parts.map(seen), shown = tabs.map(seen), ticked = whole ? 1 : 1 - (parseFloat(getComputedStyle(check).strokeDashoffset) || 0) / 12;
      whole ||= ring + plate + ticked + shown.reduce((a, b) => a + b, 0) > 10.999;
      if (whole) standing();
      // D-450: until the ring's first part comes (2.55 s) none of it is seen: drawn empty once, then not again while the
      // traces grow, so the graphics card is free for their lightning.
      if (frames && !whole && ring + plate + ticked + shown.reduce((a, b) => a + b, 0) === 0) return;
      const [g, l, n] = rows, u = { x: M, y: n.y + M, w: n.w, h: n.h };
      brush.paint([
        ...guard(M, g.y + M, g.w, { ring, plate, tabs: shown, turn: Math.atan2(spin.b, spin.a) }),
        ...logo(M, l.y + M, l.w, l.h, 1, ticked),
        { metal: METALS.letters, form: letters, x: u.x - M, y: u.y - M, w: u.w + 2 * M, h: u.h + 2 * M, fine: 1500, bevel: u.h * 0.075, line: 0.8 },
      ], { wide: brush.canvas.width / points, high: brush.canvas.height / points, time: clock });
      copies.forEach((c, i) => {
        const x = c.getContext("2d");
        x.globalCompositeOperation = "copy";
        x.drawImage(brush.canvas, 0, Math.round(rows[i].y * points), c.width, c.height, 0, 0, c.width, c.height);
      });
      frames += 1; ms += performance.now() - t0;
    }
    function end() {
      if (over) return;
      over = true;
      standing();
      root.classList.remove("metal-opening");
      copies.forEach((c) => c.remove());
      window.removeEventListener("resize", again);
      brush.gl.getExtension("WEBGL_lose_context")?.loseContext();
    }
    function loop(now) {
      if (over) return;
      if (brush.gl.isContextLost() || body.contains("entered")) return end();
      if (!document.hidden) draw(now);
      if (!still.matches) requestAnimationFrame(loop);
    }
    const again = () => { fit(); if (still.matches) draw(performance.now()); };
    window.addEventListener("resize", again);
    document.addEventListener("tg:entering", () => { if (still.matches) setTimeout(end); }, { once: true });
    for (const name of Object.keys(SHAPES)) { shape(name); await new Promise((done) => { setTimeout(done); }); } // one at a time, between the traces' pictures
    fit();
    draw(performance.now());
    root.classList.add("metal-opening");
    if (window.TGMetal) window.TGMetal.opening = { get state() { return { over, frames, ms: +(ms / frames).toFixed(2), points }; } };
    if (!still.matches) requestAnimationFrame(loop);
  }

  // ---- The site's three layers ----
  const main = document.querySelector(".main"), rail = document.querySelector(".rail");
  if (!main || !rail) return;
  const waiting = () => document.body.classList.contains("intro-on") && !document.body.classList.contains("entering");
  const openWindow = () => [...document.querySelectorAll("dialog[open]")].pop() || null;
  const piece = (el, metal, how = {}) => ({ el, metal: METALS[metal], how, hover: el.closest("button, a, label, .btn-accent, .stage.opens") });
  const mark = (el, name, value) => { if (value === null) el.removeAttribute(name); else if (el.getAttribute(name) !== value) el.setAttribute(name, value); };
  const dress = (el, metal, shape = FLAT.has(metal) ? "plate" : "pill") => { mark(el, "data-metal", null); mark(el, "data-metal-picture", metal); mark(el, "data-metal-shape", shape); };

  // Every piece of a host that has a metal: drawn by the canvas, or, where it scrolls by itself, dressed in a picture of it.
  function piecesOf(host, never) {
    const out = [];
    for (const el of host.querySelectorAll(ALL)) {
      if (el.closest(never)) continue;
      const [, metal, how = {}] = roleOf(el), rim = how.ring || how.frame;
      if (scrolls(el, host)) { if (!rim) dress(el, metal, how.shape); continue; }
      if (rim) mark(el, "data-metal-rim", how.ring ? "ring" : "frame");
      else { mark(el, "data-metal-picture", null); mark(el, "data-metal", metal); }
      out.push(piece(el, metal, how));
    }
    return out;
  }
  const pageScan = () => { const page = main.querySelector(".page:not([hidden])"); return page ? piecesOf(page, NEVER) : []; };
  const railScan = () => [
    piece(rail, "column", { marks: ".rail-logo svg, .rail-btn:not(.rail-lamp) > svg" }),
    ...[...rail.querySelectorAll(".lamp")].map((el) => piece(el, "silver", { ring: true, grow: 5 })),
    ...[...rail.querySelectorAll(".rail-bead")].map((el) => piece(el, "drop")),
    ...[...rail.querySelectorAll(".rail-logo svg")].map((el) => piece(el, "jade", { logo: true })),
  ].map((i) => ({ ...i, hover: null }));
  // A window: a person's has an emerald steel frame round the photo and the paper; the others are a plate, with a cover strip
  // where they have one. What scrolls inside wears pictures.
  const windowScan = (dialog) => {
    const x = dialog.querySelector(".dialog-x");
    const person = !!dialog.querySelector(".person-dialog-inner");
    const body = person ? piece(dialog, "steel", { hole: -12 }) : piece(dialog, dialog.matches(".out-dialog") ? "still" : "sheet", { band: dialog.matches(".ch-dialog") ? 58 : 0 });
    return [{ ...body, hover: null }, ...piecesOf(dialog, ".dialog-x"), ...(x ? [piece(x, "white")] : [])];
  };
  const dressAll = () => {
    for (const [which, metal, shape] of PICTURES) for (const el of document.querySelectorAll(which)) dress(el, metal, shape);
    for (const el of document.querySelectorAll(".tour-card :is(.btn-primary, .btn-ghost, .tour-count)")) dress(el, roleOf(el)[1]);
  };

  try {
    const railLayer = layer({ host: rail, scan: railScan, spotted: true, resting: () => waiting() || !!openWindow() });
    if (!railLayer) return;
    const pageLayer = layer({ host: main, scan: pageScan, tall: true, resting: () => waiting() || !!openWindow() });
    const windowLayer = layer({ scan: windowScan, seen: () => !!openWindow(), resting: () => false });
    if (!pageLayer || !windowLayer) { for (const l of layers) l.canvas.remove(); return; }
    root.classList.add("metal");
    dressAll();
    // D-450: the pictures are drawn once the opening's guard stands whole, as the site is entered, or at once without an
    // opening, so their drawing (a picture read back from the graphics card each) never falls in the opening's lightning.
    const drawPictures = () => (window.requestIdleCallback || ((f) => setTimeout(f, 200)))(() => pictures().catch((e) => console.warn("metal: no pictures,", e.message)));
    if (!waiting()) drawPictures();
    else {
      let asked = false;
      const ask = () => { if (!asked) { asked = true; drawPictures(); } };
      stands.then(() => setTimeout(ask, 700));
      document.addEventListener("tg:entering", ask, { once: true });
      setTimeout(ask, 12000); // an opening that never stands whole
    }

    // What changes on the site: new pieces, another page or tab, a window, a button's state. Seen before the next picture.
    const canvases = new Set([...layers].map((l) => l.canvas));
    const holds = (el) => el.matches?.(ALL) || !!el.querySelector?.(ALL); // is it a piece, or is one in it?
    const matters = (n) => n.nodeType === 1 && !canvases.has(n) && (holds(n) || n.matches("dialog, .tour-layer, .tour-card, .ag-side, .ag-guide"));
    new MutationObserver((list) => {
      let pages = false, rails = false, windows = false, fresh = false, long = false;
      for (const m of list) {
        const el = m.target;
        if (m.type === "childList") { if (![...m.addedNodes, ...m.removedNodes].some(matters)) continue; fresh = true; } else looks.delete(el);
        if (m.type !== "childList" && m.attributeName !== "open" && !holds(el) && !rail.contains(el)) continue;
        if (m.attributeName === "open") { windows = pages = rails = true; continue; }
        if (el === document.body) { pages = rails = long = true; continue; }
        if (m.type !== "childList" && el.closest(BUSY)) continue; // a new piece in them counts (Apply, after a card's turn)
        if (rail.contains(el)) rails = true;
        else if (el.closest(".tour-card")) fresh = true; // its buttons' states
        else if (el.closest("dialog")) windows = true;
        else if (main.contains(el)) { pages = true; long ||= el.matches(".page, .tab-panel"); }
      }
      if (fresh) dressAll();
      if (windows) { const d = openWindow(); if (d) { windowLayer.settle(d); windowLayer.find(); } windowLayer.wake(1200); }
      if (pages) { pageLayer.find(); pageLayer.wake(long ? 2600 : 700); } // a page or the site coming in fades for a good while
      if (rails) railLayer.wake(long ? 2600 : 1600);
    }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class", "hidden", "open", "disabled", "aria-pressed", "aria-selected", "aria-checked", "aria-current", "aria-expanded"] });

    const touch = () => { const slept = performance.now() - touched > REST; touched = performance.now(); if (slept) for (const l of layers) l.wake(300); };
    const passive = { passive: true };
    document.addEventListener("pointerdown", (e) => { touch(); if (e.isPrimary && document.body.classList.contains("entered")) for (const l of layers) l.press(e); }, passive);
    document.addEventListener("pointermove", (e) => { touch(); for (const l of layers) l.point(e); }, passive);
    document.addEventListener("keydown", touch, passive);
    window.addEventListener("scroll", () => { touch(); pageLayer.scrolled(); }, passive);
    window.addEventListener("resize", () => { looks = new WeakMap(); for (const l of layers) l.find(); });
    document.addEventListener("visibilitychange", () => { for (const l of layers) l.wake(100); });
    still.addEventListener?.("change", () => { for (const l of layers) l.wake(100); });
    // Paper has another width than the window, and no canvas follows it there: it is printed in glass.
    window.addEventListener("beforeprint", () => root.classList.remove("metal"));
    window.addEventListener("afterprint", () => { if ([...layers].every((l) => !l.gl.isContextLost())) { root.classList.add("metal"); for (const l of layers) l.wake(); } });
    const screens = () => window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`).addEventListener?.("change", () => { for (const l of layers) l.wake(300); screens(); }, { once: true });
    screens(); // the window goes to a sharper screen, or back
    // Whatever moves by a style of its own (the rail's drop, a card that lifts, a page that fades, the tour's zoom) is followed.
    for (const type of ["transitionrun", "transitionend", "animationstart", "animationend", "focusin", "focusout"]) {
      document.addEventListener(type, (e) => {
        const el = e.target, ms = type === "transitionrun" || type === "animationstart" ? 1500 : 400;
        if (e.animationName === "site-peek") { for (const l of layers) l.wake(600); return; } // the site shows under the opening's glass
        if (rail.contains(el)) railLayer.wake(ms);
        else if (el.closest?.("dialog")) windowLayer.wake(ms);
        else if (main.contains(el) && !el.closest(BUSY) && holds(el)) pageLayer.wake(ms);
      });
    }
    window.TGMetal = { page: pageLayer, window: windowLayer, rail: railLayer };
    // D-450: the opening (js/intro.js) waits at its first picture until its metal is ready, or cannot be.
    opening().catch((e) => { root.classList.remove("metal-opening"); console.warn("metal: the opening keeps its glass,", e.message); })
      .finally(() => { window.TGMetal.ready = true; document.dispatchEvent(new Event("tg:opening-ready")); });
  } catch (e) {
    root.classList.remove("metal");
    console.warn("metal: not drawn,", e.message);
  }
})();
