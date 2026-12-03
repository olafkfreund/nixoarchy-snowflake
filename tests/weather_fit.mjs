// The weather marks (#157): the layer follows the camera, no rain touches his face, reduced motion holds still, wind drifts the cloud
// across and wraps once, heavy rain shows three clouds, and a change of sky cross-fades.
//   node tests/weather_fit.mjs <cdp-port> <page-url>
// Headless Chromium with --disable-gpu only (never a desktop browser: #138). The marks' own test clock (WXT) is stepped, so nothing depends on timing.
// Exit 0 = all good.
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
async function waitForPage(previous=0){
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    if (await ev(`return performance.timeOrigin!==${previous} && typeof post==='function' && typeof WXT!=='undefined'`)) return;
    await sleep(100);
  }
  throw new Error('Nixi did not load before the weather checks');
}
const fails = [];
const check = (name, ok, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? "  " + detail : ""}`); if (!ok) fails.push(name); };

// hold one sky/state and wait until his looks have switched (3 s on, 8 s off); fidgets held off as in accessories_fit.mjs
const INIT = `const keepAwake=()=>{ info.idle_mode='off'; nextFidAt=idleSwapAt=1e15; };
  keepAwake(); setIdle('full'); setInterval(keepAwake,50); window.__hold=null;
  window.wxSleep=ms=>new Promise(r=>setTimeout(r,ms)); window.raf2=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  window.wxSet=async(o,wait=true)=>{ clearInterval(window.__hold);
    const cal=o.cal||null;
    const hold=()=>{ for(const k of Object.keys(SIT)) if(typeof SIT[k]==='boolean') SIT[k]=false;   // (SIT.day is a boolean too: set it after)
      Object.assign(SIT,{day:o.day!==false,weather:o.kind||null,heavy:!!o.heavy,windy:!!o.windy,lean:o.lean||0,party:!!o.party,cold:o.cold||0,meeting:!!o.meeting});
      Object.assign(info,{look_weather:true,look_party:true,look_meeting:true,reactions:false}); lowFx=!!o.lowFx;
      if(AMB.cal!==cal){ AMB={sys:[],cal,weather:null}; renderCue(); } };
    hold(); window.__hold=setInterval(hold,50); if(!wait) return 1;
    const want={rain:0,snow:0,clear:0,partly:0,cloudy:0,windy:!!o.windy,party:!!o.party,meeting:!!o.meeting,night:0,cold2:(o.cold||0)>=2}; if(o.kind) want[o.kind]=true;
    for(let i=0;i<400;i++){ if(Object.keys(want).every(k=>sitOn[k]===!!want[k])){ await wxSleep(1200); return 1; } await wxSleep(50); }
    throw new Error('looks did not settle '+JSON.stringify(sitOn)); };
  // every streak end of the rain, in #guy units: [violations of the face box (x -56..56, y > -48), lowest y, streaks seen]
  window.wxFace=async(n,dt)=>{ const guy=document.getElementById('guy'), bad=[]; let lowest=-1e9, seen=0;
    for(let i=0;i<n;i++){ WXT=i*dt; await raf2(); const M=guy.getScreenCTM().inverse();
      for(const d of WX.rain.drops){ if(d.getAttribute('display')==='none') continue; seen++; const m=M.multiply(d.getScreenCTM()), L=d.getTotalLength();
        for(const s of [0,L]){ const p=d.getPointAtLength(s), q=new DOMPoint(p.x,p.y).matrixTransform(m); lowest=Math.max(lowest,q.y);
          if(q.x>-56&&q.x<56&&q.y>-48) bad.push([i,+q.x.toFixed(1),+q.y.toFixed(1)]); } } }
    WXT=null; return {bad:bad.slice(0,4),nbad:bad.length,seen,lowest}; };
  window.wxSnap=()=>JSON.stringify([...document.getElementById('wx').querySelectorAll('*')].map(e=>[...e.attributes].map(a=>a.name+'='+a.value)));
  window.cloudX=g=>g.transform.baseVal[0].matrix.e;
  return 1`;
async function reloadPage(){
  const previous = await ev("return performance.timeOrigin");
  await send("Page.reload");
  await waitForPage(previous);
  await ev(INIT);
}
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await waitForPage();
await ev(INIT);

// the layer sits right after the camera group, in front of it
check("#wx follows #cam", await ev("const w=document.getElementById('wx'); return w.previousElementSibling?.id==='cam' && w.parentNode.id==='guy'"));

// wxAlpha: a streak fades in, peaks at .85 and fades out
check("wxAlpha shape", await ev("return wxAlpha(0)===0 && Math.abs(wxAlpha(.5)-.85)<1e-9 && Math.abs(wxAlpha(1))<1e-9 && Math.abs(wxAlpha(.25)-wxAlpha(.75))<1e-9 && [...Array(21)].every((_,i)=>wxAlpha(i/20)<=.85+1e-9&&wxAlpha(i/20)>=-1e-9)"));

// no streak enters the face box, in the head slot and in the hat slot; head-slot streaks stop at y -60
for (const [name, o] of [["head, calm", {}], ["head, heavy", { heavy: true }], ["head, windy lean -1", { windy: true, lean: -1 }], ["head, windy lean +1", { windy: true, lean: 1 }],
  ["hat, calm", { party: true }], ["hat, heavy windy lean +1", { party: true, heavy: true, windy: true, lean: 1 }], ["hat, cold 2", { cold: 2 }]]) {
  await ev(`await wxSet(${JSON.stringify({ kind: "rain", ...o })}); return 1`);
  const r = await ev("return await wxFace(20,.7)");
  const hat = /^hat/.test(name);
  check(`rain off his face: ${name}`, r.seen > 0 && r.nbad === 0 && (hat || r.lowest <= -60 + .5), `streaks ${r.seen}, in face box ${r.nbad} ${JSON.stringify(r.bad)}, lowest y ${r.lowest.toFixed(1)}`);
  // the hat slot: the cloud sits to his left (wind drifts it across, so calm only)
  if (hat && !o.windy) { const xs = await ev("const a=[]; for(const t of [0,6.25,12.5,18.75]){ WXT=t; await raf2(); a.push(cloudX(WX.rain.g)); } WXT=null; return a"); check(`cloud centre x < -40: ${name}`, xs.every(x => x < -40), xs.map(x => x.toFixed(1)).join(",")); }
}

// windy drift: the main cloud's x is monotonic over one 14 s pass, except one wrap
for (const lean of [-1, 1]) {
  await ev(`await wxSet({kind:'rain',windy:true,lean:${lean}}); return 1`);
  const xs = await ev("const a=[]; for(let t=0;t<=14;t+=.5){ WXT=t; await raf2(); a.push(cloudX(WX.rain.g)); } WXT=null; return a");
  const sign = lean < 0 ? 1 : -1, wraps = xs.slice(1).filter((x, i) => (x - xs[i]) * sign < 0).length;
  check(`windy drift lean ${lean}`, wraps <= 1 && xs.length === 29 && Math.abs(xs[27] - xs[0]) > 100, `${wraps} wrap, x ${xs[0].toFixed(0)} → ${xs[27].toFixed(0)}`);
}

// heavy rain: the main cloud and two extra ones; one only under lowFx
await ev("await wxSet({kind:'rain',heavy:true}); WXT=2; await raf2(); return 1");
const clouds = () => ev("return [WX.rain.g,...WX.ex].filter(g=>g.getAttribute('display')!=='none'&&+g.getAttribute('opacity')>.5).length");
check("heavy rain: 3 clouds", (await clouds()) === 3);
await ev("await wxSet({kind:'rain',heavy:true,lowFx:true},false); await wxSleep(1500); WXT=2; await raf2(); return 1");
check("heavy rain under lowFx: 1 cloud", (await clouds()) === 1);

// cross-fades: the old mark is gone (display none) within a second of the change taking effect, the new one is fully in
const fade = (from, to, flip, oldG, newG) => ev(`await wxSet(${JSON.stringify(from)}); await wxSet(${JSON.stringify(to)},false);
  ${flip}; const t1=performance.now(); let ok=false; while(performance.now()-t1<3000){ if(${oldG}.getAttribute('display')==='none'&&+${newG}.getAttribute('opacity')>.9){ ok=true; break; } await wxSleep(20); }
  return [ok, Math.round(performance.now()-t1)]`);
for (const [name, args] of [["rain → snow", [{ kind: "rain" }, { kind: "snow" }, "while(!sitOn.snow) await wxSleep(20)", "WX.rain.g", "WX.snow.g"]],
  ["day → night", [{ kind: "clear" }, { kind: "clear", day: false }, "await wxSleep(0)", "WX.sun.g", "WX.moon.g"]]]) {
  const [ok, ms] = await fade(...args);
  check(`cross-fade ${name}`, ok && ms <= 1000, `${ms} ms`);
}

// #153: the Skull's halo, meeting tie, rain and calendar badge share the viewport.
const cal = { time: "14:00", title: "Fixture meeting" };
const meetingRain = { kind: "rain", meeting: true, cal };
const skull = "applyLook({...LOOK,character:'skull',skin:'halo'});";
const cueTr = () => ev("return $('#cue').getAttribute('transform')");
const overlaySamples = times => ev(`
  const box=(el,stroke)=>{ const r=el.getBoundingClientRect(), m=el.getScreenCTM();
    if(!r.width||!r.height) return null;
    const pad=stroke/2*Math.max(Math.hypot(m.a,m.c),Math.hypot(m.b,m.d));
    return [r.left-pad,r.top-pad,r.right+pad,r.bottom+pad]; };
  const fits=r=>r&&r[0]>=0&&r[1]>=0&&r[2]<=innerWidth&&r[3]<=innerHeight;
  const rain=WX.rain, shapes=[...rain.g.children].filter(el=>!rain.drops.includes(el)), bad=[];
  for(const t of ${JSON.stringify(times)}){
    WXT=t; await raf2();
    const shapesBounds=shapes.map(el=>box(el,Number(el.getAttribute('stroke-width'))));
    const cloud=shapesBounds.every(Boolean)?[
      Math.min(...shapesBounds.map(r=>r[0])),Math.min(...shapesBounds.map(r=>r[1])),
      Math.max(...shapesBounds.map(r=>r[2])),Math.max(...shapesBounds.map(r=>r[3]))]:null;
    const drops=rain.drops.filter(el=>el.getAttribute('display')!=='none'&&+el.getAttribute('opacity')>.002).map(el=>box(el,2.8));
    const halo=box(SKIN_PARTS.halo,4), badge=box($('#cueD'),1), tie=box(SIT_P.tie,2.5);
    const separated=cloud&&halo&&badge&&cloud[2]<halo[0]&&halo[2]<badge[0];
    if(![cloud,halo,badge,tie].every(fits)||+SIT_P.tie.getAttribute('opacity')<.9||
       !drops.length||!drops.every(r=>fits(r)&&cloud&&r[1]>=cloud[3])||!separated)
      bad.push({t,cloud,halo,badge,tie,drops}); }
  WXT=null; return bad.slice(0,2);`);
await ev(`${skull} await wxSet(${JSON.stringify(meetingRain)}); return 1`);
const settled = await overlaySamples([0]);
check("Skull meeting overlays fit at rest", !settled.length, JSON.stringify(settled));
check("calendar badge moves to the upper right", (await cueTr()) === "translate(62 -110)");
const [x, y] = await ev("const r=$('#cueD').getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]");
for (const type of ["mousePressed", "mouseReleased"]) {
  await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
}
check("calendar badge opens the event chip", await ev(`return chip.classList.contains('on')&&chip.textContent===${JSON.stringify(`📅 ${cal.time} ${cal.title}`)}`));

const heavyMeeting = { ...meetingRain, heavy: true, windy: true, lean: -1 };
await ev(`await wxSet(${JSON.stringify(heavyMeeting)}); WXT=6.25; await raf2(); return 1`);
check("heavy Skull rain with a calendar badge uses one dark cloud", (await clouds()) === 1 &&
  await ev("return wxOn&&!lowFx&&WX.rain.fills[0].getAttribute('fill')==='url(#wxCgH)'"));
const moving = await overlaySamples([0, 3.125, 6.25, 9.375, 12.5, 15.625, 18.75, 21.875]);
check("Skull meeting overlays fit through wind and sway", !moving.length, JSON.stringify(moving));
const face = await ev("return await wxFace(20,1.25)");
check("Skull rain stays off his face", face.seen > 0 && face.nbad === 0, JSON.stringify(face));

await ev(`await wxSet(${JSON.stringify({ ...heavyMeeting, cal: null })},false); await wxSleep(1200); return 1`);
check("heavy Skull rain without a badge still uses one cloud", (await clouds()) === 1 &&
  await ev("return !wxOn&&!lowFx&&$('#cue').getAttribute('display')==='none'"));
await ev(`await wxSet(${JSON.stringify(heavyMeeting)},false); await raf2(); applyLook({...LOOK,skin:'none'}); await raf2(); return 1`);
check("removing the Skull's halo restores the calendar badge", (await cueTr()) === "translate(8 -110)");
await ev(`${skull} await raf2(); return 1`);
check("putting the halo back moves the calendar badge again", (await cueTr()) === "translate(62 -110)");
await ev(`await wxSet(${JSON.stringify({ ...meetingRain, kind: "clear" })}); return 1`);
check("the calendar badge remains clear of the halo on a clear day", (await cueTr()) === "translate(62 -110)");
await ev("applyLook({...LOOK,skin:'none'}); await raf2(); return 1");
check("removing the halo restores the usual calendar placement", (await cueTr()) === "translate(8 -110)");

// reduced motion: every attribute in #wx is the same across two frames 200 ms apart, with 3 particles
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await reloadPage();
check("reduced motion is on", await ev("return REDUCED.matches"));
for (const [name, o] of [["rain", { kind: "rain" }], ["heavy rain", { kind: "rain", heavy: true }], ["snow", { kind: "snow" }], ["clear night", { kind: "clear", day: false }],
  ["partly", { kind: "partly" }], ["cloudy", { kind: "cloudy" }], ["windy clear", { kind: "clear", windy: true, lean: 1 }], ["rain, party hat", { kind: "rain", party: true }]]) {
  await ev(`await wxSet(${JSON.stringify(o)}); return 1`);
  const a = await ev("return wxSnap()"); await sleep(200); const b = await ev("return wxSnap()");
  const n = o.kind === "rain" ? await ev("return WX.rain.drops.filter(d=>d.getAttribute('display')!=='none').length") : o.kind === "snow" ? await ev("return WX.snow.flakes.filter(d=>d.getAttribute('display')!=='none').length") : 3;
  check(`reduced motion holds still: ${name}`, a === b && n === 3, `${a.length} chars, ${n} particles`);
}
await ev(`${skull} await wxSet(${JSON.stringify(meetingRain)}); return 1`);
const stillSkull = () => ev(`await raf2(); return {wx:wxSnap(),cue:$('#cue').getAttribute('transform'),
  drops:WX.rain.drops.filter(d=>d.getAttribute('display')!=='none'&&+d.getAttribute('opacity')>.002).length}`);
const stillA = await stillSkull(); await sleep(200); const stillB = await stillSkull();
check("reduced motion holds compact Skull rain and badge still", stillA.wx === stillB.wx &&
  stillA.cue === "translate(62 -110)" && stillA.cue === stillB.cue && stillA.drops === 3 && stillB.drops === 3);

// Real cue placement, with the face, current calendar target and headwear reserved.
for(const [character,zoom,background,kind] of [['skull',1.25,'#f5f5f5','rain'],['robot',.6,'#191c25','snow'],['snowflake',1,'#191c25','partly']]){
  await send("Emulation.setDeviceMetricsOverride", { width: Math.ceil(340*zoom), height: Math.ceil(460*zoom), deviceScaleFactor: 1, mobile: false });
  const placement=await ev(`applyLook({...LOOK,character:'${character}',skin:'halo'}); document.documentElement.style.zoom=${zoom};
    document.body.style.background='${background}'; await wxSet({kind:'${kind}',heavy:true,meeting:true,cal:{time:'12:00',title:'Fixture calendar'}});
    await raf2();
    const box=e=>e.getBoundingClientRect(), overlap=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
    const mark=$('#cueD'), cue=box(mark), art=WX.${kind}.g, wx=box(art), halo=box(SKIN_PARTS.halo);
    const hit=document.elementFromPoint(cue.x+cue.width/2,cue.y+cue.height/2);
    const tie=box(SIT_P.tie), jaw=$('#body .tJaw');
    return [art.getAttribute('display')!=='none'&&+art.getAttribute('opacity')>.9&&wx.left>=0&&wx.right<=innerWidth&&wx.top>=0&&wx.bottom<=innerHeight, !overlap(wx,box($('#face'))),
      !overlap(wx,cue), !overlap(wx,halo), !overlap(halo,cue), hit===mark,
      !jaw||+SIT_P.tie.getAttribute('opacity')>.9&&tie.top>box(jaw).bottom&&tie.top-box($('#body .ball')).bottom<6];`);
  check(`${character} at ${zoom}: weather leaves face, halo and calendar clear, calendar is clickable, tie clears Skull jaw`, placement.every(Boolean), JSON.stringify(placement));
}
await send("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
await ev(`applyLook({...LOOK,character:'snowflake',skin:'none'}); document.documentElement.style.zoom=''; AMB.cal=null; renderCue(); return 1`);

// wind and shiver (#157 slice 2): under reduced motion nothing leans, shivers or shifts; with motion the wind spring moves towards +1
const bodyX = () => ev("return parseFloat(document.getElementById('body').getAttribute('transform').match(/translate\\(([-\\d.]+)/)[1])");
await ev(`await wxSet({cold:1,windy:true,lean:1}); return 1`); await sleep(1500);
check("reduced motion: wind spring stays 0", (await ev("return [G.wind.x,G.wind.v]")).every(v => v === 0));
const bx = []; for (let i = 0; i < 8; i++) { bx.push(await bodyX()); await sleep(100); }
check("reduced motion: #body translate x stays 0.00", bx.every(v => v === 0), bx.join());
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
await reloadPage();
check("reduced motion is off", !(await ev("return REDUCED.matches")));
await ev(`await wxSet({cold:1,windy:true,lean:1},false); return 1`); await sleep(2500);
const wx = await ev("return G.wind.x");
check("wind spring moves towards 1", wx > .5 && wx <= 1.05, wx.toFixed(2));

await ev("clearInterval(__hold); WXT=null; lowFx=false; return 1");
await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall good");
process.exit(fails.length ? 1 : 0);
