// Pins the page side of Settings -> Desktop agent (#214 step 2):
//   node tests/desktop_agents_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
// Stubs /api/settings and /api/state.
const [port, url] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => {
  const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
  return r.result?.result?.value;
};
await send("Page.enable");
await send("Page.navigate", { url }); await sleep(4000);

const fails = [];
const check = (ok, what, got) => { if (!ok) { fails.push(what); console.log(`CUT  ${what}${got === undefined ? "" : "  -> " + JSON.stringify(got)}`); } };
const eq = (got, want, what) => check(JSON.stringify(got) === JSON.stringify(want), what, got);

await ev(`
  window.__set=[]; window.__ticks=[]; window.__nextSettings=null;
  const origTick = tick;
  tick = (m, err) => { window.__ticks.push({m: String(m), err: !!err}); origTick(m, err); };
  const f0 = window.fetch.bind(window);
  window.fetch = async (u, o) => {
    const s = String(u);
    if (/\\/api\\/settings/.test(s)) {
      const body = o && o.body ? JSON.parse(o.body) : {};
      window.__set.push(body);
      if (window.__nextSettings) {
        const fn = window.__nextSettings;
        window.__nextSettings = null;
        return fn(body);
      }
      return new Response(JSON.stringify({ ...info, desktop_agents: { installed: info.desktop_agents.installed, enabled: body.desktop_agents } }));
    }
    const r = await f0(u, o);
    if (!/\\/api\\/state/.test(s)) return r;
    const j = await r.json();
    return new Response(JSON.stringify({ ...j, desktop_agents: info.desktop_agents }));
  };
  settings(true);
  return 1;
`);

// 1. hidden for null
{
  const r = await ev(`info.desktop_agents = null; renderSettings(); return document.querySelector('#desktopAgentsRow').hidden;`);
  eq(r, true, "hidden when desktop_agents is null");
}

// 2. hidden for installed: []
{
  const r = await ev(`info.desktop_agents = { installed: [], enabled: [] }; renderSettings(); return document.querySelector('#desktopAgentsRow').hidden;`);
  eq(r, true, "hidden when installed is empty");
}

// 3. one switch for ["ai-mirror"], and hint text
{
  const r = await ev(`
    info.desktop_agents = { installed: ['ai-mirror'], enabled: ['ai-mirror'] };
    renderSettings();
    const row = document.querySelector('#desktopAgentsRow');
    return {
      hidden: row.hidden,
      switches: row.querySelectorAll('input[type="checkbox"]').length,
      checked: document.querySelector('#desktopAgentAiMirrorSw').checked,
      hasHint: row.textContent.includes('Applies to your next conversation.')
    };
  `);
  eq(r, { hidden: false, switches: 1, checked: true, hasHint: true }, "one checked switch and hint for ['ai-mirror']");
}

// 4. no Omarchy switch when installed has omarchy
{
  const r = await ev(`
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: [] };
    renderSettings();
    const row = document.querySelector('#desktopAgentsRow');
    return {
      hidden: row.hidden,
      switches: row.querySelectorAll('input[type="checkbox"]').length,
      checked: document.querySelector('#desktopAgentAiMirrorSw').checked,
      hasOmarchy: /omarchy/i.test(row.textContent)
    };
  `);
  eq(r, { hidden: false, switches: 1, checked: false, hasOmarchy: false }, "no omarchy switch when installed has omarchy");
}

// 5. toggle posts the list
{
  const r = await ev(`
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: [] };
    renderSettings();
    document.querySelector('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return { posted: __set, checked: document.querySelector('#desktopAgentAiMirrorSw').checked };
  `);
  eq(r, { posted: [{ desktop_agents: ['ai-mirror'] }], checked: true }, "toggle posts {desktop_agents: ['ai-mirror']}");
}

// 6. switch follows a response that disagrees with the click
{
  const r = await ev(`
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: [] };
    renderSettings();
    window.__nextSettings = () => new Response(JSON.stringify({ ...info, desktop_agents: { installed: ['ai-mirror'], enabled: [] } }));
    document.querySelector('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return { posted: __set, checked: document.querySelector('#desktopAgentAiMirrorSw').checked };
  `);
  eq(r, { posted: [{ desktop_agents: ['ai-mirror'] }], checked: false }, "switch follows disagreeing response");
}

// 7. non-2xx response reverts the switch and shows the message
{
  const r = await ev(`
    __set.length = 0; __ticks.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: [] };
    renderSettings();
    window.__nextSettings = () => new Response(JSON.stringify({ error: "Nixi isn't running" }), { status: 409, statusText: "Conflict" });
    document.querySelector('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return {
      checked: document.querySelector('#desktopAgentAiMirrorSw').checked,
      errTick: __ticks.some(t => t.err && t.m.includes("Nixi isn't running"))
    };
  `);
  eq(r, { checked: false, errTick: true }, "non-2xx response reverts switch and shows error");
}

// 8. rejected fetch reverts the switch and shows the message
{
  const r = await ev(`
    __set.length = 0; __ticks.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: ['ai-mirror'] };
    renderSettings();
    window.__nextSettings = () => Promise.reject(new Error("network down"));
    document.querySelector('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return {
      checked: document.querySelector('#desktopAgentAiMirrorSw').checked,
      errTick: __ticks.some(t => t.err && t.m.includes("network down"))
    };
  `);
  eq(r, { checked: true, errTick: true }, "rejected fetch reverts switch and shows error");
}

ws.close();
if (fails.length) { console.log(`${fails.length} failed`); process.exit(1); }
console.log("all desktop_agents_fit checks passed");
