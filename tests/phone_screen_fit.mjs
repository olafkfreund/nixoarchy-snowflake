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
    if(u.includes('/api/phone/screen')){ window.__posts.push('/api/phone/screen'); return R({state:window.__scr, devices:window.__devs||[]}); }
    if(u.includes('/api/settings')&&o&&o.method==='POST'){ window.__posts.push(['/api/settings',JSON.parse(o.body||'{}')]);
      const q=(window.__plan&&window.__plan.shift())||{code:window.__code||200, delay:window.__delay||0};
      return new Promise(r=>setTimeout(r,q.delay)).then(()=>new Response(JSON.stringify(q.code===200?{ok:true}:{error:'x'}),{status:q.code})); }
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

// 2b. (#246) the device rows: connected, not connected and not checked, the unspeakable hint, one post per change, 409 and 400 on the row
const DEVS = [{ serial: "P1", model: "Pixel 8", name: "Pixel", status: "connected", speakable: true },
  { serial: "T1", model: "", name: "tablet", status: "away", speakable: true },
  { serial: "X9", model: "", name: "Tab\tlet", status: "unchecked", speakable: false }];
const d1 = await ev(`window.__scr='ready'; window.__devs=${JSON.stringify(DEVS)}; info={...info,phone_screen:'on'}; phoneScrProbe();
  await new Promise(r=>setTimeout(r,400));
  return [...document.querySelectorAll('#phoneScrDevs .phScrDev')].map(r=>({m:r.querySelector('.m').textContent,
    s:r.querySelector('.s').textContent, v:r.querySelector('input').value, max:r.querySelector('input').maxLength, e:r.querySelector('.e').textContent}));`);
eq(d1, [{ m: "Pixel 8", s: "P1", v: "Pixel", max: 30, e: "" }, { m: "not connected", s: "T1", v: "tablet", max: 30, e: "" },
  { m: "not checked", s: "X9", v: "Tab\tlet", max: 30, e: "Nixi can't hear this name: use letters, digits, spaces and ' . -" }],
  "the rows show the model or not connected / not checked, the serial, the name and the unspeakable hint");
const change = (i, v) => ev(`window.__posts.length=0; const inp=document.querySelectorAll('#phoneScrDevs input')[${i}]; inp.value=${JSON.stringify(v)};
  inp.dispatchEvent(new Event('change',{bubbles:true})); await new Promise(r=>setTimeout(r,300));
  return {posts:window.__posts.filter(p=>p[0]==='/api/settings'), e:document.querySelectorAll('#phoneScrDevs .e')[${i}].textContent};`);
const d2 = await change(0, "Phone");
eq(d2, { posts: [["/api/settings", { phone_screen_name: { serial: "P1", name: "Phone" } }]], e: "" }, "a change posts one phone_screen_name");
const d3 = await ev(`window.__code=409; return 1`).then(() => change(1, "Phone"));
eq(d3.e, "That name is already used", "a 409 shows the name is taken on the row");
const d4 = await ev(`window.__code=400; return 1`).then(() => change(1, "a<b"));
eq(d4.e, "Use up to 30 letters, digits, spaces and ' . -", "a 400 shows the pattern hint on the row");
const d5 = await ev(`window.__code=0; window.__scr='several'; phoneScrProbe(); await new Promise(r=>setTimeout(r,300)); return $('#phoneScrStat').textContent;`);
eq(d5, "Several devices are connected: name them below", "several asks for names below");
// 2c. (#246 review) the Flux switch and its status still draw; a missing Omarchy keeps the saved rows; a name error outlives a redraw
const f1 = await ev(`window.__code=0; window.__scr='ready'; info={...info,phone_on:true,phone_status:'Flux: 1 device',phone_screen:'on'}; renderPhone();
  return {sw:$('#phoneSw').checked, stat:$('#phoneStat').textContent, shown:!$('#phoneStat').hidden};`);
