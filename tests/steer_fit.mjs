// Pins the page side of steering (#196): words typed or said while he works join the running Nixi turn, answers are
// matched by id in either order, input stays with the turn it was entered in, stops are never steered.
//   node tests/steer_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
// Nothing reaches an agent: fetch is stubbed for /api/ask (a stream the test feeds), /api/quick, /api/steer, /api/stop.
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
await send("Page.navigate", { url }); await sleep(4000);

const fails = [];
const check = (ok, what, got) => { if (!ok) { fails.push(what); console.log(`CUT  ${what}${got === undefined ? "" : "  → " + JSON.stringify(got)}`); } };
const eq = (got, want, what) => check(JSON.stringify(got) === JSON.stringify(want), what, got);

await ev(`
  window.__req=[]; window.__ticks=[]; sfx=n=>{}; enqueue=()=>{}; say=()=>{}; poke=()=>{};
  tick=(t,bad)=>{ __ticks.push((bad?'BAD ':'')+t); };
  window.__turns=[]; window.__steerFn=null; window.__quickHold=null; window.__n=0;
  const f0=window.fetch.bind(window), enc=new TextEncoder();
  window.fetch=async(u,o)=>{ const s=String(u), body=o&&o.body?JSON.parse(o.body):{};
    const ep=(s.match(/\\/api\\/[a-z-]+/)||[''])[0];
    if(o?.method==='POST' && ep!=='/api/request-timing') __req.push({ep,body});
    if(ep==='/api/ask'){ let c; const st=new ReadableStream({start(x){c=x;}}); __turns.push(c);
      return new Response(st,{headers:{'X-Nixi-Route':'agent'}}); }
    if(ep==='/api/quick'){ const h=window.__quickHold; window.__quickHold=null; if(h) await h;   // like app/quick.py's music matcher, which claims a bare "stop" as pause
      return new Response(/^\\s*stop[\\s.!]*$/i.test(body.text||'')?'{"handled":true,"say":"Paused."}':'{}'); }
    if(ep==='/api/steer'){ const r=await (window.__steerFn?window.__steerFn(body):{status:200,json:{sent:true,id:'s'+(++__n)}});
      return new Response(JSON.stringify(r.json),{status:r.status}); }
    if(ep==='/api/stop') return new Response('{"ok":true}');
    const r=await f0(u,o); if(ep!=='/api/state') return r;
    return new Response(JSON.stringify({...(await r.json()),...window.__st})); };   // the fixture's mode survives refresh()
  window.__st={}; window.cfg=o=>{ Object.assign(__st,o); Object.assign(info,o); };
  window.push=o=>__turns[__turns.length-1].enqueue(enc.encode('data: '+JSON.stringify(o)+'\\n\\n'));
  window.until=async(f,ms=4000)=>{ const end=Date.now()+ms; while(!f()){ if(Date.now()>end) throw new Error('timeout: '+f+' '+JSON.stringify({busy,st:info.steering,br:info.bridge,cam:info.camera,tt:turnTiming&&turnTiming.id,req:__req.map(r=>r.ep),ticks:__ticks})); await new Promise(r=>setTimeout(r,20)); } };
  window.startTurn=async(words='do a long task')=>{ const n=__turns.length; window.__tp=send(words); await until(()=>__turns.length>n&&busy); };
  window.endTurn=async()=>{ push({t:'result',text:'ok'}); __turns[__turns.length-1].close(); await window.__tp; };
  window.settle=()=>new Promise(r=>setTimeout(r,60));
  window.eps=(e)=>__req.filter(r=>r.ep===e);
  window.reset=async()=>{ if(busy&&__turns.length){ try{ await endTurn(); }catch(e){} }
    __req.length=0; __ticks.length=0; __steerFn=null; __quickHold=null; atts=[];
    cfg({hover:false, camera:false, bridge:true, steering:true}); };
  return 1;`);

