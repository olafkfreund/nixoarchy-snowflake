import assert from 'node:assert/strict';

const [port, url] = process.argv.slice(2);
const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, {method: 'PUT'})).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener('open', resolve, {once: true}));
const pending = new Map();
let id = 0;
ws.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  pending.get(message.id)?.(message);
  pending.delete(message.id);
});
function call(method, params = {}) {
  return new Promise(resolve => {
    const next = ++id;
    pending.set(next, resolve);
    ws.send(JSON.stringify({id: next, method, params}));
  });
}
async function run(code) {
  const {result, error} = await call('Runtime.evaluate', {
    expression: `(async()=>{${code}})()`, awaitPromise: true, returnByValue: true,
  });
  assert.ok(!error && !result.exceptionDetails,
    result?.exceptionDetails?.exception?.description ?? JSON.stringify(error));
  return result.result.value;
}
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
try {
  await call('Page.navigate', {url});
  for (let i = 0; i < 40; i++) {
    if (await run("return typeof window.nixiCmd === 'function';")) break;
    await pause(100);
  }
  const result = await run(`
    const check=(ok,label)=>{ if(!ok) throw Error(label); };
    check(!NATIVE,'browser fallback');
    const calls=[];
    const actualSlash=slash;
    slash=cmd=>{ calls.push(cmd); };
    const key=(value, opts={})=>input.dispatchEvent(new KeyboardEvent(
      'keydown',{key:value,bubbles:true,cancelable:true,...opts}));
    const type=value=>{ input.value=value; input.dispatchEvent(new InputEvent('input',{bubbles:true})); };
    const submit=()=>ask.requestSubmit();
    const active=()=>document.getElementById(input.getAttribute('aria-activedescendant'));
    const options=()=>[...document.querySelectorAll('#actionList [role=option]')];
    showAsk();
    type('/');
    check(input.getAttribute('aria-expanded')==='true' && options().length===8,'bare slash opens the shared action list');
    check(!active() && document.activeElement===input,'bare slash stays unselected with focus in input');
    key('ArrowDown');
    check(active()?.dataset.action==='waiting-agent' && active().getAttribute('aria-selected')==='true','arrow and accessible selection');
    check(calls.length===0,'navigation does not dispatch');
    key('Escape');
    check(document.activeElement===input && input.getAttribute('aria-expanded')==='false','Escape closes just the results');

    type('/history');
    check(active()?.dataset.action==='history','exact match selected');
    type('/preferences');
    check(active()?.dataset.action==='settings','alias match selected');
    atts=[{kind:'clip',label:'fixture'}];
    submit();
    check(JSON.stringify(calls)===JSON.stringify(['/settings']) && atts.length===1,'keyboard dispatch and attachment retention');
    atts=[];
    showAsk();
    type('/unmute');
    options()[0].click();
    check(calls.at(-1)==='/mute' && calls.length===2,'click dispatches once');

    showAsk();
    type('/model sonnet');
    check(options().length===0 && !active(),'unmatched slash command stays ordinary');
    submit();
    check(calls.at(-1)==='/model sonnet','existing command preserves arguments');
    const normal=send;
    send=text=>calls.push(text);
    showAsk(); type('show settings in this app'); submit();
    check(calls.at(-1)==='show settings in this app','normal prompt passes through unchanged');
    send=normal;
    await send('/history',{heard:true});
    check(calls.at(-1)==='/history','spoken slash command still uses the normal dispatcher');

    showAsk(); type('/settings');
    check(key('Enter',{isComposing:true}),'IME Enter remains available to the composition');
    check(calls.filter(c=>c==='/settings').length===1,'IME does not select');
    askAloud=()=>{};
    queueApproval({id:'fixture',tool:'Bash',detail:'fixture',confirm:'click'});
    check(options()[0].getAttribute('aria-disabled')==='true','approval makes search result unavailable');
    const count=calls.length;
    submit();
    await window.nixiCmd('action:mute');
    check(calls.length===count && pendingAppr?.id==='fixture','blocked actions never dispatch or answer the approval');
    approvalGone('fixture');
    askPass({id:'password-fixture'});
    check(input.getAttribute('aria-expanded')==='false' && pwReq?.id==='password-fixture','password card takes precedence');
    await window.nixiCmd('action:settings');
    check(calls.length===count && pwReq?.id==='password-fixture','desktop action leaves password request alone');
    await sleep(80);
    pwClose();
    hideAsk();
    await window.nixiCmd('action:history');
    await window.nixiCmd('action:constructor');
    check(calls.length===count+1 && calls.at(-1)==='/history','native path dispatches only fixed action IDs');

    refresh=async()=>{ info.listen_on_show=true; info.hover=false; };
    let starts=0;
    startRec=()=>{ starts++; };
    window.nixiShown();
    await sleep(525);
    check(starts===1,'ordinary show honors listen on show');
    window.nixiShown();
    await sleep(40);
    window.nixiShown(false);
    await sleep(525);
    check(starts===1,'action show cancels an armed recording and starts none');
    slash=actualSlash;
    return 'action search checks passed';
  `);
  console.log(result);
} finally {
  ws.close();
}
