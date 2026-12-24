// The grant card (#253): an agent asks to use the desktop; only a pointer click on Allow grants it.
//   node tests/grant_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser: an animated page on a forced-GPU
// Chrome hung an AMD GPU twice, #138). Server events are fed to the page's own onEvent(); /api/grant is a stubbed fetch
// (window.__gr: the reply and the calls). Exit 0 = pass.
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
const exc = new Set(); ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.method === "Runtime.exceptionThrown") exc.add(m.params.exceptionDetails.exception?.description?.split("\n").slice(0,2).join(" | ")); });
await send("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await sleep(4500);
await ev("setInterval(()=>{ nextFidAt=1e15; },50); await post('/api/settings',{idle_mode:'off'}).then(r=>r.json()).then(j=>{info=j;}); if(window.setIdle) setIdle('full'); return 1");
// /api/grant is stubbed; askAloud, enqueue and startRec are spies (a grant is never spoken and never opens the microphone)
await ev(`window.__gr={status:200,reply:{ok:true},calls:[]}; window.__spoken=[]; window.__ticks=[]; const f0=window.fetch.bind(window);
  window.fetch=(u,o)=>{ if(String(u).includes('/api/grant')){ const h=(o&&o.headers)||{}; __gr.calls.push({body:JSON.parse(o.body),click:h['X-Nixi-Click']||null});
      return Promise.resolve(new Response(JSON.stringify(__gr.reply),{status:__gr.status})); } return f0(u,o); };
  const a0=askAloud, e0=enqueue, s0=startRec, t0=tick;
  askAloud=(a,s)=>{ __spoken.push(['askAloud',a.id]); return a0(a,s); }; enqueue=(x,o)=>{ __spoken.push(['enqueue',String(x)]); return e0(x,o); };
  startRec=m=>{ __spoken.push(['startRec',m]); return s0(m); }; tick=(x,b)=>{ __ticks.push(String(x)); return t0(x,b); };
  return 1`);

const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const run = async (name, js) => { const r = await ev(js); check(r.every(Boolean), name, JSON.stringify(r)); };
const waitFor = async (js, ms = 4000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(50); } return false; };
const grant = (gid, extra = {}) => ev(`onEvent(${JSON.stringify({ t: "grant", id: gid, scope: "agent-desktop", agent: "Codex", life: "chat", allow: true, ...extra })}); return 1`);
const armed = () => waitFor("pendingAppr&&apEl.classList.contains('on')&&!apEl.classList.contains('arming')");
const calls = () => ev("return __gr.calls.splice(0)");
const reset = () => ev(`for(const id of grantIds()){ grantHeld.delete(id); approvalGone(id); } __gr.status=200; __gr.reply={ok:true}; __gr.calls.length=0; __ticks.length=0; __spoken.length=0;
  SIT.meeting=false; hiddenNow=false; document.activeElement&&document.activeElement.blur&&document.activeElement.blur(); return 1`);
