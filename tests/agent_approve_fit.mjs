// Approvals for other agents (#211): the card fits, the click key goes only with a trusted click on yes, result lines,
// the working signal (code in his eyes; the panel is only for his own runs).
//   node tests/agent_approve_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (#138). Exit 0 = pass.
const [port, url] = process.argv.slice(2);
const [base, hash = ""] = url.split("#");
const nativeUrl = `${base}${base.includes("?") ? "&" : "?"}native=1${hash ? "#" + hash : ""}`;
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
await send("Page.enable"); await send("Runtime.enable");
await send("Emulation.setFocusEmulationEnabled", { enabled: true });
const exc = new Set(); ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.method === "Runtime.exceptionThrown") exc.add(m.params.exceptionDetails.exception?.description?.split("\n").slice(0, 2).join(" | ")); });
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const waitFor = async (js, ms = 4000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(60); } return false; };

await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 900, screenWidth: 1920, screenHeight: 1080, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: nativeUrl }); await sleep(4500);
await ev(`setInterval(()=>{ nextFidAt=1e15; },50); await post('/api/settings',{idle_mode:'off'}); if(window.setIdle) setIdle('full');
  window.__calls=[]; window.__ticks=[]; muted=true;
  const of=window.fetch;
  window.fetch=(u,o)=>{ const p=String(u).split('?')[0];
    if(['/api/approve/answer','/api/approve/release'].includes(p)){ __calls.push([p,JSON.parse(o.body),(o.headers||{})['X-Nixi-Click']||null]); return Promise.resolve(new Response('{"ok":true}',{status:200})); }
    return of(u,o); };
  const t0=tick; tick=(x,b)=>{ __ticks.push([x,!!b]); return t0(x,b); };
  return 1`);
