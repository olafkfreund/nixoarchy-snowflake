// The notice that clicks are off until Nixi restarts, and its button (#268):
//   node tests/click_lock_fit.mjs <cdp-port> <page-url with ?native=1>
// Needs a headless Chromium started with --disable-gpu (#138). Exit 0 = pass. /api/restart never reaches the server.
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
const fails = [], check = (ok, name, got) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok || got === undefined ? "" : "  " + JSON.stringify(got)}`); if (!ok) fails.push(name); };
const waitFor = async (js, ms = 8000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`).catch(() => false)) return true; await sleep(60); } return false; };

// one wrapper per load: `key` answers the key request with a made-up key, `state` overrides fields of /api/state
let script = null;
const wrap = async cfg => {
  if (script) await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: script });
  const r = await send("Page.addScriptToEvaluateOnNewDocument", { source: `(()=>{ const cfg=${JSON.stringify(cfg)}, f=window.fetch.bind(window);
    window.__load=${JSON.stringify(cfg.name)}; window.__restarts=[]; window.__answers=[]; window.__keys=[]; window.__states=0;
    const R=(d,status=200)=>new Response(JSON.stringify(d),{status});
    window.fetch=async(u,o)=>{ const p=new URL(String(u),location.href).pathname;
      if(p==='/api/restart'){ __restarts.push(JSON.parse(o.body)); const a=__answers.shift()||[{ok:true,restart:true},200]; return R(...a); }
      if(p==='/api/wa/open') return R({ok:true});
      if(p==='/api/click-key'&&cfg.stale) return R({error:'forbidden'},403);
      if(p==='/api/click-key'&&cfg.key) return R({key:cfg.key});
      const r=await f(u,o);
      if(p==='/api/click-key') __keys.push(r.status);
      if(p==='/api/state'){ const j=await r.json(); setTimeout(()=>__states++,50); return R({...j,...cfg.state},r.status); }
      return r; }; })();` });
  script = r.result.identifier; };
