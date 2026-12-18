// Pins the page side of meeting-quiet gates (#215 step 3).
//   node tests/meeting_quiet_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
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
  window.__oscStarts = 0; window.__bufStarts = 0; window.__stoppedNodes = 0;
  window.__audioPlays = 0; window.__audioPauses = 0;
  window.__ttsFetches = 0; window.__sayFetches = 0;
  window.__shushCalls = 0; window.__karaCalls = [];

  const mkNode = (kind) => ({
    type: 'sine',
    frequency: { value: 0, setValueAtTime(){}, exponentialRampToValueAtTime(){} },
    gain: { value: 1, setValueAtTime(){}, exponentialRampToValueAtTime(){}, linearRampToValueAtTime(){} },
    buffer: null,
    onended: null,
    connect(){ return this; },
    start(){ if(kind==='osc') window.__oscStarts++; else window.__bufStarts++; },
    stop(){ window.__stoppedNodes++; if(this.onended) this.onended(); }
  });
  window.AudioContext = window.webkitAudioContext = function(){
    return {
      state: 'running', currentTime: 0, sampleRate: 44100, destination: {},
      resume(){ return Promise.resolve(); },
      createOscillator(){ return mkNode('osc'); },
      createGain(){ return { gain: { value: 1, setValueAtTime(){}, exponentialRampToValueAtTime(){}, linearRampToValueAtTime(){} }, connect(){ return this; } }; },
      createBuffer(ch, len, sr){ return { getChannelData(){ return new Float32Array(len); } }; },
      createBufferSource(){ return mkNode('buf'); }
    };
  };
  if (typeof actx !== 'undefined') actx = null;
  if (typeof info !== 'undefined') info.sfx = true;

  window.Audio = function(src){
    return {
      src, paused: true,
      play(){ this.paused = false; window.__audioPlays++; return Promise.resolve(); },
      pause(){ this.paused = true; window.__audioPauses++; }
    };
  };

  window.__resolvePendingPreview = null;
  const f0 = window.fetch.bind(window);
  window.fetch = async (u, o) => {
    const s = String(u);
    if (/\\/api\\/tts/.test(s)) { window.__ttsFetches++; return new Response(new Blob(['fake-audio']), { status: 200 }); }
    if (/\\/api\\/say/.test(s)) { window.__sayFetches++; return new Response('{}', { status: 200 }); }
    if (/\\/api\\/eleven-preview/.test(s) || /\\/api\\/tts-preview/.test(s) || /preview/.test(s)) {
      if (window.__holdPreview) {
        await new Promise(r => { window.__resolvePendingPreview = r; });
      }
      return new Response(new Blob(['fake-preview']), { status: 200 });
    }
    if (/\\/api\\/ask/.test(s)) {
      return new Response('data: {"t":"result","text":"Quiet reply text"}\\n\\ndata: {"t":"done"}\\n\\n', { headers: { 'X-Nixi-Route': 'agent' } });
    }
    return f0(u, o);
  };

  const origShush = shush;
  shush = (...a) => { window.__shushCalls++; return origShush(...a); };
  const origKara = karaNow;
  karaNow = (txt, ...a) => { window.__karaCalls.push(String(txt)); return origKara(txt, ...a); };

  window.resetCounters = () => {
    window.__oscStarts = 0; window.__bufStarts = 0; window.__stoppedNodes = 0;
    window.__audioPlays = 0; window.__audioPauses = 0;
    window.__ttsFetches = 0; window.__sayFetches = 0;
    window.__shushCalls = 0; window.__karaCalls = [];
  };
  return 1;
