// The sign-in card and the agent desktop's menu entry (#195).
//   node tests/signin_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser: an animated page on a forced-GPU
// Chrome hung an AMD GPU twice, #138). Server events are fed to the page's own onEvent(); /api/signin and /api/desk are
// stubbed fetches (window.__sg: the reply and the calls), so nothing reaches a bridge. Exit 0 = pass.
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
await ev(`window.__sg={reply:{ok:true,say:'okay'},calls:[]}; window.__spoken=[]; window.__ticks=[]; const f0=window.fetch.bind(window);
  window.fetch=(u,o)=>{ const s=String(u); if(s.includes('/api/signin')||s.includes('/api/desk')){ const h=(o&&o.headers)||{};
      __sg.calls.push({path:s.includes('/api/signin')?'signin':'desk',body:JSON.parse(o.body),click:h['X-Nixi-Click']||null});
      return Promise.resolve(new Response(JSON.stringify(__sg.reply),{status:200})); }
    if(s.includes('/api/mirror/off')){ onEvent({t:'stop_all',ok:true,say:'Control is back with you.',failed:[]}); return Promise.resolve(new Response('{"ok":true,"say":"x","failed":[],"forced":0}',{status:200})); }
    return f0(u,o); };
  window.opa=e=>+e.getAttribute('opacity');
  window.__native=[]; window.webkit={messageHandlers:{nixiui:{postMessage:m=>__native.push(m)}}}; info.click_through=false; nixiMode({layer:true,passiveRegions:true});
  const a0=askAloud, e0=enqueue, s0=startRec, t0=tick;
  askAloud=(a,s)=>{ __spoken.push(['askAloud',a.id]); return a0(a,s); }; enqueue=(x,o)=>{ __spoken.push(['enqueue',String(x)]); return e0(x,o); };
  startRec=m=>{ __spoken.push(['startRec',m]); return s0(m); }; tick=(x,b)=>{ __ticks.push(String(x)); return t0(x,b); };
  return 1`);

const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const run = async (name, js) => { const r = await ev(js); check(r.every(Boolean), name, JSON.stringify(r)); };
const waitFor = async (js, ms = 4000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(50); } return false; };
const CARD = { t: "signin", id: "s1", phase: "ask", app: "Firefox", title: "Sign in to your account", host: "accounts.example.com", reason: "The page needs you to sign in." };
const card = (extra = {}) => ev(`onEvent(${JSON.stringify({ ...CARD, ...extra })}); return 1`);
const armed = () => waitFor("pendingAppr&&pendingAppr.signin&&apEl.classList.contains('on')&&!apEl.classList.contains('arming')");
const calls = () => ev("return __sg.calls.splice(0)");
const reset = () => ev(`signinEnd(null); for(const id of grantIds()){ grantHeld.delete(id); approvalGone(id); } __sg.reply={ok:true,say:'okay'}; __sg.calls.length=0; __ticks.length=0; __spoken.length=0; __native.length=0;
  SIT.meeting=false; hiddenNow=false; document.activeElement&&document.activeElement.blur&&document.activeElement.blur();
  onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); mirSet({owner:'off',watching:false}); return 1`);