eq(f1, { sw: true, stat: "Flux: 1 device", shown: true }, "the Flux switch and its status line still draw");
const f8 = await ev(`window.__scr='missing'; window.__devs=[{serial:'Q1',model:'',name:'tablet',status:'unchecked',speakable:true}];
  info={...info,phone_screen:'missing'}; phoneScrProbe(); await new Promise(r=>setTimeout(r,300));
  return {disabled:$('#phoneScrSw').disabled, rows:[...document.querySelectorAll('#phoneScrDevs input')].map(i=>i.value)};`);
eq(f8, { disabled: true, rows: ["tablet"] }, "with Omarchy Phone missing the saved names stay listed to fix or remove");
const f9 = await ev(`window.__scr='ready'; window.__devs=${JSON.stringify(DEVS)}; info={...info,phone_screen:'on'}; phoneScrProbe();
  await new Promise(r=>setTimeout(r,300)); window.__code=409; window.__delay=200;
  const inp=document.querySelectorAll('#phoneScrDevs input')[1]; inp.value='Pixel'; inp.dispatchEvent(new Event('change',{bubbles:true}));
  renderPhone(); await new Promise(r=>setTimeout(r,500)); renderPhone();
  const row=document.querySelectorAll('#phoneScrDevs .phScrDev')[1]; window.__delay=0; window.__code=0;
  return {v:row.querySelector('input').value, e:row.querySelector('.e').textContent};`);
eq(f9, { v: "Pixel", e: "That name is already used" }, "a 409 that lands after a redraw, and another redraw, keep the rejected name and its error");
// 2d. (#246 review r2) a late answer to an older edit is ignored; serials like "constructor" are only serials
const g5 = await ev(`window.__scr='ready'; window.__devs=[{serial:'P5',model:'Pixel 5',name:'',status:'connected',speakable:true}];
  info={...info,phone_screen:'on'}; phoneScrProbe(); await new Promise(r=>setTimeout(r,300));
  window.__plan=[{code:409,delay:400},{code:200,delay:0}];
  const inp=()=>document.querySelector('#phoneScrDevs input');
  let i=inp(); i.value='Taken'; i.dispatchEvent(new Event('change',{bubbles:true}));
  await new Promise(r=>setTimeout(r,50)); i=inp(); i.value='Fixed'; i.dispatchEvent(new Event('change',{bubbles:true}));
  await new Promise(r=>setTimeout(r,600)); renderPhone(); window.__plan=null;
  return {v:inp().value, e:document.querySelector('#phoneScrDevs .e').textContent};`);
eq(g5, { v: "Fixed", e: "" }, "a late 409 for an older edit does not bring the old name back");
const g6 = await ev(`window.__devs=[{serial:'constructor',model:'',name:'Box',status:'away',speakable:true},
  {serial:'toString',model:'',name:'Bag',status:'away',speakable:true}]; phoneScrProbe(); await new Promise(r=>setTimeout(r,300));
  return [...document.querySelectorAll('#phoneScrDevs .phScrDev')].map(r=>[r.querySelector('input').value, r.querySelector('.e').textContent]);`);
eq(g6, [["Box", ""], ["Bag", ""]], "serials named constructor and toString show their saved names");
await ev(`settings(false); return 1`);

// 3. a phone_presence event is one quiet line in the chip, with the device's name
const p5 = await ev(`onEvent({t:'phone_presence',name:'Pixel',online:true}); await new Promise(r=>setTimeout(r,200)); const on=$('#chip').textContent;
  onEvent({t:'phone_presence',name:'Pixel',online:false}); await new Promise(r=>setTimeout(r,200)); return [on,$('#chip').textContent];`);
check(p5[0].includes("Pixel") && p5[1].includes("Pixel") && p5[0] !== p5[1], "online and offline show their own line with the name", p5);

if (!fails.length) console.log("ok: phone screen card, Settings switch, presence line");
process.exit(fails.length ? 1 : 0);
