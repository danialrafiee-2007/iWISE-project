// Draws with the page's own js/report.js and js/agent.js in Node, for tests/test_page_words.py: the functions that write a
// card are called as they stand, in the page's own words, and what they write is given back as plain text.
// node report_page.js <folder of the page's scripts> <language>, the calls on stdin: {name: [function, its arguments]}.

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const [scripts, lang] = process.argv.slice(2);
const read = (name) => fs.readFileSync(path.join(scripts, `${name}.js`), "utf8");
globalThis.window = globalThis;
vm.runInThisContext(read("i18n"));
window.TG = { lang, t: (key, vars = {}) => Object.entries(vars).reduce((text, [k, v]) => text.replaceAll(`{${k}}`, v), window.TG_MESSAGES[lang][key] ?? key) };

const drawers = {};
window.drawers = drawers;
const report = read("report");
vm.runInThisContext(report.replace("  window.TGReport = {", "  Object.assign(window.drawers, { givenHTML, claimHTML, verdictHTML, sideHTML, lightReportHTML });\n  window.TGReport = {"));
globalThis.document = { documentElement: { dir: ["fa", "ar"].includes(lang) ? "rtl" : "ltr" } };
vm.runInThisContext(read("diagram")); // the claim map is drawn with it (D-433)
vm.runInThisContext(read("claimmap"));
drawers.claimMap = (...args) => window.TGClaimMap.html(...args);
const agent = read("agent");
const own = (from) => agent.slice(agent.indexOf(from), agent.indexOf("\n  }\n", agent.indexOf(from)) + 4);
const helpers = agent.slice(agent.indexOf("  const tr = "), agent.indexOf("  const short = ")) + agent.split("\n").find((line) => line.includes("const modelName = "));
vm.runInThisContext(`(() => {\n${helpers}\n${["function notProof(", "function notRead(", "function judgeHTML("].map(own).join("\n")}\nwindow.drawers.judgeHTML = judgeHTML; })();`);

const plain = (html) => html.replace(/<[^>]+>/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const calls = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(Object.fromEntries(Object.entries(calls).map(([name, [draw, args]]) => [name, plain(drawers[draw](...args))]))));
