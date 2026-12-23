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

// helpers for the page script: measure the label, never the input (.tg input{display:none})
const H = `
  const lab = n => document.querySelector('#desktopAgentsRow label[data-desktop-agent="'+n+'"]');
  const drawn = n => { const l = lab(n); return !!l && getComputedStyle(l).display !== 'none' && l.getClientRects().length > 0 && l.getBoundingClientRect().width > 0; };
  const sw = id => document.querySelector(id);
`;

// 3. ai-mirror drawn, omarchy not, and hint text
{
  const r = await ev(H + `
    info.desktop_agents = { installed: ['ai-mirror'], enabled: ['ai-mirror'] };
    renderSettings();
    const row = document.querySelector('#desktopAgentsRow');
    const ol = lab('omarchy');
    return {
      hidden: row.hidden,
      mirror: drawn('ai-mirror'),
      omarchy: drawn('omarchy'),
      omarchyNone: !!ol && getComputedStyle(ol).display === 'none',
      checked: sw('#desktopAgentAiMirrorSw').checked,
      hasHint: row.textContent.includes('Applies to your next conversation.')
    };
  `);
  eq(r, { hidden: false, mirror: true, omarchy: false, omarchyNone: true, checked: true, hasHint: true }, "ai-mirror drawn, omarchy label hidden, hint for ['ai-mirror']");
}

// 4a. both installed, first run (the bridge's real default): ai-mirror on, Omarchy off
{
  const r = await ev(H + `
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: ['ai-mirror'] };
    renderSettings();
    const row = document.querySelector('#desktopAgentsRow');
    return {
      hidden: row.hidden,
      mirror: drawn('ai-mirror'), omarchy: drawn('omarchy'),
      mirrorOn: sw('#desktopAgentAiMirrorSw').checked,
      omarchyOn: sw('#desktopAgentOmarchySw')?.checked,
      omarchyText: lab('omarchy')?.textContent.trim()
    };
  `);
  eq(r, { hidden: false, mirror: true, omarchy: true, mirrorOn: true, omarchyOn: false, omarchyText: 'Omarchy' }, "both drawn on first run: ai-mirror on, Omarchy off");
}

// 4b. both installed, explicitly all off
{
  const r = await ev(H + `
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: [] };
    renderSettings();
    return {
      mirror: drawn('ai-mirror'), omarchy: drawn('omarchy'),
      mirrorOn: sw('#desktopAgentAiMirrorSw').checked,
      omarchyOn: sw('#desktopAgentOmarchySw')?.checked
    };
  `);
  eq(r, { mirror: true, omarchy: true, mirrorOn: false, omarchyOn: false }, "both drawn and off for enabled []");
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

// 9. omarchy only
{
  const r = await ev(H + `
    info.desktop_agents = { installed: ['omarchy'], enabled: [] };
    renderSettings();
    return { hidden: document.querySelector('#desktopAgentsRow').hidden, omarchy: drawn('omarchy'), mirror: drawn('ai-mirror') };
  `);
  eq(r, { hidden: false, omarchy: true, mirror: false }, "omarchy only: row shown, only Omarchy drawn");
}

// 10. omarchy toggle posts the full list
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: ['ai-mirror'] };
    renderSettings();
    sw('#desktopAgentOmarchySw')?.click();
    await new Promise(r => setTimeout(r, 100));
    return { posted: __set, checked: sw('#desktopAgentOmarchySw')?.checked };
  `);
  eq(r, { posted: [{ desktop_agents: ['ai-mirror', 'omarchy'] }], checked: true }, "omarchy on posts both names");
}

// 10b. ai-mirror added while omarchy is on
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: ['omarchy'] };
    renderSettings();
    sw('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return __set;
  `);
  eq(r, [{ desktop_agents: ['ai-mirror', 'omarchy'] }], "ai-mirror on keeps omarchy (row order)");
}

