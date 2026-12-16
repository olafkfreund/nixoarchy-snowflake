// Run against the native page in headless Chromium: node tests/cancel_fit.mjs <cdp-port> <page-url>
import assert from "node:assert/strict";

const [port, url] = process.argv.slice(2);
const tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener("open", resolve, { once: true }));
let id = 0;
const pending = new Map();
ws.addEventListener("message", event => {
  const message = JSON.parse(event.data);
  if (pending.has(message.id)) {
    pending.get(message.id)(message);
    pending.delete(message.id);
  }
});
const send = (method, params = {}) => new Promise(resolve => {
  const request = ++id;
  pending.set(request, resolve);
  ws.send(JSON.stringify({ id: request, method, params }));
});
async function ev(js) {
  const { result } = await send("Runtime.evaluate", {
    expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true,
  });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
  return result.result.value;
}

try {
  await send("Page.enable");
  await send("Page.navigate", { url });
  const deadline = Date.now() + 20000;
  while (!(await ev("return document.readyState==='complete' && typeof nixiCmd==='function'"))) {
    if (Date.now() >= deadline) throw new Error("Nixi did not load");
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  const cases = await ev(`
    await initialState;
    await tokenReady;
    let requests, sounds, mic, stopped, restores, interruptDone;
    window.fetch=async (url, options)=>{
      requests.push([url, options?.method || 'GET']);
      if(url==='/api/stop') busy=false;
      return new Response('{}');
    };
    sfx=name=>sounds.push(name);
    say=text=>sounds.push(text);
    startRec=()=>{ mic++; };
    const restorePage=restore;
    restore=(...args)=>{ restores++; return restorePage(...args); };
    const interruptTurn=interrupt;
    interrupt=()=>{ interruptDone=interruptTurn(); return interruptDone; };
    info.voice_native=info.wake_word=info.barge_in=false;
    const checks=[];
    async function cancel(name, {turn=false, speech=false, summary=false, approval=false}={}) {
      requests=[]; sounds=[]; mic=stopped=restores=0;
      interruptDone=null;
      busy=turn; playing=speech; hiddenNow=true;
      pendingAppr=approval?{id:'test'}:null;
      agentCur=summary?{}:null;
      agentQ.length=0;
      if(summary) agentQ.push({});
      srcs=speech?[{stop(){ stopped++; }}]:[];
      transient=null;
      await nixiCmd('cancel');
      await interruptDone;
      const result={requests, sounds, mic, stopped, restores, hidden:hiddenNow,
                    playing, summary:!!agentCur, queued:agentQ.length, face:transient};
      checks.push([name,result]);
    }
    await cancel('busy', {turn:true});
    await cancel('playing only', {speech:true});
    await cancel('reading a summary', {speech:true, summary:true});
    await cancel('waiting on approval', {turn:true, approval:true});
    await cancel('idle');
    return checks;`);
  const idle = {
    requests: [], sounds: [], mic: 0, stopped: 0, restores: 0, hidden: true,
    playing: false, summary: false, queued: 0, face: null,
  };
  const interrupted = { ...idle, sounds: ["pop"], face: "surprised" };
  const turnStopped = { ...interrupted, requests: [["/api/stop", "POST"]] };
  const expected = [turnStopped, { ...interrupted, stopped: 1 }, { ...idle, stopped: 1 }, turnStopped, idle];
  for (const [index, [name, result]] of cases.entries()) {
    try {
      assert.deepEqual(result, expected[index]);
    } catch {
      console.error(`CUT ${name}\n  got  ${JSON.stringify(result)}\n  want ${JSON.stringify(expected[index])}`);
      process.exitCode = 1;
    }
  }
  // A long turn, cancelled by the key while Nixi is hidden, ends without popping him up or notifying (Codex on #200)
  const late = await ev(`
    const natives=[], posts=[]; let release=null, skew=0;
    window.webkit={messageHandlers:{nixiui:{postMessage:m=>natives.push(m)}}};
    info.popup_done=true; info.notify_done=true;
    const pn=performance.now.bind(performance); performance.now=()=>pn()+skew;
    window.fetch=async (url, options)=>{
      posts.push(String(url));
      if(String(url).includes('/api/ask')) return new Response(new ReadableStream({start(c){
        release=()=>{ c.enqueue(new TextEncoder().encode('data: {"t":"stopped"}\\n\\ndata: {"t":"done"}\\n\\n')); c.close(); }; }}),
        {headers:{'Content-Type':'text/event-stream'}});
      if(String(url).includes('/api/stop')){ skew=9000; release&&release(); }
      return new Response('{}');
    };
    busy=false; playing=false; pendingAppr=null; agentCur=null; hiddenNow=true;
    const turn=send('do a long thing');
    for(let i=0;i<50&&!release;i++) await new Promise(r=>setTimeout(r,20));
    hiddenNow=true;
    await nixiCmd('cancel'); await turn;
    performance.now=pn;
    return {started:posts.some(u=>u.includes('/api/ask')), stop:posts.some(u=>u.includes('/api/stop')),
            shown:natives.includes('show'), notified:posts.some(u=>u.includes('/api/notify'))};`);
  try {
    assert.deepEqual(late, { started: true, stop: true, shown: false, notified: false });
  } catch {
    console.error(`CUT hidden long turn cancelled by the key\n  got  ${JSON.stringify(late)}`);
    process.exitCode = 1;
  }
  if (!process.exitCode) console.log("cancel fit: ok (6 cases)");
} finally {
  ws.close();
}