const mouse = async sel => { const r = await ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", clickCount: 1 }); };
const keyOn = async sel => { await ev(`document.querySelector(${JSON.stringify(sel)}).focus(); return 1`);
  const k = { key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" };
  await send("Input.dispatchKeyEvent", { type: "keyDown", ...k }); await send("Input.dispatchKeyEvent", { type: "keyUp", ...k, text: undefined }); await sleep(200); };
const B = a => `#appr [data-ans="${a}"]`;
const vis = list => `['always','no','yes','deny','allow','snot','sgo','saway','sdone'].every(a=>apEl.querySelector('[data-ans="'+a+'"]').hidden===!${JSON.stringify(list)}.includes(a))`;

// 1. the card in words, as text: Show me and Not now only; never spoken
await reset(); await card(); await armed();
await run("ask card: words, Site line, Show me and Not now only, no terminal button", `return [$('#apQ').textContent==='Please sign in',
  $('#apWho').textContent==='Firefox: Sign in to your account', $('#apCmd').textContent==='Site: accounts.example.com\\nThe page needs you to sign in.',
  $('#apHint').textContent==='click Show me or Not now', ${vis(["snot", "sgo"])}, $('#apTerm').hidden]`);
check((await ev("return __spoken.length")) === 0, "the card is never spoken: no askAloud, enqueue or microphone", JSON.stringify(await ev("return __spoken")));

// 2. hostile text stays text; a bad host says unknown
await reset(); const pwn = '<img src=x onerror="window.__pwn=1">';
await card({ id: "x1", app: pwn, title: pwn, reason: pwn, host: "<b>evil.com</b>" }); await armed(); await sleep(300);
await run("hostile app, title, reason and host render as text; no element; Site: unknown", `return [$('#apWho').children.length===0, $('#apCmd').children.length===0,
  $('#apWho').textContent.startsWith('<img src=x'), $('#apCmd').textContent.startsWith('Site: unknown\\n<img'), !window.__pwn, !apEl.querySelector('img')]`);
await reset(); await card({ id: "x2", title: "t".repeat(400), reason: "r".repeat(400), host: "a".repeat(81) }); await armed();
await run("the page caps hold too (title 60, reason 120, host 80)", `return [$('#apWho').textContent.length<=8+2+60, $('#apCmd').textContent==='Site: unknown\\n'+'r'.repeat(120)]`);
for (const host of [null, "", 7, "a b.com", "a/b"]) {
  await reset(); await card({ id: "h" + String(host).length, host }); await armed();
  check(await ev("return $('#apCmd').textContent.startsWith('Site: unknown')"), `host ${JSON.stringify(host)} shows Site: unknown`);
}

// 3. who answers: a real click; the click never turns the card; voice and yes never answer
await reset(); await card(); await armed();
await ev(`document.querySelector('${B("sgo")}').click(); return 1`); await sleep(150);
check((await calls()).length === 0 && await ev("return __ticks.includes('Show me needs a click')"), "an untrusted click on Show me posts nothing");
await ev("__ticks.length=0; return 1"); await keyOn(B("sgo"));
check((await calls()).length === 0 && await ev("return __ticks.includes('Show me needs a click')"), "Enter on Show me posts nothing and says it needs a click");
await ev("answer('yes'); answer('no'); answer('always'); answer('allow'); const v=voiceAnswer('yes go ahead',true); if(v) answer(v); return 1"); await sleep(200);
check((await calls()).length === 0 && await ev("return pendingAppr&&pendingAppr.id==='s1'"), "yes, no, always, allow and a voice yes answer nothing");
await mouse(B("sgo")); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].path === "signin" && c[0].body.id === "s1" && c[0].body.action === "go" && !!c[0].click, "a pointer click on Show me posts go with the click key", JSON.stringify(c)); }
await run("the click leaves the card in the ask phase", `return [pendingAppr&&pendingAppr.phase==='ask', ${vis(["snot", "sgo"])}]`);
await keyOn(B("snot"));
{ const c = await calls(); check(c.length === 1 && c[0].body.action === "notnow" && !!c[0].click, "Enter on Not now posts notnow with the click key", JSON.stringify(c)); }
await ev(`document.querySelector('${B("snot")}').click(); return 1`); await sleep(150);
check((await calls()).length === 0, "an untrusted click on Not now posts nothing");

// 4. signin_lent (a second signin event with phase lent) turns it: Done and Put it away
await card({ phase: "lent" }); await sleep(200);
await run("lent: Done and Put it away; the same card, redrawn", `return [pendingAppr&&pendingAppr.id==='s1'&&pendingAppr.phase==='lent', ${vis(["saway", "sdone"])},
  $('#apQ').textContent==='Sign in, then click Done', $('#apHint').textContent==='Nixi does not see your password or codes', apprQ.length===0]`);
