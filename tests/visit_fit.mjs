// A visit from another machine's Nixi (#291): two characters, one speaker at a time, and nothing left after it ends.
//   node tests/visit_fit.mjs <cdp-port> <page-url> <native|page>
// native: the server plays the voice and tells the page when; page: the page plays it itself. Headless Chromium without a GPU only.
const [port, url, how] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(), errors = [];
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || "?");
  if (m.method === "Runtime.consoleAPICalled" && /event error/.test(JSON.stringify(m.params.args))) errors.push(JSON.stringify(m.params.args)); });
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await cdp("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(js.slice(0, 120) + "\n" + (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text)); return r.result?.result?.value; };
const until = async (js, ms = 6000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(25); } return false; };
const view = (w, h = 460) => cdp("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok || extra === "" ? "" : "  " + JSON.stringify(extra)}`); if (!ok) fails.push(name); };
await cdp("Page.enable"); await cdp("Runtime.enable"); await view(1140);
await cdp("Page.navigate", { url }); await sleep(3000);
await ev(`window.log=[]; const real=window.fetch.bind(window), vq=[]; let run=false;
  const wav=n=>{ const b=new ArrayBuffer(44+n*2), v=new DataView(b), s=(o,t)=>[...t].forEach((c,i)=>v.setUint8(o+i,c.charCodeAt(0)));
    s(0,'RIFF'); v.setUint32(4,36+n*2,true); s(8,'WAVEfmt '); v.setUint32(16,16,true); v.setUint16(20,1,true); v.setUint16(22,1,true); v.setUint32(24,8000,true); v.setUint32(28,16000,true); v.setUint16(32,2,true); v.setUint16(34,16,true); s(36,'data'); v.setUint32(40,n*2,true);
    for(let i=0;i<n;i++) v.setInt16(44+i*2,Math.sin(i*.35)*9000,true); return b; };
  const secs=t=>.25+t.length*.012;
  const go=async()=>{ if(run) return; run=true; while(vq.length){ const x=vq.shift(); if(x.epoch<sayEpoch) continue; const d=secs(x.text); onEvent({t:'spk',id:x.id,at:30,dur:d,step:40,level:Array(Math.ceil(d*25)).fill(80)});
    for(let i=0;i<d*1000+60&&x.epoch>=sayEpoch;i+=20) await new Promise(r=>setTimeout(r,20)); } run=false; onEvent({t:'spk_done'}); };
  window.fetch=async(u,o)=>{ const p=new URL(u,location.href).pathname; let b={}; try{ b=JSON.parse(o.body); }catch(e){} const J=(o,s=200)=>new Response(JSON.stringify(o),{status:s});
    if(p==='/api/say'){ log.push({say:b.text,visit:b.visit}); if(window.holdSpeech) window.heldSpeech=b;
      else if(window.noVoice) setTimeout(()=>onEvent({t:'spk_skip',id:b.id}),20); else { vq.push(b); setTimeout(go,30); } return J({ok:true}); }
    if(p==='/api/tts'){ log.push({say:b.text,visit:b.visit}); return window.noVoice?new Response(null,{status:204}):new Response(wav(Math.round(secs(b.text)*8000)),{status:200,headers:{'X-Nixi-Engine':'kokoro'}}); }
    if(p==='/api/say/stop'){ log.push({stop:b.epoch}); window.heldSpeech=null; vq.length=0; return J({ok:true}); }
    if(p==='/api/visit/end'){ log.push({end:b.id}); return J({ok:true}); }
    if(p==='/api/word'){ return J({}); }
    if(p==='/api/quick'&&/razer/.test(b.text)){ window.rid=b.request_id; if(window.quickWait) await quickWait; return J({handled:true,visit:{id:b.request_id,machine:'razer',name:'Razer',q:'load',call:'Razer?'}}); }
    if(p==='/api/quick') return J({handled:true,say:'Something else.'});
    if(/\\/api\\/(ask|stop|stage)/.test(p)){ log.push({other:p,b}); return J({ok:true}); }
    return real(u,o); };
  setInterval(()=>{ nextFidAt=1e15; info.voice_native=${how === "native"}&&!window.voiceFlipped; info.tts='kokoro'; info.visit_scene=window.sceneOff?false:true; },10); if(window.setIdle) setIdle('full'); muted=false; ac().resume(); return 1`);
await sleep(60);
const LOOK = { character: "skull", body: "#8a1f2b", pupL: "#ff8a4c", pupR: "#ff8a4c", whiteL: "#ffe9d6", whiteR: "#ffe9d6", skin: "none" };
const TEXT = "37 percent processor use, and 13 of 47 gigabytes of memory are free.";
const CARD = { v: 1, kind: "gauges", title: "Razer", source: "Read at 14:05", hosts: [{ name: "razer", state: "up", badges: [], lists: [], meters: [{ label: "CPU", pct: 37 }, { label: "Memory", pct: 72 }] }] };
const ANSWER = { case: "answer", look: LOOK, lines: [{ who: "guest", text: TEXT }], card: CARD };
const told = (e, vid = "window.rid") => `onEvent({t:'visit',id:${vid},machine:'razer',name:'Razer',q:'load',...${JSON.stringify(e)}});`;
const reset = async (first = false) => { await ev(`visitEnd(); visitDead.clear(); shush(); karaDrop(); himSet(''); stageHide(false); log.length=0; window.quickWait=null; window.noVoice=false; window.sceneOff=false; muted=false; hiddenNow=false; SIT.meeting=false;
  document.body.classList.remove('bar','calm'); ${first ? "localStorage.removeItem('nixi.visit.razer')" : "localStorage.setItem('nixi.visit.razer',visitDay())"}; return 1`); await sleep(230); };
const ask = async (first, e = ANSWER) => { await reset(first); await ev("send('ask razer what the load is'); return 1"); await until("visit"); if (e) await ev(told(e) + "return 1"); };
const state = () => ev(`return {visit:!!visit,raf:visitRaf,stg:stgState==='closed'?null:stg.kind,cap:himEl.textContent,win:!!document.querySelector('.vz'),said:log.filter(x=>x.say).map(x=>[x.say,!!x.visit]),ends:log.filter(x=>x.end).length,other:log.filter(x=>x.other).map(x=>x.other+' '+(x.b.act||'')),playing}`);

// A returning machine opens a visit without a quick response.
await reset(); await ev("onEvent({t:'visit_call',id:'back',machine:'razer',name:'Razer',q:'ok',call:'Razer is back.'}); return 1");
check(await ev("return visit?.id==='back'"), "the return visit opens");
await reset(); await ev(`stageShow({t:'stage',...${JSON.stringify(CARD)},title:'Mine',own:true}); onEvent({t:'visit_call',id:'aside',machine:'razer',name:'Razer',q:'ok',call:'Razer is back.'}); return 1`);
await ev(told(ANSWER, "'aside'") + "return 1"); check(await until("!visit", 9000) && await ev("return stgState!=='closed'&&stg.title==='Mine'"), "a return nobody asked for just now leaves the open card alone");

// Two comparison snapshots arrive before the quick response. A late one cannot reopen a closed card.
await reset();
await ev(`const hosts=Array.from({length:6},(_,i)=>({name:'a-long-machine-name-'+i,case:'answer',look:{},meters:[{label:'CPU',pct:i},{label:'Memory',pct:42}]}));
  const real=window.fetch; window.fetch=async(u,o)=>{ if(new URL(u,location.href).pathname!=='/api/quick') return real(u,o);
    window.fetch=real; const id=JSON.parse(o.body).request_id; window.freeEvent={id,kind:'free',title:'Machines',hosts,best:0,label:'least busy'};
    onEvent({t:'free',...freeEvent,seq:2}); onEvent({t:'free',...freeEvent,seq:1});
    return new Response(JSON.stringify({handled:true,free:{...freeEvent,seq:0}})); }; send('which machine is free'); return 1`);
check(await until("stg?.kind==='free'&&stg.seq===2",1500), "comparison draws the newest early snapshot");
check(await ev("return stgEl.querySelectorAll('.nw-plate').length>=6&&stgEl.textContent.includes('least busy')"), "six named windows and a labelled winner");
await ev("stageClose(); onEvent({t:'free',...freeEvent,seq:3,say:'late result'}); return 1");
check(await ev("return stgState==='closed'&&!log.some(x=>x.say==='late result')"), "closed comparison stays silent");
const compare = `const real=window.fetch; window.fetch=async(u,o)=>{ if(new URL(u,location.href).pathname!=='/api/quick') return real(u,o);
    window.fetch=real; const id=JSON.parse(o.body).request_id; window.freeEvent={id,kind:'free',title:'Machines',hosts:[{name:'razer',case:'answer',meters:[]}],label:'least busy'};
    return new Response(JSON.stringify({handled:true,free:{...freeEvent,seq:0}})); }; send('which machine is free');`;
const last = "onEvent({t:'free',...freeEvent,seq:1,best:0,say:'Razer is the least busy.'}); return 1";
await reset(); await ev(compare + "return 1"); await until("freeId"); await ev(last);
check(await ev("return !freeId&&stg?.kind==='free'&&stgState==='open'") && (await state()).ends > 0, "the last reading ends the request and keeps the card");
for (const mode of ["bar", "calm"]) {
  await reset(); await ev(`document.body.classList.add('${mode}');` + compare + "return 1"); await until("freeId"); await ev(last);
  check(await until("/least busy/.test(himEl.textContent)||log.some(x=>x.say==='Razer is the least busy.')") && !(await state()).stg, `${mode}: the comparison is said without a card`, await state());
}

// ---- the first visit of the day
for (const [pos, ox] of Object.entries({ "left edge": w => 0, middle: w => w / 2, "right edge": w => w })) {
  await ask(true, null); await ev(`nixiLayout(${ox(800)},0); return 1`); await sleep(500);
  const boxes = () => ev(`const r=q=>{ const b=document.querySelector(q).getBoundingClientRect(); return [b.left,b.top,b.right,b.bottom]; }; const paint=[...document.querySelectorAll('.vg [data-part]')].map(e=>e.getBoundingClientRect()).filter(b=>b.width); return {win:r('.vw'),guest:[Math.min(...paint.map(b=>b.left)),Math.min(...paint.map(b=>b.top)),Math.max(...paint.map(b=>b.right)),Math.max(...paint.map(b=>b.bottom))],W:innerWidth,H:innerHeight,side:stgSide}`);
  check(await ev("return document.querySelector('.vg').childElementCount===0 && getComputedStyle(document.querySelector('.vroom')).opacity==='0'"), `${pos}: nobody is shown before it answers`);
  await ev(told({ ...ANSWER, lines: [{ who: "guest", text: TEXT }, { who: "guest", text: TEXT }] }) + "return 1"); await until("visit.talk.some(t=>t.who==='guest'&&performance.now()>t.from+80)"); await until("!document.querySelector('.vz').getAnimations({subtree:true}).some(a=>a instanceof CSSTransition)"); await sleep(120);
  const b = await boxes(), s = [ox(800), ox(800) + 340], [l, tp, r, bt] = b.win;
  check(l >= 0 && tp >= 0 && r <= b.W && bt <= b.H && (r <= s[0] || l >= s[1]), `${pos}: the window is on the screen and beside him`, b);
  check(b.guest[0] >= l && b.guest[1] >= tp && b.guest[2] <= r && b.guest[3] <= bt, `${pos}: the guest is inside its window`, b);
  await until("visit?.g?.lv>.1&&mood(performance.now())==='curious'", 2000);
  const look = await ev(`const [gx]=visitGaze(performance.now()), p=document.querySelector('.vg [data-part=pupL]').parentNode.getAttribute('transform'); return {gx:gx*lx>0?gx:0,p:+p.match(/-?[\\d.]+/)[0],side:stgSide==='r'?1:-1,mood:mood(performance.now()),lv:visit.g.lv}`);
  check(look.gx * look.side > 0 && look.p * look.side < 0, `${pos}: each looks at the other while the guest speaks`, look);
  check(look.mood === "curious" && look.lv > .1, `${pos}: the guest's face moves with the voice, and yours listens`, look);
  if (pos !== "middle") continue;
  check(await ev("return document.querySelector('.vt').textContent") === TEXT, "the guest's words are in its window");
  check(await until("document.querySelector('.vz.lean')"), "it leans out at the end"); await sleep(500);
  const lean = await boxes(); check(lean.side === "r" ? lean.guest[0] < lean.win[0] : lean.guest[2] > lean.win[2], "over the frame", lean);
  check(await until("stgState==='open'&&stg.kind==='gauges'"), "then the gauge stays as a card"); await sleep(150);
  const z = await state();
  check(!z.visit && !z.raf && !z.win, "nothing of the visit runs on", z);
  check(await ev("return localStorage.getItem('nixi.visit.razer')===visitDay()"), "and the first visit of the day is remembered");
  check(JSON.stringify(z.said) === JSON.stringify([["Razer?", false], [TEXT, true], [TEXT, true]]), "only the guest's sentences carry the visit", z.said);
  check(z.cap === "Razer?" && !z.other.some(x => /ask|close|shown/.test(x)), "its words are in no caption, no conversation and no server card", z);
  check(/Read at 14:05/.test(await ev("return stgEl.textContent")), "the card has the time");
  await ev("stageClose(); return 1"); check(!(await state()).other.some(x => /close/.test(x)), "closing the card closes no card of the server's");
}
await ev("nixiLayout(400,0); return 1");

// ---- later the same day
await ask(false); await until("visit&&visit.talk.length"); check(!(await state()).said.some(x => x[0] === "Razer?"), "a later visit opens on the answer");
await ask(false, { ...ANSWER, lines: [{ who: "guest", text: "One failed service: <img src=x onerror=boom()>.service." }], look: { ...LOOK, body: "red;}", pupL: "url(x)", character: "plug:evil" } }); await until("document.querySelector('.vt').textContent");
check(await ev("return !document.querySelector('.vz img')&&/<img/.test(document.querySelector('.vt').textContent)&&!/url|red/.test(stgEl.style.cssText+document.querySelector('.vg').outerHTML.replace(/url\\(#/g,''))"), "markup stays text, and a bad look is not used");

check(await ev("CHARACTERS['plug:evil']=CHARACTERS.robot; const c=['plug:evil','constructor',{},undefined].map(x=>visitLook({character:x}).character); delete CHARACTERS['plug:evil']; return c.join()") === "snowflake,snowflake,snowflake,snowflake", "only the built-in characters can visit");

// ---- each way to end it, in the middle of a sentence; then a late event
const ENDS = { "a click": "document.querySelector('.vw').click()", "the close button": "$('#stgX').click()", stop: "onEvent({t:'barge'})", wait: "onEvent({t:'barge',pause:true})", "a new question": "send('what else')", hiding: "nixiHidden()", mute: "toggleMute()", "a meeting": "onSituation?.({})", "stop everything": "onEvent({t:'visit_end'})", "a click on him": "interrupt()" };
ENDS["a meeting"] = "onEvent({t:'situation',meeting:true})";
for (const [name, js] of Object.entries(ENDS)) {
  await ask(false, { ...ANSWER, lines: [{ who: "guest", text: TEXT }, { who: "guest", text: "SECOND" }] }); await until("visit.talk.length"); await sleep(150);
  await ev(js + ";" + told(ANSWER) + "return 1"); await sleep(name === "a new question" ? 900 : 420);
  const z = await state();
  check(!z.visit && !z.raf && !z.win && z.stg === null && z.ends >= 1 && !/percent|SECOND/.test(z.cap) && await ev("return !PAUSED&&!stgHeld"), `${name} ends it, and a late answer changes nothing`, z);
  if (name === "a new question") check(/Something else/.test(z.cap), "and the new question is answered", z);
  else check(!z.playing && !(await ev("return srcs.length+q.length+spkMap.size")), `${name}: no sound is left`, z);
}

await ask(false, { case: "away", lines: [{ who: "me", text: TEXT }, { who: "me", text: "SECOND" }] }); await until("visit.talk.length"); await sleep(150);
await ev("onEvent({t:'barge',pause:true}); return 1"); await sleep(420);
check(!/SECOND/.test((await state()).cap) && await ev("return !PAUSED"), "wait drops what your Nixi had left to say", await state());

if (how === "native") for (const word of ["wait", "stop"]) for (const scheduled of [false, true]) {
  await ask(false, null);
  await ev("window.holdSpeech=true; window.heldSpeech=null;" + told(ANSWER) + "return 1");
  check(await until("window.heldSpeech"), `${word}: the server accepted the sentence`);
  const { ready, epoch } = await ev(`const {id,epoch}=heldSpeech;
    if(${scheduled}) onEvent({t:'spk',id,at:60000,dur:1});
    const ready=${scheduled}? !spkMap.has(id)&&visit.talk.some(t=>t.from>performance.now()) : spkMap.has(id);
    window.voiceFlipped=true; info.voice_native=false;
    onEvent({t:'barge',pause:${word === "wait"}}); return {ready,epoch};`);
  const label = `${word} after changing voice, ${scheduled ? "scheduled by spk" : "waiting for spk"}`;
  check(ready, `${label}: sentence in the expected state`);
  check(await until(`log.some(x=>x.stop>${epoch})`), `${label}: sends /api/say/stop`);
  check(await ev("return !window.heldSpeech&&!visit&&!playing&&!spkMap.size"), `${label}: nothing left to speak`);
  await ev("window.holdSpeech=false; window.voiceFlipped=false; return 1");
}

// ---- order of events
await ask(false, null); await ev(`document.querySelector('.vw').click(); ${told(ANSWER)} return 1`); await sleep(400);
check((z => !z.visit && !z.stg && !z.said.length)(await state()), "ended before the answer came");
await ask(false, null); await ev("window.old=rid; send('ask razer what the load is'); return 1"); await until("visit&&visit.id!==old"); await ev(told({ ...ANSWER, lines: [{ who: "guest", text: "OLD" }] }, "old") + told(ANSWER) + "return 1"); await until("visit.talk.length");
check((z => z.visit && !z.said.some(x => x[0] === "OLD"))(await state()), "a new visit is not given the old one's answer", await state());
await reset(); await ev("let go; window.quickWait=new Promise(r=>go=r); window.rid=null; send('ask razer what the load is'); while(!window.rid) await new Promise(r=>setTimeout(r,10)); " + told(ANSWER) + "visitDead.add('dead');" + told({ ...ANSWER, lines: [] }, "'dead'") + "go(); return 1");
check(await until("visit&&visit.told"), "an answer that is faster than the reply is kept, whatever comes late for an ended visit");

for (const [name, js] of [["mute", "toggleMute(); toggleMute()"], ["hiding", "nixiHidden(); hiddenNow=false"], ["a click on him", "interrupt()"]]) {
  await reset(); await ev("window.quickWait=new Promise(r=>window.go=r); window.rid=null; send('ask razer what the load is'); while(!window.rid) await new Promise(r=>setTimeout(r,10)); " + js + ";" + told(ANSWER) + "go(); return 1"); await sleep(400);
  check((z => !z.visit && !z.stg && !z.said.length && z.ends)(await state()), `${name} before the server replied: no visit`, await state());
}
await ask(false, null); await ev("window.realRec=startRec; navigator.mediaDevices&&(navigator.mediaDevices.getUserMedia=async()=>{ throw new Error('no microphone here'); }); E.body.dispatchEvent(new MouseEvent('click',{bubbles:true})); return 1"); await sleep(150); await ev(told(ANSWER) + "return 1"); await sleep(400);
check((z => !z.visit && !z.said.length)(await state()), "a click on him to talk ends a visit that is still waiting", await state());
await reset(); await ev("muted=true; send('is razer ok'); return 1"); await until("visit"); await ev(told({ ...ANSWER, lines: [{ who: "guest", text: "One failed service: a.service." }, { who: "guest", text: "On for 3 days." }] }) + "return 1"); await until("/days/.test(document.querySelector('.vt').textContent)");
check(await ev("return document.querySelector('.vt').textContent") === "One failed service: a.service. On for 3 days.", "without a voice every sentence stays readable");

// ---- without the scene, without a voice, without room
for (const [name, js] of Object.entries({ "the scene switched off": "window.sceneOff=true; await new Promise(r=>setTimeout(r,30))", "the notch": "document.body.classList.add('bar')", "calm": "document.body.classList.add('calm')" })) {
  await reset(true); await ev(js + "; send('ask razer what the load is'); return 1"); await until("visit"); await ev(told(ANSWER) + "return 1"); await sleep(250);
  check((z => !z.win && !z.raf)(await state()) && await until("/Razer: 37 percent.*free/.test(himEl.textContent)"), `${name}: the answer without the window`, await state());
  if (/scene/.test(name)) { check(await until("stgState==='open'&&stg.kind==='gauges'"), `${name}: and the card`); check((await state()).said.length === 1, "without the call"); }
}
for (const [name, js, quiet] of [["muted", "muted=true", true], ["in a meeting", "SIT.meeting=true", true], ["no voice made", "window.noVoice=true", false]]) {
  await reset(); await ev(js + "; send('ask razer what the load is'); return 1"); await until("visit"); await ev(told(ANSWER) + "return 1");
  check(await until("document.querySelector('.vt')?.textContent.includes('13 of 47')") && (await state()).said.length === (quiet ? 0 : 1), `${name}: the words are shown`, await state());
  await sleep(1000); check((await state()).visit, `${name}: long enough to read`); check(await until("stgState==='open'&&stg.kind==='gauges'", 9000), `${name}: then the card`);
}

// ---- what is missing
for (const [c, text] of Object.entries({ gone: "I can't reach Razer.", no: "Razer isn't taking visits from this machine.", busy: "Razer has a visitor.", key: "Razer doesn't recognise this machine's key.", slow: "Razer's Nixi isn't answering right now.", unreadable: "Razer gave an answer I can't read." })) {
  await ask(true, { case: c, lines: [{ who: "me", text }] }); await until("visit.told"); await sleep(200);
  check(await ev("return !!document.querySelector('.vz.dark')&&!document.querySelector('.vg').childElementCount&&!document.querySelector('.vgau')"), `${c}: a dark window`);
  check(await until("!visit&&stgState==='closed'") && (z => z.cap.includes(text) && z.said.every(x => !x[1]))(await state()) && await ev("return !localStorage.getItem('nixi.visit.razer')"), `${c}: your Nixi says so`, await state());
}
await ask(false, { case: "away", lines: [{ who: "me", text: "Razer is on, but its Nixi isn't running." }, { who: "me", text: TEXT }], card: CARD }); await until("visit.told"); await sleep(150);
check(await ev("return document.querySelectorAll('.vg rect').length>3&&!document.querySelector('.vg [data-part]')&&!visitRaf"), "away: a plain machine without a face"); check(await until("stgState==='open'&&stg.kind==='gauges'"), "away: and its numbers as a card");

// ---- settings opened and closed meanwhile
await ask(false); await until("visit.talk.length"); await ev("openPanel('settings'); return 1"); await until("!visit"); await sleep(100); await ev("closePanels(); return 1"); await sleep(300);
check((z => !z.visit && (z.stg === null || z.stg === "gauges"))(await state()) && await ev("return !stgHeld"), "settings during a visit leave the card, not the visit", await state());

// ---- a visit to this machine: a small window, six seconds, no sound
const VISITED = { t: "visited", name: "P620", line: "P620 asked how <b>busy</b> this machine is.", look: LOOK }, chip = () => ev("return chip.className.includes('on')?chip.textContent:''");
await reset(); await ev("chip.className=''; nixiLayout(400,0); onEvent(" + JSON.stringify(VISITED) + "); return 1"); await sleep(900);
{ const s = await ev(`const r=e=>e.getBoundingClientRect(), w=r(document.querySelector('.vw')), p=[...document.querySelectorAll('.vg [data-part]')].map(r).filter(b=>b.width); return {text:document.querySelector('.vt').textContent,name:document.querySelector('.vplate').textContent,w:w.width,on:w.left>=0&&w.right<=innerWidth&&(w.left>=740||w.right<=400),inside:p.length>3&&p.every(b=>b.left>=w.left&&b.right<=w.right&&b.top>=w.top&&b.bottom<=w.bottom),raf:visitRaf}`);
  check(s.text === VISITED.line && s.name === "P620" && s.on && s.inside && s.w < 260 && !s.raf, "a visit here: a small window with the caller and one line", s); }
await sleep(3600); check((await state()).win, "it stays while you read"); check(await until("stgState==='closed'", 3500), "and goes after six seconds");
check((z => !z.said.length && !z.other.length && z.cap === "")(await state()), "without a sound, a caption or a word to the server", await state());
await ev("onEvent(" + JSON.stringify(VISITED) + "); return 1"); await sleep(500); await ev("document.querySelector('.vw').click(); return 1"); await sleep(300); check((await state()).stg === null, "a click closes it");
await ev("onEvent(" + JSON.stringify(VISITED) + "); return 1"); await sleep(400); await ev("onEvent({t:'situation',locked:true}); return 1"); await sleep(100); check(await ev("return stgState==='closed'"), "it is gone when the screen locks"); await ev("onEvent({t:'situation'}); return 1");
await reset(); await ev("onEvent({t:'stage',...(" + JSON.stringify(CARD) + ")}); return 1"); await sleep(300); await ev("onEvent(" + JSON.stringify(VISITED) + "); return 1"); await sleep(200);
check((await state()).stg === "gauges" && await chip() === VISITED.line, "an open card stays; the visit is a line", await state());
await reset(); await ev("chip.className=''; onEvent({t:'visited',line:'14:05 P620 asked if all is well here. +1'}); return 1"); await sleep(200);
check((await state()).stg === null && /^14:05 P620.*\+1$/.test(await chip()), "what was kept during a hold is one line");

// Released notes and the kept-visit line arrive in the same event-loop turn.
await reset(); await ev("onEvent({t:'visited',note:true,line:'First build is done.'}); onEvent({t:'visited',note:true,line:'Second build is done.'}); onEvent({t:'visited',line:'An ordinary visit.'}); return 1");
check(await chip() === "First build is done.", "the first released note stays readable");
check(await until("chip.textContent==='Second build is done.'",4500), "the second released note has its own turn");
check(await until("chip.textContent==='An ordinary visit.'",4500), "the kept-visit line follows both notes");

// ---- the style's own rules (#301): long words, a dark accent, the keyboard
{ const LONG = "Drei Dienste sind ausgefallen: datensicherung-taeglich.service, zertifikatserneuerung.service und benutzerverzeichnis-synchronisierung.service. Der Rechner ist seit siebzehn Tagen eingeschaltet, und die Festplatte ist zu dreiundneunzig Prozent belegt. Ende.";
  await ask(false, { ...ANSWER, look: { ...LOOK, pupL: "#1c2230" }, lines: [{ who: "guest", text: LONG }], card: { ...CARD, hosts: [{ ...CARD.hosts[0], meters: [{ label: "WWWWWWWWWWWWWWWW", pct: 93 }] }] } });
  await until("document.querySelector('.vt')?.textContent.includes('Ende.')"); await sleep(500);
  const l = await ev(`const e=document.querySelector('.vt'), b=e.getBoundingClientRect(), n=[...e.childNodes].find(n=>n.nodeType===3), at=i=>{ const g=document.createRange(); g.setStart(n,i); g.setEnd(n,i+1); return g.getBoundingClientRect(); };
    const first=at(0).top>=b.top-1, more=e.scrollHeight>e.clientHeight+4; e.scrollTop=9999; return {first,more,last:at(n.length-1).bottom<=b.bottom+1,gauge:document.querySelector('.vz .vgau text').textContent,fits:(t=>t.getComputedTextLength()<=80&&t.getBBox().x>=1)(document.querySelector('.vz .vgau text')),
      acc:contrast(rgb2hex(getComputedStyle(document.querySelector('.vplate')).borderBottomColor.match(/\\d+/g).slice(0,3).map(v=>v/255)),'#262b38'),plate:document.querySelector('.vplate').title};`);
  check(l.first && l.more && l.last, "long words: the first and the last can both be read", l);
  check(l.fits && /^W+\u2026 93%$/.test(l.gauge), "a long label never costs the number", l.gauge);
  check(l.acc >= 4.5, "a dark accent is made light enough", l.acc); check(l.plate === "Razer", "the plate gives the full name", l.plate);
  await cdp("Emulation.setFocusEmulationEnabled", { enabled: true }); await ev("$('#stgX').focus({focusVisible:true}); return 1"); check(await ev("return getComputedStyle($('#stgX')).outlineStyle==='solid'"), "the close button shows where the keyboard is"); }

// ---- reduced motion
await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await ask(true); await until("visit.talk.some(t=>t.who==='guest')"); await sleep(200);
check(await ev("return !!visit&&!visitRaf&&/translate\\((?!0\\.00)/.test(document.querySelector('.vg [data-part=pupL]').parentNode.getAttribute('transform'))"), "reduced motion: one picture of the guest, and no drawing loop");
check(await ev("return !!document.querySelector('.vz')&&!document.querySelector('.vz.lean')&&getComputedStyle(document.querySelector('.vg')).transitionDuration==='0s'&&!document.querySelector('.vg').style.scale"), "reduced motion: no folding, no leaning");
check(await until("stgState==='open'&&stg.kind==='gauges'"), "reduced motion: the card");
check(!errors.length, "no errors on the page", errors.slice(0, 3));
console.log(fails.length ? `${fails.length} failed` : "all ok"); process.exit(fails.length ? 1 : 0);
