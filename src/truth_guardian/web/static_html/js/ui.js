// The site's languages, the rail's two menus (the tour and the languages) and the tour itself, after the React
// site's LanguageMenu, TourMenu and Tour. No framework: plain DOM.

(() => {
  const MESSAGES = window.TG_MESSAGES || { en: {} };
  // The previous site's seven languages, in its order; Arabic and Persian named in English (the list reads left to right).
  const LANGUAGES = [
    { code: "en", name: "English", dir: "ltr" },
    { code: "ar", name: "Arabic", dir: "rtl" },
    { code: "zh", name: "中文", dir: "ltr" },
    { code: "fr", name: "Français", dir: "ltr" },
    { code: "ru", name: "Русский", dir: "ltr" },
    { code: "es", name: "Español", dir: "ltr" },
    { code: "fa", name: "Persian", dir: "rtl" },
  ];
  const root = document.documentElement;
  const find = (code) => LANGUAGES.find((l) => l.code === String(code || "").toLowerCase().split("-")[0]);

  // Every start opens in English (D-238): only a link's ?lang= chooses another language; the globe changes it for this
  // visit, and the choice is not kept for the next start.
  function detect() {
    try {
      const fromUrl = find(new URLSearchParams(location.search).get("lang"));
      if (fromUrl) return fromUrl.code;
    } catch { /* no URL */ }
    return "en";
  }

  let lang = detect();
  let scoped = null; // the language of a report being drawn, while TG.within draws it (D-249)
  const listeners = new Set();

  function t(key, vars) {
    const use = scoped || lang;
    const text = (MESSAGES[use] && MESSAGES[use][key]) || (MESSAGES.en && MESSAGES.en[key]) || key;
    return vars ? text.replace(/\{(\w+)\}/g, (all, name) => (name in vars ? String(vars[name]) : all)) : text;
  }

  // TG.within(code, draw): what draw writes with TG.t, and TG.lang while it runs, are in that language and not the
  // page's: the Guardian's answer and report are written in the question's language (D-249). Drawing only: nothing
  // asynchronous runs inside it.
  function within(code, draw) {
    const info = find(code);
    if (!info) return draw();
    const was = scoped;
    scoped = info.code;
    try { return draw(); } finally { scoped = was; }
  }

  // ---- The language a text is written in (D-249), told as the engine tells it (language.py, D-137) but smaller: the
  // script of the letters first (a Chinese character weighs as a word), then, where several languages share a script,
  // the letters only one of them writes and its small words. One of the site's languages or null: another language
  // (German, Japanese, Ukrainian...), or a text too short to tell, such as a name, leaves the page's language.
  const SCRIPTS = [
    ["Latin", /\p{Script=Latin}/u], ["Arabic", /\p{Script=Arabic}/u], ["Cyrillic", /\p{Script=Cyrillic}/u],
    ["Han", /\p{Script=Han}/u], ["Kana", /[\p{Script=Hiragana}\p{Script=Katakana}]/u], ["Hangul", /\p{Script=Hangul}/u],
  ];
  const WEIGHT = { Han: 3, Kana: 3, Hangul: 2 };
  // Typed Persian writes its own yeh and kaf (ی ک), typed Arabic the Arabic ones (ي ك); words are compared with them folded.
  const fold = (s) => s.replace(/ي/g, "ی").replace(/ك/g, "ک");
  const SMALL = {
    en: "the is are was were what who whom whose when where which how why does did do of in on and an to for with from has have its this that it be by at not or there",
    fr: "le les des du est et un une dans pour sur avec quel quelle quels quelles où comment pourquoi quand qui quoi ce cette ces il elle ils sont ont été au aux qu c l d n se ne pas plus par",
    es: "el los las del que y es un una por para con qué quién quiénes cuándo dónde cuál cuáles cómo está están son fue su sus al lo más hay",
    pt: "o os as do da dos das em é um uma não onde qual quem quando como fica foi são no na pelo pela ao",
    it: "il gli della dello che è per dove chi quando come perché sono nel nella questo questa",
    de: "der die das und ist ein eine wo wer was wann wie warum nicht mit von zu im den dem des sind",
    nl: "de het een van en niet wat wie waar wanneer hoe waarom zijn op met voor ligt",
    fa: "است در به از که این آن را با برای یک می چه چیست چیه کجا کجاست کدام چرا چگونه چطور آیا هست بود شد کرد هستند",
    ar: "في على إلى عن هل ماذا متى أين كيف لماذا هي التي الذي هذا هذه كان مع ذلك",
    ur: "ہے ہیں کا کی کے میں نے کیا کہاں",
  };
  const SMALL_SETS = Object.fromEntries(Object.entries(SMALL).map(([code, words]) => [code, new Set(fold(words).split(" "))]));
  const OWN = { fa: "پچژگیکۀ", ar: "يكةى", ur: "ٹڈڑںےھ", es: "ñ¿¡", fr: "œçèêëîïûùâ", pt: "ãõ", de: "ßäöü" };
  function pick(text, codes) {
    const words = fold(text.toLowerCase()).split(/[^\p{L}\p{M}]+/u).filter(Boolean);
    let best = null;
    let top = 0;
    let tie = false;
    for (const code of codes) {
      const own = OWN[code] || "";
      const score = 2 * words.filter((w) => SMALL_SETS[code].has(w)).length + [...text].filter((ch) => own.includes(ch)).length;
      if (score > top) { best = code; top = score; tie = false; } else if (score && score === top) tie = true;
    }
    return top && !tie ? best : null;
  }
  function language(text) {
    const s = String(text || "");
    const count = {};
    for (const ch of s) {
      if (!/\p{L}/u.test(ch)) continue;
      const script = (SCRIPTS.find(([, re]) => re.test(ch)) || ["Other"])[0];
      count[script] = (count[script] || 0) + (WEIGHT[script] || 1);
    }
    const [script, n] = Object.entries(count).sort((a, b) => b[1] - a[1])[0] || [];
    if (!script || n < 2) return null;
    const code = script === "Han" ? (count.Kana ? "ja" : "zh")
      : script === "Cyrillic" ? (/[іїєґ]/i.test(s) ? "uk" : "ru")
      : script === "Arabic" ? pick(s, ["fa", "ar", "ur"])
      : script === "Latin" ? pick(s, ["en", "fr", "es", "pt", "it", "de", "nl"])
      : null;
    return find(code)?.code || null;
  }

  // Every marked element takes its words in the chosen language: text (data-i18n), the rail's name tag and
  // accessible name (data-i18n-label) and a list's accessible name (data-i18n-aria).
  function apply() {
    const info = find(lang) || LANGUAGES[0];
    root.lang = info.code;
    root.dir = info.dir;
    document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    // In every page title, "Guardian" takes the home page's look: italic, in the site's peach (".title-text em").
    document.querySelectorAll(".title-text[data-i18n]").forEach((el) => {
      const text = el.textContent;
      const at = text.indexOf("Guardian");
      if (at < 0) return;
      el.textContent = text.slice(0, at);
      const em = document.createElement("em");
      em.textContent = "Guardian";
      el.append(em, text.slice(at + "Guardian".length));
    });
    document.querySelectorAll("[data-i18n-label]").forEach((el) => {
      const text = t(el.dataset.i18nLabel);
      el.dataset.label = text;
      el.setAttribute("aria-label", text);
      if (el.matches(".tool-btn, .send-btn")) el.title = text; // the composer's buttons show their name under the pointer
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nAria)));
    const intro = document.getElementById("intro");
    if (intro) intro.setAttribute("aria-label", `Truth Guardian. ${t("splash.enter")}`);
    renderLanguages();
    listeners.forEach((fn) => fn(lang));
  }

  function setLang(code) {
    if (!find(code) || code === lang) return;
    lang = code;
    window.TGLog?.log("language", "changed", code);
    apply();
  }

  window.TG = {
    t, setLang, within, language,
    dir: (code) => (find(code) || LANGUAGES[0]).dir,
    get lang() { return scoped || lang; },
    onLang: (fn) => listeners.add(fn),
  };

  // ---- The rail's menus: a click or tap opens one beside the rail; Esc, a click outside or a choice closes it ----

  const CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';

  function renderLanguages() {
    const list = document.getElementById("lang-menu");
    if (!list) return;
    list.innerHTML = "";
    for (const l of LANGUAGES) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "pop-item";
      item.setAttribute("role", "menuitemradio");
      item.setAttribute("aria-checked", String(l.code === lang));
      item.lang = l.dir === "rtl" ? "en" : l.code;
      item.innerHTML = `<span></span>${l.code === lang ? CHECK : ""}`;
      item.firstChild.textContent = l.name;
      item.addEventListener("click", () => {
        close();
        setLang(l.code);
      });
      list.appendChild(item);
    }
  }

  let openMenu = null;
  function close() {
    if (!openMenu) return;
    openMenu.querySelector(".pop").hidden = true;
    openMenu.querySelector(".rail-btn").setAttribute("aria-expanded", "false");
    openMenu.classList.remove("open");
    openMenu = null;
  }
  function open(menu, focus = true) {
    close();
    const pop = menu.querySelector(".pop");
    pop.hidden = false;
    menu.querySelector(".rail-btn").setAttribute("aria-expanded", "true");
    menu.classList.add("open");
    openMenu = menu;
    if (focus) (pop.querySelector('[aria-checked="true"]') || pop.querySelector(".pop-item:not([aria-disabled])"))?.focus();
  }

  document.querySelectorAll(".rail-menu").forEach((menu) => {
    // A click closes an open menu, except one the mouse has just opened by resting on it.
    menu.querySelector(".rail-btn").addEventListener("click", (e) => {
      if (openMenu !== menu) return open(menu);
      if (!(menu.hasAttribute("data-hover") && e.pointerType === "mouse")) close();
    });
    menu.querySelector(".pop").addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const items = [...menu.querySelectorAll(".pop-item:not([aria-disabled])")];
      const at = items.indexOf(document.activeElement);
      items[(at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
    });
  });
  // A menu marked data-hover (the AI engine) also opens while the mouse rests on it and closes a moment after it
  // leaves, as the previous site's AI engine menu did; a click or tap still opens it on touch screens.
  document.querySelectorAll(".rail-menu[data-hover]").forEach((menu) => {
    let timer = 0;
    menu.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      clearTimeout(timer);
      if (openMenu !== menu) open(menu, false);
    });
    menu.addEventListener("pointerleave", (e) => {
      if (e.pointerType !== "mouse") return;
      timer = setTimeout(() => { if (openMenu === menu) close(); }, 260);
    });
  });
  window.TG.closeMenus = close;

  // ---- The rail comes alive under the mouse: a light follows the pointer along it (--ly), and each icon grows and
  // rises the nearer the pointer is (--mag), like a dock. Mouse only; nothing moves for those who ask for less. ----
  const rail = document.querySelector(".rail");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (rail && !reducedMotion) {
    const buttons = [...rail.querySelectorAll(".rail-btn:not(.rail-lamp)")];
    let frame = 0;
    let lastY = null;
    const RANGE = 80; // px from an icon's centre at which it starts to grow
    const GROW = 0.26; // how much larger the icon right under the pointer is
    const update = () => {
      frame = 0;
      const box = rail.getBoundingClientRect();
      rail.style.setProperty("--ly", lastY === null ? "-200px" : `${lastY - box.top}px`);
      for (const b of buttons) {
        let mag = 1;
        if (lastY !== null) {
          const r = b.getBoundingClientRect();
          const d = Math.abs(lastY - (r.top + r.height / 2));
          mag = 1 + GROW * Math.max(0, 1 - d / RANGE) ** 2;
        }
        b.style.setProperty("--mag", mag.toFixed(3));
      }
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(update); };
    rail.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      lastY = e.clientY;
      schedule();
    });
    rail.addEventListener("pointerleave", () => { lastY = null; schedule(); });
  }

  // ---- The open page's bead (D-291): a neon glass lens behind the open page's button that goes along the rail to
  // the button clicked, and to the tour's or the languages' button while its menu is open (back when it closes). It
  // moves as a drop of water (D-293): down it drips, gathering speed and drawn out into a drop with its tail up; up it
  // slides, slowing as it comes, its tail down; a faint wet trail follows it and dries, and it settles round on the
  // button with no overshoot, taking longer the further it goes. It follows aria-current (pages.js), aria-expanded (the
  // menus above) and the tour's aria-pressed. ----
  if (rail) {
    const bead = document.createElement("span");
    bead.className = "rail-bead";
    bead.setAttribute("aria-hidden", "true");
    const trail = document.createElement("span");
    trail.className = "rail-trail";
    trail.setAttribute("aria-hidden", "true");
    rail.prepend(trail, bead);
    rail.classList.add("has-bead");
    let shown = null, lastY = null;
    const place = (glide) => {
      // The languages' menu while it is open, the tour's button while the tour runs (its pages change under it), else
      // the open page's button.
      const button = rail.querySelector(".rail-menu:not([data-hover]).open .rail-btn") || rail.querySelector('[data-tour][aria-pressed="true"]')
        || rail.querySelector('.rail-btn[aria-current="page"]');
      bead.classList.toggle("on", !!button);
      if (!button) return;
      const box = rail.getBoundingClientRect(), r = button.getBoundingClientRect();
      const y = r.top - box.top + r.height / 2;
      if (glide && shown && shown !== button && !reducedMotion && lastY !== null) {
        const down = y > lastY, far = Math.abs(y - lastY);
        const ms = Math.round(Math.min(1250, 600 + far * 1.5));
        // Down it falls: slow to start, faster, then a soft stop; up it slides: quick to start, slowing as it comes.
        const ease = down ? "cubic-bezier(0.55, 0, 0.35, 1)" : "cubic-bezier(0.25, 0.1, 0.2, 1)";
        bead.style.setProperty("--glide", `${ms}ms`);
        bead.style.setProperty("--ease", ease);
        bead.classList.remove("down", "up");
        void bead.offsetWidth; // its drop shape starts again on every move
        bead.classList.add(down ? "down" : "up");
        trail.style.top = `${Math.min(y, lastY).toFixed(1)}px`;
        trail.style.height = `${far.toFixed(1)}px`;
        trail.style.transformOrigin = down ? "50% 0%" : "50% 100%";
        trail.style.background = `linear-gradient(${down ? "180deg" : "0deg"}, rgb(88 186 150 / 0), rgb(140 206 180 / 0.45) 70%, rgb(196 236 220 / 0.65))`;
        trail.animate([{ transform: "scaleY(0)", opacity: 0 }, { transform: "scaleY(1)", opacity: 0.75, offset: 0.62 }, { transform: "scaleY(1)", opacity: 0 }],
          { duration: ms + 380, easing: ease });
      } else {
        bead.style.transition = "none";
      }
      bead.style.setProperty("--y", `${y.toFixed(1)}px`);
      if (bead.style.transition) { void bead.offsetWidth; bead.style.transition = ""; }
      shown = button;
      lastY = y;
    };
    new MutationObserver(() => place(true)).observe(rail, { subtree: true, attributes: true, attributeFilter: ["aria-current", "aria-expanded", "aria-pressed"] });
    bead.addEventListener("animationend", (e) => { if (!e.pseudoElement) bead.classList.remove("down", "up"); });
    window.addEventListener("resize", () => place(false));
    window.addEventListener("load", () => place(false));
    document.addEventListener("tg:entering", () => setTimeout(() => place(false), 50));
    place(false);
  }

  // ---- The mouse's light (D-348), as the owner asked, on the pattern of the rail's: the wet light the rail's glass
  // lens leaves as it glides (.rail-trail, D-293) follows the pointer (the logo's shield, css/style.css) the same way. A
  // soft band 10 px wide and blurred 1.5 px, clear where it starts and lighter towards the shield (soft mint at 70%,
  // pale at the head), three quarters lit at most; it reaches back over the way the shield came in the last 420 ms, and
  // when the mouse stops it dries all at once in 380 ms, as the rail's does once its lens has landed. One canvas over
  // the page, drawn only while some light is left; mouse only, and none for those who ask for less motion. ----
  if (!reducedMotion && window.matchMedia("(hover: hover)").matches) {
    const canvas = document.createElement("canvas");
    canvas.className = "tg-trail";
    canvas.setAttribute("aria-hidden", "true");
    document.body.append(canvas);
    const pen = canvas.getContext("2d");
    const SPAN = 420; // ms of the way behind the shield the band reaches over while the mouse moves
    const STILL = 70; // ms with no move after which the mouse has stopped
    const DRY = 380; // ms the band takes to dry once it has (the rail trail's 380 ms after its lens lands)
    const WIDTH = 10, BLUR = "blur(1.5px)", LIT = 0.75; // the rail trail's width, blur and brightest
    // px from the pointer's tip (the shield's point, leading up and to the left; its hot spot in css/style.css) to the
    // shield's middle, where the band meets it
    const MID_X = 10, MID_Y = 10;
    let points = [], lastMove = 0, frame = 0, ratio = 1;
    const size = () => {
      ratio = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(innerWidth * ratio);
      canvas.height = Math.round(innerHeight * ratio);
    };
    const draw = () => {
      frame = 0;
      const now = performance.now();
      pen.setTransform(1, 0, 0, 1, 0, 0);
      pen.clearRect(0, 0, canvas.width, canvas.height);
      const still = now - lastMove > STILL;
      if (!still) while (points.length > 2 && now - points[0].t > SPAN) points.shift();
      const fade = still ? 1 - (now - lastMove - STILL) / DRY : 1;
      if (fade <= 0) { points = []; return; }
      if (points.length > 1) {
        const tail = points[0], head = points[points.length - 1];
        let paint = "rgb(196 236 220 / 0.65)";
        if (Math.hypot(head.x - tail.x, head.y - tail.y) > 1) {
          paint = pen.createLinearGradient(tail.x, tail.y, head.x, head.y);
          paint.addColorStop(0, "rgb(88 186 150 / 0)");
          paint.addColorStop(0.7, "rgb(140 206 180 / 0.45)");
          paint.addColorStop(1, "rgb(196 236 220 / 0.65)");
        }
        pen.setTransform(ratio, 0, 0, ratio, 0, 0);
        pen.globalAlpha = LIT * fade;
        pen.filter = BLUR;
        pen.strokeStyle = paint;
        pen.lineWidth = WIDTH;
        pen.lineCap = "round";
        pen.lineJoin = "round";
        pen.beginPath(); // one stroke through the middles of the moves, so the band bends smoothly and never doubles
        pen.moveTo(tail.x, tail.y);
        for (let i = 1; i < points.length - 1; i++) {
          const p = points[i], q = points[i + 1];
          pen.quadraticCurveTo(p.x, p.y, (p.x + q.x) / 2, (p.y + q.y) / 2);
        }
        pen.lineTo(head.x, head.y);
        pen.stroke();
        pen.filter = "none";
        pen.globalAlpha = 1;
      }
      frame = requestAnimationFrame(draw);
    };
    size();
    window.addEventListener("resize", size);
    document.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const now = performance.now();
      if (now - lastMove > STILL + DRY) points = []; // a new move after the last band has dried starts a new band
      const between = e.getCoalescedEvents?.() || []; // the moves the browser gathered since the last event
      for (const p of between.length ? between : [e]) {
        const last = points[points.length - 1];
        const x = p.clientX + MID_X, y = p.clientY + MID_Y;
        if (last && Math.hypot(x - last.x, y - last.y) < 2) continue;
        points.push({ x, y, t: now });
      }
      lastMove = now;
      if (!frame) frame = requestAnimationFrame(draw);
    }, { passive: true });
  }

  // ---- The chosen tab's glass (D-296), after the owner's film: in every row of tabs (Model performance, About) the
  // chosen one sits under a mint glass pill that, when another tab is chosen, turns over on itself like a card (seen
  // edge-on halfway, a thin line between the two tabs) as it goes there, taking the new tab's width; eased in and out,
  // with no overshoot. It follows aria-selected, which pages.js sets. ----
  document.querySelectorAll('.tabs[role="tablist"]').forEach((row) => {
    const glass = document.createElement("span");
    glass.className = "tab-glass";
    glass.setAttribute("aria-hidden", "true");
    row.prepend(glass);
    row.classList.add("has-glass");
    let at = null; // the tab it sits on and that tab's box when it got there
    let later = false; // a new size or language while it turns: put in place once the turn is over (D-298)
    const boxOf = (tab) => ({ x: tab.offsetLeft, y: tab.offsetTop, w: tab.offsetWidth, h: tab.offsetHeight });
    const put = (b) => Object.assign(glass.style, { left: `${b.x}px`, top: `${b.y}px`, width: `${b.w}px`, height: `${b.h}px` });
    const place = (turn) => {
      if (!turn && glass.classList.contains("turning")) { later = true; return; } // never moved under its own turn
      const tab = row.querySelector('.tab[aria-selected="true"]');
      glass.classList.toggle("on", !!tab && tab.offsetWidth > 0);
      if (!tab || !tab.offsetWidth) return;
      const to = boxOf(tab);
      const from = at?.box;
      put(to);
      if (turn && from && at.tab !== tab && !reducedMotion) {
        const tabs = [...row.querySelectorAll(".tab")];
        const steps = Math.abs(tabs.indexOf(tab) - tabs.indexOf(at.tab));
        const dx = from.x + from.w / 2 - (to.x + to.w / 2), dy = from.y + from.h / 2 - (to.y + to.h / 2), sx = from.w / to.w;
        const turnTo = dx > 0 ? 180 : -180; // it turns over toward where it goes
        glass.getAnimations().forEach((a) => a.cancel());
        // While it turns its glass stops blurring what is behind it (redrawn at every frame of a turn, that blur made the
        // turn stutter, D-298) and the turn runs on the compositor alone (transform only).
        glass.classList.add("turning");
        const turnAnim = glass.animate([
          { transform: `perspective(700px) translate(${dx}px, ${dy}px) scaleX(${sx}) rotateY(0deg)` },
          { transform: `perspective(700px) translate(${dx / 2}px, ${dy / 2}px) scaleX(${(sx + 1) / 2}) rotateY(${turnTo / 2}deg)`, offset: 0.5 },
          { transform: "perspective(700px) translate(0px, 0px) scaleX(1) rotateY(" + turnTo + "deg)" },
        ], { duration: Math.min(820, 520 + (steps - 1) * 70), easing: "cubic-bezier(0.4, 0, 0.2, 1)" });
        const done = () => {
          if (glass.getAnimations().length) return; // a newer turn has started: it ends this one
          glass.classList.remove("turning");
          if (later) { later = false; place(false); }
        };
        turnAnim.onfinish = done;
        turnAnim.oncancel = done;
      }
      at = { tab, box: to };
    };
    new MutationObserver(() => place(true)).observe(row, { subtree: true, attributes: true, attributeFilter: ["aria-selected"] });
    // A row shown again, a new language (other words, other widths) or another window size: in place, at once.
    new ResizeObserver(() => place(false)).observe(row);
    listeners.add(() => requestAnimationFrame(() => place(false)));
    place(false);
  });
  document.addEventListener("mousedown", (e) => { if (openMenu && !openMenu.contains(e.target)) close(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && openMenu) {
      const button = openMenu.querySelector(".rail-btn");
      close();
      button.focus();
    }
  });

  // ---- The site tour (D-209, D-211), after the previous site's, for the judges: the site as a whole, the home page,
  // Model performance, the brain (Architecture: its map, its four parts, the trained models among them since D-240, and
  // six stages), Team, About and Contact. Each step opens its page (and tab), dims everything but the part it explains, and puts the card
  // where it covers none of that part; Back, Next, Autoplay (which counts only once the part is on screen), the arrow
  // keys and Escape, as there. The page stays usable underneath; only the card takes clicks. ----

  // The tour (D-315, D-317): every part of the site in order: the home page and the rail, Model performance, the brain
  // on the Architecture page, Team, About, Contact, the tour itself and the languages last. A step's words are
  // html.tour.<id>.t and .b, or the site's own words for its part (title, body), so a step can be taken out alone.
  const STEPS = [
    // The first step frames the site's name alone, a little larger and brighter (D-274, the owner 2026-12-04).
    { id: "welcome", url: "/", target: ".home-banner .title-text", lift: true },
    { id: "rail", url: "/", target: ".rail", seconds: 10 },
    { id: "home", url: "/", target: ".home-banner" },
    { id: "lamps", url: "/", target: ".home-banner .status-stack", seconds: 11 },
    { id: "ask", url: "/", target: "#composer", seconds: 11 },
    { id: "check", url: "/", target: "#chat-check", seconds: 11 },
    { id: "log", url: "/", target: ".log-fab", seconds: 10 },
    { id: "models", url: "/models", target: ".tabs" },
    { id: "answer", url: "/models", tab: "tab-report", target: "#panel-report", seconds: 11 },
    { id: "agent", url: "/models", tab: "tab-agent", target: "#panel-agent", seconds: 11 },
    { id: "fool", url: "/models", tab: "tab-fool", target: "#panel-fool", seconds: 11 },
    { id: "arch", url: "/architecture", target: ".arch-banner", seconds: 10 },
    // The brain's whole map is lit whole, with the card at its left (D-275, the owner 2026-12-04).
    { id: "map", url: "/architecture", graph: "map", target: ".ag-graph", seconds: 13, side: "left" },
    { id: "verdict", url: "/architecture", graph: "verdict", target: ".ag-graph", seconds: 10 },
    { id: "online", url: "/architecture", graph: "online", target: ".ag-graph", seconds: 10 },
    { id: "answers", url: "/architecture", graph: "answers", target: ".ag-graph", seconds: 10 },
    { id: "meta", url: "/architecture", graph: "meta", target: ".ag-graph", seconds: 13 },
    { id: "detect", url: "/architecture", graph: "detect", target: ".ag-graph", seconds: 14 },
    // D-354: the input and evidence steps say their part's rows in the list under the map, as their recordings do (D-276).
    { id: "input", url: "/architecture", target: '#arch-chain .ch-group[data-part="input"]', seconds: 10 },
    // D-354: the owner moved Detection, Input and Evidence after the map's other parts, and took the step on the
    // list of what runs in each part out (2026-12-07).
    // The Evidence part is lit whole, with the card above it (D-275, the owner 2026-12-04).
    { id: "evidence", url: "/architecture", target: '#arch-chain .ch-group[data-part="evidence"]', side: "top", seconds: 10 },
    { id: "paths", url: "/architecture", target: "#arch-paths", seconds: 10 },
    // The card in the middle, where it covers no one's face (D-275, the owner 2026-12-04).
    { id: "team", url: "/team", target: '.page[data-page="team"] .banner', clear: '.page[data-page="team"] .avatar', seconds: 10 },
    { id: "about", url: "/about", target: '.page[data-page="about"] .tabs' },
    { id: "progress", url: "/about", tab: "tab-progress", target: "#panel-progress", seconds: 12 },
    { id: "challenge", url: "/about", tab: "tab-ab-challenge", target: "#panel-ab-challenge", seconds: 11 },
    { id: "engine", url: "/about", tab: "tab-ab-engine", target: "#panel-ab-engine", seconds: 11 },
    { id: "runs", url: "/about", tab: "tab-ab-runs", target: "#panel-ab-runs", seconds: 10 },
    { id: "credits", url: "/about", tab: "tab-ab-credits", target: "#panel-ab-credits", seconds: 10 },
    { id: "data", url: "/about", tab: "tab-ab-data", target: "#panel-ab-data", seconds: 10 },
    { id: "abModels", url: "/about", tab: "tab-ab-models", target: "#panel-ab-models", seconds: 10 },
    { id: "results", url: "/about", tab: "tab-ab-results", target: '#about-results-body [data-list="results:ragtruth"]', seconds: 13 },
    { id: "contact", url: "/contact", target: '.page[data-page="contact"] .banner', seconds: 10 },
    { id: "tour", url: "/contact", target: '[data-tour="site"]', seconds: 10 },
    { id: "languages", url: "/contact", target: '[aria-controls="lang-menu"]', seconds: 11 },
    // D-358: the Improvement page, opened behind its rail button under the languages; its voice comes from the owner.
    { id: "improve", url: "/improve", target: '.rail a[data-page="improve"]', seconds: 15 },
  ].map((step) => ({ title: `html.tour.${step.id}.t`, body: `html.tour.${step.id}.b`, ...step }));
  const SECONDS = 8;
  const PAD = 10;
  let tour = null;

  const visible = (selector) => [...document.querySelectorAll(selector)].find((el) => el.getClientRects().length > 0) || null;

  // The tour's voice (D-275): a step with a recording in tour/voice.json (scripts/tour_voice.py, which times each word
  // with M1 and checks the recording says the step's words) plays it while the site is in the recording's language, and
  // a pale emerald frame moves over the step's own words with the voice (the owner, 2026-12-04): the words stay where
  // they are, the frame goes from word to word as each is said, along a line softly and to the next line at once, and
  // fades when the voice ends. A recording that says the step's title before its words frames the title's words first.
  // Every step with a recording takes the same pattern. A step without a recording, or a recording the browser will not
  // play, keeps the tour as it was.
  let VOICE = {};
  const voiceReady = fetch("/tour/voice.json", { cache: "no-store" })
    .then((response) => (response.ok ? response.json() : {}))
    .then((data) => { VOICE = data.steps || {}; })
    .catch(() => undefined);
  // The step's words as shown, a dash kept with the word before it, as scripts/tour_voice.py splits them.
  const pieces = (token) => token.split(/(?<=[—–])/).filter(Boolean);
  const same = (text, said) => {
    const shown = (text.match(/\S+/g) || []).flatMap(pieces);
    return Array.isArray(said) && shown.length > 0 && shown.length === said.length && shown.every((word, i) => word === said[i][0]);
  };
  const voiceOf = (index) => {
    // D-354: a voice belongs to a step by the step's id (tour/voice.json), so steps can be added or taken out.
    const v = VOICE[STEPS[index].id];
    if (!v || v.lang !== lang) return null;
    // A recording is played only over the very words it says: a step whose words or said title changed since waits
    // for a new one.
    const step = STEPS[index];
    return same(t(step.body), v.words) && (!v.title || same(t(step.title), v.title)) ? v : null;
  };
  // A text of the card (the step's title or words): with a voice, each word in its own span, for the frame to find;
  // else plain text.
  function sayText(el, text, voiced) {
    if (el.dataset.text === text && el.dataset.voiced === String(voiced)) return;
    el.dataset.text = text;
    el.dataset.voiced = String(voiced);
    if (!voiced) { el.textContent = text; return; }
    const nodes = [];
    let at = 0;
    for (const token of text.matchAll(/\S+/g)) {
      if (token.index > at) nodes.push(document.createTextNode(text.slice(at, token.index)));
      for (const piece of pieces(token[0])) {
        const span = document.createElement("span");
        span.className = "tour-word";
        span.textContent = piece;
        nodes.push(span);
      }
      at = token.index + token[0].length;
    }
    if (at < text.length) nodes.push(document.createTextNode(text.slice(at)));
    el.replaceChildren(...nodes);
  }
  // The card's title and words for its step: in spans where the recording says them.
  function sayCard(card, index) {
    const step = STEPS[index], v = voiceOf(index);
    sayText(card.querySelector(".tour-title"), t(step.title), Boolean(v?.title));
    sayText(card.querySelector(".tour-body"), t(step.body), Boolean(v));
    return v;
  }
  // The lens on the word being said (D-356), as the owner asked from a picture of the first step, for every step: in the
  // look of the rail's lens, a soft neon glass pill (clear glass, a white light at its top, emerald light from below, a
  // pale mint rim and a glow that breathes) lies over the card's words and glides to each word as it is said, and the
  // word under it is drawn larger, over the lens (--zoom: a fifth for a short word, a tenth for a long one, the lens's
  // frosted glass softening the neighbours it reaches), both from the recording's time (the said title's words first, as in the card). The lens
  // moves on a critically damped spring, so it eases onto each word with no overshoot and no jump, even when the voice is
  // moved. On a new line it does not sweep back across the text: it goes on a little forward and fades where it was,
  // while the card's second lens fades in at the new line's first word, coming in from the line's start. Its place is
  // read again each frame, so it follows the words when the card changes size, and it fades when the voice ends. Without
  // motion the lens is set on each word at once and no word grows; in a right-to-left page no word grows either, since
  // a word drawn larger has to stand as a box of its own, which would reorder English words among Persian ones.
  const LENS_TIME = 0.07; // s: the spring's time; the lens is on a word about a quarter of a second after it sets out
  const LENS_LEAD = 0.1; // s: the lens and the zoom set out this much before the word is said, to be on it as it is
  const LENS_IN = 14; // px: how far a new line's lens comes in from, and an old one goes on as it fades
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const zoomFor = (word) => (root.dir === "rtl" || still.matches ? 1 : Math.min(1.2, Math.max(1.1, 1 + 14 / Math.max(1, word.offsetWidth))));
  const LENS_KEYS = ["x", "y", "w", "h"];
  const newLens = (el) => ({ el, on: false, aim: null, line: null, x: 0, y: 0, w: 0, h: 0, v: { x: 0, y: 0, w: 0, h: 0 } });
  // One step of a critically damped spring toward its aim (as Unity's SmoothDamp): held at the aim, never past it.
  function spring(lens, key, aim, dt) {
    const omega = 2 / LENS_TIME, x = omega * dt, decay = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x);
    const from = lens[key], change = from - aim, push = (lens.v[key] + omega * change) * dt;
    let to = aim + (change + push) * decay, v = (lens.v[key] - omega * push) * decay;
    if (aim - from > 0 === to > aim) { to = aim; v = 0; }
    lens[key] = to;
    lens.v[key] = v;
  }
  // Which word is being said, which lens is on it, and where each lens is going (in the card's own pixels).
  function aimLens(voice) {
    const now = voice.audio.currentTime;
    let k = -1;
    while (k + 1 < voice.times.length && voice.times[k + 1][1] <= now + LENS_LEAD) k += 1;
    const word = !voice.ended && k >= 0 ? voice.card.querySelectorAll(".tour-word")[k] : null;
    const was = voice.card.querySelector(".tour-word.now");
    if (was !== word) {
      was?.classList.remove("now");
      if (word) {
        word.style.setProperty("--zoom", zoomFor(word).toFixed(3));
        word.classList.add("now");
      }
    }
    let lens = voice.lenses[voice.at];
    if (!word) {
      if (lens.on) { lens.on = false; lens.el.classList.remove("on"); }
      return;
    }
    const zoom = parseFloat(word.style.getPropertyValue("--zoom")) || 1;
    const w = word.offsetWidth, h = word.offsetHeight, line = word.offsetTop;
    const aim = { x: word.offsetLeft + w / 2, y: line + h / 2, w: w * zoom + 10, h: h * zoom + 6 };
    if (!lens.on || lens.line !== line) {
      const ahead = root.dir === "rtl" ? -1 : 1;
      if (lens.on) {
        lens.aim.x += ahead * LENS_IN;
        lens.on = false;
        lens.el.classList.remove("on");
      }
      voice.at = 1 - voice.at;
      lens = voice.lenses[voice.at];
      Object.assign(lens, { on: true, x: aim.x - ahead * LENS_IN, y: aim.y, w: aim.w * 0.92, h: aim.h * 0.92, v: { x: 0, y: 0, w: 0, h: 0 } });
      lens.el.classList.add("on");
    }
    lens.aim = aim;
    lens.line = line;
  }
  // Each lens one step on its spring (dt in seconds; 0 only draws it where it is); true while one is still moving.
  function moveLens(voice, dt) {
    let moving = false;
    for (const lens of voice.lenses) {
      if (!lens.aim) continue;
      for (const key of LENS_KEYS) {
        if (still.matches) lens[key] = lens.aim[key];
        else if (dt > 0) spring(lens, key, lens.aim[key], dt);
        if (Math.abs(lens[key] - lens.aim[key]) > 0.05 || Math.abs(lens.v[key]) > 0.5) moving = true;
      }
      Object.assign(lens.el.style, {
        width: `${lens.w.toFixed(2)}px`,
        height: `${lens.h.toFixed(2)}px`,
        transform: `translate(${(lens.x - lens.w / 2).toFixed(2)}px, ${(lens.y - lens.h / 2).toFixed(2)}px)`,
      });
    }
    return moving;
  }
  // The lens is moved on every screen frame while the voice plays and until it has come to rest; the tour's timer, the
  // voice starting, moved or ended wake it, so it keeps up where the browser draws few frames.
  function sayWords() {
    const voice = tour?.voice;
    if (!voice || voice.raf) return;
    let last = null;
    const frame = (time) => {
      voice.raf = 0;
      if (tour?.voice !== voice) return;
      const dt = last === null ? 0 : Math.min(0.05, (time - last) / 1000);
      last = time;
      aimLens(voice);
      const moving = moveLens(voice, dt);
      if (moving || (!voice.audio.paused && !voice.audio.ended)) voice.raf = requestAnimationFrame(frame);
    };
    voice.raf = requestAnimationFrame(frame);
  }
  function stopVoice() {
    const voice = tour?.voice;
    if (!voice) return;
    tour.voice = null;
    cancelAnimationFrame(voice.raf);
    voice.audio.pause();
    for (const lens of voice.lenses) lens.el.classList.remove("on");
    voice.card.querySelector(".tour-word.now")?.classList.remove("now");
  }
  async function playVoice(current) {
    await voiceReady;
    // A moment for the part to take its frame before the voice begins.
    await new Promise((done) => setTimeout(done, 300));
    if (!tour || !current()) return;
    const card = tour.layer.querySelector(".tour-card");
    const v = sayCard(card, tour.index);
    if (!v) return;
    const audio = new Audio(v.audio);
    const times = [...(v.title || []), ...v.words];
    const lenses = [...card.querySelectorAll(".tour-mark")].map(newLens);
    const voice = (tour.voice = { audio, v, card, times, lenses, at: 0, raf: 0, ended: false, after: 0 });
    audio.addEventListener("ended", () => { voice.ended = true; if (tour?.voice === voice) sayWords(); });
    audio.addEventListener("play", () => { voice.ended = false; if (tour?.voice === voice) sayWords(); });
    audio.addEventListener("seeked", () => { if (tour?.voice === voice) sayWords(); });
    try {
      await audio.play();
    } catch {
      if (tour?.voice === voice) stopVoice();
      return;
    }
    if (tour?.voice !== voice) audio.pause();
  }

  // The part a step explains is drawn a little larger while it is explained (the owner, 2026-12-04): up to 14% for a
  // small part, 7% for a middle one and 4% for a large one, from its middle, and never past the screen's edge or out of
  // a box that clips it; a part with no such room keeps its size. Its place unzoomed is read back from where it stands now.
  function unzoomed(el) {
    const r = el.getBoundingClientRect(), s = parseFloat(getComputedStyle(el).scale) || 1;
    return { cx: r.left + r.width / 2, cy: r.top + r.height / 2, w: r.width / s, h: r.height / s };
  }
  const roomIn = (b, c) => Math.min((b.cx - c.left) / (b.w / 2), (c.right - b.cx) / (b.w / 2), (b.cy - c.top) / (b.h / 2), (c.bottom - b.cy) / (b.h / 2));
  function zoomCap(el, b) {
    if (getComputedStyle(el).display === "inline" || !b.w || !b.h) return 1;
    const share = (b.w * b.h) / (window.innerWidth * window.innerHeight);
    let s = share < 0.06 ? 1.14 : share < 0.3 ? 1.07 : 1.04;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const cs = getComputedStyle(p);
      if (cs.overflowX !== "visible" || cs.overflowY !== "visible" || /paint|strict|content/.test(cs.contain)) s = Math.min(s, roomIn(b, p.getBoundingClientRect()));
    }
    return s;
  }
  function zoomOf(el, b) {
    const m = PAD + 6;
    const s = Math.min(zoomCap(el, b), roomIn(b, { left: m, top: m, right: window.innerWidth - m, bottom: window.innerHeight - m }));
    return s >= 1.01 ? Math.round(s * 1000) / 1000 : 1;
  }

  // A step whose card goes at the part's left (side: "left", the brain's whole map, the owner 2026-12-04) has the whole
  // part lit and the whole card beside it: the card is 400 px wide where there is room, else down to 300, and the part is
  // drawn smaller where the screen has no room for it whole, in height or beside the card. On a narrow screen, or where
  // the part would be drawn under 55% of its size, the step is placed as any other.
  function sideFit(el, b) {
    const vw = window.innerWidth, vh = window.innerHeight, gap = PAD + 14, edge = 16;
    if (vw < 640 || !b.w || !b.h) return null;
    // The largest size at which the part fits in the screen's height and stays off its right edge.
    const most = Math.min(zoomCap(el, b), (vh - 2 * (PAD + 8)) / b.h, (2 * (vw - PAD - 6 - b.cx)) / b.w);
    const left = (s) => b.cx - (b.w * s) / 2 - gap - edge;
    let s = most, width = Math.min(400, left(most));
    if (width < 300) {
      width = 300;
      s = Math.min(most, (2 * (b.cx - gap - edge - width)) / b.w);
    }
    if (s < 0.55) return null;
    return { side: "left", s: Math.abs(s - 1) < 0.01 ? 1 : Math.floor(s * 1000) / 1000, width: Math.floor(width) };
  }

  // A step whose card goes above the part (side: "top", a part as wide as the page, the owner 2026-12-04) has the whole
  // part lit and the whole card above it, at its left, the two together in the middle of the screen's height: the card
  // is 400 px wide, or up to 800 on a short screen, where a wider and shorter card leaves the part larger, and the part
  // is drawn smaller where the screen is too short for both. On a narrow screen, or where the part would be drawn under
  // 55% of its size, the step is placed as any other.
  function topFit(el, b, card) {
    const vw = window.innerWidth, vh = window.innerHeight, gap = PAD + 14, edge = 16, m = PAD + 6;
    if (vw < 640 || !b.w || !b.h) return null;
    const across = Math.min((b.cx - m) / (b.w / 2), (vw - m - b.cx) / (b.w / 2));
    const was = card.style.width;
    let best = null;
    for (const width of [400, 480, 560, 680, 800]) {
      if (width > vw - 2 * edge) break;
      card.style.width = `${width}px`;
      const height = card.offsetHeight;
      const s = Math.min(zoomCap(el, b), across, (vh - 2 * edge - height - gap - PAD) / b.h);
      if (!best || s > best.s + 0.01) best = { s, width, height };
    }
    card.style.width = was;
    if (!best || best.s < 0.55) return null;
    return { side: "top", ...best, s: Math.abs(best.s - 1) < 0.01 ? 1 : Math.floor(best.s * 1000) / 1000 };
  }

  // A step whose card must leave some things in sight (clear: a selector, the people's faces on Team, the owner
  // 2026-12-04) has its card in the middle of the part's width, under it, at the first height where it covers none of
  // them: 400 px wide, else wider and so shorter, else narrower (down to 300, to stand between them). Where the middle
  // has no such place, the card goes as near it as one is; where none is, to the middle at the height that hides the
  // least of them. On a narrow screen the step is placed as any other.
  function clearFit(step, r, card) {
    const vw = window.innerWidth, vh = window.innerHeight, gap = PAD + 14, edge = 16, margin = 6;
    if (vw < 640) return null;
    const keep = [...document.querySelectorAll(step.clear)].map((k) => k.getBoundingClientRect()).filter((k) => k.width && k.height);
    const hides = (left, top, width, height) => keep.reduce((sum, k) => sum +
      Math.max(0, Math.min(left + width + margin, k.right) - Math.max(left - margin, k.left)) *
      Math.max(0, Math.min(top + height + margin, k.bottom) - Math.max(top - margin, k.top)), 0);
    const was = card.style.width;
    const sizes = [400, 480, 560, 680, 800, 360, 300].filter((width) => width <= vw - 2 * edge).map((width) => {
      card.style.width = `${width}px`;
      return { width, height: card.offsetHeight };
    });
    card.style.width = was;
    const middle = (r.left + r.right) / 2;
    const tops = (height) => {
      const all = [];
      for (let top = Math.max(edge, r.bottom + gap); top <= vh - height - edge; top += 4) all.push(top);
      return all;
    };
    let least = null;
    for (const { width, height } of sizes) {
      const left = Math.min(Math.max(edge, middle - width / 2), vw - width - edge);
      for (const top of tops(height)) {
        const hidden = hides(left, top, width, height);
        if (!hidden) return { width, height, left, top };
        if (!least || hidden < least.hidden) least = { width, height, left, top, hidden };
      }
    }
    let near = null;
    for (const { width, height } of sizes) {
      for (let left = edge; left <= vw - width - edge; left += 16) {
        const off = Math.abs(left + width / 2 - middle);
        if (near && off >= near.off) continue;
        const top = tops(height).find((top) => !hides(left, top, width, height));
        if (top !== undefined) near = { width, height, left, top, off };
      }
    }
    return near || least;
  }

  // The part in focus is zoomed (tour-zoom), and the site's name in the first step has brighter letters (tour-lift);
  // a part left behind goes back to its size softly.
  function release(el) {
    el.classList.remove("tour-lift");
    el.style.setProperty("--tour-zoom", "1");
    setTimeout(() => {
      if (tour?.focusEl === el) return;
      el.classList.remove("tour-zoom");
      el.style.removeProperty("--tour-zoom");
    }, 460);
  }
  function focus(el, step) {
    if (tour.focusEl && tour.focusEl !== el) release(tour.focusEl);
    tour.focusEl = el || null;
    if (!el) return;
    el.classList.add("tour-zoom");
    el.classList.toggle("tour-lift", Boolean(step.lift));
  }

  // The tour's card fades out softly, as everything else on the site.
  function stopTour() {
    if (!tour) return;
    clearInterval(tour.timer);
    const layer = tour.layer;
    stopVoice();
    if (tour.focusEl) release(tour.focusEl);
    tour = null;
    document.querySelector('[data-tour="site"]')?.setAttribute("aria-pressed", "false"); // the rail's lens goes back (D-291)
    layer.classList.add("closing");
    setTimeout(() => layer.remove(), 320);
  }

  function words() {
    const step = STEPS[tour.index];
    const card = tour.layer.querySelector(".tour-card");
    card.querySelector(".tour-count").textContent = t("tour.count", { i: tour.index + 1, n: STEPS.length });
    // In another language than the recording's, the voice stops and the step's title and words are plain text again.
    if (!sayCard(card, tour.index)) stopVoice();
    card.querySelector('[data-act="back"]').disabled = tour.index === 0;
    card.querySelector('[data-act="back"]').textContent = t("tour.back");
    card.querySelector('[data-act="auto"]').textContent = tour.auto ? t("common.pause") : t("tour.autoplay");
    card.querySelector('[data-act="auto"]').setAttribute("aria-pressed", String(tour.auto));
    card.querySelector('[data-act="next"]').textContent = tour.index === STEPS.length - 1 ? t("tour.finish") : t("tour.next");
    card.querySelector('[data-act="close"]').setAttribute("aria-label", t("tour.close"));
    card.querySelector(".tour-bar").hidden = !tour.auto;
  }

  // Enter a step: its page, then its tab, then wait for its part and bring it into view once.
  async function showStep() {
    const step = STEPS[tour.index];
    // Only the latest step may go on after waiting: Next clicked quickly leaves earlier steps still waiting.
    const mine = tour, seq = (tour.seq = (tour.seq || 0) + 1);
    const current = () => tour === mine && tour.seq === seq;
    tour.found = false;
    tour.scrolled = false;
    tour.elapsed = 0;
    tour.layer.querySelector(".tour-bar span").style.width = "0%";
    stopVoice();
    words();
    // The new step's words may make the card taller: it takes its new place at once rather than sliding off the screen.
    const card = tour.layer.querySelector(".tour-card");
    card.style.transition = "none";
    place();
    requestAnimationFrame(() => requestAnimationFrame(() => { card.style.transition = ""; }));
    if (step.url !== location.pathname && window.TG?.go) {
      // A new page comes in with its layers rising; the part is brought into view once they have settled.
      tour.scrolled = true;
      // While a page changes (counted, as Next may be pressed again meanwhile) the spot is off and the card waits in
      // the middle; the step shown then finds its part once no page is still changing.
      tour.moves = (tour.moves || 0) + 1;
      try {
        await window.TG.go(step.url);
        await new Promise((done) => setTimeout(done, 900));
      } finally {
        tour.moves -= 1;
      }
      if (!current()) { if (!tour.moves) tour.scrolled = false; return; }
      tour.scrolled = false;
    }
    if (!current()) return;
    if (step.tab && document.getElementById(step.tab)?.getAttribute("aria-selected") !== "true") window.TG?.openTab?.(step.tab);
    // A step on the brain's map shows the whole map or opens one of its parts (D-257: answers, input, detection).
    if (step.graph) window.TGArchMap?.show(step.graph === "map" ? null : step.graph);
    place();
    playVoice(current);
  }

  // Dim around the part (or the whole page when the step has none), draw it a little larger, and set the card where it
  // covers none of it: below, above, beside, else under the part's top; on a narrow screen always at the bottom.
  function place() {
    if (!tour) return;
    const step = STEPS[tour.index];
    const spot = tour.layer.querySelector(".tour-spot");
    const card = tour.layer.querySelector(".tour-card");
    const el = step.target && !tour.moves ? visible(step.target) : null;
    focus(el, step);
    const vw = window.innerWidth, vh = window.innerHeight, gap = PAD + 14;
    const fit = !el ? null : step.side === "left" ? sideFit(el, unzoomed(el)) : step.side === "top" ? topFit(el, unzoomed(el), card) : null;
    if (el && !tour.scrolled) {
      tour.scrolled = true;
      const b = unzoomed(el), half = (b.h * (fit ? fit.s : zoomCap(el, b))) / 2;
      // The part, as large as it will be drawn, is brought near the top of the screen, unless it is already wholly on it;
      // a part with its card above is brought to where the two stand together in the middle of the screen's height.
      let by = b.cy - half >= PAD * 2 && b.cy + half <= vh - PAD * 2 ? 0 : b.cy - half - PAD * 3;
      if (fit?.side === "top") {
        const partTop = Math.max(16, (vh - fit.height - gap - 2 * half - PAD) / 2) + fit.height + gap;
        by = Math.abs(b.cy - half - partTop) < 2 ? 0 : b.cy - half - partTop;
      }
      const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
      // To a place counted from where the page is now (a smooth scrollBy while the last step's scroll still runs would add
      // to where that one was going), and even where the page need not move, which stops a scroll the last step began.
      window.scrollTo({ top: window.scrollY + by, behavior: by ? behavior : "auto" });
    }
    let width = fit ? fit.width : Math.min(400, vw - 32), height = fit?.height ?? (card.offsetHeight || 240), clear = null;
    let box = { left: (vw - width) / 2, top: Math.max(16, vh / 2 - height / 2) };
    if (el) {
      const b = unzoomed(el), s = fit ? fit.s : zoomOf(el, b);
      if (Math.abs((parseFloat(el.style.getPropertyValue("--tour-zoom")) || 1) - s) > 0.004) el.style.setProperty("--tour-zoom", String(s));
      const r = { left: b.cx - (b.w * s) / 2, right: b.cx + (b.w * s) / 2, top: b.cy - (b.h * s) / 2, bottom: b.cy + (b.h * s) / 2 };
      // The whole part is lit when it fits on the screen and the card finds room below, above or beside it (the rail, a
      // tall and narrow part, takes the card at its side). Only a part taller than the screen, or one with no room around
      // it, keeps just its top lit, with the card under that (D-209).
      const top = Math.max(r.top, 8), whole = Math.min(r.bottom, vh - 8);
      const alongX = Math.min(Math.max(16, r.left), vw - width - 16);
      const alongY = Math.min(Math.max(16, top), vh - height - 16);
      const topOnly = () => Math.min(whole, Math.max(top + 120, vh - height - gap - PAD - 16));
      let bottom = whole;
      if (vw < 640) { bottom = topOnly(); box = { left: 16, top: vh - height - 16 }; }
      else if (fit?.side === "left") box = { left: r.left - gap - width, top: alongY };
      else if (fit?.side === "top") box = { left: alongX, top: r.top - gap - height };
      else if (step.clear && (clear = clearFit(step, r, card))) ({ width, height, left: box.left, top: box.top } = clear);
      // A tall, narrow part with room beside it (the rail) is lit whole, and the card stands beside its foot (D-315).
      else if (r.bottom - r.top > vh * 0.6 && vw - r.right - gap >= width + 16) box = { left: r.right + gap, top: Math.max(16, whole - height) };
      else if (whole + gap + height <= vh - 8) box = { left: alongX, top: whole + gap };
      else if (top - gap - height >= 8) box = { left: alongX, top: top - gap - height };
      else if (vw - r.right - gap >= width + 16) box = { left: r.right + gap, top: alongY };
      else if (r.left - gap >= width + 16) box = { left: r.left - gap - width, top: alongY };
      else { bottom = topOnly(); box = { left: alongX, top: bottom + gap }; }
      Object.assign(spot.style, { top: `${top - PAD}px`, left: `${r.left - PAD}px`, width: `${r.right - r.left + PAD * 2}px`, height: `${Math.max(0, bottom - top) + PAD * 2}px` });
      spot.classList.add("on");
      tour.found = true;
    } else {
      spot.classList.remove("on");
      tour.found = !step.target;
    }
    // The card always stays on the screen.
    box.top = Math.min(Math.max(16, box.top), vh - height - 16);
    Object.assign(card.style, { width: `${width}px`, left: `${box.left}px`, top: `${box.top}px` });
  }

  // A step whose words the page does not have (words from another version, D-316) is passed over, never shown as its key.
  const hasWords = (i) => t(STEPS[i].title) !== STEPS[i].title;
  function go(delta) {
    let next = tour.index + delta;
    while (next > 0 && next < STEPS.length && !hasWords(next)) next += delta < 0 ? -1 : 1;
    if (next >= STEPS.length) { window.TGLog?.log("tour", "finished"); return stopTour(); }
    tour.index = Math.max(0, next);
    showStep();
  }

  function startTour(auto = false) {
    stopTour();
    window.TGLog?.log("tour", auto ? "played by itself" : "started");
    const layer = document.createElement("div");
    layer.className = "tour-layer";
    layer.innerHTML = `
      <div class="tour-dim"></div>
      <div class="tour-spot"></div>
      <div class="tour-card" role="dialog" aria-modal="false" aria-labelledby="tour-title" tabindex="-1">
        <span class="tour-mark" aria-hidden="true"></span><span class="tour-mark" aria-hidden="true"></span>
        <div class="tour-head"><span class="tour-count"></span>
          <button type="button" class="tour-x" data-act="close"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
        </div>
        <h2 class="tour-title" id="tour-title"></h2>
        <p class="tour-body"></p>
        <div class="tour-bar" hidden><span></span></div>
        <div class="tour-actions">
          <button type="button" class="btn-ghost" data-act="back"></button>
          <button type="button" class="btn-ghost" data-act="auto"></button>
          <button type="button" class="btn-primary" data-act="next"></button>
        </div>
      </div>`;
    document.body.appendChild(layer);
    tour = { layer, index: 0, auto, elapsed: 0, timer: null, found: false, scrolled: false };
    document.querySelector('[data-tour="site"]')?.setAttribute("aria-pressed", "true"); // the rail's lens stays on it (D-291)
    layer.addEventListener("click", (e) => {
      const act = e.target.closest("[data-act]")?.dataset.act;
      if (act === "close") stopTour();
      if (act === "back") go(-1);
      if (act === "next") go(1);
      if (act === "auto") { tour.auto = !tour.auto; tour.elapsed = 0; words(); }
    });
    // Every tenth of a second: follow the part as the page moves, and in Autoplay fill the bar once it is on screen.
    tour.timer = setInterval(() => {
      if (!tour) return;
      place();
      if (tour.voice) sayWords();
      if (!tour.auto || !tour.found) return;
      // A step with its voice goes on a second after the voice has ended; the bar follows the voice.
      const voice = tour.voice;
      if (voice) {
        const length = voice.audio.duration || voice.v.seconds;
        layer.querySelector(".tour-bar span").style.width = `${Math.min(100, (voice.audio.currentTime / length) * 100)}%`;
        if (voice.ended && (voice.after += 0.1) >= 1) go(1);
        return;
      }
      const seconds = STEPS[tour.index].seconds || SECONDS;
      tour.elapsed += 0.1;
      layer.querySelector(".tour-bar span").style.width = `${Math.min(100, (tour.elapsed / seconds) * 100)}%`;
      if (tour.elapsed >= seconds) go(1);
    }, 100);
    showStep();
    layer.querySelector(".tour-card").focus({ preventScroll: true });
  }

  document.addEventListener("keydown", (e) => {
    if (!tour) return;
    if (e.target.closest?.("input, textarea, select")) return;
    if (e.key === "Escape") stopTour();
    if (e.key === "ArrowRight") go(root.dir === "rtl" ? -1 : 1);
    if (e.key === "ArrowLeft") go(root.dir === "rtl" ? 1 : -1);
  });
  window.addEventListener("resize", () => { if (tour) tour.scrolled = true; });
  // A click anywhere but the tour's card ends the tour (D-293): the page under it is the person's again, and the tour
  // never stays on screen over what they opened. A click on the tour's own button while the tour runs only ends it.
  let endedByItsButton = false;
  document.addEventListener("pointerdown", (e) => {
    if (!tour || e.target.closest?.(".tour-card")) return;
    endedByItsButton = !!e.target.closest?.('[data-tour="site"]');
    stopTour();
  }, true);
  // One button in the rail starts the tour; its card has Autoplay for a hands-free run (D-211).
  document.querySelector('[data-tour="site"]')?.addEventListener("click", () => {
    close();
    if (endedByItsButton) { endedByItsButton = false; return; }
    startTour(false);
  });
  listeners.add(() => { if (tour) words(); });

  // ---- The hourglass (D-418): wherever the site waits on its models, a small hourglass empties into its lower half and
  // turns over beside the words that say so, so that a pause reads as work going on and a judge knows to wait. The page
  // is watched: an element whose whole text is one of the waiting texts below, in any of the seven languages, gets one,
  // and loses it when its text changes to something else. The texts themselves are not changed. The lamps of the rail
  // ("Guardian · loading…") have their own light and are left out.
  const WAITING = [
    "common.loadingModels", "app.loading", "card.loading", "html.m.loading", "analyze.checking", "panels.waiting",
    "heal.checkingOriginal", "heal.checkingRound", "html.group.checking", "form.reading", "form.scan.progress",
    "library.reading", "library.adding", "agent.preparingText", "agent.read.tracing", "agent.judgeAsking",
    "fool.loadingAnswers", "fool.checking", "html.liar.writing", "html.liar.trying", "html.f.finding",
    "ask.stage.search", "ask.stage.write", "ask.stage.check", "ask.stage.heal", "ask.stage.think",
    "ask.stage.documents", "ask.stage.calculate", "html.chat.reading", "html.chat.transcribing", "html.chat.thinking",
    "html.chat.online", "html.free.asking", "html.free.waiting", "html.free.sources", "html.free.checking",
    "html.mem.recall", "html.mem.writing", "html.full.pending", "html.both.start", "html.both.o.asking",
    "html.both.o.waiting", "html.both.o.sources", "html.both.o.check", "html.both.g.search", "html.both.g.encyclopedia",
    "html.both.g.write", "html.both.g.check", "html.both.compare", "html.improve.loading", "contact.sending",
  ];
  const HOURGLASS_MS = 2600; // one emptying and turn, as style.css's tg-hg-* animations last
  const HOURGLASS = '<svg viewBox="0 0 24 24" focusable="false"><g class="tg-hg-turn">'
    + '<path class="tg-hg-glass" d="M8 4C8 8.5 11.2 10 11.2 12S8 15.5 8 20H16C16 15.5 12.8 14 12.8 12S16 8.5 16 4Z"/>'
    + '<path class="tg-hg-top" d="M9.3 6.2H14.7L12 11.2Z"/><path class="tg-hg-bottom" d="M12 14.6L15 19.2H9Z"/>'
    + '<path class="tg-hg-stream" d="M12 11.4V19"/><path class="tg-hg-caps" d="M6.5 4H17.5M6.5 20H17.5"/></g></svg>';
  const SKIP = "script, style, textarea, select, option, title, svg, .tour-card, .tg-hourglass";
  const INLINE = new Set(["SPAN", "B", "I", "EM", "STRONG", "SMALL", "BDI", "CODE", "Q"]);
  const squeeze = (s) => s.replace(/\s+/g, " ").trim();
  let waitTexts = null;
  function isWaiting(text) {
    if (!text || text.length > 600) return false; // a waiting text is one short line; a long block is never one
    const said = squeeze(text);
    if (!waitTexts) {
      waitTexts = { exact: new Set(), shaped: [] };
      const quote = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      for (const code of Object.keys(MESSAGES)) for (const key of WAITING) {
        const parts = MESSAGES[code]?.[key] ? squeeze(MESSAGES[code][key]).split(/\{\w+\}/) : null;
        if (parts?.length === 1) waitTexts.exact.add(parts[0]);
        else if (parts) waitTexts.shaped.push(new RegExp(`^${parts.map(quote).join("[\\s\\S]*?")}$`));
      }
    }
    return waitTexts.exact.has(said) || waitTexts.shaped.some((r) => r.test(said));
  }
  const glassOf = (el) => el.querySelector(":scope > .tg-hourglass");
  // The element holding a waiting text whole: the text's own, or the one around it when bold or a span splits it.
  function holder(node) {
    for (let el = node.parentElement; el; el = el.parentElement) {
      if (el.closest(SKIP)) return null;
      if (isWaiting(el.textContent)) return el;
      if (!INLINE.has(el.tagName)) return null;
    }
    return null;
  }
  function mark(el) {
    if (glassOf(el)) return;
    const around = el.parentElement?.closest("[data-tg-wait]");
    if (around && glassOf(around)) return;
    const glass = document.createElement("span");
    glass.className = "tg-hourglass";
    glass.setAttribute("aria-hidden", "true");
    glass.innerHTML = HOURGLASS;
    // Every hourglass at the same point of its turn, also one drawn again when its text is written again each second.
    glass.style.setProperty("--tg-hg-at", `${-Math.round(performance.now() % HOURGLASS_MS)}ms`);
    el.dataset.tgWait = "";
    el.prepend(glass);
  }
  function settle(el) {
    if (!el?.hasAttribute?.("data-tg-wait")) return;
    if (glassOf(el) && isWaiting(el.textContent)) return;
    glassOf(el)?.remove();
    delete el.dataset.tgWait;
  }
  function look(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      const el = node.data.trim() && holder(node);
      if (el) mark(el);
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE || node.closest(SKIP)) return;
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text; text = walker.nextNode()) look(text);
  }
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === "characterData") {
        settle(r.target.parentElement?.closest("[data-tg-wait]"));
        look(r.target);
        continue;
      }
      settle(r.target);
      r.addedNodes.forEach(look);
    }
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
  look(document.body);
  window.TG.waiting = isWaiting;

  apply();
})();
