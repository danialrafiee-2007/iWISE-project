/* D-446: the live site's frame. js/frame.js sends the page here with its path after the '#'; the page opens in the
   frame, which is the window's size divided by --tg-scale and drawn at --tg-scale (0.8, or 1 in a window narrower than
   1024 px), so the site looks as the app window shows it on this computer (D-422). Only a page of this site is opened,
   never another address. The address bar and the title follow the page inside, so a reload or a copied link opens the
   same page, and the keyboard goes to it once it is loaded. */
(function () {
  window.TG_FRAME = true; // the page inside reads this and does not go into a frame again (js/frame.js)
  var frame = document.getElementById("tg-frame");
  var to = "/";
  try {
    var asked = new URL(location.hash.slice(1) || "/", location.origin); // "//x", "/\x" or "http:..." name another site
    if (asked.origin !== location.origin) asked = new URL("/", location.origin);
    to = asked.pathname + asked.search + asked.hash;
  } catch (e) { to = "/"; }
  // D-469: this frame reloaded opens the home page, as a reload of the site does (D-205).
  try { if ((performance.getEntriesByType("navigation")[0] || {}).type === "reload") to = "/"; } catch (e) { /* nothing to do */ }

  function fit() {
    document.documentElement.style.setProperty("--tg-scale", window.innerWidth < 1024 ? "1" : "0.8");
  }
  fit();
  window.addEventListener("resize", fit);

  frame.addEventListener("load", function () {
    try { frame.contentWindow.focus(); } catch (e) { /* nothing to do */ }
  });
  frame.src = to;

  var shown = "";
  setInterval(function () {
    try {
      var inside = frame.contentWindow.location;
      if (inside.protocol === "about:") return;
      var here = inside.pathname + inside.search + inside.hash;
      if (here !== shown) {
        shown = here;
        history.replaceState(null, "", here);
      }
      var title = frame.contentWindow.document.title;
      if (title && document.title !== title) document.title = title;
    } catch (e) { /* the page inside is still loading */ }
  }, 400);
})();
