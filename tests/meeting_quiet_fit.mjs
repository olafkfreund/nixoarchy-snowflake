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
  window.__speechChecks = 0; window.__textChecks = 0; window.__textGo = true; window.__textNo = []; window.__holdText = false;
  window.__heldShows = 0; window.__holdSpeech = false;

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
    if (s === '/api/agent-say/check') {
      const b = JSON.parse((o && o.body) || '{}');
      if (b.text !== true) { window.__speechChecks++; if (window.__holdSpeech) await new Promise(r => { window.__releaseSpeech = r; });
        return new Response(window.__serverMeeting ? '{"go":false,"held":true}' : '{"go":true}'); }
      window.__textChecks++;
      if (window.__holdText) await new Promise(r => { window.__releaseText = r; });
      return new Response(JSON.stringify({ go: window.__textGo !== false && !window.__textNo.includes(b.from) }));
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
    window.__speechChecks = 0; window.__textChecks = 0; window.__heldShows = 0;
  };
  const cq = capQuiet;
  capQuiet = (...a) => { window.__heldShows++; return cq(...a); };
  const pn = performance.now.bind(performance);
  window.__skew = 0;
  performance.now = () => pn() + window.__skew;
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
    clearTimeout(chipT); chipT=null;
    busy=true; workT0=performance.now(); workWhat='Reading app.py';
    workChip();
    const workChipLabel=document.querySelector('#chip').textContent;
    busy=false;
    onEvent({t:'attention',kind:'ask',from:'codex',name:'Codex',text:'needs your input'});
    const attentionChip=document.querySelector('#chip');
    const attentionLabel=attentionChip.textContent, attentionAction=attentionChip.classList.contains('act');
    tick("couldn't copy", true);
    workChip();                                                              // (runs on its own while busy; must not cut the message)
    const tickShown=document.querySelector('#chip').textContent;
    clearTimeout(chipT); chipT=null; chip.className=''; workChip();          // (what tick's timer does when it ends)
    const tickAfter=document.querySelector('#chip').textContent;
    return { tickShown, tickAfter, osc: window.__oscStarts, buf: window.__bufStarts, tts: window.__ttsFetches, say: window.__sayFetches,
             plays: window.__audioPlays, chip, pill, workChipLabel,
             attentionLabel, attentionAction };
  `);
  eq(r.osc, 0, "quiet meeting: sfx makes no oscillator start");
  eq(r.buf, 0, "quiet meeting: sfx makes no buffer start");
  eq(r.tts, 0, "quiet meeting: enqueue makes no /api/tts fetch");
  eq(r.say, 0, "quiet meeting: enqueue makes no /api/say fetch");
  eq(r.plays, 0, "quiet meeting: previewEleven makes no Audio.play");
  check(r.chip.includes("Quiet: meeting"), "chip shows Quiet: meeting", r.chip);
  check(r.pill.includes("Quiet: meeting"), "barPill shows Quiet: meeting", r.pill);
  eq(r.workChipLabel, "Quiet: meeting", "working chip preserves the quiet label");
  check(r.attentionLabel.includes("needs your input"), "attention text still shows during quiet", r.attentionLabel);
  eq(r.tickShown, "couldn't copy", "a short chip message still shows during quiet");
  eq(r.tickAfter, "Quiet: meeting", "the quiet label returns when the chip message ends");
  eq(r.attentionAction, false, "quiet chip does not become an attention action");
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
    hiddenNow=false; info.hover=false; muted=false; info.notify_sound=true; info.notify_speak=['chat'];
    busy=true;
    onEvent({t:'notify',key:'quiet-before',category:'chat',app:'Fixture',summary:'Before edge note'});
    onEvent({ t: 'situation', meeting: true, phone_call: false, quiet: "meeting" });
    onEvent({t:'notify',key:'quiet-during',category:'chat',app:'Fixture',summary:'During quiet note'});
    onEvent({t:'agent_say',from:'codex',name:'Codex',turn:'quiet-fit',text:'During quiet agent summary'});
    notifyAt=performance.now()+3000; // a held summary waits for notifyAt like the rows (#216)
    onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null });
    busy=false;
    await new Promise(res => setTimeout(res, 350));
    const early=himEl.textContent;
    const rows=notifyQ.splice(0);   // (the rows are drained by hand below: let the summary take the caption first)
    notifyAt=0;
    await new Promise(res => setTimeout(res, 700));
    const agent=himEl.textContent;
    for(const x of rows){ x.rt=performance.now(); notifyQ.push(x); }
    shush(); // Isolate the notification drain even when the agent speech gate is broken.
    notifyAt=0; notifyDrain(performance.now());
    const before=himEl.textContent;
    shush();
    notifyAt=0; notifyDrain(performance.now());
    const during=himEl.textContent;
    await Promise.resolve();
    return { tts: window.__ttsFetches, say: window.__sayFetches, osc: window.__oscStarts, buf: window.__bufStarts,
             agent, early, before, during };
  `);
  eq(r.tts, 0, "queued items from quiet drain with no /api/tts");
  eq(r.say, 0, "queued items from quiet drain with no /api/say");
  eq(r.osc, 0, "queued items from quiet drain with no sfx");
  eq(r.buf, 0, "queued items from quiet drain with no buffer starts");
  check(!r.early.includes("During quiet agent summary"), "held summary waits for notifyAt", r.early);
  check(r.agent.includes("During quiet agent summary"), "quiet agent summary renders after quiet", r.agent);
  check(r.before.includes("Before edge note"), "notification queued before the edge renders", r.before);
  check(r.during.includes("During quiet note"), "notification queued during quiet renders", r.during);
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

