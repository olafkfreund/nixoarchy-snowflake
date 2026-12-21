// The working sheet's step trail (#223): his last finished steps, ticked, above the current one.
//   node tests/code_trail_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (#138). Exit 0 = pass.
const [port, url] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
await send("Page.enable"); await send("Runtime.enable");
const exc = new Set(); ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.method === "Runtime.exceptionThrown") exc.add(m.params.exceptionDetails.exception?.description?.split("\n")[0]); });
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const waitFor = async (js, ms = 8000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(60); } return false; };

await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 900, screenWidth: 1920, screenHeight: 1080, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await sleep(4500);
await ev(`muted=true; info.bridge=false; info.code_panel=true; busy=false; return 1`);

const trail = () => ev("return [...document.querySelectorAll('#code .trail div')].map(d=>d.textContent)");
const title = () => ev("return document.querySelector('#code .tb b').textContent");
// one tool: its result (or none) arrives with it, so the sheet's view finishes without waiting
const tool = (tid, desc, res) => ev(`${res === undefined ? "" : `CP.result({id:${JSON.stringify(tid)},text:'out',is_error:${res === "err"}});`}
  CP.tool({t:'tool',id:${JSON.stringify(tid)},name:'Bash',input:{command:'true',description:${JSON.stringify(desc)}}}); return 1`);
const settle = desc => waitFor(`document.querySelector('#code .tb b').textContent===${JSON.stringify(desc)}`);

// (a) two finished steps: the first is ticked in the trail, the second is the title
await ev("busy=true; return 1");
await tool("s1", "first step", "ok"); await settle("first step");
await tool("s2", "second step", "ok"); await settle("second step");
check(JSON.stringify(await trail()) === JSON.stringify(["✓first step"]), "a finished step is ticked in the trail", JSON.stringify(await trail()));
check(await title() === "second step", "the current step is the title");

// (b) a failed step gets ✕
await tool("s3", "broken step", "err"); await settle("broken step");
await tool("s4", "after broken", "ok"); await settle("after broken");
check((await trail()).includes("✕broken step"), "a failed step is crossed", JSON.stringify(await trail()));

// (d) four finished steps: only the last three stay (first, second, broken -> second, broken, after broken)
await tool("s5", "fifth", "ok"); await settle("fifth");
check(JSON.stringify(await trail()) === JSON.stringify(["✓second step", "✕broken step", "✓after broken"]), "only the last three stay", JSON.stringify(await trail()));

// (c) a step whose result never came is not in the trail
await tool("s6", "no result"); await sleep(200);
await tool("s7", "after no result", "ok"); await settle("after no result");
check(!(await trail()).some(x => x.includes("no result") && !x.includes("after")), "a step without its result is left out", JSON.stringify(await trail()));

// (f) a card takes focus mid-turn and goes: the trail is still there
const before = JSON.stringify(await trail());
await ev("document.body.dataset.focus='answer'; CP.sync(); return 1"); await sleep(300);
await ev("delete document.body.dataset.focus; CP.sync(); return 1"); await sleep(300);
check(JSON.stringify(await trail()) === before && before !== "[]", "a card taking focus mid-turn keeps the trail", before);

// (e) the turn ends; the next turn's first step starts with an empty trail
await ev("busy=false; CP.done(); return 1");
check(await waitFor("!document.querySelector('#code').classList.contains('on')"), "the sheet goes when the turn ends");
await ev("busy=true; return 1");
await tool("n1", "next turn", "ok"); await settle("next turn");
check(JSON.stringify(await trail()) === "[]", "a new turn starts with an empty trail", JSON.stringify(await trail()));
await ev("busy=false; CP.done(); return 1");

// a title is text, never markup
await ev("busy=true; return 1");
await tool("x1", "<b>bold</b>", "ok"); await settle("<b>bold</b>");
await tool("x2", "after markup", "ok"); await settle("after markup");
check(await ev("return !document.querySelector('#code .trail b') && document.querySelector('#code .trail').textContent.includes('<b>bold</b>')"), "titles go in as text");
await ev("busy=false; CP.done(); return 1");

check(exc.size === 0, "no page exceptions", [...exc].join(" ;; "));
await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall pass");
process.exit(fails.length ? 1 : 0);