const mouse = async sel => { const r = await ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", clickCount: 1 }); };
const keyOn = async (sel, which) => { await ev(`document.querySelector(${JSON.stringify(sel)}).focus(); return 1`);
  const k = which === "Enter" ? { key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" } : { key: " ", code: "Space", windowsVirtualKeyCode: 32, text: " " };
  await send("Input.dispatchKeyEvent", { type: "keyDown", ...k }); await send("Input.dispatchKeyEvent", { type: "keyUp", ...k, text: undefined }); await sleep(150); };
const key = async name => { const c = { Escape: 27, n: 78 }[name];
  await send("Input.dispatchKeyEvent", { type: "rawKeyDown", key: name, windowsVirtualKeyCode: c }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: name, windowsVirtualKeyCode: c }); await sleep(150); };
const ALLOW = '#appr [data-ans="allow"]', DENY = '#appr [data-ans="deny"]';

// 1. the card in words: scope, agent, lifetime; Allow and Deny only; no terminal button
await reset(); await grant("g1"); await armed();
await run("agent-desktop card: question, agent, lifetime, buttons", `return [$('#apQ').textContent==='Let the agent use its own desktop?', $('#apWho').textContent==='Codex · this conversation',
  $('#apCmd').textContent==='Stop (Super+Shift+Esc) ends it at once.', $('#apHint').textContent==='click Allow or Deny',
  !document.querySelector('${ALLOW}').hidden, !document.querySelector('${DENY}').hidden,
  ['yes','no','always'].every(x=>apEl.querySelector('[data-ans="'+x+'"]').hidden), $('#apTerm').hidden, !pendingAppr.agent]`);
check((await ev("return __spoken.length")) === 0, "the card is never spoken: no askAloud, enqueue or microphone", JSON.stringify(await ev("return __spoken")));
await reset(); await grant("g2", { scope: "foreground", life: "task" }); await armed();
await run("foreground card: question and lifetime", `return [$('#apQ').textContent==='Let the agent control your screen?', $('#apWho').textContent==='Codex · until this task ends']`);
await reset(); await grant("g3", { scope: "unknown", allow: false }); await armed();
await run("unknown scope: says so and hides Allow", `return [$('#apQ').textContent==="An agent asked for something Nixi doesn't know.", document.querySelector('${ALLOW}').hidden, !document.querySelector('${DENY}').hidden]`);
await reset(); await grant("g4", { agent: "" }); await armed();
check(await ev("return $('#apWho').textContent==='An agent · this conversation'"), "a missing agent shows \"An agent\"");
await reset(); await grant("g5", { agent: '<img src=x onerror="window.__pwn=1">Evil' }); await armed();
await run("hostile agent text renders as text", `return [$('#apWho').children.length===0, $('#apWho').textContent.startsWith('<img src=x'), !window.__pwn]`);

// 2. who may answer Allow: only a pointer press and click
await reset(); await grant("g6"); await armed();
await ev(`document.querySelector('${ALLOW}').click(); return 1`); await sleep(150);
check((await calls()).length === 0 && await ev("return __ticks.includes('Allow needs a click')&&!!pendingAppr&&!pendingAppr.sent"), "an untrusted click on Allow posts nothing, says it needs a click");
await ev(`document.querySelector('${ALLOW}').dispatchEvent(new MouseEvent('click',{bubbles:true,detail:0})); return 1`); await sleep(150);
check((await calls()).length === 0, "a detail-0 click with no press on Allow posts nothing");
for (const k of ["Enter", "Space"]) {
  await ev("__ticks.length=0; return 1"); await keyOn(ALLOW, k);
  check((await calls()).length === 0 && await ev("return __ticks.includes('Allow needs a click')&&pendingAppr&&pendingAppr.id==='g6'"), `${k} on the focused Allow posts nothing, says it needs a click`);
}
await ev("answer('yes'); answer('always'); voiceAnswer('yes go ahead',true)==='yes'&&answer(voiceAnswer('yes go ahead',true)); return 1"); await sleep(150);
check((await calls()).length === 0 && await ev("return pendingAppr&&pendingAppr.id==='g6'"), "answer('yes'), answer('always') and a voice yes post nothing on a grant card");
await mouse(ALLOW); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].body.id === "g6" && c[0].body.answer === "allow" && !!c[0].click && await ev("return !pendingAppr&&!apEl.classList.contains('on')"), "a real pointer press and click posts Allow with the click key, the card closes", JSON.stringify(c)); }

// 3. Deny is not gated: the Deny button by pointer, Enter, Space and an untrusted click; Escape and n
for (const [how, act] of [["pointer", () => mouse(DENY)], ["Enter", () => keyOn(DENY, "Enter")], ["Space", () => keyOn(DENY, "Space")],
  ["untrusted click", () => ev(`document.querySelector('${DENY}').click(); return 1`)], ["Escape", () => key("Escape")], ["n", () => key("n")]]) {
  await reset(); await grant("d-" + how); await armed(); await act(); await sleep(250);
  const c = await calls(); check(c.length === 1 && c[0].body.answer === "deny" && !c[0].click, `${how} on Deny posts deny without the click key`, JSON.stringify(c));
}

