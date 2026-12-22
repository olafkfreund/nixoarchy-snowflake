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
let id = 0; const pend = new Map(); let onFrame = null;
ws.addEventListener("message", e => { const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  else if (m.method === "Page.screencastFrame") { send("Page.screencastFrameAck", { sessionId: m.params.sessionId }); if (onFrame) onFrame(m.params); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
// the wording app/privacy.py refuse() returns, for a made-up password manager in the area
const REFUSAL = "a password manager is visible in that area, so nothing was captured. Capture a specific region that excludes it, or ask the user to close it. This matches on window class and title, so it misses things and it misfires.";
const W = 720, H = 460;   // every scene: the companion plus room for a card, at 2x
const view = (w = W, h = H) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: false });
const need = async (js, what) => { for (let i = 0; i < 20; i++) { if (await ev(js)) return; await sleep(150); }
  console.error(`${what}: not drawn as expected, nothing recorded`, process.env.SHOWCASE_DEBUG ? await ev(process.env.SHOWCASE_DEBUG) : ""); process.exit(1); };
const shot = async (name, h) => { const r = await send("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 340, height: h, scale: 1 } });
  writeFileSync(`${stills}/${name}.png`, Buffer.from(r.result.data, "base64")); console.log("wrote", `${name}.png`); };

// record(name, ms, during): screencast frames with their timestamps, then one mp4 at a steady 30 fps
async function record(name, ms, during) {
  const dir = `${scenes}/${name}-frames`; rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
  const got = [];
  onFrame = p => { const f = `${dir}/${String(got.length).padStart(5, "0")}.png`; writeFileSync(f, Buffer.from(p.data, "base64")); got.push([f, p.metadata.timestamp]); };
  await send("Page.startScreencast", { format: "png", everyNthFrame: 1, maxWidth: W * 2, maxHeight: H * 2 });   // the 2x pixels, not the 1x default
  const t0 = Date.now(); if (during) await during(); const left = ms - (Date.now() - t0); if (left > 0) await sleep(left);
  await send("Page.stopScreencast"); onFrame = null;
  if (got.length < 2) { console.error(`${name}: no frames`); process.exit(1); }
  const list = got.map(([f, ts], i) => `file '${f}'\nduration ${Math.max(0.001, ((got[i + 1]?.[1] ?? ts + 1 / 30) - ts)).toFixed(4)}`).join("\n") + `\nfile '${got.at(-1)[0]}'\n`;
  writeFileSync(`${dir}/list.txt`, list);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", `${dir}/list.txt`, "-vf", "fps=30,format=yuv420p",
    "-c:v", "libx264", "-crf", "16", `${scenes}/${name}.mp4`]);
  rmSync(dir, { recursive: true, force: true });
  console.log("wrote", `${name}.mp4 (${got.length} frames, ${(ms / 1000).toFixed(1)} s)`);
}

await send("Page.enable"); await view(340);
await send("Page.navigate", { url }); await sleep(4500);
await ev("setInterval(()=>{ nextFidAt=1e15; },50); await post('/api/settings',{idle_mode:'off'}); return 1");
await ev("clearTimeout(chipT); chip.className=''; return 1");   // the "no voice engine" chip: a throwaway home has none
// made-up answers for everything that would reach a server, agent or phone
await ev(`window.__said=[]; const say0=say; say=(m,...a)=>{ __said.push(String(m)); return say0(m,...a); }; sfx=()=>{};
  window.__answer='Your tests pass, and the build is green. Want me to open a pull request?';
  const f0=window.fetch.bind(window);
  window.fetch=async(u,o)=>{ const s=String(u);
    if(/\\/api\\/ask/.test(s)) return new Response('data: '+JSON.stringify({t:'result',text:__answer})+'\\n\\ndata: {"t":"done"}\\n\\n',{headers:{'X-Nixi-Route':'agent'}});
    if(/\\/api\\/(notify|approve|quick|capture|consent)/.test(s)) return new Response('{}');
    return f0(u,o); }; return 1`);

// stills: the six characters with no picture yet (the first six are made by capture.mjs)
const ALL = await ev("return Object.keys(CHARACTERS)");
if (ALL.length !== 12) { console.error(`expected 12 characters, found ${ALL.length}`); process.exit(1); }
for (const c of ["moth", "deep-sea-diver", "pocket-storm", "porcelain-ghost", "ember", "wax-seal"]) {
  await ev(`setCharacter(${JSON.stringify(c)}); nextBlink=performance.now()+1e9; blinkAt=-1e9; return 1`);
  await need(`return BODY===CHARACTERS[${JSON.stringify(c)}] && document.querySelector("#body>path.ball").getAttribute("d")===CHARACTERS[${JSON.stringify(c)}].ball`, `character ${c}`); await sleep(2500); await shot(`char-${c}`, 320);
}

await view(); await sleep(800);   // the new size reaches the page before the first scene records
const layout = () => ev("window.nixiLayout(0,0); return 1");
// 1. faces: all twelve, then a few moods and skins
await record("faces", 9000, async () => {
  for (const c of ALL) { await ev(`setCharacter(${JSON.stringify(c)}); return 1`); await need(`return BODY===CHARACTERS[${JSON.stringify(c)}] && document.querySelector("#body>path.ball").getAttribute("d")===CHARACTERS[${JSON.stringify(c)}].ball`, c); await sleep(450); }
  await ev("setCharacter('snowflake'); return 1");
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
process.exit(0);