await mouse(B("sdone")); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].path === "signin" && c[0].body.action === "done" && !!c[0].click, "Done posts done", JSON.stringify(c)); }
await mouse(B("saway")); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].path === "desk" && c[0].body.action === "hide" && !!c[0].click, "Put it away posts /api/desk hide", JSON.stringify(c)); }
await ev("__sg.reply={ok:false,gone:true}; return 1"); await mouse(B("sdone")); await sleep(300); await calls();
check(await ev("return !pendingAppr&&__ticks.includes('That sign-in is over')"), "a gone reply closes the card");
await reset(); await card(); await armed(); await ev("__sg.reply={ok:false,say:'busy, try again'}; return 1"); await mouse(B("sgo")); await sleep(300); await calls();
check(await ev("return pendingAppr&&pendingAppr.id==='s1'&&__ticks.includes('busy, try again')&&!pendingAppr.sent"), "a refused reply says its words and leaves the card answerable");

// 5. a reconnect's replay in the lent phase draws the lent buttons
await reset(); await card({ id: "r1", phase: "lent" }); await armed();
await run("a replayed signin with phase lent draws Done and Put it away", `return [${vis(["saway", "sdone"])}]`);
await card({ id: "r1", phase: "lent" }); await sleep(150);
check(await ev("return apprQ.length===0&&sgItems().length===1"), "a replay of the open card adds no second card");

// 6. the mark: waiting words, the order screen > signin > agentdesk > pending > watch, flat and steady
await reset();
await run("mirKind order and words", `
  const k=(o,g,s)=>{ MIR={owner:o.owner??null,watching:!!o.watching}; Object.assign(GR,{agentDesktop:false,foreground:false,pending:null,cards:0},g); if(s) grantHeld.set('z',{id:'z',signin:true}); else grantHeld.delete('z'); return mirKind(); };
  const r=[k({owner:'agent'},{},true)==='screen', k({},{foreground:true},true)==='screen', k({},{agentDesktop:true,pending:'foreground'},true)==='signin',
    k({owner:'pending'},{cards:1},true)==='signin', k({owner:'off',watching:true},{},true)==='signin', k({},{agentDesktop:true},false)==='agentdesk', k({},{},false)===''];
  grantHeld.delete('z'); mirSet({owner:'off',watching:false}); return [...r, MIR_TXT.signin==='An agent is waiting for you to sign in']`);
await card({ id: "m1" }); await armed();
await run("the sign-in mark: words, amber ring and dot, steady, amber pill class, clickable", `
  await new Promise(r=>setTimeout(r,900)); const rs=[]; for(let i=0;i<8;i++){ rs.push(MX.ring.getAttribute('r')+'/'+MX.ring.getAttribute('opacity')); await new Promise(z=>setTimeout(z,90)); }
  return [mirKind()==='signin', MX.mk.getAttribute('aria-label')==='An agent is waiting for you to sign in', MX.ttl.textContent==='An agent is waiting for you to sign in',
    MX.ring.getAttribute('stroke')==='#ffb02a', MX.dot.getAttribute('display')==='', MX.ptr.getAttribute('display')==='none', new Set(rs).size===1,
    document.body.classList.contains('mir-pending'), !document.body.classList.contains('mir-agent'), MX.mk.getAttribute('pointer-events')==='all',
    !getComputedStyle(MX.mk).filter||getComputedStyle(MX.mk).filter==='none']`);
await ev("onEvent({t:'grants',agentDesktop:true,foreground:false,pending:null}); onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); return 1");
check(await ev("return mirKind()==='signin'&&SG.on"), "grants events leave the waiting mark alone");

