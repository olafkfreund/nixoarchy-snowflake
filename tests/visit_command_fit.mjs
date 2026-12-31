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

check(!errors.length, "no errors on the page", errors.slice(0, 3));
ws.close(); if (fails.length) { console.log("\nfailed: " + fails.join("; ")); process.exit(1); }
