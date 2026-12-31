// Pins the page side of the webcam (#187): which words ask for the camera, the quick action, camera live view's fixed
// ten minutes, the Settings switch.
//   node tests/camera_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
// Nothing reaches an agent: fetch is stubbed for /api/ask, /api/quick, /api/capture and /api/settings.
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
  window.__ask=[]; window.__cap=[]; window.__set=[]; window.__posts=[]; sfx=n=>{}; enqueue=()=>{}; window.__said=[]; say=m=>{ __said.push(String(m)); };
  const f0=window.fetch.bind(window);
  window.fetch=async(u,o)=>{ const s=String(u), body=o&&o.body?JSON.parse(o.body):{};
    if(o?.method==='POST' && s!=='/api/request-timing' && s!=='/api/word') window.__posts.push(s);
    if(/\\/api\\/ask/.test(s)){ window.__ask.push(body); return new Response('data: {"t":"result","text":"ok"}\\n\\ndata: {"t":"done"}\\n\\n',{headers:{'X-Nixi-Route':'agent'}}); }
    if(/\\/api\\/capture/.test(s)){ window.__cap.push(body); return new Response(JSON.stringify({kind:body.kind,path:'/x'+__cap.length+'.png',label:'screenshot'})); }
    if(/\\/api\\/quick/.test(s)) return new Response(JSON.stringify(window.__quick||{}));
    if(/\\/api\\/settings/.test(s)){ window.__set.push(body); return new Response(JSON.stringify({...info,...body})); }
    const r=await f0(u,o); if(!/\\/api\\/state/.test(s)) return r;
    const j=await r.json(); r.json=async()=>({...j,camera:info.camera,bridge:info.bridge,trust:info.trust,...(window.__qa?{quick_actions:window.__qa}:{})}); return r; };   // read as late as possible: a test may switch the camera while this is on its way
  window.T=Date.now(); Date.now=()=>window.T;
  window.reset=()=>{ __ask.length=0; __cap.length=0; __said.length=0; __posts.length=0; atts=[]; setCamLive(false); setLive(false); busy=false; info.camera=true; info.bridge=false; };
  window.cams=()=>__ask.map(b=>(b.attach||[]).filter(a=>a.kind==='camera'));
  window.screenLive=()=>({on:liveOn(), tag:document.querySelector('#liveTag').getAttribute('display'), cap:__cap.length});
  await new Promise(r=>setTimeout(r,500));   // a status request from before this still answers with the server's own camera setting
  return 1;`);

export { ev, eq };
export function finish() {
  ws.close();
  if (fails.length) { console.log(`${fails.length} cut`); process.exit(1); }
}
if (process.argv[1].endsWith("/camera_fit.mjs")) {
// 1. with the camera on, these words send one camera attachment and take no screenshot
for (const said of ["look at me", "Hey Nixi, how do I look?", "what am I wearing", "what am I holding?", "read this", "look at this",
                    "look at me please", "what am I holding Nixi?"]) {
  const r = await ev(`reset(); await send(${JSON.stringify(said)}); return {cams:cams(), cap:__cap.length};`);
  eq(r, { cams: [[{ kind: "camera" }]], cap: 0 }, `"${said}" sends one camera attachment and no screenshot`);
}
// (#189) a camera-only phrase may start a longer request: one camera attachment, and the whole text goes along
for (const said of ["look at me and tell me what you think of my shirt", "how do I look today, honestly?",
                    "what am I wearing? be honest", "Hey Nixi, look at me, what do you think?",
                    "How do I look today\u2014be honest", "look at me\u2014be honest",
                    "how do I look, honestly?", "How do I look, Nixi?", "read what I'm holding", "Read what I\u2019m holding.",
                    "read what I am holding up", "look at what I'm holding and tell me what it is", "read what I'm showing you",
                    "look at what I'm wearing"]) {
  const r = await ev(`reset(); await send(${JSON.stringify(said)}); return {cams:cams(), prompt:__ask[0]&&__ask[0].prompt};`);
  eq(r, { cams: [[{ kind: "camera" }]], prompt: said }, `"${said}" sends one camera attachment and the whole text`);
}
// ...and these do not
for (const said of ["look at my screen", "read this file please", "what's the weather", "how do I look up a file?",
                    "look at this stack trace", "camera on my laptop is broken", "watch me fix this bug",
                    "how do I look for large files?", "look at me later", "what am I wearing out tonight",
                    "look at me.txt in the project", "how do I look today's orders up?",
                    "How do I look, without sudo, for files owned by root?", "how do I look\u2014without sudo\u2014for files",
                    "read what I'm holding in my clipboard history file"]) {
  const r = await ev(`reset(); await send(${JSON.stringify(said)}); return {cams:cams().flat().length, live:camLiveOn(), asked:__ask.length};`);
  eq(r, { cams: 0, live: false, asked: 1 }, `"${said}" goes to the agent as text, with no camera and no camera live view`);
}
{ // "look at this stack trace" is still the screen's: its ask carries exactly the window shot
  const r = await ev(`reset(); await send("look at this stack trace"); return __ask[0]&&(__ask[0].attach||[]).map(a=>a.kind);`);
  eq(r, ["window"], "“look at this stack trace” carries only the window shot");
}
// (#189) a follow-up (no "hey Nixi") may be meant for someone else: only a whole-request phrase opens the camera
{
  const r = await ev(`reset(); await send("look at me and tell me about my shirt",{follow:true}); return {cams:cams().flat().length, asked:__ask.length};`);
  eq(r, { cams: 0, asked: 1 }, "follow-up: a longer request goes as text, no camera");
  const r2 = await ev(`reset(); await send("look at me",{follow:true}); return cams();`);
  eq(r2, [[{ kind: "camera" }]], "follow-up: “look at me” alone still takes a picture");
}

// 2. with the camera off, the words behave as before: "look at this" is the screen's again
{
  const r = await ev(`reset(); info.camera=false; await send("look at this"); return {cams:cams().flat().length, cap:__cap.map(c=>c.kind)};`);
  eq(r, { cams: 0, cap: ["window"] }, "camera off: “look at this” shoots the window as before");
  const r2 = await ev(`reset(); info.camera=false; await send("look at me"); return cams().flat().length;`);
  eq(r2, 0, "camera off: “look at me” sends no camera attachment");
  // (#189) ...and says so itself, instead of letting the agent say it has no camera
  for (const said of ["look at me", "how do I look?", "read this", "watch me", "look at me and tell me about my shirt"]) {
    const r = await ev(`reset(); info.camera=false; await send(${JSON.stringify(said)});
      return {asked:__ask.length, cap:__cap.length, off:__said.filter(s=>/camera is off/.test(s)&&/Settings → Camera/.test(s)).length};`);
    eq(r, { asked: 0, cap: 0, off: 1 }, `camera off: "${said}" gets the camera-off reply, nothing to the agent, no picture`);
  }
  const r3 = await ev(`reset(); info.camera=false; atts=[{kind:'clipboard',path:'/c.png',label:'clipboard'}]; await send("read this");
    return {asked:__ask.length, attach:__ask[0]&&(__ask[0].attach||[]).map(a=>a.kind+':'+a.path), said:__said.length};`);
  eq(r3, { asked: 1, attach: ["clipboard:/c.png"], said: 0 }, "camera off: “read this” with an attachment goes to the agent with exactly it");
  const r4 = await ev(`reset(); info.camera=false; await send("look at me",{follow:true}); return {asked:__ask.length, off:__said.filter(s=>/camera is off/.test(s)).length};`);
  eq(r4, { asked: 1, off: 0 }, "camera off: a follow-up “look at me” goes to the agent, no local reply");
  // a camera quick action brings its own attachment: it goes on to the server's camera check, whatever its words
  const r5 = await ev(`reset(); info.camera=false; window.__qa=info.quick_actions=[{label:'Desk',prompt:'read this',attach:'camera'}]; openPanel('actions');
    await new Promise(r=>setTimeout(r,100)); document.querySelector('[data-qa="0"]').click(); await new Promise(r=>setTimeout(r,600));
    const n=__ask.length, off=__said.filter(s=>/camera is off/.test(s)).length; window.__qa=null; return {asked:n, off};`);
  eq(r5, { asked: 1, off: 0 }, "camera off: a camera quick action saying “read this” still goes on, no local reply");
}

// 3. the quick action: one camera attachment through the normal send path, never /api/capture, whatever its words
{
  const r = await ev(`reset(); window.__qa=info.quick_actions=[{label:'Desk',prompt:'tell me something nice',attach:'camera'}]; openPanel('actions');
    await new Promise(r=>setTimeout(r,100)); document.querySelector('[data-qa="0"]').click(); await new Promise(r=>setTimeout(r,600));
    return {cams:cams(), cap:__cap.length, prompt:__ask[0]&&__ask[0].prompt};`);
  eq(r, { cams: [[{ kind: "camera" }]], cap: 0, prompt: "tell me something nice" }, "a camera quick action sends one camera attachment and no capture");
}

// 4. camera live view: each message carries a fresh live camera, the ten minutes are fixed, live_minutes does not apply
{
  const on = await ev(`reset(); info.live_minutes=60; await send("watch me"); return {asks:__ask.length, tag:document.querySelector('#camTag').getAttribute('display')};`);
  eq(on, { asks: 0, tag: "inline" }, "“watch me” turns camera live view on locally and shows the CAM tag");
  const two = await ev(`__ask.length=0; await send("what's the weather"); T+=120000; await send("and tomorrow?"); return cams();`);
  eq(two, [[{ kind: "camera", live: true }], [{ kind: "camera", live: true }]], "two messages in camera live view send two live camera attachments");
  const later = await ev(`__ask.length=0; for(let i=0;i<4;i++){ T+=120000; await send("still there?"); } return cams().map(c=>c.length);`);
  eq(later, [1, 1, 1, 0], "talking does not extend camera live view: nothing after ten minutes");
  const screenStill = await ev(`return liveOn();`);
  eq(screenStill, false, "camera live view does not turn on screen live view");
  const off = await ev(`reset(); await send("watch me"); __ask.length=0; setLive(true); await send("stop watching me"); return {cam:camLiveOn(), screen:liveOn(), asks:__ask.length};`);
  eq(off, { cam: false, screen: true, asks: 0 }, "“stop watching me” turns off camera live view, not screen live view");
  await ev(`setLive(false); return 1;`);
  const off2 = await ev(`reset(); await send("watch me"); info.camera=false; showInfo(); info.camera=true; showInfo(); __ask.length=0; await send("what's new"); return {cam:camLiveOn(), cams:cams().flat().length};`);
  eq(off2, { cam: false, cams: 0 }, "turning Camera off ends camera live view; turning it back on does not resume it");
}

// 5. the Settings switch round-trips
{
  const r = await ev(`reset(); __set.length=0; const el=document.querySelector('#camSw');
    el.checked=true; el.dispatchEvent(new Event('change',{bubbles:true})); await new Promise(r=>setTimeout(r,200));
    el.checked=false; el.dispatchEvent(new Event('change',{bubbles:true})); await new Promise(r=>setTimeout(r,200));
    return __set.filter(b=>'camera' in b).map(b=>b.camera);`);
  eq(r, [true, false], "the Camera switch writes camera true, then false");
}

const liveUnavailable = "I can't watch your screen in Nixi mode. Describe what's on screen and I can help.";
const screenOff = { on: false, tag: "none", cap: 0 };

for (const trust of ["guide", "mechanic"]) {
  const mode = await ev(`reset(); info.bridge=true; info.trust=${JSON.stringify(trust)}; await refresh();
    return {bridge:info.bridge, trust:info.trust};`);
  eq(mode, { bridge: true, trust }, `/api/state keeps Nixi mode at ${trust}`);
  const watch = await ev(`await send("watch my screen"); return {said:__said, posts:__posts, live:screenLive()};`);
  eq(watch, { said: [liveUnavailable], posts: [], live: screenOff }, `Nixi ${trust}: watch request stays local with live off`);
  const look = await ev(`__said.length=0; __posts.length=0; await send("look at my screen");
    return __ask[0]?.attach;`);
  eq(look, [{kind:"look", area:"window"}], `Nixi ${trust}: one-time look sends the window marker`);
}
{
  const watch = await ev(`reset(); info.bridge=true; setLive(true); await send("watch my screen"); return screenLive();`);
  eq(watch, screenOff, "Nixi watch request clears existing screen live view");
  const ordinary = await ev(`await send("what's the weather"); return screenLive();`);
  eq(ordinary, screenOff, "Nixi ordinary turn after watch keeps screen live off");
  const toggle = await ev(`reset(); info.bridge=true; toggleLive(); return {said:__said, live:screenLive()};`);
  eq(toggle, { said: [liveUnavailable], live: screenOff }, "Nixi live toggle replies locally with screen live off");
}
{
  const r = await ev(`reset(); info.bridge=true; setLive(true); const expiry=liveUntil; T+=60000;
    await send("what's the weather"); return {cap:__cap.length, renewed:liveUntil>expiry, live:screenLive()};`);
  eq(r, { cap: 0, renewed: false, live: screenOff }, "Nixi ordinary turn with screen live active skips capture and switches live off");
}
for (const said of ["lock my screen", "dim the screen"]) {
  const r = await ev(`reset(); info.bridge=true; window.__quick={handled:true, say:"Done."};
    try{ await send(${JSON.stringify(said)}); } finally { window.__quick=null; }
    return {said:__said, posts:__posts, cap:__cap.length};`);
  eq(r, { said: ["Done."], posts: ["/api/quick"], cap: 0 }, `Nixi: “${said}” is still a quick command`);
}
{
  const r = await ev(`reset(); info.bridge=true; await refresh(); await send("look at this");
    return {cams:cams(), cap:__cap.length, said:__said};`);
  eq(r, { cams: [[{ kind: "camera" }]], cap: 0, said: [] }, "Nixi camera on: “look at this” still sends the camera to the agent");
}
{
  const look = await ev(`reset(); await send("look at my screen");
    return {cap:__cap.map(c=>c.kind), attach:__ask[0]?.attach.map(a=>a.kind)};`);
  eq(look, { cap: ["window"], attach: ["window"] }, "non-bridged one-time look attaches one window capture");
  const watch = await ev(`reset(); await send("watch my screen"); return screenLive();`);
  eq(watch, { on: true, tag: "inline", cap: 0 }, "non-bridged watch enables screen live view without capturing yet");
  const later = await ev(`await send("what's the weather"); T+=60000; await send("and tomorrow?");
    return {cap:__cap.map(c=>c.kind), attach:__ask.map(b=>b.attach.map(a=>[a.kind,a.path,a.live]))};`);
  eq(later, { cap: ["window", "window"], attach: [[["window", "/x1.png", true]], [["window", "/x2.png", true]]] },
    "non-bridged later turns each attach a fresh live window capture");
  const stop = await ev(`__cap.length=0; await send("stop watching"); await send("what's new"); return screenLive();`);
  eq(stop, screenOff, "non-bridged stop ends live view and later turns take no captures");
}

finish();
}