const reload = async cfg => { await wrap(cfg); await send("Page.reload"); await waitFor(`window.__load===${JSON.stringify(cfg.name)}&&__states>0&&document.readyState==='complete'`, 20000); await sleep(500); };
const BAR = "document.querySelector('#lock')", BTN = "document.querySelector('#lock button')";
const shown = `${BAR}&&${BAR}.getBoundingClientRect().height>0`;
const click = async () => { const r = await ev(`const b=${BTN}.getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
  for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
    await send("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", buttons: type === "mousePressed" ? 1 : 0, clickCount: 1, pointerType: "mouse" });
  await sleep(250); };
const FAILED = "nixi-companion restart";

await send("Page.enable"); await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 900, deviceScaleFactor: 1, mobile: false });
await wrap({ name: "first" });
await send("Page.navigate", { url });
await waitFor("__keys.length", 20000); await sleep(500);
check(await ev(`return __keys[0]===200&&!(${BAR})`), "the first page has the key and shows no notice");

// 1. a reload locks the key: the notice, its words, and it stays
await reload({ name: "reload" });
check(await ev("return __keys[0]") === 403, "the second key request is refused");
if (!await waitFor(shown, 3000)) { check(false, "the notice is there after a reload"); process.exit(1); }
const words = await ev(`return ${BAR}.textContent`);
check(["approvals", "grants", "sign-in", "phone", "WhatsApp", "mail", "plugin", "notification", "root", "trust", "ElevenLabs", "history", "memory"].every(w => words.includes(w)) && await ev(`return ${BTN}.textContent`) === "Restart Nixi", "it names what is off and has Restart Nixi", words);
await sleep(8000);
check(await ev(`return ${shown}`), "eight seconds later it is still there");

// 2. a page that loads after the lock learns it from the state alone
await reload({ name: "state", key: "made-up" });
check(await waitFor(shown), "the state shows the notice");

// 3. refused and allowed
await ev("chip.className=''; chip.textContent=''; post('/api/mail/send',{draft:'x',text:'y'},{headers:hdr(Object.assign({'Content-Type':'application/json'},CLICKKEY.hdr()))}); return 1");
check(await waitFor(`chip.textContent==='Clicks are off until Nixi restarts'&&chip.classList.contains('on')&&${BAR}.classList.contains('flash')`, 1500), "a refused click says so and flashes the notice", await ev("return chip.textContent"));
await waitFor(`!chip.classList.contains('on')&&!${BAR}.classList.contains('flash')`, 9000);
await ev("chip.textContent=''; await waPost('/api/wa/open',{}); return 1"); await sleep(600);
check(await ev(`return !chip.textContent.includes('Clicks are off')&&!${BAR}.classList.contains('flash')`), "an allowed action shows nothing");

// 4. the native window passes clicks to the button, and nothing is there in the small modes
await ev(`window.__native=[]; window.webkit={messageHandlers:{nixiui:{postMessage:m=>__native.push(m)}}}; info.click_through=false; nixiMode({layer:true,passiveRegions:true}); return 1`);
const region = await ev(`sendRegion(true); const r=JSON.parse(__native.filter(m=>m.startsWith('region:')).at(-1).slice(7)), b=${BTN}.getBoundingClientRect();
  return {n:r&&r.length, holds:!!r&&r.some(([x,y,w,h])=>x<=b.left&&y<=b.top&&x+w>=b.right&&y+h>=b.bottom)}`);
check(region.n && region.holds, "the click region holds the button", region);
for (const m of ["bar", "hover", "calm"])
  check(await ev(`document.body.classList.add('${m}'); const h=${BAR}.getBoundingClientRect().height; document.body.classList.remove('${m}'); return h===0`), `hidden in ${m}`);

check(await ev(`const b=${BTN}.getBoundingClientRect(), x=b.left+b.width/2, y=b.top+b.height/2; document.body.classList.add('hover'); sendRegion(true);
  const r=JSON.parse(__native.filter(m=>m.startsWith('region:')).at(-1).slice(7)); document.body.classList.remove('hover');
  return !(r||[]).some(([l,t,w,h])=>x>=l&&x<=l+w&&y>=t&&y<=t+h)`), "in hover no click region covers its place");

// 5. the button: a real click only; a running task is asked about first
await reload({ name: "button", key: "made-up" }); await waitFor(shown);
await ev(`${BTN}.click(); return 1`); await sleep(200);
check(await ev("return __restarts.length") === 0, "a scripted click posts nothing");
await ev("__answers.push([{busy:true},409],[{ok:true,restart:true},200]); return 1");
await click();
check(await ev(`return JSON.stringify(__restarts)==='[{}]'&&${BTN}.textContent==='Stop the task and restart'&&!${BTN}.disabled`), "a running task: the button asks", await ev(`return [__restarts,${BTN}.textContent]`));
await ev("info.restart_failed=true; showInfo(); return 1");
check(await ev(`return ${BTN}.textContent`) === "Stop the task and restart", "an older failed restart does not wipe the question");
await click();
check(await ev(`return JSON.stringify(__restarts[1])==='{"confirm":true}'&&${BTN}.disabled&&${BAR}.textContent.includes('Restarting Nixi…')`), "the second click confirms and restarts", await ev(`return [__restarts,${BAR}.textContent]`));
await click();
check(await ev("return __restarts.length") === 2, "a third click posts nothing");

// 6. pending, failed, and a restart that did not replace the server
await reload({ name: "pending", key: "made-up" }); await waitFor(shown);
await ev("__answers.push([{pending:true},409]); return 1"); await click();
check(await ev(`const s=${BAR}.textContent; return s.includes('Restarting Nixi…')&&!s.includes('${FAILED}')`), "already being tried: no failure text");
await reload({ name: "failed", key: "made-up" }); await waitFor(shown);
await ev("__answers.push([{ok:true,restart:false},200]); return 1"); await click();
check(await ev(`return ${BAR}.textContent.includes('${FAILED}')&&!${BTN}.disabled&&${BTN}.textContent==='Restart Nixi'`), "a failed restart gives the terminal command and the button works again", await ev(`return ${BAR}.textContent`));
await reload({ name: "still-here", key: "made-up", state: { restart_failed: true } });
check(await waitFor(`${BAR}&&${BAR}.textContent.includes('${FAILED}')`), "a new page says the restart did not work");

// 7. an old token's 403 is not a locked key
await reload({ name: "old-token", stale: true, state: { click_locked: false } });
check(!await ev(`return !!${BAR}`), "a refused token shows no notice");

// 8. the event alone
await reload({ name: "event", key: "made-up", state: { click_locked: false } });
check(!await ev(`return !!${BAR}`), "no notice without a signal");
await ev("chip.textContent=''; onEvent({t:'click_locked'}); return 1");
check(await ev(`return ${shown}&&!chip.textContent.includes('Clicks are off')`), "the event shows the notice, without the refused line");

console.log(fails.length ? `${fails.length} failed` : "all ok");
process.exit(fails.length ? 1 : 0);
