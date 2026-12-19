// Runs the page's own js/chat.js file adding in Node, for tests/test_chat_files.py (D-472):
// node chat_page.js <folder of the page's scripts> < {"files": [names], "fail": [names]}; prints what the server saw.

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const chat = fs.readFileSync(path.join(process.argv[2], "chat.js"), "utf8");
const cut = (from, to) => chat.slice(chat.indexOf(from), chat.indexOf(to, chat.indexOf(from)));
const state = cut("  const uploads = new Set();", "  // ---- The server's streamed answers");
const addFile = cut("  async function addFile(file) {", "  fileInput.addEventListener(");
const { files, fail } = JSON.parse(fs.readFileSync(0, "utf8"));
const seen = { order: [], most: 0, notes: [] };
let now = 0;
const element = () => ({ className: "", innerHTML: "", classList: { add() {}, remove() {} }, querySelector: () => ({ textContent: "" }) });
Object.assign(globalThis, {
  window: {}, seen, fail,
  document: { createElement: element },
  fileList: { hidden: true, appendChild() {} },
  tr: (key) => key,
  base64: async () => "eA==",
  addNote: (text, kind) => seen.notes.push([text, kind || ""]),
  // The server takes one media file at a time; a second one sent meanwhile is refused, as app.py's media_job does.
  stream: async (url, body) => {
    now += 1; seen.most = Math.max(seen.most, now); seen.order.push(body.name);
    const busy = now > 1;
    await new Promise((r) => setTimeout(r, 30));
    now -= 1;
    if (busy) throw new Error("another media file is being read; try again in a moment");
    if (fail.includes(body.name)) throw new Error("the file could not be read");
    return { document: { id: body.name } };
  },
});
vm.runInThisContext(`(async () => {\n${state}\n${addFile}\nfor (const name of ${JSON.stringify(files)}) addFile({ name, size: 1000 });\nawait Promise.allSettled([...uploads]);\nseen.added = added;\nconsole.log(JSON.stringify(seen));\n})();`);
