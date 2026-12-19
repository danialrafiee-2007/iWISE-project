// Runs the page's own js/agent.js pieces in Node, for tests/test_agent_small.py (D-471):
// node agent_page.js <folder of the page's scripts> < {"name": ["parseRun" | "originShown", [args]]}, each value as JSON.

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const agent = fs.readFileSync(path.join(process.argv[2], "agent.js"), "utf8");
const own = (from) => agent.slice(agent.indexOf(from), agent.indexOf("\n  }\n", agent.indexOf(from)) + 4);
const block = agent.slice(agent.indexOf("  const LABELS = ["), agent.indexOf("  // One file button"));
vm.runInThisContext(`(function () {\nconst tr = (key) => key;\n${block}\n${own("function parseRun(")}\n${own("function originShown(")}\nglobalThis.parseRun = parseRun; globalThis.originShown = originShown; })();`);
const calls = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {};
for (const [name, [fn, args]] of Object.entries(calls)) {
  try { out[name] = globalThis[fn](...args); } catch (e) { out[name] = { error: e.message }; }
}
console.log(JSON.stringify(out));
