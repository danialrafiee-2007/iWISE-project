// Runs the page's own js/diagram.js, js/claimmap.js or js/pictures.js in Node, for tests/test_diagram.py and
// tests/test_pictures.py: node diagram_page.js <folder of the page's scripts> <language> <expression>, its value as JSON.

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const [scripts, lang, expression] = process.argv.slice(2);
globalThis.window = globalThis;
globalThis.document = { getElementById: () => null, documentElement: { dir: ["fa", "ar"].includes(lang) ? "rtl" : "ltr" } };
for (const name of ["i18n", "diagram", "output", "claimmap", "pictures"]) {
  vm.runInThisContext(fs.readFileSync(path.join(scripts, `${name}.js`), "utf8"));
  if (name === "i18n") window.TG = { lang, t: (key, vars = {}) => Object.entries(vars).reduce((text, [k, v]) => text.replaceAll(`{${k}}`, v), window.TG_MESSAGES[lang][key] ?? key) };
}
console.log(JSON.stringify(vm.runInThisContext(expression)));