`);

// 1. situation {meeting: true, quiet: "meeting"} gates sfx, enqueue, previewEleven; send() still renders text
{
  const r = await ev(`
    resetCounters();
    onEvent({ t: 'situation', meeting: true, phone_call: false, quiet: "meeting" });
    sfx('wake'); sfx('ok'); sfx('remind');
    enqueue('hello');
    await previewEleven();
    const chip = document.querySelector('#chip')?.textContent?.trim() || '';
    const pill = document.querySelector('#barPill')?.textContent?.trim() || '';
    return { osc: window.__oscStarts, buf: window.__bufStarts, tts: window.__ttsFetches, say: window.__sayFetches, plays: window.__audioPlays, chip, pill };
  `);
  eq(r.osc, 0, "quiet meeting: sfx makes no oscillator start");
  eq(r.buf, 0, "quiet meeting: sfx makes no buffer start");
  eq(r.tts, 0, "quiet meeting: enqueue makes no /api/tts fetch");
  eq(r.say, 0, "quiet meeting: enqueue makes no /api/say fetch");
  eq(r.plays, 0, "quiet meeting: previewEleven makes no Audio.play");
  check(r.chip.includes("Quiet: meeting"), "chip shows Quiet: meeting", r.chip);
  check(r.pill.includes("Quiet: meeting"), "barPill shows Quiet: meeting", r.pill);
}

// 2. captioned enqueue during quiet still shows words through karaNow
{
  const r = await ev(`
    resetCounters();
    onEvent({ t: 'situation', meeting: true, phone_call: false, quiet: "meeting" });
    enqueue('caption words here', { cap: true });
    return { kara: window.__karaCalls, tts: window.__ttsFetches };
  `);
  check(r.kara.some(k => k.includes('caption words here')), "captioned enqueue shows words through karaNow", r.kara);
  eq(r.tts, 0, "captioned enqueue during quiet makes no /api/tts fetch");
}

// 3. chip/barPill labels for recording and call
{
  const r = await ev(`
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: "recording" });
    const recChip = document.querySelector('#chip')?.textContent?.trim() || '';
    const recPill = document.querySelector('#barPill')?.textContent?.trim() || '';
    onEvent({ t: 'situation', meeting: false, phone_call: true, quiet: "call" });
    const callChip = document.querySelector('#chip')?.textContent?.trim() || '';
    const callPill = document.querySelector('#barPill')?.textContent?.trim() || '';
    return { recChip, recPill, callChip, callPill };
  `);
  check(r.recChip.includes("Quiet: recording"), "chip shows Quiet: recording", r.recChip);
  check(r.recPill.includes("Quiet: recording"), "barPill shows Quiet: recording", r.recPill);
  check(r.callChip.includes("Quiet: call"), "chip shows Quiet: call", r.callChip);
  check(r.callPill.includes("Quiet: call"), "barPill shows Quiet: call", r.callPill);
}

// 4. edge: shush(), playing preview paused, late-resolving preview never plays, scheduled sfx node stopped
{
  const r = await ev(`
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null });
    resetCounters();
    sfx('ok');
    prevAudio = new Audio('blob:playing');
    prevAudio.paused = false;
    window.__holdPreview = true;
    const lateP = previewEleven();
    // Now trigger the edge
    onEvent({ t: 'situation', meeting: true, phone_call: false, quiet: "meeting" });
    window.__holdPreview = false;
    if (window.__resolvePendingPreview) window.__resolvePendingPreview();
    await lateP;
    return {
      shush: window.__shushCalls,
      pauses: window.__audioPauses,
      plays: window.__audioPlays,
      stopped: window.__stoppedNodes
    };
  `);
  check(r.shush >= 1, "edge: shush() runs", r.shush);
  check(r.pauses >= 1, "edge: playing preview is paused", r.pauses);
  eq(r.plays, 0, "edge: late-resolving preview never plays");
  check(r.stopped >= 1, "edge: scheduled sfx node is stopped", r.stopped);
}

// 5. queues: notification and agent summary arriving during quiet, and one queued before edge, drain after quiet as text with no sound
{
  const r = await ev(`
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null });
    resetCounters();
    // Queue one before the edge
    if (typeof notifyQ !== 'undefined') notifyQ.push({ text: 'pre-edge note', title: 'Pre' });
    // Edge
    onEvent({ t: 'situation', meeting: true, phone_call: false, quiet: "meeting" });
    // Arrive during quiet
    if (typeof notifyQ !== 'undefined') notifyQ.push({ text: 'during-quiet note', title: 'During' });
    if (typeof agentQ !== 'undefined') agentQ.push({ text: 'during-quiet agent', title: 'Agent' });
    // End quiet
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null });
    if (typeof drainQueues === 'function') drainQueues();
    await new Promise(res => setTimeout(res, 100));
    return { tts: window.__ttsFetches, say: window.__sayFetches, osc: window.__oscStarts };
  `);
  eq(r.tts, 0, "queued items from quiet drain with no /api/tts");
  eq(r.say, 0, "queued items from quiet drain with no /api/say");
  eq(r.osc, 0, "queued items from quiet drain with no sfx");
}

// 6. after {quiet: null}, sfx('ok') plays again
{
  const r = await ev(`
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null });
    resetCounters();
    sfx('ok');
    return { osc: window.__oscStarts, buf: window.__bufStarts };
  `);
  check(r.osc + r.buf > 0, "after quiet:null, sfx('ok') plays again", r);
}

ws.close();
console.log(fails.length ? `FAIL ${fails.length} (${fails.join("; ")})` : "PASS");
process.exit(fails.length ? 1 : 0);
