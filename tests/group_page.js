// Runs the page's own js/group.js in Node, against the app's own routes, for tests/test_groups.py: what the group draws is
// read from the HTML it writes, its buttons are pressed by their data-… names. The texts are their keys, with no language.
// node group_page.js <address of the app> <folder of the page's scripts>, the steps to play on stdin.

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const [base, scripts] = process.argv.slice(2);
const read = (name) => fs.readFileSync(path.join(scripts, `${name}.js`), "utf8");

const listens = {};
const listen = (name) => (event, fn) => { listens[`${name} ${event}`] = fn; };
const drawn = (selector) => {
  const [, name, value] = selector.match(/^\[data-([a-z]+)(?:="([^"]*)")?\]$/) || [];
  if (!name) return [];
  return [...panel.innerHTML.matchAll(/<[^>]*\sdata-[^>]*>/g)].map(([tag]) => Object.fromEntries([...tag.matchAll(/data-([a-z]+)="([^"]*)"/g)].map((m) => [m[1], m[2]])))
    .filter((data) => name in data && (value === undefined || data[name] === value))
    .map((dataset) => {
      const el = { dataset, value: "", checked: false };
      el.addEventListener = (event, fn) => { listens[`${name}=${dataset[name]}${dataset.row ? `@${dataset.row}` : ""} ${event}`] = (set) => fn({ target: Object.assign(el, set) }); };
      return el;
    });
};
const summary = { innerHTML: "", querySelectorAll: drawn, querySelector: () => null };
const panel = {
  innerHTML: "", hidden: false, classList: { add() {}, remove() {} }, contains: () => false, scrollIntoView() {}, querySelectorAll: drawn,
  querySelector: (s) => (s === "#gs-add" ? { addEventListener: listen("add") } : s === "#gs-summary" ? summary : null), addEventListener: listen("panel"),
};
const saved = [];
globalThis.document = {
  activeElement: null, addEventListener() {}, getElementById: () => ({ querySelector: () => ({ after() {} }) }),
  createElement: (tag) => (tag === "div" ? panel : { click() {} }),
};
URL.createObjectURL = (blob) => { saved.push(blob); return "blob:"; };
const ask = globalThis.fetch;
// hold: { an address of the app: the milliseconds its next calls wait, one after the other }, for what meets on a slow computer.
globalThis.hold = {};
globalThis.fetch = async (url, options) => { const wait = hold[url]?.shift(); if (wait) await new Promise((r) => setTimeout(r, wait)); return ask(new URL(url, base), options); };

const check = read("check");
const own = (from) => check.slice(check.indexOf(from), check.indexOf("\n  }\n", check.indexOf(from)) + 4);
globalThis.window = globalThis;
vm.runInThisContext(`${own("async function stream(")}\n${own("async function base64(")}
  window.TGCheck = { stream, base64, filesAlone: () => null, show() {}, clear() { window.cleared = (window.cleared || 0) + 1; }, redraw() {}, accept: "", ready: () => true, busy: () => false, version: () => "fake-1" };`);
vm.runInThisContext(read("group"));

const words = (html) => html.replace(/<option[^>]*>[^<]*<\/option>/g, "").replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/\s+/g, " ").trim();
const cell = (tr, i) => [...tr.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)][i][1];
const file = (name, text) => new File([text], name);
const settle = async () => { for (let i = 0, last = null; i < 100; i++) { await new Promise((r) => setTimeout(r, 30)); if (panel.innerHTML === last && i > 5 && !window.TGGroup.running() && !last.includes("form.reading")) return; last = panel.innerHTML; } };
const form = (question, answer, source = "", name = null) => ({ question, answer, evidence: "", sources: [source], names: [name], pages: [null] });

Object.assign(globalThis, {
  file, form, settle, saved,
  add: async (...files) => { await listens["add change"]({ target: { files } }); await settle(); },
  press: async (name, extra = {}) => { await listens[name](extra); await settle(); },
  begin: (name, extra = {}) => { listens[name](extra); }, // pressed, and the next step does not wait for it
  // Each sample as its row tells it: [the file beside it and the site's mark, its state].
  rows: () => [...panel.innerHTML.matchAll(/<tr data-key[\s\S]*?<\/tr>/g)].map(([tr]) => [words(cell(tr, 2).replace(/<div class="gs-menu">[\s\S]*?<\/div>/, "")), words(cell(tr, 4))]),
  html: () => panel.innerHTML,
  notes: () => [...panel.innerHTML.matchAll(/<li class="rp-small[^>]*>([^<]*)/g)].map((m) => m[1]),
});

vm.runInThisContext(`(async () => { ${fs.readFileSync(0, "utf8")} })()`).then((out) => { console.log(JSON.stringify(out)); process.exit(0); }, (e) => { console.error(e); process.exit(1); });