// 7. every end closes the card and clears the mark
for (const outcome of ["signed in", "still on the sign-in page", "could not tell", "the owner did not sign in", "the owner said not now",
  "stopped", "cancelled", "could not show", "the Nixi bridge stopped"]) {
  await reset(); await card({ id: "e1" }); await armed();
  check(await ev(`onEvent({t:'signin_end',id:'e1',outcome:${JSON.stringify(outcome)}}); await new Promise(r=>setTimeout(r,100));
    return !pendingAppr&&!apEl.classList.contains('on')&&!SG.on&&mirKind()===''`), `signin_end "${outcome}" closes the card and clears the mark`);
}
await reset(); await card({ id: "e2" }); await armed();
check(await ev("onEvent({t:'signin_end',id:'other',outcome:'stopped'}); return pendingAppr&&pendingAppr.id==='e2'&&SG.on"), "a signin_end for another id leaves the card");
await reset(); await card({ id: "c1" }); await armed();
check(await ev("onEvent({t:'stop_all',ok:true,say:'Control is back with you.',failed:[]}); return !pendingAppr&&!SG.on&&mirKind()===''&&sgItems().length===0"), "stop_all closes the card and clears the mark");

// 8. held while quiet: only the mark; the card shows when the hold ends; an end while held drops it
await reset(); await ev("SIT.meeting=true; return 1"); await card({ id: "q1" });
await run("held while quiet: no card, the mark shows, nothing raised", "await new Promise(r=>setTimeout(r,600)); return [!pendingAppr, grantHeld.has('q1'), SG.on, mirKind()==='signin', !__native.includes('show'), __spoken.length===0]");
await ev("SIT.meeting=false; return 1");
check(await waitFor("pendingAppr&&pendingAppr.id==='q1'&&apEl.classList.contains('on')", 1500), "the held card appears when the hold ends");
await reset(); await card({ id: "q2", quiet: true, hold: "meeting" });
check(await ev("await new Promise(r=>setTimeout(r,300)); return !pendingAppr&&grantHeld.has('q2')"), "a card the server published with hold is held");
await ev("onEvent({t:'signin_end',id:'q2',outcome:'stopped'}); return 1"); await sleep(900);
check(await ev("return !pendingAppr&&!grantHeld.has('q2')&&!SG.on"), "a held card whose sign-in ends is dropped and never appears");
await reset(); await ev("hiddenNow=true; return 1"); await card({ id: "w1" }); await sleep(300);
check(await ev("return pendingAppr&&pendingAppr.id==='w1'&&__native.includes('show')"), "a card that is not held raises a hidden window");
await reset(); await ev("hiddenNow=true; SIT.meeting=true; return 1"); await card({ id: "w2" }); await sleep(600);
check(await ev("return !pendingAppr&&grantHeld.has('w2')&&!__native.includes('show')"), "hidden and in a meeting: the card is held, nothing raised");
await ev("SIT.meeting=false; return 1");
check(await waitFor("pendingAppr&&pendingAppr.id==='w2'&&__native.includes('show')", 2000), "the hold ends while hidden: the sign-in card shows and raises the window");
await reset(); await ev("hiddenNow=true; SIT.meeting=true; onEvent({t:'grant',id:'gw',scope:'foreground',agent:'Codex',life:'task',allow:true}); return 1"); await sleep(300);
await ev("SIT.meeting=false; return 1"); await sleep(900);
check(await ev("return grantHeld.has('gw')&&!__native.includes('show')"), "a held grant card still waits while hidden");

// a turn's stream ends: the sign-in card and its mark stay together (only Nixi's own cards go with the turn)
await reset(); await card({ id: "t1" }); await armed();
await ev(`const f1=window.fetch; window.fetch=(u,o)=>String(u).includes('/api/ask')?Promise.resolve(new Response('data: {"t":"done"}\\n\\n',{status:200})):f1(u,o);
  try{ await send('hello there'); } finally { window.fetch=f1; } return 1`); await sleep(300);
check(await ev("return pendingAppr&&pendingAppr.id==='t1'&&apEl.classList.contains('on')&&SG.on&&mirKind()==='signin'"), "the end of a turn leaves the sign-in card and its mark");
await ev("signinEnd(null); return 1");
check(await ev("return !SG.on&&mirKind()===''"), "the mark follows the card, not a flag");
await reset(); await card({ id: "t2" }); await armed(); await ev("__sg.reply={ok:false,gone:true}; return 1"); await mouse(B("sgo")); await sleep(300); await calls();
check(await ev("return !pendingAppr&&!SG.on&&mirKind()===''"), "a gone reply clears the card and the mark together");