const card = (extra = "") => ev(`onEvent(Object.assign({t:'approve',id:'a1',agent:'codex',tool:'Bash',project:'proj',detail:${JSON.stringify("uname -r\n" + "x".repeat(160))},say:'Codex wants to run a command',confirm:'click',always:false},${extra||"{}"})); return 1`);
const click = async sel => { if (sel.startsWith("#appr")) await waitFor("!apEl.classList.contains('arming')");   // (#224: the card ignores clicks for 500 ms)
  const r = await ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", clickCount: 1 }); };
const calls = () => ev("return __calls.splice(0)");

// Native region messages use the compositor capability even with the default preference.
await ev(`window.__native=[]; window.webkit={messageHandlers:{nixiui:{postMessage:m=>__native.push(m)}}};
  info.click_through=false; nixiMode({layer:true,passiveRegions:true}); return 1`);
const region = () => ev("sendRegion(true); return JSON.parse(__native.filter(m=>m.startsWith('region:')).at(-1).slice(7))");
const passive = await region();
check(Array.isArray(passive) && passive.length && !passive.some(([x,y,w,h])=>x<=330&&y<=450&&x+w>330&&y+h>450), "empty floating corner passes clicks", JSON.stringify(passive));
await ev("document.body.classList.add('bar','e-top'); return 1");
const notch = await region();
check(notch.some(([, ,w,h])=>w===150&&h===52) && !notch.some(([x,y,w,h])=>x<=330&&y<=450&&x+w>330&&y+h>450), "passive notch keeps its eye target and passes the empty corner");
await ev("document.body.classList.remove('bar','e-top'); nixiMode({layer:false,passiveRegions:false}); return 1");
check(await region() === null, "unsupported window keeps its whole-window default");
await ev("nixiMode({layer:true,passiveRegions:true}); __native.length=0; showAsk(); return 1");
check(await ev("return document.activeElement===input && !__native.includes('kbd:grab')"), "typing from the surface keeps click-to-focus");
await ev("hideAsk(); return 1");
check(await ev("return __native.includes('kbd:release')"), "closing typing releases focus");

// 1. the card: head line, fits the window, no always, terminal button
await card(); await waitFor("pendingAppr");
const g = await ev(`const r=apEl.getBoundingClientRect(); return {q:$('#apQ').textContent, who:$('#apWho').textContent, l:r.left, t:r.top, r:r.right, b:r.bottom, vw:innerWidth, vh:innerHeight, wx:cardWant[0], wy:cardWant[1], al:apEl.querySelector('[data-ans="always"]').offsetParent===null, term:$('#apTerm').offsetParent!==null}`);
check(g.q === "Can I run this?" && g.who === "Codex · proj", "the card asks, and names the agent and project under it (#224)", g.q + " / " + g.who);
check(g.l >= 0 && g.t >= 0 && g.r <= 340 + g.wx + 1 && g.b <= 460 + g.wy + 1, "the card fits the window it asks for", JSON.stringify(g));
check(g.al && g.term, "no always button, terminal button shown");

await ev("info.click_through=true; return 1");
const approvalRegions = await region();
const buttons = await ev("return [...apEl.querySelectorAll('button')].filter(b=>b.offsetWidth).map(b=>{const r=b.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]})");
check(buttons.length && buttons.every(([cx,cy])=>approvalRegions.some(([x,y,w,h])=>x<=cx&&cx<x+w&&y<=cy&&cy<y+h)), "shaped input covers each visible approval button");

// 2. a trusted click on yes sends the key; a click on no and the keyboard path do not
await sleep(300);
await click('#appr [data-ans="yes"]'); await waitFor("!pendingAppr");
let c = await calls();
check(c.length === 1 && c[0][1].ans === "yes" && typeof c[0][2] === "string" && c[0][2].length > 10, "trusted yes carries X-Nixi-Click", JSON.stringify(c));
await card(); await waitFor("pendingAppr"); await sleep(300);
await ev("answer('yes'); return 1"); await waitFor("!pendingAppr"); c = await calls();
check(c.length === 1 && c[0][2] === null, "a yes that is not a trusted click carries no key", JSON.stringify(c));
await card(); await waitFor("pendingAppr"); await sleep(300);
await click('#appr [data-ans="no"]'); await waitFor("!pendingAppr"); c = await calls();
check(c.length === 1 && c[0][1].ans === "no" && c[0][2] === null, "a no never carries the key", JSON.stringify(c));

// 3. a refused answer says so
await ev("window.fetch=(u,o)=>String(u).includes('/api/approve/answer')?Promise.resolve(new Response('{\"ok\":false}',{status:200})):Promise.resolve(new Response('{}',{status:200})); return 1");
await card(); await waitFor("pendingAppr"); await sleep(300);
await click('#appr [data-ans="yes"]'); await waitFor("!pendingAppr");
check(await ev("return __ticks.some(x=>/already gone/.test(x[0]))"), "a refused yes says it had already gone");

// 4. answer in the terminal releases
await ev(`window.fetch=(u,o)=>{ if(String(u).includes('/api/approve/release')) __calls.push([String(u),JSON.parse(o.body),null]); return Promise.resolve(new Response('{"ok":true}',{status:200})); }; __calls.length=0; return 1`);
await card(); await waitFor("pendingAppr"); await sleep(300);
await click('#appr [data-term]'); await waitFor("!pendingAppr"); c = await calls();
check(c.length === 1 && c[0][0].endsWith("/api/approve/release") && c[0][1].id === "a1", "terminal button releases the request", JSON.stringify(c));

// 5. result lines
const lines = async (e) => { await ev(`__ticks.length=0; onEvent(${JSON.stringify(Object.assign({ t: "agent_result", agent: "codex" }, e))}); return 1`); return ev("return __ticks.map(x=>x.join('|')).join(';')"); };
check(await lines({ state: "ran", ok: true, exit: 0 }) === "Codex ran it ✓|false", "ran ok");
check(await lines({ state: "ran", ok: false, exit: 2 }) === "Codex ran it ✗ (exit 2)|true", "ran failed with exit");
check(await lines({ state: "denied", ok: false }) === "denied in Nixi|false", "denied");
check((await lines({ state: "ran-after-deny", ok: true })).endsWith("|true"), "ran after deny is red");
check(await lines({ state: "unknown", ok: null }) === "approved, result unknown|false", "unknown");

// 6. the working signal (#227): code in his eyes and no panel, no flash, no attnPend; done ends it
await ev("attnPend=null; return 1");
await ev("onEvent({t:'attention',from:'claude',name:'Claude',kind:'working',project:'p',text:''}); return 1");
check(await waitFor("!document.querySelector('#code').classList.contains('on')&&getComputedStyle(document.querySelector('#eL .ce')).display!=='none'"), "working shows code in his eyes, no panel");
check(await ev("return attnPend===null && !chip.classList.contains('act')"), "working sets no attnPend and no chip");
// his own tool run still opens the sheet (busy keeps it out after the tool): beside him, at 14/15 in native (#109: 380 px -> 355)
await ev("busy=true; CP.tool({t:'tool',id:'geo1',name:'Bash',input:{command:'true',description:'geometry'}}); return 1");
await sleep(1500);
const fz = await ev("const c=document.querySelector('#code').getBoundingClientRect(), b=document.querySelector('#body > .ball').getBoundingClientRect(); const over=Math.max(0,Math.min(c.right,b.right)-Math.max(c.left,b.left))*Math.max(0,Math.min(c.bottom,b.bottom)-Math.max(c.top,b.top)); return {w:Math.round(c.width), over:Math.round(over), ball:Math.round(b.width*b.height)};");
check(fz.w <= 360 && fz.over < fz.ball * 0.1, "the sheet is drawn at 14/15 (<=360 px) and doesn't cover him", JSON.stringify(fz));
// he shrinks to the corner when idle (peek): the panel shrinks with him and stays beside him, not over him
await ev("document.body.classList.add('peek'); return 1"); await sleep(1500);
const pk = await ev("const c=document.querySelector('#code').getBoundingClientRect(), b=document.querySelector('#body > .ball').getBoundingClientRect(); const over=Math.max(0,Math.min(c.right,b.right)-Math.max(c.left,b.left))*Math.max(0,Math.min(c.bottom,b.bottom)-Math.max(c.top,b.top)); return {w:Math.round(c.width), over:Math.round(over), ball:Math.round(b.width*b.height)};");
check(pk.w < 250 && pk.over < pk.ball * 0.1, "in peek the panel is scaled down with him and doesn't cover him", JSON.stringify(pk));
await ev("document.body.classList.remove('peek'); return 1"); await sleep(1000);
await ev("busy=false; CP.done(); onEvent({t:'attention',from:'claude',name:'Claude',kind:'done',project:'p',text:''}); return 1");
check(await waitFor("!document.querySelector('#code').classList.contains('on')&&CP.n()===0"), "his turn done and the agent's done: no panel, no entry");

// 7. The same action picker opens from slash and from the native launcher.
const key = async name => {
  for (const type of ["rawKeyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: name });
};
await ev(`window.__actions=[]; window.__ci=false;
  info={...info,bridge:true,answer_stages:true,reactions:true};
  const state=()=>({...info,cwd:info.cwd||'/test'});
  window.fetch=async (u,o)=>{
    if(u==='/api/companion-plugins') return Response.json({items:__ci===null?[]:[{id:'ci-watch',stage:true,enabled:__ci}]});
    if(u==='/api/state') return Response.json(state());
    if(['/api/ask','/api/quick','/api/settings','/api/attention/focus','/api/approve/answer'].includes(u)){
      const body=JSON.parse(o.body);
      __actions.push([u,body,!!o.headers['X-Nixi-Token'],!!o.headers['X-Nixi-Click']]);
      if(u==='/api/settings'){ info.reactions=body.reactions; return Response.json(state()); }
      if(u==='/api/ask') return new Response('data: {"t":"done"}\\n\\n');
    }
    return Response.json({ok:true});
  };
  window.__native=[];
  window.webkit={messageHandlers:{nixiui:{postMessage(msg){
    __native.push(msg);
    if(msg==='actions:monitors') queueMicrotask(()=>nixiActionMonitors(''));
  }}}};
  $('#barPill').tabIndex=0; $('#barPill').focus(); return 1;`);
await key("/");
check(await ev("return document.activeElement===input && input.value==='/' && !actionList.hidden && !__native.includes('kbd:grab')"), "slash opens the picker with click-to-focus");
await key("ArrowDown"); await key("ArrowDown"); await key("ArrowDown");
check(await waitFor("$('#action-ci-watch')?.matches('[aria-selected=true][aria-disabled=true]')&&$('#action-ci-watch').textContent.includes('Plugin is disabled')"), "arrow navigation selects disabled CI Watch and shows why");
await key("Enter"); await click("#action-ci-watch");
check(await ev("return !actionList.hidden && __actions.length===0"), "keyboard and click leave disabled CI Watch in place");
await key("Escape");
check(await ev("return actionList.hidden && document.activeElement===$('#barPill')"), "Escape restores prior focus");

await ev("showAsk('keep this draft'); __native.length=0; nixiCmd('actions'); return 1");
check(await waitFor("$('#action-waiting-agent') && !actionList.hidden && input.value==='/'"), "native launcher opens the same action IDs");
await key("Escape");
check(await ev("return input.value==='keep this draft' && document.activeElement===input && __native.includes('kbd:grab') && __native.includes('kbd:release')"), "launcher restores the draft and releases the native keyboard");
await ev("input.value=''; return 1");
await send("Input.insertText", {text:"/reactions"});
await key("Enter");
check(await waitFor("__actions.some(([u,b,t,k])=>u==='/api/settings' && b.reactions===false && t && !k)"), "Enter in the existing type box pauses reactions through Settings");
await send("Input.insertText", {text:"/reactions"});
check(await ev("return $('#action-reactions')?.textContent.includes('Resume reactions')"), "reaction action reflects the current setting");
await key("Enter");
check(await waitFor("__actions.some(([u,b,t])=>u==='/api/settings' && b.reactions===true && t)"), "the same action resumes reactions");
await ev("nixiCmd('actions'); return 1");
check(await waitFor("$('#action-next-monitor')?.matches('[aria-disabled=false]')"), "native monitor availability enables the monitor action");
await ev("$('#action-next-monitor').scrollIntoView({block:'nearest'}); return 1");
await click("#action-next-monitor");
check(await ev("return __native.includes('monitor:next') && actionList.hidden"), "monitor action uses the existing fixed native message");
await ev("showAsk(); return 1"); await send("Input.insertText", {text:"ordinary typed request"}); await click("#go");
check(await waitFor("__actions.some(([u,b,t])=>u==='/api/ask' && b.prompt==='ordinary typed request' && t)"), "typed requests still use the normal ask route");

await ev("__ci=true; nixiCmd('actions'); return 1");
check(await waitFor("$('#action-ci-watch')?.matches('[aria-disabled=false]')"), "enabled CI Watch becomes available");
await ev("__ci=false; return 1");
await click("#action-ci-watch");
check(await waitFor("$('#action-ci-watch')?.matches('[aria-disabled=true]') && !__actions.some(([u,b])=>u==='/api/ask' && b.prompt==='check CI')"), "dispatch rechecks a plugin disabled while the picker was open");
await key("Escape");
await ev("__ci=true; atts=[{kind:'window',label:'Existing screenshot'}]; nixiCmd('actions'); return 1");
check(await waitFor("$('#action-ci-watch')?.matches('[aria-disabled=false]')"), "CI Watch is selectable after re-enabling");
await click("#action-ci-watch");
check(await waitFor("atts.length===1 && __actions.some(([u,b,t,k])=>u==='/api/ask' && b.prompt==='check CI' && b.attach.length===0 && t && !k)"), "CI Watch invokes the authorized stage phrase and leaves the screenshot in the draft");
await ev("__ci=null; nixiCmd('actions'); return 1");
check(await waitFor("$('#action-ci-watch')?.textContent.includes('Plugin is not installed')"), "missing CI Watch has an availability reason");
await key("Escape");

await card();
await ev("attnPend={from:'codex',at:performance.now()}; nixiCmd('actions'); return 1");
check(await waitFor("$('#action-waiting-agent')?.matches('[aria-selected=true][aria-disabled=false]')"), "waiting agent available during a click-only approval");
await key("Enter"); await key("Enter");
check(await waitFor("__actions.some(([u,b,t,k])=>u==='/api/attention/focus' && b.from==='codex' && t && !k)"), "picker Enter focuses the waiting agent");
check(await ev("return !!pendingAppr && !__actions.some(([u])=>u==='/api/approve/answer')"), "picker and subsequent Enter leave click-only approval pending");
await sleep(300);
await click('#appr [data-ans="yes"]');
check(await waitFor("__actions.some(([u,b,t,k])=>u==='/api/approve/answer' && b.ans==='yes' && t && k)"), "the separate approval click still sends the click key");

const timings = await ev(`hideAsk(); const times={slash:[],native:[]};
  for(const [name,open] of Object.entries({
    slash:()=>dispatchEvent(new KeyboardEvent('keydown',{key:'/'})),
    native:()=>nixiCmd('actions')
  })) for(let i=0;i<30;i++){
    const start=performance.now(); await open(); await new Promise(requestAnimationFrame);
    if(!picker || document.activeElement!==input || actionList.hidden) throw Error('picker did not become interactive');
    times[name].push(performance.now()-start); exitActions();
  }
  return Object.fromEntries(Object.entries(times).map(([name,v])=>[name,v.sort((a,b)=>a-b)[28]]));`);
for (const [entry, p95] of Object.entries(timings)) check(p95 <= 200, `warm browser ${entry} p95 ${p95.toFixed(1)} ms over 30 opens`);

const fallback = new URL(url);
fallback.searchParams.delete("native");
fallback.hash = new URLSearchParams({...Object.fromEntries(new URLSearchParams(hash)), actions:"1"}).toString();
await send("Page.navigate", { url: fallback.toString() });
check(await waitFor("document.querySelector('#action-next-monitor')?.textContent.includes('Available in the Nixi window')"), "browser launcher opens the picker with monitor switching unavailable");

check(exc.size === 0, "no page exceptions", [...exc].join(" ;; "));
await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall pass");
process.exit(fails.length ? 1 : 0);