// 7. #216: held agent summaries in a meeting or call show as text, never spoken, never stale, paced, never unseen
{
  const r = await ev(`
    const wait = ms => new Promise(res => setTimeout(res, ms));
    const B = document.body.classList;
    const sit = (o) => onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null, dnd: false, locked: false, fullscreen: false, ...o });
    const meet = (o) => sit({ meeting: true, quiet: 'meeting', ...o });
    const release = () => { const f = window.__releaseText; window.__releaseText = null; if (f) f(); };
    const fresh = () => { window.__holdText = false; release(); agentQ.length = 0; agentCur = null; notifyQ.length = 0; notifyAt = 0; himEl.textContent = '';
      B.remove('pnl', 'bar', 'appr', 'peek'); hiddenNow = false; busy = false; info.hover = false; muted = false;
      window.__textGo = true; window.__textNo = []; window.__holdText = false; window.__skew = 0; restore(60000, false); resetCounters(); };
    const say = (from, text, o) => onEvent({ t: 'agent_say', from, name: from, turn: 'fit-' + text, text, kind: 'short', ...o });
    const counts = () => ({ speech: window.__speechChecks, say: window.__sayFetches, tts: window.__ttsFetches, kara: window.__karaCalls.length,
      osc: window.__oscStarts, buf: window.__bufStarts, plays: window.__audioPlays });
    const sound = () => window.__speechChecks + window.__sayFetches + window.__ttsFetches + window.__oscStarts + window.__bufStarts + window.__audioPlays;
    const out = {};

    fresh(); meet(); say('codex', 'Meeting held one', { quiet: true }); await wait(900);
    out.meeting = { shown: himEl.textContent, sound: sound(), text: window.__textChecks };

    fresh(); sit({ phone_call: true, quiet: 'call' }); say('agy', 'Call held one', { quiet: true }); await wait(900);
    out.call = { shown: himEl.textContent, sound: sound() };

    fresh(); meet(); B.add('pnl'); say('claude', 'Panel held one', { quiet: true }); await wait(600);
    window.__skew = 3600000; await wait(600);
    out.panel = { during: himEl.textContent, queued: agentQ.length };
    B.remove('pnl'); await wait(900);
    out.panel.after = himEl.textContent; out.panel.sound = sound();

    fresh(); sit(); busy = true; say('claude', 'Pre one'); say('claude', 'Pre two'); meet();
    out.pre = { queue: agentQ.map(x => x.text + ':' + x.quiet) }; busy = false; await wait(900);
    out.pre.shown = himEl.textContent; out.pre.sound = sound();

    fresh(); meet({ dnd: true }); say('codex', 'Dnd held one', { quiet: true }); await wait(900);
    out.dnd = { during: himEl.textContent, queued: agentQ.length }; meet(); await wait(900);
    out.dnd.after = himEl.textContent; out.dnd.sound = sound();

    fresh(); meet(); busy = true;
    say('claude', 'C one', { quiet: true }); say('codex', 'X one', { quiet: true }); say('agy', 'A one', { quiet: true }); say('claude', 'C two', { quiet: true });
    out.pace = { queue: agentQ.map(x => x.text), seen: [] }; busy = false;
    for (let i = 0; i < 3; i++) { await wait(900); out.pace.seen.push(himEl.textContent); out.pace['gap' + i] = Math.round(notifyAt - performance.now());
      if (i === 0) { await wait(1500); out.pace.held = himEl.textContent;
        onEvent({ t: 'notify', key: 'fit-row', category: 'chat', app: 'Fixture', summary: 'Row mid summary' }); out.pace.row = himEl.textContent;
        notifyQ.length = 0; }   // (the row waits; drop it so the next summary is what the gap frees)
      notifyAt = 0; }
    out.pace.sound = sound();

    fresh(); meet(); setIdle('peek'); say('codex', 'Peek held one', { quiet: true }); await wait(1500);
    out.peek = { shown: himEl.textContent, display: getComputedStyle(document.querySelector('#cap')).display, peek: B.contains('peek') };

    fresh(); meet(); window.__textGo = false; say('codex', 'Retry one', { quiet: true }); await wait(900);
    out.retry = { during: himEl.textContent, queued: agentQ.length };
    window.__textGo = true; agentQ.forEach(x => x.retryAt = 0); await wait(900);
    out.retry.after = himEl.textContent; out.retry.shows = window.__heldShows; await wait(600); out.retry.shows2 = window.__heldShows;

    fresh(); meet(); window.__textNo = ['claude']; say('claude', 'Muted one', { quiet: true }); say('codex', 'Codex one', { quiet: true }); await wait(1200);
    out.muted = { shown: himEl.textContent, left: agentQ.map(x => x.from) };

    fresh(); meet(); window.__holdText = true; say('codex', 'Deferred one', { quiet: true }); await wait(600);
    B.add('pnl'); release(); await wait(200);
    out.defer = { panel: himEl.textContent, queued: agentQ.length };
    window.__holdText = true; B.remove('pnl'); await wait(600);
    meet({ dnd: true }); release(); await wait(200); out.defer.dnd = himEl.textContent;
    window.__holdText = true; meet(); await wait(600);
    say('codex', 'Deferred two', { quiet: true }); release(); await wait(200);
    out.defer.replaced = himEl.textContent; window.__holdText = false; release(); await wait(900);
    out.defer.after = himEl.textContent; out.defer.sound = sound();

    fresh(); sit(); say('claude', 'Spoken one'); await wait(2500);
    out.spoken = counts(); shush();
    fresh(); sit(); agentQ.push({ from: 'claude', text: 'Stale one', turn: 'fit-stale', at: performance.now() - 121000, quiet: false }); await wait(900);
    out.stale = { speech: window.__speechChecks, queued: agentQ.length };
    fresh(); sit(); agentLog.push({ from: 'codex', name: 'codex', turn: 'fit-replay', text: 'Replay one', kind: 'short', at: performance.now(), quiet: true });
    const btn = document.createElement('button'); btn.dataset.areplay = 'fit-replay'; setEl.appendChild(btn); btn.click(); btn.remove(); await wait(2500);
    out.replay = counts(); shush(); await wait(300);
    fresh(); meet(); B.add('pw'); say('codex', 'Password held', { quiet: true }); await wait(900);
    out.pw = { during: himEl.textContent, queued: agentQ.length }; B.remove('pw'); await wait(900); out.pw.after = himEl.textContent;

    fresh(); sit(); window.__holdSpeech = true; say('claude', 'Asking one'); await wait(600);
    meet(); window.__holdSpeech = false; const rs = window.__releaseSpeech; window.__releaseSpeech = null; if (rs) rs(); await wait(1200);
    out.asking = { shown: himEl.textContent, say: window.__sayFetches + window.__ttsFetches, queued: agentQ.length };

    fresh(); meet(); say('codex', 'Behind one', { quiet: true }); sit(); info.hover = true;
    agentLog.push({ from: 'agy', name: 'agy', turn: 'fit-front', text: 'Front one', kind: 'short', at: performance.now(), quiet: false });
    const b3 = document.createElement('button'); b3.dataset.areplay = 'fit-front'; setEl.appendChild(b3); b3.click(); b3.remove(); await wait(1500);
    out.front = { speech: window.__speechChecks }; info.hover = false; shush(); await wait(300);

    fresh(); sit(); window.__holdSpeech = true; say('claude', 'Server first'); await wait(600);
    window.__serverMeeting = true; window.__holdSpeech = false; { const f = window.__releaseSpeech; window.__releaseSpeech = null; if (f) f(); } await wait(300);
    meet(); window.__serverMeeting = false; await wait(1200);
    out.serverFirst = { shown: himEl.textContent, say: window.__sayFetches + window.__ttsFetches };

    fresh(); meet(); B.add('hover'); say('codex', 'Hover held', { quiet: true }); await wait(900);
    out.hover = { during: himEl.textContent, queued: agentQ.length }; B.remove('hover'); await wait(900); out.hover.after = himEl.textContent;

    fresh(); sit(); say('codex', 'Panel head', { quiet: true }); B.add('pnl'); say('agy', 'Ordinary behind');
    await wait(1500); out.pass = { speech: window.__speechChecks, held: agentQ.map(x => x.text) }; B.remove('pnl'); shush(); await wait(300);

    fresh(); sit(); window.__holdSpeech = true; say('claude', 'Older asking'); await wait(600);
    window.__serverMeeting = true; say('claude', 'Newer held', { quiet: true }); B.add('pnl');
    window.__holdSpeech = false; { const f = window.__releaseSpeech; window.__releaseSpeech = null; if (f) f(); } await wait(300);
    out.newest = { queue: agentQ.map(x => x.text) }; window.__serverMeeting = false; B.remove('pnl');

    fresh(); meet(); say('codex', 'Long. '.repeat(85), { quiet: true }); await wait(900);
    const capEl = document.querySelector('#cap'); await wait(7000);
    out.long = { shown: himEl.textContent.length, off: capEl.classList.contains('off') };

    fresh(); meet(); agentLog.push({ from: 'agy', name: 'agy', turn: 'fit-replay2', text: 'Replay two', kind: 'short', at: performance.now(), quiet: false });
    const b2 = document.createElement('button'); b2.dataset.areplay = 'fit-replay2'; setEl.appendChild(b2); b2.click(); b2.remove(); await wait(900);
    out.replayMeeting = { shown: himEl.textContent, sound: sound(), ...counts() };
    fresh(); sit();
    return out;
  `);
  check(r.meeting.shown.includes("Meeting held one") && r.meeting.sound === 0 && r.meeting.text >= 1, "#216 meeting: held summary shows as text, silently, after a text check", r.meeting);
  check(r.call.shown.includes("Call held one") && r.call.sound === 0, "#216 call: held summary shows as text, silently", r.call);
  check(!r.panel.during.includes("Panel held one") && r.panel.queued === 1, "#216 panel open: held summary stays queued, also 60 min on", r.panel);
  check(r.panel.after.includes("Panel held one") && r.panel.sound === 0, "#216 panel closed: it shows, silently", r.panel);
  eq(r.pre.queue, ["Pre two:true"], "#216 meeting edge: queued summaries turn held, newest per agent");
  check(r.pre.shown.includes("Pre two") && r.pre.sound === 0, "#216 the converted summary shows silently", r.pre);
  check(!r.dnd.during.includes("Dnd held one") && r.dnd.queued === 1, "#216 meeting plus DND: it waits", r.dnd);
  check(r.dnd.after.includes("Dnd held one") && r.dnd.sound === 0, "#216 DND over, meeting on: it shows silently", r.dnd);
  eq(r.pace.queue, ["X one", "A one", "C two"], "#216 a newer held summary replaces the same agent's older one");
  check(r.pace.seen[0].includes("X one") && r.pace.seen[1].includes("A one") && r.pace.seen[2].includes("C two"), "#216 backlog shows one at a time", r.pace.seen);
  check(r.pace.gap0 >= 5000 && r.pace.held.includes("X one"), "#216 a shown summary holds the caption about 6 s", r.pace);
  check(r.pace.row.includes("X one"), "#216 a row arriving mid-summary is not drawn over it", r.pace.row);
  eq(r.pace.sound, 0, "#216 backlog makes no sound");
  check(r.peek.shown.includes("Peek held one") && r.peek.display !== "none" && !r.peek.peek, "#216 idle peek: restored, then shown visibly", r.peek);
  check(!r.retry.during.includes("Retry one") && r.retry.queued === 1, "#216 a refused text check keeps it queued", r.retry);
  check(r.retry.after.includes("Retry one") && r.retry.shows === 1 && r.retry.shows2 === 1, "#216 then go: exactly one silent show", r.retry);
  check(r.muted.shown.includes("Codex one") && r.muted.left.join() === "claude", "#216 a refused agent never blocks the others", r.muted);
  check(!r.defer.panel.includes("Deferred one") && r.defer.queued === 1, "#216 panel opened during the check: not shown", r.defer);
  check(!r.defer.dnd.includes("Deferred one"), "#216 DND started during the check: not shown", r.defer.dnd);
  check(!r.defer.replaced.includes("Deferred one"), "#216 replaced during the check: the old one is not shown", r.defer.replaced);
  check(r.defer.after.includes("Deferred two") && r.defer.sound === 0, "#216 the newer one shows, silently", r.defer);
  check(r.spoken.speech === 1 && r.spoken.say + r.spoken.tts >= 1, "#216 not quiet: a fresh summary asks the speech check once and speaks", r.spoken);
  check(r.stale.speech === 0 && r.stale.queued === 0, "#216 not quiet: a 121 s old summary is dropped", r.stale);
  check(r.replay.speech === 1 && r.replay.say + r.replay.tts >= 1, "#216 a replay outside a meeting is spoken", r.replay);
  check(r.replayMeeting.shown.includes("Replay two") && r.replayMeeting.sound === 0, "#216 a replay in a meeting is text only", r.replayMeeting);
  check(!r.pw.during.includes("Password held") && r.pw.queued === 1 && r.pw.after.includes("Password held"), "#216 password prompt: held summary waits, then shows", r.pw);
  check(r.asking.shown.includes("Asking one") && r.asking.say === 0, "#216 a summary still asking to speak when a meeting starts shows as text", r.asking);
  eq(r.front.speech, 1, "#216 an ordinary replay at the head is not starved by a held one behind it");
  check(r.serverFirst.shown.includes("Server first") && r.serverFirst.say === 0, "#216 the server's meeting answer comes before the situation event: shown as text", r.serverFirst);
  check(!r.hover.during.includes("Hover held") && r.hover.queued === 1 && r.hover.after.includes("Hover held"), "#216 hover-hidden caption: held summary waits, then shows", r.hover);
  check(r.pass.speech === 1 && r.pass.held.join() === "Panel head", "#216 a held head that cannot show lets an ordinary summary go", r.pass);
  eq(r.newest.queue, ["Newer held"], "#216 a refused older summary never replaces the agent's newer held one");
  check(r.long.shown > 400 && !r.long.off, "#216 a long held summary stays up for its reading time", r.long);
}