// 11. keeps the other agent
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: ['omarchy', 'ai-mirror'] };
    renderSettings();
    sw('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return __set;
  `);
  eq(r, [{ desktop_agents: ['omarchy'] }], "ai-mirror off keeps omarchy");
}

// 12. reverse order
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: ['ai-mirror', 'omarchy'] };
    renderSettings();
    sw('#desktopAgentOmarchySw')?.click();
    await new Promise(r => setTimeout(r, 100));
    return __set;
  `);
  eq(r, [{ desktop_agents: ['ai-mirror'] }], "omarchy off keeps ai-mirror");
}

// 13. omarchy installed and enabled
{
  const r = await ev(H + `
    info.desktop_agents = { installed: ['omarchy'], enabled: ['omarchy'] };
    renderSettings();
    return { omarchy: drawn('omarchy'), on: sw('#desktopAgentOmarchySw')?.checked, mirror: drawn('ai-mirror') };
  `);
  eq(r, { omarchy: true, on: true, mirror: false }, "omarchy installed and enabled: drawn and checked");
}

// 14. enabled but not installed: not drawn, not checked, never posted
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: ['omarchy'] };
    renderSettings();
    const before = { omarchy: drawn('omarchy'), on: sw('#desktopAgentOmarchySw')?.checked, mirror: drawn('ai-mirror'), mirrorOn: sw('#desktopAgentAiMirrorSw').checked };
    sw('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 100));
    return { before, posted: __set };
  `);
  eq(r, { before: { omarchy: false, on: false, mirror: true, mirrorOn: false }, posted: [{ desktop_agents: ['ai-mirror'] }] }, "enabled-but-uninstalled omarchy is not drawn, checked or posted");
}

// 15. two quick toggles before the first reply: the second save waits (the server refuses overlap with 409), then posts both names
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror', 'omarchy'], enabled: [] };
    renderSettings();
    const releases = [];
    const hold = body => { window.__nextSettings = releases.length < 1 ? hold : null; return new Promise(res => releases.push(() => res(new Response(JSON.stringify({ ...info, desktop_agents: { installed: info.desktop_agents.installed, enabled: body.desktop_agents } }))))); };
    window.__nextSettings = hold;
    sw('#desktopAgentAiMirrorSw').click();
    await new Promise(r => setTimeout(r, 50));
    sw('#desktopAgentOmarchySw')?.click();
    await new Promise(r => setTimeout(r, 50));
    const whileHeld = __set.length;
    releases[0] && releases[0]();
    await new Promise(r => setTimeout(r, 100));
    const omarchyWhileQueued = sw('#desktopAgentOmarchySw')?.checked;   // the first reply must not untick the queued toggle
    releases[1] && releases[1]();
    await new Promise(r => setTimeout(r, 200));
    return { whileHeld, omarchyWhileQueued, posted: __set, mirror: sw('#desktopAgentAiMirrorSw').checked, omarchy: sw('#desktopAgentOmarchySw')?.checked };
  `);
  eq(r, { whileHeld: 1, omarchyWhileQueued: true, posted: [{ desktop_agents: ['ai-mirror'] }, { desktop_agents: ['ai-mirror', 'omarchy'] }], mirror: true, omarchy: true }, "two quick toggles: the second save waits, then posts both names");
}

// 16. an uninstalled agent cannot post
{
  const r = await ev(H + `
    __set.length = 0;
    info.desktop_agents = { installed: ['ai-mirror'], enabled: ['ai-mirror'] };
    renderSettings();
    const o = sw('#desktopAgentOmarchySw');
    if (o) { o.click(); o.dispatchEvent(new Event('change', { bubbles: true })); }
    await new Promise(r => setTimeout(r, 100));
    return { posted: __set.length, on: !!sw('#desktopAgentOmarchySw')?.checked };
  `);
  eq(r, { posted: 0, on: false }, "uninstalled omarchy posts nothing and stays off");
}

ws.close();
if (fails.length) { console.log(`${fails.length} failed`); process.exit(1); }
console.log("all desktop_agents_fit checks passed");
