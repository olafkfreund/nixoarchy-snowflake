// The phone screen card, its Settings switch and the presence line (#242):
//   node tests/phone_screen_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
// The /api/phone/* routes are stubbed in the page (fetch) and every POST is recorded, so no omarchy phone, adb or phone is involved.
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
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1100, height: 760, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await sleep(4500);

const fails = [];
const check = (ok, what, got) => { if (!ok) { fails.push(what); console.log(`CUT  ${what}${got === undefined ? "" : "  → " + JSON.stringify(got)}`); } };
const eq = (got, want, what) => check(JSON.stringify(got) === JSON.stringify(want), what, got);
const mouse = async (x, y) => { for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
  await send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mousePressed" ? 1 : 0, clickCount: 1, pointerType: "mouse" }); await sleep(200); };
const centre = sel => ev(`const r=(${sel}).getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2];`);

await ev(`
  window.__posts=[]; window.__scr='ready';
  const f0=window.fetch.bind(window), R=o=>Promise.resolve(new Response(JSON.stringify(o)));
  window.fetch=(u,o)=>{ u=String(u);
    if(u.includes('/api/phone/screen')){ window.__posts.push('/api/phone/screen'); return R({state:window.__scr}); }
    if(u.includes('/api/settings')&&o&&o.method==='POST'){ window.__posts.push(['/api/settings',JSON.parse(o.body||'{}')]); return R({ok:true}); }
    return f0(u,o); };
  sfx=()=>{}; enqueue=()=>{};
  setInterval(()=>{ nextFidAt=1e15; },50);
  info={...info,idle_mode:'off'}; if(window.setIdle) setIdle('full');
  window.show=async ev=>{ stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(ev); await new Promise(r=>setTimeout(r,500)); };
  return 1;`);
await sleep(300);

// 1. a phone_screen card shows its synthetic text as text, with no Copy or other action
const SCREEN = { t: "stage", v: 1, kind: "phone_screen", title: "Phone screen", text: "Inbox\n<b>3 unread</b>", from_phone: true };
const c1 = await ev(`await show(${JSON.stringify(SCREEN)});
  return {title:$('#stgT').textContent, body:$('#stgBd').textContent, html:$('#stgBd').innerHTML.includes('<b>'), acts:$('#stgActs').children.length, open:stgEl.classList.contains('on')};`);
eq(c1, { title: "Phone screen", body: "Inbox\n<b>3 unread</b>", html: false, acts: 0, open: true }, "the phone_screen card shows the text as plain text with no actions");

// 2. Settings → Phone: opening the tab probes once; missing disables the switch with its reason; the switch posts phone_screen_on
const s2 = await ev(`info={...info,phone_screen:'off'}; settings(true,'phone'); await new Promise(r=>setTimeout(r,400));
  const sw=$('#phoneScrSw'); return {probes:window.__posts.filter(p=>p==='/api/phone/screen').length, checked:sw.checked, disabled:sw.disabled, reason:$('#phoneScrStat').hidden};`);
eq(s2, { probes: 1, checked: false, disabled: false, reason: true }, "opening the Phone tab probes once; off shows an enabled, unticked switch and no reason");
const s3 = await ev(`window.__posts.length=0; const sw=$('#phoneScrSw'); sw.checked=true; sw.dispatchEvent(new Event('change',{bubbles:true}));
  await new Promise(r=>setTimeout(r,400)); return window.__posts;`);
check(JSON.stringify(s3).includes('"phone_screen_on":true'), "ticking the switch posts phone_screen_on: true", s3);
const s4 = await ev(`window.__scr='no_phone'; info={...info,phone_screen:'on'}; phoneScrProbe(); await new Promise(r=>setTimeout(r,300));
  const a=$('#phoneScrStat').textContent; window.__scr='missing'; info={...info,phone_screen:'missing'}; phoneScrProbe(); await new Promise(r=>setTimeout(r,300));
  return {noPhone:/No phone connected/.test(a), missing:$('#phoneScrSw').disabled&&!$('#phoneScrSw').checked&&/isn't installed/.test($('#phoneScrStat').textContent)};`);
eq(s4, { noPhone: true, missing: true }, "no phone and missing give their reasons; missing disables the switch");
await ev(`settings(false); return 1`);

// 3. a phone_presence event is one quiet line in the chip, with the device's name
const p5 = await ev(`onEvent({t:'phone_presence',name:'Pixel',online:true}); await new Promise(r=>setTimeout(r,200)); const on=$('#chip').textContent;
  onEvent({t:'phone_presence',name:'Pixel',online:false}); await new Promise(r=>setTimeout(r,200)); return [on,$('#chip').textContent];`);
check(p5[0].includes("Pixel") && p5[1].includes("Pixel") && p5[0] !== p5[1], "online and offline show their own line with the name", p5);

if (!fails.length) console.log("ok: phone screen card, Settings switch, presence line");
process.exit(fails.length ? 1 : 0);