const GOT = "Got it — adding that.", ADDED = "✓ added", NO = "BAD Couldn't pass that on — say it again when I'm done.",
  UNSURE = "I'm not sure that reached me in time — say it again if I missed it.", BUSY = "one sec — I'm still on the last thing";

// (a) steering learned from the stream, not the state poll; typed words go to /api/steer with the turn's id
{
  const r = await ev(`await reset(); cfg({steering:false}); await startTurn(); push({t:'steering',on:true}); await until(()=>info.steering);
    const rid=turnTiming.id; __req.length=0; __ticks.length=0; await send("use Firefox instead");
    return {steer:eps('/api/steer').map(x=>x.body), ridOk:eps('/api/steer')[0]?.body.request_id===rid, you:document.querySelector('#you').textContent,
      asks:eps('/api/ask').length, ticks:__ticks};`);
  eq(r, { steer: [{ text: "use Firefox instead", request_id: r.steer?.[0]?.request_id }], ridOk: true, you: "use Firefox instead", asks: 0, ticks: [GOT] },
    "(a) typed words are steered into the running turn, shown, and acknowledged");
  // (b) answered after the response
  const b = await ev(`__ticks.length=0; push({t:'steered',id:'s'+__n,ok:true}); await settle(); return __ticks;`);
  eq(b, [ADDED], "(b) a steered ok after the response gives ✓ added");
  const b3 = await ev(`__ticks.length=0; await send("and make it big"); push({t:'steered',id:'s'+__n,ok:false}); await settle(); return __ticks;`);
  eq(b3, [GOT, NO], "(b) a not-ok answer gives the refusal");
}
// (b) answered before the response: ✓ added, never "Got it"
{
  const r = await ev(`await reset(); await startTurn(); __ticks.length=0;
    window.__steerFn=b=>new Promise(r=>{ window.__rel=r; });
    const p=send("the other window"); await until(()=>window.__rel);
    push({t:'steered',id:'x1',ok:true}); await settle(); __rel({status:200,json:{sent:true,id:'x1'}}); await p; await settle();
    return __ticks;`);
  eq(r, [ADDED], "(b) a steered ok before the response gives ✓ added and no Got it");
}
// (c) a 409 is refused and not queued
{
  const r = await ev(`await reset(); await startTurn(); __ticks.length=0; window.__steerFn=()=>({status:409,json:{sent:false,error:'no turn'}});
    await send("use Firefox"); const t1=[...__ticks]; const n=__req.length; await endTurn(); await settle();
    return {t1, after:__req.slice(n).filter(x=>x.ep==='/api/ask'||x.ep==='/api/steer').length};`);
  eq(r, { t1: [NO], after: 0 }, "(c) a refused steer says so and nothing is sent after the turn");
}
// (d) unanswered at turn end, and a response after the turn ended
{
  const r = await ev(`await reset(); await startTurn(); await send("use Firefox"); __ticks.length=0; await endTurn(); await settle(); return __ticks;`);
  check(r.includes(UNSURE), "(d) a turn ending with an unanswered steer says not sure", r);
  const r2 = await ev(`await reset(); await startTurn(); window.__rel=null; window.__steerFn=b=>new Promise(r=>{ window.__rel=r; });
    const p=send("use Firefox"); await until(()=>window.__rel); await endTurn(); __ticks.length=0;
    __rel({status:200,json:{sent:true,id:'late'}}); await p; return __ticks;`);
  eq(r2, [UNSURE], "(d) a response arriving after its turn ended says not sure");
}
// (e) the turn ends during the /api/quick wait: never a new ask, nothing to a new turn, also with steering switched off
for (const [name, mid] of [["ends", ""], ["new turn", "await startTurn('another task');"], ["steering off", "cfg({steering:false});"]]) {
  const r = await ev(`await reset(); await startTurn(); let rel; window.__quickHold=new Promise(r=>{ rel=r; });
    const p=send("no, the other window"); await until(()=>eps('/api/quick').length>=2);
    await endTurn(); ${mid} const n=__req.length; __ticks.length=0; rel(); await Promise.race([p, new Promise(r=>setTimeout(r,1500))]); await settle();   // a wrong new ask would never end
    return {asks:__req.slice(n).filter(x=>x.ep==='/api/ask').length, steers:__req.slice(n).filter(x=>x.ep==='/api/steer').length, ticks:__ticks};`);
  eq(r, { asks: 0, steers: 0, ticks: [NO] }, `(e) turn ${name} during the quick wait: a refusal, no ask, no steer`);
}
// (f) bare stop phrases stop the turn and are never steered; a longer sentence is steered
for (const said of ["stop", "Stop.", "cancel", "never mind", "nevermind", "forget it!", "  STOP  "]) {
  const r = await ev(`await reset(); await startTurn(); __req.length=0; await send(${JSON.stringify(said)});
    return {stop:eps('/api/stop').length, steer:eps('/api/steer').length};`);
  eq(r, { stop: 1, steer: 0 }, `(f) typed "${said}" stops and is not steered`);
}
{
  const r = await ev(`await reset(); await startTurn(); __req.length=0; await send("stop using Chrome");
    return {stop:eps('/api/stop').length, steer:eps('/api/steer').map(x=>x.body.text)};`);
  eq(r, { stop: 0, steer: ["stop using Chrome"] }, "(f) “stop using Chrome” is steered");
}
// (g) spoken: one-word "stop" through the wake handler stops; a two-word correction is steered
{
  const r = await ev(`await reset(); await startTurn(); __req.length=0; onEvent({t:'wake',text:'stop'}); await settle();
    return {stop:eps('/api/stop').length, steer:eps('/api/steer').length};`);
  eq(r, { stop: 1, steer: 0 }, "(g) spoken “stop” while busy stops");
  const r2 = await ev(`await reset(); await startTurn(); __req.length=0; onEvent({t:'wake',text:'use Firefox'}); await until(()=>eps('/api/steer').length);
    return {stop:eps('/api/stop').length, steer:eps('/api/steer').map(x=>x.body.text)};`);
  eq(r2, { stop: 0, steer: ["use Firefox"] }, "(g) a spoken two-word correction is steered");
}
// (h) nothing with a picture, the camera, a stage or an action is steered
for (const [name, js] of [["an attachment", `atts=[{kind:'clipboard',path:'/c.png',label:'clipboard'}]; await send("use this");`],
                          ["opts.attach", `await send("use this",{attach:[{kind:'window'}]});`],
                          ["the camera", `cfg({camera:true}); await send("look at me");`],
                          ["a stage", `await send("run it",{stage:{kind:'commands'}});`],
                          ["an action", `await send("run it",{action:'demo'});`]]) {
  const r = await ev(`await reset(); await startTurn(); __req.length=0; ${js} await settle(); return eps('/api/steer').length;`);
  eq(r, 0, `(h) ${name} is never steered`);
}
// (i) outside Nixi mode, or without steering: the quick lookup, today's busy tick, no steer, no new ask
for (const [name, js] of [["bridge off", "cfg({bridge:false});"], ["steering off", "cfg({steering:false});"]]) {
  const r = await ev(`await reset(); ${js} await startTurn(); __req.length=0; __ticks.length=0; await send("use Firefox");
    return {quick:eps('/api/quick').length, steer:eps('/api/steer').length, ask:eps('/api/ask').length, ticks:__ticks};`);
  eq(r, { quick: 1, steer: 0, ask: 0, ticks: [BUSY] }, `(i) ${name}: today's busy reply`);
}
await ev(`await reset(); return 1;`);

console.log(fails.length ? `${fails.length} CUT` : "steer fit: all ok");
process.exit(fails.length ? 1 : 0);
