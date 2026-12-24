// The grant card (#253): an agent asks to use the desktop; only a pointer click on Allow grants it.
//   node tests/grant_fit.mjs <cdp-port> <page-url> <screenshot-dir>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser: an animated page on a forced-GPU
// Chrome hung an AMD GPU twice, #138). Server events are fed to the page's own onEvent(); /api/grant is a stubbed fetch
// (window.__gr: the reply and the calls); /api/mirror/off is stubbed and delivers the stop_all event as the server does
// (window.__mo). Exit 0 = pass.
import { writeFileSync } from "node:fs";
const [port, url, shots] = process.argv.slice(2);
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
      return Promise.resolve(new Response(JSON.stringify(__gr.reply),{status:__gr.status})); }
    if(String(u).includes('/api/mirror/off')){ __mo.calls.push(String(u)); const r=__mo.ok?{ok:true,say:'Control is back with you.',failed:[]}:{ok:false,say:"I couldn't stop everything: the agent's permission. Press Super, Shift and Escape.",failed:["the agent's permission"]};
      onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); onEvent({t:'stop_all',...r}); return Promise.resolve(new Response(JSON.stringify({...r,forced:0}),{status:200})); }
    return f0(u,o); };
  window.__mo={ok:true,calls:[]}; window.__said=[]; const y0=say; say=(x,...r)=>{ __said.push(String(x)); return y0(x,...r); };
  window.opa=e=>+e.getAttribute('opacity'); window.ins=e=>{ const r=e.getBoundingClientRect(); return r.left>=3&&r.top>=3&&r.right<=337&&r.bottom<=457&&r.width>0; };
  window.__native=[]; window.webkit={messageHandlers:{nixiui:{postMessage:m=>__native.push(m)}}}; info.click_through=false; nixiMode({layer:true,passiveRegions:true});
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
  SIT.meeting=false; hiddenNow=false; document.activeElement&&document.activeElement.blur&&document.activeElement.blur();
  onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); mirSet({owner:'off',watching:false}); __mo.ok=true; __mo.calls.length=0; __said.length=0; return 1`);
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

// ---- #253 step 9: who controls the desktop, drawn from the grants too (GR)
await reset();
await run("no grant events: mirKind() as before for each ai-mirror state ('agent' is now 'screen'); the Settings Stop button", `
  const r=[]; for(const [o,k] of [[{owner:'agent'},'screen'],[{owner:'pending'},'pending'],[{owner:'off',watching:true},'watch'],[{owner:'off'},''],[null,'']]){ mirSet(o); r.push(mirKind()===k); }
  mirSet({owner:'off'}); return [...r, $('#mirStopBtn').textContent==='Stop', $('#mirStopBtn').closest('.row').textContent.includes('Stop ends every grant and takes control back. Super+Shift+Esc always works.')]`);
await run("MIR x GR: screen over agentdesk over pending over watch; the three texts", `
  const k=(o,g)=>{ MIR={owner:o.owner??null,watching:!!o.watching}; Object.assign(GR,{agentDesktop:false,foreground:false,pending:null,cards:0},g); return mirKind(); };
  const r=[k({owner:'agent'},{agentDesktop:true,pending:'foreground'})==='screen', k({},{foreground:true,agentDesktop:true})==='screen', k({owner:'pending'},{agentDesktop:true})==='agentdesk',
    k({owner:'off',watching:true},{agentDesktop:true})==='agentdesk', k({owner:'off',watching:true},{pending:'agent-desktop'})==='pending', k({owner:'off',watching:true},{cards:1})==='pending',
    k({owner:'pending'},{})==='pending', k({},{foreground:true})==='screen', k({owner:'off',watching:true},{})==='watch', k({},{})===''];
  mirSet({owner:'off',watching:false});
  return [...r, MIR_TXT.screen==="An agent is controlling your screen through Nixi's tools: click to stop", MIR_TXT.agentdesk==='An agent is working in its own desktop', MIR_TXT.pending==='An agent is asking to use the desktop']`);
await run("agentdesk: the wxAside and ! mark read sites see it; mood working", `
  AMB.cal={time:'10:00',title:'x'}; renderCue(); const c0=$('#cue').getAttribute('display')==='';
  onEvent({t:'grants',agentDesktop:true,foreground:false,pending:null}); await new Promise(r=>setTimeout(r,300)); transient=null;
  const r=[c0, mirKind()==='agentdesk', wxAside(performance.now()), $('#cue').getAttribute('display')==='none', mood(performance.now())==='working'];
  onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); AMB.cal=null; renderCue(); return r`);
await run("an idle grants event changes the mark within a frame; an all-false one clears it", `
  await new Promise(r=>setTimeout(r,800));
  onEvent({t:'grants',agentDesktop:true,foreground:false,pending:null}); await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  const a=[mirLast==='agentdesk', MX.dot.getAttribute('display')==='', MX.ptr.getAttribute('display')==='none', MX.ring.getAttribute('stroke')==='#ffb02a',
    MX.mk.getAttribute('pointer-events')==='all', document.body.classList.contains('mir-agent'), MX.mk.getAttribute('aria-label')==='An agent is working in its own desktop'];
  onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); await new Promise(r=>setTimeout(r,900));
  return [...a, mirKind()==='', opa(MX.mk)===0, !document.body.classList.contains('mir-agent'), MX.mk.getAttribute('pointer-events')==='none']`);
await reset(); await grant("x1"); await ev("onEvent({t:'grants',agentDesktop:true,foreground:false,pending:null}); return 1"); await armed();
await run("a bridge exit (grant_done, then all-false grants) clears the card and the mark", `
  onEvent({t:'grant_done',id:'x1',why:'gone'}); onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); await new Promise(r=>setTimeout(r,900));
  return [!pendingAppr, GR.cards===0, mirKind()==='', opa(MX.mk)===0]`);
check(await ev(`const ac=new AbortController(); const r=await post('/api/events',{},{signal:ac.signal}); const rd=r.body.getReader(); let txt=''; const end=performance.now()+3000;
  while(performance.now()<end&&!txt.includes('"grants"')){ const x=await Promise.race([rd.read(),new Promise(z=>setTimeout(()=>z({}),500))]); if(x.value) txt+=new TextDecoder().decode(x.value); if(x.done) break; }
  ac.abort(); return txt.includes('"grants"')`), "a fresh event stream (a reload) starts with the grants state");

// every Stop entry posts /api/mirror/off; the stop_all event says how it went, once
for (const [name, js] of [["mark", "MX.mk.dispatchEvent(new MouseEvent('click',{bubbles:true}))"], ["bar button", "$('#mirBarBtn').click()"],
  ["menu entry", "menu(true); await new Promise(r=>setTimeout(r,200)); document.querySelector('#menu .mb[data-a=\"mirror\"]').click()"], ["Settings Stop", "$('#mirStopBtn').click()"]]) {
  await reset();
  await run(`${name}: posts /api/mirror/off; "Control is back with you." once, happy`, `
    onEvent({t:'grants',agentDesktop:false,foreground:true,pending:null}); await new Promise(r=>setTimeout(r,700)); __said.length=0; __mo.calls.length=0;
    ${js}; await new Promise(r=>setTimeout(r,500)); if(menuOn) menu(false);
    return [__mo.calls.length===1, __mo.calls[0]&&__mo.calls[0].endsWith('/api/mirror/off'), __said.filter(x=>x==='Control is back with you.').length===1, mood(performance.now())==='happy', mirKind()==='']`);
}
await reset();
await run("a failed stop_all: its line in red, sad, the mark stays", `
  __mo.ok=false; onEvent({t:'grants',agentDesktop:true,foreground:false,pending:null}); await new Promise(r=>setTimeout(r,700));
  const f0=window.fetch; window.fetch=(u,o)=>String(u).includes('/api/mirror/off')?(__mo.calls.push(String(u)),onEvent({t:'stop_all',ok:false,say:"I couldn't stop everything: the agent's permission. Press Super, Shift and Escape.",failed:["the agent's permission"]}),Promise.resolve(new Response('{"ok":false,"say":"x"}',{status:200}))):f0(u,o);
  $('#mirStopBtn').click(); await new Promise(r=>setTimeout(r,500)); window.fetch=f0;
  return [__mo.calls.length===1, (himEl.textContent||'').includes("I couldn't stop everything: the agent's permission. Press Super, Shift and Escape."), himEl.classList.contains('err'), mood(performance.now())==='sad', mirKind()==='agentdesk', __said.length===0]`);

// the pending line: a grant asks on the card; a bare ai-mirror request still points at its dialog
await reset(); await grant("p1"); await armed();
check(await ev("return (himEl.textContent||'').includes('An agent is asking to use the desktop. Answer on the card.')&&!(himEl.textContent||'').includes(\"ai-mirror's dialog\")"), "a grant request's line points at the card, not ai-mirror's dialog");
await reset(); await ev("await new Promise(r=>setTimeout(r,500)); mirSet({owner:'pending',watching:false}); return 1");
check(await ev("return (himEl.textContent||'').includes(\"An agent is asking to control your desktop — answer in ai-mirror's dialog.\")"), "a bare ai-mirror request still points at its dialog");

// foreground alone (no ai-mirror owner) is the screen state everywhere
await reset();
await run("GR.foreground alone: body class, pill ring, calm bar, input region, title and aria-label", `
  onEvent({t:'grants',agentDesktop:false,foreground:true,pending:null}); await new Promise(r=>setTimeout(r,900));
  const t="An agent is controlling your screen through Nixi's tools: click to stop", mr=MX.mk.getBoundingClientRect(), cx=mr.left+mr.width/2, cy=mr.top+mr.height/2;
  sendRegion(true); const reg=JSON.parse(__native.filter(m=>m.startsWith('region:')).at(-1).slice(7))||[];
  const inReg=reg.some(([x,y,w,h])=>x<=cx&&y<=cy&&x+w>=cx&&y+h>=cy);
  document.body.classList.add('bar','e-top'); await new Promise(r=>setTimeout(r,300)); const sh=getComputedStyle($('#barPill')).boxShadow; document.body.classList.remove('bar','e-top');
  settings(true); await new Promise(r=>setTimeout(r,700)); calmCheck(); const bar=getComputedStyle($('#mirBar')).display; settings(false); await new Promise(r=>setTimeout(r,400));
  return [document.body.classList.contains('mir-agent'), MX.ttl.textContent===t, MX.mk.getAttribute('aria-label')===t, inReg, sh.includes('255, 59, 59'), bar!=='none', ['worried','scared'].includes(mood(performance.now()))]`);
for (const [k, g] of [["agentdesk", "{agentDesktop:true}"], ["pending", "{pending:'foreground'}"]]) {
  await reset();
  check(await ev(`onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null,...${g}}); await new Promise(r=>setTimeout(r,900)); return MX.mk.getAttribute('pointer-events')==='all'&&opa(MX.mk)>.5`), `${k}: the mark is drawn and clickable (the click is Stop)`);
}

// preview: screen, agentdesk and pending look different and sit inside the window (screenshots in the test's temp dir)
{ const seen = [];
  for (const [k, g] of [["screen", "{foreground:true}"], ["agentdesk", "{agentDesktop:true}"], ["pending", "{pending:'foreground'}"]]) {
    await reset();
    seen.push(await ev(`onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null,...${g}}); await new Promise(r=>setTimeout(r,1000));
      const rs=[]; for(let i=0;i<8;i++){ rs.push(MX.ring.getAttribute('r')); await new Promise(z=>setTimeout(z,90)); }
      return JSON.stringify([mirLast, MX.ring.getAttribute('stroke'), MX.ptr.getAttribute('display'), MX.dot.getAttribute('display'), new Set(rs).size>1?'pulse':'steady', ins(MX.mk)])`));
    const shot = await send("Page.captureScreenshot", { format: "png" });
    if (shots && shot.result?.data) writeFileSync(`${shots}/mark-${k}.png`, Buffer.from(shot.result.data, "base64"));
  }
  check(new Set(seen.map(x => JSON.stringify(JSON.parse(x).slice(1, 5)))).size === 3 && seen.every(x => JSON.parse(x)[5] === true), "screen, agentdesk and pending marks differ and sit inside the window", seen.join(" "));
}
await reset();

check(exc.size === 0, "no page exceptions", [...exc].join(" ; "));
console.log(fails.length ? `${fails.length} FAILED` : "all ok");
ws.close();
process.exit(fails.length ? 1 : 0);