// 4. the server's replies: gone closes it, a 403 leaves it answerable
await reset(); await grant("g7"); await armed(); await ev("__gr.reply={ok:false,gone:true}; return 1"); await mouse(ALLOW); await sleep(300);
check(await ev("return !pendingAppr&&__ticks.includes('That one had already gone')"), "a {ok:false, gone:true} reply closes the card");
await reset(); await grant("g8"); await armed(); await ev("__gr.status=403; __gr.reply={ok:false}; return 1"); await mouse(ALLOW); await sleep(300);
await run("a 403 leaves the card up and answerable, no terminal button", "return [pendingAppr&&pendingAppr.id==='g8', pendingAppr&&pendingAppr.sent===false, apEl.classList.contains('on'), $('#apTerm').hidden, !__ticks.includes('okay!')]");

// 5. held while quiet or hidden: the card waits, then shows
await reset(); await ev("SIT.meeting=true; return 1"); await grant("h1");
await run("a card while quietNow() is held (no card, kept in grantHeld)", "await new Promise(r=>setTimeout(r,600)); return [!pendingAppr, !apEl.classList.contains('on'), grantHeld.has('h1'), GR.cards===1, __spoken.length===0]");
await ev("SIT.meeting=false; return 1");
check(await waitFor("pendingAppr&&pendingAppr.id==='h1'&&apEl.classList.contains('on')", 1500), "the held card appears when SIT.meeting clears");
await reset(); await ev("hiddenNow=true; return 1"); await grant("h2", { quiet: true, hold: "hidden" });
await run("a card while hidden is held", "await new Promise(r=>setTimeout(r,600)); return [!pendingAppr, grantHeld.has('h2')]");
await ev("hiddenNow=false; return 1");
check(await waitFor("pendingAppr&&pendingAppr.id==='h2'", 1500), "the held card appears when the window is shown");
await reset(); await ev("SIT.meeting=true; return 1"); await grant("h3"); await ev("onEvent({t:'grant_done',id:'h3',why:'end'}); SIT.meeting=false; return 1"); await sleep(900);
check(await ev("return !pendingAppr&&!grantHeld.has('h3')"), "a held card whose request ends first is dropped");

// 6. grant_done and stop_all close it
await reset(); await grant("c1"); await armed(); await ev("onEvent({t:'grant_done',id:'c1',why:'end'}); return 1");
check(await ev("return !pendingAppr&&!apEl.classList.contains('on')&&GR.cards===0"), "grant_done closes the card");
await reset(); await grant("c2"); await grant("c3"); await armed(); await ev("onEvent({t:'stop_all',ok:true,say:'Control is back with you.',failed:[]}); return 1");
check(await ev("return !pendingAppr&&apprQ.length===0&&GR.cards===0"), "stop_all closes the shown and the queued grant card");

// 7. a re-emitted grant (the SSE connect re-sends every open card) adds no second card
await reset(); await grant("r1"); await grant("r2"); await ev("SIT.meeting=true; return 1"); await grant("r3"); await ev("SIT.meeting=false; return 1"); await sleep(600);
await grant("r1"); await grant("r2"); await grant("r3");
check(await ev("return apprQ.filter(x=>x.id==='r2').length+apprQ.filter(x=>x.id==='r3').length===2&&pendingAppr.id==='r1'&&!apprQ.some(x=>x.id==='r1')"), "a re-emitted grant for a shown, queued or held id adds no second card", await ev("return JSON.stringify([pendingAppr&&pendingAppr.id,apprQ.map(x=>x.id)])"));
await armed(); await mouse(DENY); await sleep(300); await calls();
check(await ev("return pendingAppr&&pendingAppr.id==='r2'"), "after the first is answered the next card is the queued one, not a duplicate");

// 8. a non-grant card keeps today's buttons
await reset(); await ev("onEvent({t:'approve',id:'n1',agent:'codex',tool:'Bash',detail:'ls',say:'x',confirm:'click',always:false}); return 1"); await armed();
await run("a non-grant card shows yes/no, not Allow/Deny", `return [document.querySelector('${ALLOW}').hidden, document.querySelector('${DENY}').hidden, !apEl.querySelector('[data-ans="yes"]').hidden, !apEl.querySelector('[data-ans="no"]').hidden]`);
await ev("approvalGone('n1'); return 1");

check(exc.size === 0, "no page exceptions", [...exc].join(" ; "));
console.log(fails.length ? `${fails.length} FAILED` : "all ok");
ws.close();
process.exit(fails.length ? 1 : 0);