// 8. #216: nudges in a meeting or call show as text and keep their chip, never spoken, never stale, never unseen
{
  const r = await ev(`
    const wait = ms => new Promise(res => setTimeout(res, ms));
    const B = document.body.classList;
    const sit = (o) => onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null, dnd: false, locked: false, fullscreen: false, ...o });
    const meet = (o) => sit({ meeting: true, quiet: 'meeting', ...o });
    const fresh = () => { nudgeQ.clear(); notifyQ.length = 0; notifyAt = 0; himEl.textContent = ''; remClose(); window.__skew = 0;
      B.remove('pnl', 'bar', 'appr', 'peek', 'hover', 'calm'); hiddenNow = false; busy = false; info.hover = false; muted = false;
      lastSpokeAt = -1e9; restore(60000, false); resetCounters(); };
    const nudge = (o) => onEvent({ t: 'nudge', speak: true, wait: 600, ...o });
    const sound = () => window.__sayFetches + window.__ttsFetches + window.__oscStarts + window.__bufStarts + window.__audioPlays + window.__karaCalls.length;
    const out = {};

    fresh(); sit(); notifyAt = performance.now() + 1e9;
    nudge({ kind: 'break', id: 7, text: 'Stretch keep', keep: true }); meet();
    window.__skew = 700000; notifyAt = 0; nudgeDrain(performance.now());
    out.keep = { shown: himEl.textContent, chip: !remEl.hidden, sound: sound() };

    fresh(); meet(); nudge({ kind: 'water', id: 8, text: 'Water held', held: true, wait: null });
    out.water = { shown: himEl.textContent, chip: !remEl.hidden, sound: sound() };

    fresh(); sit(); B.add('pnl'); nudge({ kind: 'ram', text: 'Held ram', held: true, wait: null });
    out.panel = { during: himEl.textContent, queued: nudgeQ.has('ram') };
    meet(); B.remove('pnl'); nudgeDrain(performance.now());
    out.panel.after = himEl.textContent; out.panel.sound = sound();

    fresh(); meet(); setIdle('peek'); nudge({ kind: 'cpu', text: 'Held cpu', held: true, wait: null });
    out.peek = { shown: himEl.textContent, peek: B.contains('peek'), display: getComputedStyle(document.querySelector('#cap')).display, sound: sound() };

    fresh(); meet(); B.add('pnl'); nudge({ kind: 'water', id: 9, text: 'Late keep', held: true, keep: true, wait: 1 });
    window.__skew = 5000; nudgeDrain(performance.now()); out.late = { queued: nudgeQ.has('water') };
    B.remove('pnl'); nudgeDrain(performance.now()); out.late.after = himEl.textContent; window.__skew = 0;

    fresh(); meet(); B.add('pnl'); nudge({ kind: 'swap', text: 'Blocked held', held: true, wait: null }); sit();
    nudge({ kind: 'net', text: 'Ordinary after', speak: false, wait: 600 }); nudgeDrain(performance.now());
    out.passN = { shown: himEl.textContent, left: [...nudgeQ.keys()] }; B.remove('pnl');

    fresh(); meet(); B.add('hover'); nudge({ kind: 'mem', text: 'Hover nudge', held: true, wait: null });
    out.hoverN = { during: himEl.textContent, queued: nudgeQ.has('mem') }; B.remove('hover'); nudgeDrain(performance.now()); out.hoverN.after = himEl.textContent;

    fresh(); meet(); B.add('pw'); nudge({ kind: 'disk', text: 'Held disk', held: true, wait: null });
    out.pw = { during: himEl.textContent, queued: nudgeQ.has('disk') }; B.remove('pw'); nudgeDrain(performance.now()); out.pw.after = himEl.textContent;

    fresh(); meet({ dnd: true }); nudge({ kind: 'news', text: 'Held news', held: true, wait: null });
    out.dnd = { during: himEl.textContent, queued: nudgeQ.has('news') };
    meet(); nudgeDrain(performance.now());
    out.dnd.after = himEl.textContent; out.dnd.sound = sound();
    fresh(); sit();
    return out;
  `);
  check(r.keep.shown.includes("Stretch keep") && r.keep.chip && r.keep.sound === 0, "#216 a keep nudge queued before the meeting outlives its wait and shows with its chip, silently", r.keep);
  check(r.water.shown.includes("Water held") && r.water.chip && r.water.sound === 0, "#216 a held nudge in a meeting shows text and chip, silently", r.water);
  check(!r.panel.during.includes("Held ram") && r.panel.queued, "#216 a held nudge before the situation event, panel open: stays queued", r.panel);
  check(r.panel.after.includes("Held ram") && r.panel.sound === 0, "#216 panel closed: it shows, silently", r.panel);
  check(r.peek.shown.includes("Held cpu") && !r.peek.peek && r.peek.display !== "none" && r.peek.sound === 0, "#216 idle peek: restored, the held nudge shows visibly and silently", r.peek);
  check(!r.dnd.during.includes("Held news") && r.dnd.queued, "#216 meeting plus DND: the nudge waits", r.dnd);
  check(r.dnd.after.includes("Held news") && r.dnd.sound === 0, "#216 DND over: it shows, silently", r.dnd);
  check(r.late.queued && r.late.after.includes("Late keep"), "#216 a keep nudge arriving held after the meeting edge outlives its wait", r.late);
  check(r.passN.shown.includes("Ordinary after") && r.passN.left.join() === "swap", "#216 an ordinary nudge goes past a blocked held one, which stays", r.passN);
  check(!r.hoverN.during.includes("Hover nudge") && r.hoverN.queued && r.hoverN.after.includes("Hover nudge"), "#216 hover-hidden caption: held nudge waits, then shows", r.hoverN);
  check(!r.pw.during.includes("Held disk") && r.pw.queued && r.pw.after.includes("Held disk"), "#216 password prompt: held nudge waits, then shows", r.pw);
}

