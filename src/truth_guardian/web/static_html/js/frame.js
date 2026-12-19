/* D-446: on the live site the page is drawn at 80 %, as the app window draws it on this computer (D-422). A page cannot
   set the browser's own zoom, and CSS zoom would shrink every 100vh and misplace the tour's frames, so the page goes
   into a frame (hosted.html, js/hosted.js) as large as the window divided by 0.8 and drawn at 0.8: inside it every
   measure is the page's own, as under a smaller screen scale. Loaded first and at once, before the styles. Left alone:
   the app window on this computer (a localhost name, already at 80 % by D-422), a window narrower than 1024 px, and the
   page inside that frame (its parent says TG_FRAME). Another site's frame
   cannot be read, so it is not ours: the page still goes to its own frame inside it. */
(function () {
  function wants(host, inOurs, width) {
    var local = /^(localhost|127\.0\.0\.1|\[?::1\]?)$/i.test(host);
    return !local && !inOurs && width >= 1024;
  }
  var inOurs = false;
  try {
    inOurs = window.parent !== window && window.parent.TG_FRAME === true;
  } catch (e) {
    inOurs = false;
  }
  window.TGFrame = { wants: wants };
  if (wants(location.hostname, inOurs, window.innerWidth)) {
    document.documentElement.style.visibility = "hidden"; // nothing of this page flashes while it goes
    // D-469: a reload opens the home page (D-205), which pages.js cannot see once hosted.html loads as a new page.
    var again = false;
    try { again = (performance.getEntriesByType("navigation")[0] || {}).type === "reload"; } catch (e) { again = false; }
    location.replace("/hosted.html#" + (again ? "/" : location.pathname + location.search + location.hash));
  }
})();