// 9. the menu: show / put away the agent desktop, only with deskhand; the mirror entry during a sign-in
await reset();
await ev(`const f2=window.fetch; window.fetch=async (u,o)=>{ const r=await f2(u,o); if(!String(u).includes('/api/state')) return r;   // (a refresh keeps the test's deskhand and deskshown)
  const j=await r.json(); return Response.json({...j,deskhand:info.deskhand,deskshown:info.deskshown}); }; return 1`);
const entry = `document.querySelector('#menu .mb[data-a="desk"]')`;
await run("deskhand false: no menu entry", `info.deskhand=false; menu(true); await new Promise(r=>setTimeout(r,200)); const off=${entry}.classList.contains('off'); menu(false); return [off]`);
await run("deskhand true: show the agent desktop; desk_state shown: put the agent desktop away; never 'hide it'", `
  info.deskhand=true; info.deskshown=false; menu(true); await new Promise(r=>setTimeout(r,200)); const e=${entry};
  const a=[!e.classList.contains('off'), e.querySelector('span').textContent==='show the agent desktop'];
  onEvent({t:'desk_state',shown:true}); const b=[e.querySelector('span').textContent==='put the agent desktop away', info.deskshown===true];
  onEvent({t:'desk_state',shown:false}); const c=e.querySelector('span').textContent==='show the agent desktop'; menu(false);
  return [...a, ...b, c, !/hide it/i.test(e.textContent)]`);
await ev("info.deskhand=true; info.deskshown=false; menu(true); return 1"); await sleep(300); await mouse('#menu .mb[data-a="desk"]'); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].path === "desk" && c[0].body.action === "show" && !!c[0].click, "the menu entry posts /api/desk show", JSON.stringify(c)); }
await ev("info.deskshown=true; menu(true); return 1"); await sleep(300); await mouse('#menu .mb[data-a="desk"]'); await sleep(300);
{ const c = await calls(); check(c.length === 1 && c[0].body.action === "hide", "with the desktop shown it posts hide", JSON.stringify(c)); }
await ev("menu(true); document.querySelector('#menu .mb[data-a=\"desk\"]').click(); return 1"); await sleep(200); await ev("if(menuOn) menu(false); return 1");
check((await calls()).length === 0, "an untrusted click on the menu entry posts nothing");
await card({ id: "n1" }); await armed();
await run("during a sign-in the menu shows the waiting words and the Stop entry", `menu(true); await new Promise(r=>setTimeout(r,200));
  const r=[${entry}.title==='An agent is waiting for you to sign in', !document.querySelector('#menu .mb[data-a="mirror"]').classList.contains('off')]; menu(false); return r`);
await reset(); await ev("info.deskhand=false; info.deskshown=false; return 1");

// 10. other cards keep their buttons
await reset(); await ev("onEvent({t:'approve',id:'n2',agent:'codex',tool:'Bash',detail:'ls',say:'x',confirm:'click',always:false}); return 1");
await waitFor("pendingAppr&&pendingAppr.id==='n2'");
check(await ev(`return ${vis(["no", "yes"])}`), "a non-sign-in card shows no sign-in buttons");
await ev("approvalGone('n2'); onEvent({t:'grant',id:'g1',scope:'foreground',agent:'Codex',life:'task',allow:true}); return 1");
await waitFor("pendingAppr&&pendingAppr.id==='g1'");
check(await ev(`return ${vis(["deny", "allow"])}`), "a grant card shows Allow and Deny only");
await reset();

check(exc.size === 0, "no page exceptions", [...exc].join(" ; "));
console.log(fails.length ? `${fails.length} FAILED` : "all ok");
ws.close();
process.exit(fails.length ? 1 : 0);