// 9. #221: DND, lock and fullscreen hold text silently without quiet:true, survive an hour, and show once released
{
  const r = await ev(`
    const wait = ms => new Promise(res => setTimeout(res, ms));
    const B = document.body.classList;
    const sit = (o) => onEvent({ t: 'situation', meeting: false, phone_call: false, quiet: null, dnd: false, locked: false, fullscreen: false, ...o });
    const fresh = () => { shush(); agentQ.length = 0; agentCur = null; nudgeQ.clear(); notifyQ.length = 0; if (notifyRow) notifyClear();
      notifyRow = null; notifyAt = 0; himEl.textContent = ''; remClose(); window.__skew = 0;
      B.remove('pnl', 'bar', 'appr', 'peek', 'hover', 'calm', 'pw'); hiddenNow = false; busy = false; info.hover = false; muted = false;
      info.notify_sound = true; info.notify_speak = ['chat']; lastSpokeAt = -1e9;
      window.__textGo = true; window.__textNo = []; window.__holdText = false; window.__holdSpeech = false; window.__serverMeeting = false;
      restore(60000, false); resetCounters(); };
    const say = (from, text) => onEvent({ t: 'agent_say', from, name: from, turn: 'fit221-' + text, text, kind: 'short' });
    const nudge = (o) => onEvent({ t: 'nudge', speak: true, wait: 600, ...o });
    const sound = () => window.__speechChecks + window.__sayFetches + window.__ttsFetches + window.__oscStarts + window.__bufStarts + window.__audioPlays;
    const out = { during: {}, pre: {}, replay: {}, ntf: {}, nudgeDuring: {}, nudgePre: {}, controls: {} };

    for (const hold of ['dnd', 'locked', 'fullscreen']) {
      fresh(); sit({ [hold]: true });
      say('codex', hold + ' old'); say('codex', hold + ' new');
      await wait(600);
      const during = himEl.textContent, q1 = agentQ.length;
      window.__skew += 3600000;
      await wait(350);
      const duringLate = himEl.textContent, q2 = agentQ.length;
      sit();
      await wait(900);
      const after = himEl.textContent, shows = window.__heldShows;
      await wait(500);
      out.during[hold] = { during, q1, duringLate, q2, after, shows, shows2: window.__heldShows, sound: sound() };

      fresh(); sit(); busy = true;
      say('claude', hold + ' pre1'); say('claude', hold + ' pre2');
      sit({ [hold]: true });
      const queue = agentQ.map(x => x.text + ':' + x.quiet);
      busy = false;
      await wait(600);
      const preDuring = himEl.textContent;
      window.__skew += 3600000;
      sit();
      await wait(900);
      out.pre[hold] = { queue, during: preDuring, after: himEl.textContent, shows: window.__heldShows, sound: sound() };

      fresh(); sit({ [hold]: true });
      const turn = 'fit221-rep-' + hold;
      agentLog.push({ from: 'agy', name: 'agy', turn, text: 'Replay ' + hold, kind: 'short', at: performance.now(), quiet: false });
      const btn = document.createElement('button'); btn.dataset.areplay = turn; setEl.appendChild(btn); btn.click(); btn.remove();
      await wait(600);
      const repDuring = himEl.textContent, repQ = agentQ.map(x => x.text + ':' + x.quiet);
      sit();
      await wait(900);
      out.replay[hold] = { during: repDuring, queue: repQ, after: himEl.textContent, shows: window.__heldShows, sound: sound() };
    }

    // overlapping display holds: DND -> DND+locked -> locked -> fullscreen -> clear
    fresh(); sit({ dnd: true });
    say('claude', 'Overlap old'); say('claude', 'Overlap new');
    sit({ dnd: true, locked: true }); await wait(400); const s1 = himEl.textContent;
    sit({ locked: true }); await wait(600); const s2 = himEl.textContent;
    sit({ fullscreen: true }); await wait(600); const s3 = himEl.textContent;
    window.__skew += 3600000;
    sit(); await wait(900);
    const sAfter = himEl.textContent, sShows = window.__heldShows;
    await wait(500);
    out.overlap = { during: [s1, s2, s3], after: sAfter, shows: sShows, shows2: window.__heldShows, sound: sound() };

    // overlapping meeting + locked: waits while locked, then shows silently while meeting continues (#216 preserved)
    fresh(); sit({ meeting: true, quiet: 'meeting', locked: true });
    say('codex', 'Meet plus lock');
    await wait(600);
    const mlDuring = himEl.textContent, mlQ = agentQ.length;
    sit({ meeting: true, quiet: 'meeting' });
    await wait(900);
    out.meetLock = { during: mlDuring, q: mlQ, after: himEl.textContent, shows: window.__heldShows, sound: sound() };

    // notifications arriving before and during DND/fullscreen drain silently after release
    fresh(); sit(); busy = true;
    onEvent({ t: 'notify', key: 'pre-dnd', category: 'chat', app: 'Fixture', summary: 'Pre DND note' });
    sit({ dnd: true });
    onEvent({ t: 'notify', key: 'in-dnd', category: 'chat', app: 'Fixture', summary: 'In DND note' });
    sit(); busy = false;
    notifyAt = 0; notifyDrain(performance.now()); const n1 = himEl.textContent;
    notifyAt = 0; notifyDrain(performance.now()); const n2 = himEl.textContent;
    out.ntf.dnd = { n1, n2, sound: sound() };

    // a replay during a hold never replaces a newer, unseen summary from the same agent
    fresh(); sit({ dnd: true });
    agentPush({ from: 'codex', name: 'Codex', turn: 't-new', text: 'Newer unseen', kind: 'short', at: performance.now(), quiet: true });
    agentPush({ from: 'codex', name: 'Codex', turn: 't-old', text: 'Older replayed', kind: 'short', at: performance.now() + 1, quiet: true, retryAt: 0, replay: true }, true);
    out.replayKeep = agentQ.map(x => x.text); sit();

    fresh(); sit({ fullscreen: true });
    onEvent({ t: 'notify', key: 'in-fs', category: 'chat', app: 'Fixture', summary: 'In FS note' });
    await wait(200); const fsDuring = himEl.textContent;
    sit(); notifyAt = 0; notifyDrain(performance.now());
    out.ntf.fullscreen = { during: fsDuring, after: himEl.textContent, sound: sound() };

    // nudges (keep:true, no held:true) arriving during and before each display hold survive an hour and show silently
    for (const hold of ['dnd', 'locked', 'fullscreen']) {
      fresh(); sit({ [hold]: true });
      nudge({ kind: 'break', id: 41, text: hold + ' keep', keep: true });
      const ndDuring = himEl.textContent, ndQ = nudgeQ.has('break');
      window.__skew += 3600000;
      nudgeDrain(performance.now());
      const ndLate = himEl.textContent, ndQLate = nudgeQ.has('break');
      sit(); notifyAt = 0; nudgeDrain(performance.now());
      out.nudgeDuring[hold] = { during: ndDuring, q: ndQ, late: ndLate, qLate: ndQLate, after: himEl.textContent, chip: !remEl.hidden, sound: sound() + window.__karaCalls.length };

      fresh(); sit(); notifyAt = performance.now() + 1e9;
      nudge({ kind: 'water', id: 42, text: hold + ' prekeep', keep: true });
      sit({ [hold]: true });
      window.__skew += 3600000;
      sit(); notifyAt = 0; nudgeDrain(performance.now());
      out.nudgePre[hold] = { after: himEl.textContent, chip: !remEl.hidden, sound: sound() + window.__karaCalls.length };
    }

    // controls: a finite-wait nudge (no keep) still expires; an expired workout never shows
    fresh(); sit({ dnd: true });
    nudge({ kind: 'cpu', text: 'Finite during', wait: 60 });
    window.__skew += 61000; sit(); notifyAt = 0; nudgeDrain(performance.now());
    out.controls.finiteDuring = { shown: himEl.textContent, q: nudgeQ.size, sound: sound() + window.__karaCalls.length };

    fresh(); sit(); notifyAt = performance.now() + 1e9;
    nudge({ kind: 'cpu', text: 'Finite pre', wait: 60 });
    sit({ locked: true });
    window.__skew += 61000; sit(); notifyAt = 0; nudgeDrain(performance.now());
    out.controls.finitePre = { shown: himEl.textContent, q: nudgeQ.size, sound: sound() + window.__karaCalls.length };

    fresh(); sit({ dnd: true });
    nudge({ kind: 'workout', id: 43, text: 'Workout during', wait: 60 });
    window.__skew += 61000; sit(); notifyAt = 0; nudgeDrain(performance.now());
    out.controls.workoutDuring = { shown: himEl.textContent, chip: !remEl.hidden, q: nudgeQ.size, sound: sound() + window.__karaCalls.length };

    fresh(); sit(); notifyAt = performance.now() + 1e9;
    nudge({ kind: 'workout', id: 44, text: 'Workout pre', wait: 60 });
    sit({ fullscreen: true });
    window.__skew += 61000; sit(); notifyAt = 0; nudgeDrain(performance.now());
    out.controls.workoutPre = { shown: himEl.textContent, chip: !remEl.hidden, q: nudgeQ.size, sound: sound() + window.__karaCalls.length };

    fresh(); sit();
    return out;
  `);

  for (const hold of ['dnd', 'locked', 'fullscreen']) {
    const d = r.during[hold];
    check(d.during === '' && d.q1 === 1 && d.duringLate === '' && d.q2 === 1, `#221 ${hold} during: unmarked summaries wait silently past an hour, newest per agent`, d);
    check(d.after.includes(hold + ' new') && !d.after.includes(hold + ' old') && d.shows === 1 && d.shows2 === 1 && d.sound === 0,
      `#221 ${hold} release: newest summary shows once silently, replaced one never`, d);

    const p = r.pre[hold];
    eq(p.queue, [hold + ' pre2:true'], `#221 ${hold} edge: pre-hold summaries convert to quiet, newest per agent`);
    check(p.during === '' && p.after.includes(hold + ' pre2') && !p.after.includes(hold + ' pre1') && p.shows === 1 && p.sound === 0,
      `#221 ${hold} pre-hold: waits through hold, then shows once silently`, p);

    const rep = r.replay[hold];
    eq(rep.queue, ['Replay ' + hold + ':true'], `#221 ${hold} replay: marked silent on click`);
    check(rep.during === '' && rep.after.includes('Replay ' + hold) && rep.shows === 1 && rep.sound === 0,
      `#221 ${hold} replay: waits through hold, then shows once silently`, rep);

    const nd = r.nudgeDuring[hold];
    check(nd.during === '' && nd.q && nd.late === '' && nd.qLate && nd.after.includes(hold + ' keep') && nd.chip && nd.sound === 0,
      `#221 ${hold} nudge during: keep nudge survives an hour and shows silently with chip`, nd);

    const np = r.nudgePre[hold];
    check(np.after.includes(hold + ' prekeep') && np.chip && np.sound === 0,
      `#221 ${hold} nudge pre-hold: keep nudge survives an hour and shows silently with chip`, np);
  }
  check(r.overlap.during.every(x => x === '') && r.overlap.after.includes('Overlap new') && !r.overlap.after.includes('Overlap old')
    && r.overlap.shows === 1 && r.overlap.shows2 === 1 && r.overlap.sound === 0,
    "#221 overlapping holds: silent until last clears, newest appears once silently", r.overlap);
  check(r.meetLock.during === '' && r.meetLock.q === 1 && r.meetLock.after.includes('Meet plus lock') && r.meetLock.shows === 1 && r.meetLock.sound === 0,
    "#221 meeting + lock: waits while locked, shows silently when unlocked while meeting continues", r.meetLock);
  check(r.replayKeep.includes('Newer unseen') && r.replayKeep.includes('Older replayed'), "#221 a replay during a hold keeps the newer unseen summary", r.replayKeep);
  check(r.ntf.dnd.n1.includes('Pre DND note') && r.ntf.dnd.n2.includes('In DND note') && r.ntf.dnd.sound === 0,
    "#221 DND notifications: pre- and during-DND rows drain silently after release", r.ntf.dnd);
  check(r.ntf.fullscreen.during === '' && r.ntf.fullscreen.after.includes('In FS note') && r.ntf.fullscreen.sound === 0,
    "#221 fullscreen notification: waits while fullscreen, drains silently after release", r.ntf.fullscreen);
  check(r.controls.finiteDuring.shown === '' && r.controls.finiteDuring.q === 0 && r.controls.finiteDuring.sound === 0,
    "#221 control: finite-wait nudge during hold still expires", r.controls.finiteDuring);
  check(r.controls.finitePre.shown === '' && r.controls.finitePre.q === 0 && r.controls.finitePre.sound === 0,
    "#221 control: finite-wait nudge queued before hold still expires", r.controls.finitePre);
  check(r.controls.workoutDuring.shown === '' && !r.controls.workoutDuring.chip && r.controls.workoutDuring.q === 0 && r.controls.workoutDuring.sound === 0,
    "#221 control: expired workout nudge during hold never shows", r.controls.workoutDuring);
  check(r.controls.workoutPre.shown === '' && !r.controls.workoutPre.chip && r.controls.workoutPre.q === 0 && r.controls.workoutPre.sound === 0,
    "#221 control: expired workout nudge queued before hold never shows", r.controls.workoutPre);
}

ws.close();
console.log(fails.length ? `FAIL ${fails.length} (${fails.join("; ")})` : "PASS");
process.exit(fails.length ? 1 : 0);
