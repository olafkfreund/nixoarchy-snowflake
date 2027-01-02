// Showcase scenes (#238): the real page in a throwaway home, driven by made-up events, each scene checked before it
// is recorded; and the six character stills the README lacks.
//   node docs/media/showcase.mjs <cdp-port> <page-url> <stills-dir> <scenes-dir>     (docs/media/showcase.py starts both)
// Headless Chromium with --disable-gpu only (a forced-GPU desktop browser hung an AMD GPU, #138). Nothing outside the
// page exists to be recorded: frames come from Page.startScreencast of this one page.
import { writeFileSync, mkdirSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";
const [port, url0, stills, scenes] = process.argv.slice(2);
const url = url0.replace("/#", "/?native=1#");
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(); let onFrame = null, vtDone = null;
ws.addEventListener("message", e => { const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  else if (m.method === "Emulation.virtualTimeBudgetExpired") { if (vtDone) { const f = vtDone; vtDone = null; f(); } }
  else if (m.method === "Page.screencastFrame") { send("Page.screencastFrameAck", { sessionId: m.params.sessionId }); if (onFrame) onFrame(m.params); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const realSleep = ms => new Promise(r => setTimeout(r, ms));
// Frame mode (SHOWCASE_FRAMES=1): the page runs on virtual time, paused between frames, so every frame is a
// full 2x screenshot with a see-through background and the clip is exactly as long as the scene says.
const FRAMES = process.env.SHOWCASE_FRAMES === "1", FPS = 30, STEP = 1000 / FPS;
const DPR = FRAMES ? 3 : 2;   // frame mode feeds the film, whose close-ups reach 1.45x: 3x keeps every Nixi pixel at or under 1:1
let vt = false, frameDir = null, frameN = 0;
const advance = ms => new Promise(r => { vtDone = r; send("Emulation.setVirtualTimePolicy", { policy: "advance", budget: ms }); });
async function tick() {   // one frame of page time; captured while a scene records
  await advance(STEP);
  if (frameDir) { const r = await send("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: W, height: H, scale: 1 } });
    writeFileSync(`${frameDir}/${String(frameN++).padStart(5, "0")}.png`, Buffer.from(r.result.data, "base64")); } }
const sleep = async ms => { if (!vt) return realSleep(ms); for (let n = Math.round(ms / STEP); n > 0; n--) await tick(); };
const ev = async js => { const p = send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  let r; if (vt) { let done = false; p.then(() => { done = true; }); await realSleep(30); while (!done) await tick(); }   // page timers run only on page time
  r = await p;
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
// the wording app/privacy.py refuse() returns, for a made-up password manager in the area
const REFUSAL = "a password manager is visible in that area, so nothing was captured. Capture a specific region that excludes it, or ask the user to close it. This matches on window class and title, so it misses things and it misfires.";
const W = 720, H = 460;   // every scene: the companion plus room for a card, at 2x
const view = (w = W, h = H) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: DPR, mobile: false });
const need = async (js, what) => { for (let i = 0; i < 20; i++) { if (await ev(js)) return; await sleep(150); }
  console.error(`${what}: not drawn as expected, nothing recorded`, process.env.SHOWCASE_DEBUG ? await ev(process.env.SHOWCASE_DEBUG) : ""); process.exit(1); };
const shot = async (name, h) => { const r = await send("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 340, height: h, scale: 1 } });
  writeFileSync(`${stills}/${name}.png`, Buffer.from(r.result.data, "base64")); console.log("wrote", `${name}.png`); };

// record(name, ms, during): screencast frames with their timestamps, then one mp4 at a steady 30 fps
async function record(name, ms, during) {
  if (FRAMES) {
    if (!vt) { await send("Emulation.setVirtualTimePolicy", { policy: "pause" }); vt = true; }
    if (name !== "faces") { await asHero(); await need("return BODY===CHARACTERS.skull", `the skull before ${name}`); }   // the skull in every scene but the faces montage
    frameDir = `${scenes}/${name}-frames`; rmSync(frameDir, { recursive: true, force: true }); mkdirSync(frameDir, { recursive: true }); frameN = 0;
    const want = Math.round(ms / STEP); if (during) await during(); while (frameN < want) await tick();
    const dir = frameDir, n = frameN; frameDir = null;
    execFileSync("ffmpeg", ["-v", "error", "-y", "-framerate", String(FPS), "-i", `${dir}/%05d.png`, "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
      "-b:v", "0", "-crf", "18", "-row-mt", "1", "-auto-alt-ref", "0", `${scenes}/${name}.webm`]);
    rmSync(dir, { recursive: true, force: true });
    console.log("wrote", `${name}.webm (${n} frames, ${(n / FPS).toFixed(1)} s)`); return;
  }
  const dir = `${scenes}/${name}-frames`; rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
  const got = [];
  onFrame = p => { const f = `${dir}/${String(got.length).padStart(5, "0")}.png`; writeFileSync(f, Buffer.from(p.data, "base64")); got.push([f, p.metadata.timestamp]); };
  await send("Page.startScreencast", { format: "png", everyNthFrame: 1, maxWidth: W * 2, maxHeight: H * 2 });   // the 2x pixels, not the 1x default
  const t0 = Date.now(); if (during) await during(); const left = ms - (Date.now() - t0); if (left > 0) await sleep(left);
  await send("Page.stopScreencast"); onFrame = null;
  if (got.length < 2) { console.error(`${name}: no frames`); process.exit(1); }
  const rel = f => f.slice(dir.length + 1);   // concat resolves entries against list.txt's folder
  const list = got.map(([f, ts], i) => `file '${rel(f)}'\nduration ${Math.max(0.001, ((got[i + 1]?.[1] ?? ts + 1 / 30) - ts)).toFixed(4)}`).join("\n") + `\nfile '${rel(got.at(-1)[0])}'\n`;
  writeFileSync(`${dir}/list.txt`, list);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", `${dir}/list.txt`, "-vf", "fps=30,format=yuv420p",
    "-c:v", "libx264", "-crf", "16", `${scenes}/${name}.mp4`]);
  rmSync(dir, { recursive: true, force: true });
  console.log("wrote", `${name}.mp4 (${got.length} frames, ${(ms / 1000).toFixed(1)} s)`);
}

await send("Page.enable"); await view(340);
if (FRAMES) await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
await send("Page.navigate", { url }); await sleep(4500);
await ev("setInterval(()=>{ nextFidAt=1e15; lastActive=1e15; },50); await post('/api/settings',{idle_mode:'off'}); return 1");   // awake: no sleepy face mid-scene
await ev("clearTimeout(chipT); chip.className=''; return 1");   // the "no voice engine" chip: a throwaway home has none
// made-up answers for everything that would reach a server, agent or phone
await ev(`window.__said=[]; const say0=say; say=(m,...a)=>{ __said.push(String(m)); return say0(m,...a); }; sfx=()=>{};
  window.__answer='Your tests pass, and the build is green. Want me to open a pull request?';
  const f0=window.fetch.bind(window);
  window.fetch=async(u,o)=>{ const s=String(u);
    if(/\\/api\\/ask/.test(s)) return new Response('data: '+JSON.stringify({t:'result',text:__answer})+'\\n\\ndata: {"t":"done"}\\n\\n',{headers:{'X-Nixi-Route':'agent'}});
    if(/\\/api\\/(notify|approve|quick|capture|consent)/.test(s)) return new Response('{}');
    return f0(u,o); }; return 1`);

// the README's clip (#285, SHOWCASE_ONLY=clip): you ask, he asks first, he does it, you take control back. Every beat checks the page before the next one
if (process.env.SHOWCASE_ONLY === "clip") {
  await view(W, 560); await sleep(800);   // the new size reaches the page first: the first frame gives the clip its shape
  await ev(`window.nixiLayout(0,0); setCharacter('snowflake'); muted=true; info.bridge=false; info.code_panel=true;
    const s=document.createElement('style'); s.textContent=`+"`"+`#clip{position:fixed;left:372px;top:0;bottom:0;right:28px;display:flex;flex-direction:column;padding-top:130px;box-sizing:border-box;gap:14px;font:600 var(--fs)/1.4 var(--sans);color:var(--dim)}
      #clip b{font-size:calc(var(--fs-l)*1.8);line-height:1.2;color:var(--nw-ink)} #clip i{font-style:normal;font-size:calc(var(--fs-l)*1.2);color:var(--nw-acc)} #clip kbd{align-self:flex-start;padding:9px 15px;border:1px solid var(--line);border-bottom-width:4px;border-radius:var(--rad-s);background:var(--panel2);color:var(--text);font:700 calc(var(--fs-l)*1.1) var(--sans)}
      #ptr{position:fixed;z-index:99;left:690px;top:520px;width:24px;height:24px;transition:left .9s cubic-bezier(.3,0,.2,1),top .9s cubic-bezier(.3,0,.2,1);pointer-events:none}`+"`"+`; document.head.append(s);
    document.body.insertAdjacentHTML('beforeend','<div id="clip"></div><svg id="ptr" viewBox="0 0 24 24"><path d="M3 2l7 19 3-8 8-3z" fill="var(--nw-ink)" stroke="var(--panel)" stroke-width="1.5"/></svg>');
    window.__sent=[]; const f3=window.fetch; window.fetch=async(u,o)=>{ const s=String(u); if(/\\/api\\/(approve\\/answer|agent-grant|grant)/.test(s)){ __sent.push([s.replace(/^.*\\/api\\//,''),JSON.parse(o.body)]); return new Response('{"ok":true}'); } return f3(u,o); };
    window.step=(head,say,key)=>{ const c=document.getElementById('clip'); c.replaceChildren(); for(const [t,x] of [['b',head],['i',say],['kbd',key]]) if(x){ const e=document.createElement(t); e.textContent=x; c.append(e); } }; return 1`);
  const step = (...a) => ev(`step(${a.map(x => JSON.stringify(x || "")).join(",")}); return 1`);
  const click = async sel => { await need(`return !!pendingAppr && !apEl.classList.contains('arming')`, "buttons awake"); const [x, y] = await ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(), p=document.getElementById('ptr'); p.style.left=b.left+b.width/2+'px'; p.style.top=b.top+b.height/2+'px'; return [b.left+b.width/2,b.top+b.height/2]`);
    await sleep(1500); for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); await sleep(350); };
  const sentIs = (want, what) => need(`return JSON.stringify(__sent)===${JSON.stringify(JSON.stringify(want))}`, what);
  const tool = (id, command, description) => ev(`CP.tool({t:'tool',id:'${id}',name:'Bash',input:{command:${JSON.stringify(command)},description:${JSON.stringify(description)}}}); return 1`);
  const did = id => ev(`CP.result({id:'${id}',text:'ok',is_error:false}); return 1`);
  await record("clip", 25000, async () => {
    await step("You ask.", "“Hey Nixi, run the tests and push my fix.”"); await ev("poke('listening',2200); return 1"); await sleep(2600);
    await step("He works.", ""); await ev("busy=true; return 1"); await tool("c1", "pytest", "run the tests"); await sleep(1500); await did("c1"); await tool("c2", "git commit -m 'Fix the date parser'", "commit the fix");
    await need("return [...document.querySelectorAll('#code .trail div')].some(d=>d.textContent==='✓run the tests')", "the trail"); await sleep(1500); await did("c2"); await ev("busy=false; CP.done(); return 1");
    await step("He asks first.", "“The tests pass. Can I push it?”");
    await ev("onEvent({t:'approve',id:'a1',tool:'Bash',project:'sample-app',detail:'git push origin fix/date-parser',say:'',confirm:'click',always:false}); return 1"); await need("return !!pendingAppr && apEl.textContent.includes('git push')", "the question"); await sleep(1300);
    await click('#appr [data-ans="yes"]'); await sentIs([["approve/answer", { id: "a1", ans: "yes" }]], "your yes"); await need("return !pendingAppr", "the card goes");
    await step("He does it.", "“Done. Your fix is pushed.”"); await ev("__sent.length=0; poke('joy',1800); return 1"); await sleep(2700);
    await step("He can use your screen, when you let him.", "“Nixi, fill in this form for me.”");
    await ev("onEvent({t:'grant',id:'g1',scope:'foreground',agent:'Nixi',life:'task',allow:true}); return 1"); await need("return !!pendingAppr && apEl.textContent.includes('control your screen')", "the grant"); await sleep(1100);
    await click('#appr [data-ans="allow"]'); await sentIs([["grant", { id: "g1", answer: "allow" }]], "your permission"); await need("return !pendingAppr", "the card goes");
    await ev("onEvent({t:'grants',agentDesktop:false,foreground:true,pending:null}); mirSet({owner:'agent',watching:false}); document.getElementById('ptr').style.opacity=0; himSet(''); return 1"); await need("return document.body.classList.contains('mir-agent')", "the red mark"); await step("He works on your screen.", "A red mark shows it."); await sleep(2600);
    await step("You take over, any time.", "", "Super + Shift + Esc"); await sleep(1300);
    await ev("onEvent({t:'stop_all',ok:true,say:'Control is back with you.',failed:[]}); onEvent({t:'grants',agentDesktop:false,foreground:false,pending:null}); return 1");   // (the page itself must take the red mark away)
    await need("return !document.body.classList.contains('mir-agent') && __said.includes('Control is back with you.')", "control is back"); await step("You take over, any time.", "“Control is back with you.”", "Super + Shift + Esc"); await ev("poke('happy',2500); return 1");
  });
  process.exit(0);
}

// stills: the six characters with no picture yet (the first six are made by capture.mjs)
const ALL = await ev("return Object.keys(CHARACTERS)");
if (ALL.length !== 12) { console.error(`expected 12 characters, found ${ALL.length}`); process.exit(1); }
for (const c of ["moth", "deep-sea-diver", "pocket-storm", "porcelain-ghost", "ember", "wax-seal"]) {
  await ev(`setCharacter(${JSON.stringify(c)}); nextBlink=performance.now()+1e9; blinkAt=-1e9; return 1`);
  await need(`return BODY===CHARACTERS[${JSON.stringify(c)}] && document.querySelector("#body>path.ball").getAttribute("d")===CHARACTERS[${JSON.stringify(c)}].ball`, `character ${c}`); await sleep(2500); await shot(`char-${c}`, 320);
}

await view(); await sleep(800);   // the new size reaches the page before the first scene records
const HERO = FRAMES ? "skull" : "snowflake";   // revision 2: the skull is the hero of every scene but the montage
const asHero = () => ev(`${FRAMES ? `await setLook({character:'${HERO}'}); ` : ""}setCharacter('${HERO}'); info.reactions=true; info.proactive=true; return 1`);   // saved too: a page-only choice reverts to the server's on the next refresh
const rx = async id => { const ok = await ev(`info.proactive=true; info.reactions=true; RX_AT={}; if(RX) rxEnd(); return rxPlay('${id}')`);   // a reaction, past its 10-minute rule
  if (!ok) { console.error(`reaction ${id} refused:`, await ev("return JSON.stringify({base:rxBase(),hidden:document.hidden,hiddenNow,fs:SIT.fullscreen,locked:SIT.locked,cls:document.body.className})")); process.exit(1); } };
await asHero();
if (FRAMES) {
  // cold open: the skull, jaw chattering (his load reaction), then a look at the viewer
  await record("coldopen", 6000, async () => {
    await sleep(600); await rx("load");
    await need("return document.querySelector('.c-skull.r-load')!==null", "skull load reaction"); await sleep(2600);
    await ev("poke('curious',1600); return 1"); await sleep(1600); await ev("poke('happy',1400); return 1");
  });
}
const layout = () => ev("window.nixiLayout(0,0); return 1");
// 1. faces: all twelve, then a few moods and skins
await record("faces", 9000, async () => {
  for (const c of FRAMES ? [...ALL.filter(x => x !== "skull"), "skull"] : ALL) { await ev(`setCharacter(${JSON.stringify(c)}); return 1`); await need(`return BODY===CHARACTERS[${JSON.stringify(c)}] && document.querySelector("#body>path.ball").getAttribute("d")===CHARACTERS[${JSON.stringify(c)}].ball`, c); await sleep(450); }
  if (FRAMES) for (const r of ["memory", "error", "soon"]) {   // the skull's own jaw reactions, close up in the edit
    await rx(r); await need(`return document.querySelector('.c-skull.r-${r}')!==null`, `skull ${r}`); await sleep(1100); await ev("rxEnd(); return 1"); }
  await asHero();
  for (const [m, ms] of [["happy", 700], ["wink", 700], ["love", 700], ["curious", 700]]) { await ev(`poke('${m}',${ms}); return 1`); await sleep(ms); }
  for (const s of ["halo", "crown", "sprout"]) { await ev(`applyLook({...LOOK, skin:'${s}'}); return 1`); await sleep(400); }
  await ev("applyLook({...LOOK, skin:'none'}); return 1");
});
// 2. hey nixi: a typed question and his answer
await record("heynixi", 9000, async () => {
  await ev("poke('listening',1500); return 1"); await sleep(1500);
  await ev("showAsk(); input.value='are my tests passing?'; return 1"); await sleep(900);
  await ev("document.getElementById('go').click(); return 1");
  await need("return document.body.textContent.includes('build is green')", "answer card"); await sleep(2500);
  // staged beats: the hover dot and the top-bar notch (both need Hyprland live, so they are shown here)
  await ev("hideAsk(); document.body.classList.add('hover'); return 1");
  await need("return document.body.classList.contains('hover')", "hover dot"); await sleep(1300);
  await ev("document.body.classList.remove('hover'); document.body.classList.add('bar','e-top'); return 1");
  await need("return document.body.classList.contains('bar')", "bar notch"); await sleep(1300);
  await ev("document.body.classList.remove('bar','e-top'); return 1");
});
// 3. agents: the code trail, then an approval card
await record("agents", 10000, async () => {
  await ev(`muted=true; info.bridge=false; info.code_panel=true; busy=true;
    CP.tool({t:'tool',id:'s1',name:'Bash',input:{command:'nix flake check',description:'run the checks'}}); return 1`); await sleep(1200);
  await ev("CP.result({id:'s1',text:'ok',is_error:false}); CP.tool({t:'tool',id:'s2',name:'Edit',input:{file_path:'src/app.py',description:'fix the date parser'}}); return 1"); await sleep(1200);
  await ev("CP.result({id:'s2',text:'ok',is_error:false}); CP.tool({t:'tool',id:'s3',name:'Bash',input:{command:'pytest',description:'run the tests'}}); return 1");
  await need("return [...document.querySelectorAll('#code .trail div')].some(d=>d.textContent==='✓run the checks') && document.querySelector('#code .tb b').textContent==='run the tests'", "code trail"); await sleep(1800);
  await ev("CP.result({id:'s3',text:'ok',is_error:false}); busy=false; CP.done(); return 1"); await sleep(700);
  await ev(`onEvent({t:'approve',id:'a1',agent:'codex',tool:'Bash',project:'sample-app',detail:'git push origin fix/date-parser',say:'Codex wants to run a command',confirm:'click',always:false}); return 1`);
  await layout(); await need("return !!pendingAppr && document.getElementById('apWho').textContent.includes('Codex')", "approval card");
});
await ev("approvalGone('a1'); return 1"); await sleep(500);
// 4. your day: a notification, the mail pop-out, a WhatsApp chat, a ringing handset
const wa = { t: "stage", v: 1, kind: "wa_thread", card: "wc_thread", title: "WhatsApp", is_group: false, reply: "r", file: "f", summary: "s", suggest: "g",
  messages: [{ from_me: false, sender_name: "Clara Example", at: "14:18", text: "Are we still on for lunch?", kind: "text" },
    { from_me: true, sender_name: "Me", at: "14:19", text: "Yes! 12:30 at the usual place", kind: "text" },
    { from_me: false, sender_name: "Clara Example", at: "14:21", text: "On my way!", kind: "text" }].reverse() };
const call = { t: "call", id: "c1", gen: 1, phase: "ringing", path: "host", who: "Ada Lovelace", number: null, answered_at: null, audio_here: false, muted: false, volume: null, keys: ["answer", "reject"], note: "" };
await record("day", 12000, async () => {
  await ev(`notifyIn({t:'notify',key:'n1',category:'chat',app:'signal',source:'signal',summary:'Ola Nordmann',body:'Running five minutes late',icon:''}); return 1`);
  await need("return notifyRow && notifyRow.key==='n1'", "notification row"); await sleep(2600);
  await ev("mailPop({key:'m1',app:'thunderbird',summary:'Invoice 42 is due Friday',category:'mail'}); return 1");
  await need("return !!document.querySelector('#mailPop .lt')", "mail pop-out"); await sleep(2400);
  await ev(`mailPopClear(); stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(${JSON.stringify(wa)}); return 1`); await layout();
  await need("return stgState==='open' && document.getElementById('stg').textContent.includes('On my way')", "whatsapp card"); await sleep(2600);
  await ev(`stageClose(); await new Promise(r=>setTimeout(r,400)); onEvent(${JSON.stringify(call)}); return 1`); await layout();
  await need("const h=document.getElementById('handset'); return getComputedStyle(h).display!=='none' && h.textContent.includes('Ada Lovelace')", "handset");
});
await ev(`onEvent(${JSON.stringify({ ...call, phase: "gone" })}); return 1`); await sleep(500);
// 5. quiet: a meeting puts the tie on; after it, a held summary shows as text
await record("quiet", 8000, async () => {
  await ev("info.look_meeting=true; onEvent({t:'situation',meeting:true,phone_call:false,quiet:'meeting'}); return 1");
  await sleep(3500);   // a look goes on after 3 s of signal
  await need("return SIT.meeting===true && sitOn.meeting===true && +SIT_P.tie.getAttribute('opacity')>.9", "meeting tie"); await sleep(800);
  // an agent finishes during the meeting: no sound, the summary shows as text
  await ev("onEvent({t:'attention',kind:'done',name:'Claude',from:'claude',text:'Finished: the date parser fix is pushed.'}); return 1");
  await need("return document.body.innerText.includes('date parser')", "held summary as text"); await sleep(3500);
  await ev("onEvent({t:'situation',meeting:false,quiet:null}); info.look_meeting=false; sitOn.meeting=false; return 1");   // the tie comes off for the next scene
});
// 6. look: the consent card, a refusal, the SCR tag
await record("look", 12000, async () => {
  // the camera: a consent card first (who would see the picture), then he looks up
  await ev("onEvent({t:'consent',nonce:'show1',receivers:['Claude'],new:['Claude']}); return 1");
  await need("return document.getElementById('consentCard').classList.contains('on') && document.getElementById('consentList').textContent.includes('Claude')", "consent card"); await sleep(2000);
  await ev("consentCloseDom(); pendingConsent=null; onEvent({t:'saw'}); return 1");
  await need("return transient==='looking' && transientUntil>performance.now()", "look-up"); await sleep(1800);
  // outside Nixi mode a window look goes to /api/capture; the privacy check refuses (made-up: a password manager)
  await ev(`info.bridge=false; const f2=window.fetch;
    window.fetch=async(u,o)=>String(u).includes('/api/capture') ? new Response(JSON.stringify({error:${JSON.stringify(REFUSAL)}}),{status:400}) : f2(u,o);
    __answer="I couldn't see it: the look was refused because a password manager was in the way. Close it, or pick a region without it.";
    send('look at this window'); return 1`);
  await need("return chip.classList.contains('bad') && chip.textContent.includes('password manager')", "privacy refusal"); await sleep(3000);
  // asked to look at a window: the page tags the request SCR while the look is in flight
  await ev(`info.bridge=true; window.__scr=false; const f1=window.fetch;
    window.fetch=async(u,o)=>{ if(String(u).includes('/api/ask')){ const request_id=JSON.parse(o.body).request_id;
        onEvent({t:'saw',kind:'look',request_id}); __scr=[...document.querySelectorAll('g[display="inline"] text')].some(el=>el.textContent==='SCR');
        await new Promise(r=>setTimeout(r,2200)); }
      return f1(u,o); };
    __answer='That is a terminal running the tests: all 140 passed.'; send('look at this window'); return 1`);
  await need("return __scr===true", "SCR tag"); await sleep(3500);
});
// 7. plugins: news headlines, Nix status gauges, then the two plugin props
const headlines = { t: "stage", v: 1, kind: "headlines", title: "News", items: [
  { title: "NixOS 27.05 released with faster evaluation", source: "Example News", open: "https://example.org/1" },
  { title: "Open-source desktop companions are having a moment", source: "Example Tech", open: "https://example.org/2" },
  { title: "CI: all green on main", source: "Nixi CI", open: "https://example.org/3" }] };
await record("plugins", 9000, async () => {
  await ev(`stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(${JSON.stringify(headlines)}); return 1`); await layout();
  await need("return stgState==='open' && document.getElementById('stg').textContent.includes('NixOS 27.05')", "headlines"); await sleep(3500);
  await ev("stageClose(); return 1"); await sleep(500);
  await need("return (info.plugin_props||[]).length>=2", "plugin props loaded");
  for (const s of ["plug:party-hat-plus", "plug:night-shift"]) { await ev(`applyLook({...LOOK, skin:'${s}'}); return 1`);
    await need("const a=document.getElementById('accFront'), b=document.getElementById('accBack'); return (a&&a.getBoundingClientRect().width>0)||(b&&b.getBoundingClientRect().width>0)", s); await sleep(1800); }
  await ev("applyLook({...LOOK, skin:'none'}); return 1");
});
// 8. stop: an agent holds the desktop through ai-mirror, then control comes back
await record("stop", 7000, async () => {
  await ev("mirSet({owner:'agent',watching:false}); return 1");
  await need("const m=document.getElementById('mirMk'); return m && +getComputedStyle(m).opacity>.5", "ai-mirror mark"); await sleep(3500);
  await ev("mirSet({owner:'off',watching:false}); return 1");
});
if (FRAMES) {
  const theme = async name => { writeFileSync(process.env.SHOWCASE_THEME_FILE, name);   // the real theme hook, as omarchy calls it
    const r = await fetch(`http://127.0.0.1:${process.env.SHOWCASE_PORT}/api/theme`, { method: "POST", body: "{}",
      headers: { "Content-Type": "application/json", "X-Nixi-Token": process.env.SHOWCASE_TOOL_TOKEN } });
    if (!r.ok) { console.error(`theme hook: HTTP ${r.status}`); process.exit(1); } };
  const accent = () => "return getComputedStyle(document.documentElement).getPropertyValue('--tacc').trim().toLowerCase()";
  // in control: Settings -> Look -> Character to the skull, then the desktop theme changes and he recolours with it
  await ev("setCharacter('snowflake'); return 1");
  await record("incontrol", 10000, async () => {
    await ev("settings(true,'look'); return 1"); await need("return setEl.classList.contains('on') && !!document.querySelector('#characterGrid [data-character=\"skull\"]')", "character grid"); await sleep(1200);
    await ev("document.querySelector('#characterGrid [data-character=\"skull\"]').click(); return 1");
    await need("return BODY===CHARACTERS.skull", "skull picked"); await sleep(1500);
    await ev("settings(false); return 1"); await sleep(1200);
    const before = await ev(accent()); await theme("dusk");
    await need(`const a=(${accent().replace("return ", "")}); return a==='#e0a458' && a!==${JSON.stringify(before)}`, "theme recolour to dusk"); await sleep(3000);
  });
  await theme("nord-v2"); await sleep(600);
  // full control: ai-mirror's amber mark while an agent asks, the red mark while it drives
  await record("fullcontrol", 10000, async () => {
    await ev("mirSet({owner:'pending',watching:false}); return 1"); await need("return document.body.classList.contains('mir-pending')", "amber mark"); await sleep(3000);
    await ev("mirSet({owner:'agent',watching:false}); return 1"); await need("return document.body.classList.contains('mir-agent')", "red mark"); await sleep(5500);
  });
  await ev("mirSet({owner:'off',watching:false}); return 1");
}
process.exit(0);
