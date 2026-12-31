// Commands between machines (#298) on the page: the card only a real click allows, the visitor's scene and the list in Settings.
//   node tests/visit_command_fit.mjs <cdp-port> <page-url>
// Headless Chromium without a GPU only. The server's events are fed to onEvent(); its routes are stubbed.
const [port, url] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(), errors = [];
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || "?"); });
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await cdp("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(js.slice(0, 120) + "\n" + (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text)); return r.result?.result?.value; };
const until = async (js, ms = 5000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(25); } return false; };
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok || extra === "" ? "" : "  " + JSON.stringify(extra)}`); if (!ok) fails.push(name); };
await cdp("Page.enable"); await cdp("Runtime.enable");
await cdp("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
await cdp("Page.navigate", { url }); await sleep(3000);
await ev(`window.calls=[]; window.reply={status:200,body:{ok:true}}; window.spoke=[]; const real=window.fetch.bind(window);
  window.fetch=(u,o)=>{ const p=new URL(u,location.href).pathname; if(p==='/api/visit/allow'){ calls.push({...JSON.parse(o.body),click:!!(o.headers||{})['X-Nixi-Click']}); return Promise.resolve(new Response(JSON.stringify(reply.body),{status:reply.status})); }
    if(/\\/api\\/(say|tts)$/.test(p)) return Promise.resolve(new Response('{}')); return real(u,o); };
  const a0=askAloud,e0=enqueue,s0=startRec; askAloud=(...a)=>{ spoke.push('ask'); return a0(...a); }; enqueue=(...a)=>{ spoke.push('say'); return e0(...a); }; startRec=(...a)=>{ spoke.push('rec'); };
  setInterval(()=>{ nextFidAt=1e15; },50); if(window.setIdle) setIdle('full'); return 1`);

// ---- the card
const ask = (n, extra = {}) => ev(`onEvent(${JSON.stringify({ t: "visit_ask", id: n.repeat(32), cmd: "suspend", name: "Razer", q: "Razer asks: put this computer to sleep?", note: "Razer can't wake it again. You do that here.", hint: "Click Allow or Deny within a minute", ...extra })}); return 1`);
const armed = () => until("pendingAppr&&apEl.classList.contains('on')&&!apEl.classList.contains('arming')");
const gone = n => ev(`onEvent({t:'visit_ask_gone',id:'${n.repeat(32)}'}); return 1`);
const calls = () => ev("return calls.splice(0)");
const mouse = async sel => { const [x, y] = await ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
  for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); await sleep(120); };
const key = async (k, text) => { const p = { key: k, code: k === " " ? "Space" : k === "y" ? "KeyY" : k, windowsVirtualKeyCode: { Enter: 13, " ": 32, y: 89 }[k] };
  await cdp("Input.dispatchKeyEvent", { type: "keyDown", ...p, text }); await cdp("Input.dispatchKeyEvent", { type: "keyUp", ...p }); await sleep(120); };
const ALLOW = '#appr [data-ans="allow"]', DENY = '#appr [data-ans="deny"]';
await ev("window.focused=document.activeElement; return 1"); await ask("a"); await armed();
const c = await ev(`return {q:$('#apQ').textContent,who:$('#apWho').textContent,note:$('#apCmd').textContent,hint:$('#apHint').textContent,shown:[...apEl.querySelectorAll('button')].filter(b=>b.offsetWidth).map(b=>b.dataset.ans||b.id),focus:document.activeElement===focused,
  inside:[...apEl.querySelectorAll('button')].filter(b=>b.offsetWidth).every(b=>{ const r=b.getBoundingClientRect(); return r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight; })}`);
check(c.q === "Razer asks: put this computer to sleep?" && c.who === "Razer" && c.note.startsWith("Razer can't wake") && c.hint.startsWith("Click"), "the card says who, what and what follows", c);
check(JSON.stringify(c.shown) === '["deny","allow"]' && c.focus && c.inside, "two buttons on the screen, and the keyboard stays where it was", c);
await ev(`document.querySelector('${ALLOW}').click(); return 1`); await sleep(100);
await ev(`const b=document.querySelector('${ALLOW}'); for(const t of ['pointerdown','pointerup']) b.dispatchEvent(new PointerEvent(t,{bubbles:true,pointerId:1})); b.dispatchEvent(new MouseEvent('click',{bubbles:true,detail:1})); return 1`);
await key("Enter", "\r"); await key("y", "y");
await ev(`document.querySelector('${ALLOW}').focus(); return 1`); await key("Enter", "\r"); await key(" ", " ");
await ev("answer('yes'); answer('always'); answer(voiceAnswer('yes')); return 1"); await sleep(100);
check((await calls()).length === 0 && await ev("return pendingAppr?.id[0]==='a'&&!pendingAppr.sent"), "a script's click, the keyboard and a spoken yes allow nothing");
await ask("a"); check(await ev("return apprQ.length") === 0, "the same card after a reconnect is one card");
await mouse(ALLOW);
check(JSON.stringify(await calls()) === JSON.stringify([{ id: "a".repeat(32), answer: "allow", click: true }]) && !await ev("return pendingAppr"), "a real click allows, once, with the click key");
await ask("b"); await armed(); await ask("c"); await gone("b"); await sleep(30); await mouse(ALLOW);
check((await calls()).length === 0, "a click meant for the card before does not allow the next one"); await armed(); await mouse(DENY);
check(JSON.stringify(await calls()) === JSON.stringify([{ id: "c".repeat(32), answer: "deny", click: false }]), "Deny is sent without the key");
await ask("d"); await armed(); await gone("d"); check(await until("!pendingAppr&&!apEl.classList.contains('on')"), "the card goes when the server says so");
await ev("reply={status:403,body:{ok:false}}; return 1"); await ask("e"); await armed(); await mouse(ALLOW);
check(await ev("return pendingAppr?.id[0]==='e'&&!pendingAppr.sent"), "refused by the server: the card stays"); await gone("e");
await ev("reply={status:200,body:{ok:false,gone:true}}; return 1"); await ask("f"); await armed(); await mouse(ALLOW);
check(await until("!pendingAppr"), "a card that had gone goes here too"); await calls();
await ask("1", { q: "<img src=x onerror=window.bad=1>", name: "<b>x</b>", note: "<i>y</i>" }); await armed();
check(await ev("return !window.bad&&!apEl.querySelector('img,b,i')&&$('#apQ').textContent.startsWith('<img')"), "its text is text"); await gone("1");
check(await ev("return spoke.length") === 0, "it is never read out and never opens the microphone", await ev("return spoke"));

// ---- asking another machine: told in parts, in one window
await cdp("Emulation.setDeviceMetricsOverride", { width: 1140, height: 460, deviceScaleFactor: 1, mobile: false });
await ev(`muted=true; info.visit_scene=true; nixiLayout(400,0); window.ends=0; const f=window.fetch; window.fetch=(u,o)=>{ if(new URL(u,location.href).pathname==='/api/visit/end'){ ends++; return Promise.resolve(new Response('{"ok":true}')); } return f(u,o); }; return 1`);
const LOOK = { character: "skull", body: "#8a1f2b", pupL: "#ff8a4c", pupR: "#ff8a4c", whiteL: "#ffe9d6", whiteR: "#ffe9d6", skin: "none" };
const begin = vid => ev(`visitEnd(); visitStart({id:'${vid}',machine:'p620',name:'P620',q:'lock',call:'P620?'},'lock p620'); return 1`);
const tell = (vid, texts, extra = {}) => ev(`onEvent(${JSON.stringify({ t: "visit", id: vid, machine: "p620", name: "P620", q: "lock", case: "answer", look: LOOK, more: false, lines: texts.map(text => ({ who: extra.who || "guest", text })), ...extra })}); return 1`);
const words = () => ev("return document.querySelector('.vt')?.textContent");
for (const mode of ["", "reduced motion"]) {
  await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: mode ? "reduce" : "no-preference" }] });
  const v = "v" + mode.length; await begin(v); await tell(v, ["Somebody has to click Allow here first."], { more: true });
  check(await until("/click Allow/.test(document.querySelector('.vt')?.textContent)"), `${mode || "a command"}: the visitor says what it waits for`);
  const n = await ev("return {g:!!visit.g,parts:document.querySelector('.vg').childElementCount}"); await sleep(3500);
  check(await ev("return !!visit&&!!document.querySelector('.vz:not(.shut)')"), `${mode || "a command"}: and stays while it waits`);
  await tell(v, ["I'll lock the screen.", "The screen is locked."]); check(await until("/is locked/.test(document.querySelector('.vt')?.textContent)"), `${mode || "a command"}: then how it went`, await words());
  check(n.g && await ev("return document.querySelector('.vg')?.childElementCount") === n.parts, `${mode || "a command"}: one visitor, drawn once`, n);
  check(await until("!visit&&stgState==='closed'", 9000), `${mode || "a command"}: and it leaves`);
}
await begin("w"); await tell("w", ["WAITS"], { more: true }); await until("visit?.told"); const before = await ev("return ends"); await ev("onEvent({t:'barge'}); return 1");
await tell("w", ["LATE"]); await sleep(300); check(await ev("return !visit&&stgState==='closed'") && await ev("return ends") > before, "stop ends it while it waits, and the server is told");
await begin("x"); await tell("x", ["WAITS"], { more: true }); await tell("x", ["I don't know whether P620 did it."], { who: "me", case: "unknown", look: undefined });
check(await until("/know whether/.test(himEl.textContent)") && await ev("return !!visit?.g"), "what nobody knows is said by your own Nixi, with the visitor still there"); await until("!visit", 9000);
await ev("document.body.classList.add('bar'); return 1"); await begin("y"); await tell("y", ["ONE"], { more: true }); await until("/ONE/.test(himEl.textContent)"); await tell("y", ["TWO"]);
check(await until("/P620: TWO/.test(himEl.textContent)") && await ev("return visit?.scene===false"), "the notch: the same words without the window", await ev("return himEl.textContent")); await until("!visit", 9000);
await ev("document.body.classList.remove('bar'); return 1");

// ---- the machine that did it, and the list in Settings
await ev("const b=document.body.classList; b.remove('bar','calm'); hiddenNow=false; onEvent({t:'visited',name:'Razer',line:'Razer locked the screen.',look:" + JSON.stringify(LOOK) + "}); return 1");
check(await until("/locked the screen/.test(document.querySelector('.vt')?.textContent)"), "a small visitor says who did what"); await ev("stageHide(false); return 1");
const L = await ev(`const at=new Date(2026,11,31,14,5).getTime()/1000; Object.assign(info,{visits_possible:true,visits_on:true,visit_commands:[{from:'razer',cmd:'lock',state:'done',at},{from:'<b>x',cmd:'suspend',state:'refused',at}],visit_commands_broken:false}); renderSettings();
  const a=[...$('#visitDidList').children].map(x=>x.textContent), shown=!$('#visitDid').hidden, safe=!$('#visitDidList').querySelector('b'); info.visit_commands=[]; renderSettings(); const none=$('#visitDid').hidden; info.visit_commands_broken=true; renderSettings(); return {a,shown,safe,none,broken:!$('#visitDid').hidden&&/none will run/.test($('#visitDidList').textContent)};`);
check(JSON.stringify(L.a) === JSON.stringify(["31.12 14:05 · razer · lock the screen · done", "31.12 14:05 · <b>x · go to sleep · you said no"]) && L.shown && L.safe && L.none && L.broken, "Settings lists who asked for what and how it went", L);

check(!errors.length, "no errors on the page", errors.slice(0, 3));
ws.close(); if (fails.length) { console.log("\nfailed: " + fails.join("; ")); process.exit(1); }
