// Approval cards against a real server (#224): denying a deletion keeps the file, allowing it removes it, and a click
// or key meant for one card never answers another (the 500 ms guard, repeated keys, a press that spans two cards,
// Enter on a focused "no", a card shown from a hidden window). Voice answers are not held.
//   node tests/approve_e2e_fit.mjs <cdp-port> <page-url> <temp-dir>
// The test plays the agent's hook: it posts /api/approve and waits for the server's answer. Needs a headless
// Chromium started with --disable-gpu (#138). Exit 0 = pass.
import { existsSync, rmSync, writeFileSync } from "node:fs";
const [port, url, dir] = process.argv.slice(2);
const server = new URL(url).origin, token = new URL(url).hash.replace(/^#t=/, "");
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
const exc = new Set(); ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.method === "Runtime.exceptionThrown") exc.add(m.params.exceptionDetails.exception?.description?.split("\n").slice(0, 2).join(" | ")); });
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const waitFor = async (js, ms = 4000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(`return !!(${js})`)) return true; await sleep(30); } return false; };
const GUARD = 650;   // a little over the page's 500 ms

await send("Page.enable"); await send("Runtime.enable");
await send("Emulation.setFocusEmulationEnabled", { enabled: true });
await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 900, screenWidth: 1920, screenHeight: 1080, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await sleep(4500);
// the recogniser is stubbed at its transcript: '' hears nothing; the voice case sets 'yes'
await ev(`setInterval(()=>{ nextFidAt=1e15; },50); await post('/api/settings',{idle_mode:'off'}); if(window.setIdle) setIdle('full');
  muted=true; window.__heard=''; window.__fake=[]; window.__sentLog=[]; startRec=async mode=>mode==='approve'?__heard:'';
  const of=window.fetch;
  window.fetch=(u,o)=>{ const p=String(u).split('?')[0], b=o&&o.body?JSON.parse(o.body):{};   // only the made-up agent cards are answered here
    if(p==='/api/approve/answer') __sentLog.push([b.id,b.ans,apHeld()]);
    if(['/api/approve/answer','/api/approve/release'].includes(p)&&String(b.id).startsWith('fake')){ __fake.push([p,b.ans||null]); return Promise.resolve(new Response('{"ok":true}',{status:200})); }
    return of(u,o); };
  return 1`);

// ---- the agent's side: one request, and whether the server has answered it
const H = { "Content-Type": "application/json", "X-Nixi-Token": token };
const ask = command => { const r = { command, done: null };
  r.p = fetch(server + "/api/approve", { method: "POST", headers: H, body: JSON.stringify({ tool: "Bash", input: { command } }) })
    .then(x => x.json()).then(j => (r.done = j)); return r; };
const settle = async (r, ms = 3000) => { await Promise.race([r.p, sleep(ms)]); return r.done; };
const shown = r => waitFor(`pendingAppr&&pendingAppr.detail===${JSON.stringify(r.command)}&&apEl.classList.contains('on')`, 10000);   // (a loaded machine: the card can take a few seconds)
const askTwo = async (x, y) => { const a = ask(x); await shown(a); return [a, ask(y)]; };   // (two at once could reach the page in either order)
const cardId = () => ev("return pendingAppr&&pendingAppr.id");
const external = async (aid, ans) => (await (await fetch(server + "/api/approve/answer", { method: "POST", headers: H, body: JSON.stringify({ id: aid, ans }) })).json()).ok;
const at = sel => ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
const mouse = (type, [x, y]) => send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
const click = async sel => { const p = await at(sel); await mouse("mousePressed", p); await mouse("mouseReleased", p); };
const KEYS = { Enter: ["Enter", 13, "\r"], y: ["KeyY", 89, "y"], n: ["KeyN", 78, "n"], Escape: ["Escape", 27, ""], " ": ["Space", 32, " "], Shift: ["ShiftLeft", 16, ""] };
const key = (type, k, autoRepeat = false) => { const [code, vk, text] = KEYS[k];
  return send("Input.dispatchKeyEvent", { type, key: k, code, windowsVirtualKeyCode: vk, autoRepeat, ...(type === "keyDown" && text ? { text } : {}) }); };
const press = async (k, autoRepeat = false) => { await key("keyDown", k, autoRepeat); await key("keyUp", k); };
const YES = '#appr [data-ans="yes"]', NO = '#appr [data-ans="no"]', ALWAYS = '#appr [data-ans="always"]';
const focus = sel => ev(sel ? `document.querySelector(${JSON.stringify(sel)}).focus(); return 1` : "document.activeElement.blur(); document.body.focus(); return 1");
let n = 0; const cmd = what => `echo ${what}-${++n}`;   // every command differs: an "always" must not carry over

// O4: the real thing, against a file
const victim = `${dir}/victim`;
writeFileSync(victim, "x");
let r = ask(`rm ${victim}`);
check(await shown(r), "the page shows the request the test sent");
await sleep(GUARD); await click(NO);
let ans = await settle(r);
check(ans && ans.ok === false && !ans.why, "deny: the server answers no", JSON.stringify(ans));
check(existsSync(victim), "deny: the file is still there");
r = ask(`rm ${victim}`);
await shown(r); await sleep(GUARD); await click(YES);
ans = await settle(r);
check(ans && ans.ok === true, "allow: the server answers yes", JSON.stringify(ans));
if (ans && ans.ok === true) rmSync(victim);   // as the agent would: it runs the command only on yes
check(!existsSync(victim), "allow: the file is gone");

// O1: early clicks on yes, no and always do nothing; the same click after the guard works
r = ask(cmd("early"));
await shown(r); await ev("__sentLog.length=0; return 1");
for (const b of [YES, NO, ALWAYS]) await click(b);
check(await settle(r, 300) === null && (await ev("return __sentLog.length")) === 0, "early clicks on yes, no and always: nothing sent, the card is still waiting");
await sleep(GUARD); await click(ALWAYS);
check((await settle(r))?.ok === true, "the same card answers a click on always after the guard");
r = ask(cmd("early-yes"));
await shown(r); await click(YES);
const pendingAfterEarly = await settle(r, 250) === null;
await sleep(GUARD); await click(YES);
check(pendingAfterEarly && (await settle(r))?.ok === true, "an early yes waits; yes after the guard answers it");
// a key handled late (the page busy past the deadline) counts from when it was pressed
r = ask(cmd("late-key"));
check(await shown(r), "(late) the card is on screen");
await ev("hideAsk(); document.activeElement.blur(); return 1");
check(await waitFor("apArmAt!==Infinity"), "(late) the guard has a deadline");
await ev(`const y=new KeyboardEvent('keydown',{key:'y',bubbles:true}); Object.defineProperty(y,'timeStamp',{value:performance.now()}); window.__lateY=y;
  window.__lateGap=null; await new Promise(r=>setTimeout(r,Math.max(0,apArmAt-performance.now())+150)); __lateGap=performance.now()-apArmAt; dispatchEvent(__lateY); return 1`);
const gap = await ev("return __lateGap");
check(gap > 0 && await settle(r, 250) === null, "a key pressed inside the guard but handled after it does not answer", `handled ${Math.round(gap)} ms after the deadline`);
await click(NO); await settle(r);

// O1: fresh (not repeated) keys and a click with no press (assistive tools) are held too, then work
const freshKey = async (k, want, focusSel) => { const q = ask(cmd(`fresh-${k}`)); await shown(q); await ev("hideAsk(); return 1"); await focus(focusSel);
  await press(k); const early = await settle(q, 250); await sleep(GUARD); await focus(focusSel); await press(k);
  check(early === null && (await settle(q))?.ok === want, `a fresh ${k === " " ? "Space" : k} is held, then answers`, JSON.stringify([early, q.done])); };
await freshKey("y", true, null); await freshKey("n", false, null); await freshKey("Escape", false, null); await freshKey("Enter", true, null);
await freshKey("Enter", false, NO);
// the count starts after the card is drawn: a page busy for 400 ms right after the card arrives still holds it 500 ms after
await ev(`window.__busy=null; const q=queueApproval; queueApproval=ev=>{ q(ev); const t=performance.now(); while(performance.now()-t<400); __busy=ev.detail; queueApproval=q; }; return 1`);
r = ask(cmd("busy"));
check(await shown(r) && await ev("return __busy") === r.command, "(busy) the card is on screen, and its first draw was slow");
await ev("hideAsk(); document.activeElement.blur(); return 1"); await sleep(150); await press("y");
check(await settle(r, 250) === null, "a key soon after a slow first draw is still held");
await sleep(GUARD); await click(NO); await settle(r);
for (const [sel, want] of [[NO, false], [ALWAYS, true]]) {
  const q = ask(cmd("noclick")); await shown(q);
  await ev(`document.querySelector(${JSON.stringify(sel)}).click(); return 1`); const early = await settle(q, 250);
  await sleep(GUARD); await ev(`document.querySelector(${JSON.stringify(sel)}).click(); return 1`);
  check(early === null && (await settle(q))?.ok === want, `a click with no press on ${sel.includes("always") ? "always" : "no"} is held, then answers`, JSON.stringify([early, q.done]));
}

// O1: "Answer in the terminal" (an agent card; the made-up id is answered by the page's stub, not the server)
await ev(`__fake.length=0; onEvent({t:'approve',id:'fake1',agent:'codex',tool:'Bash',project:'proj',detail:'uname -r',say:'',confirm:'click',always:false}); return 1`);
await waitFor("pendingAppr&&pendingAppr.id==='fake1'");
await click("#appr [data-term]");
check(await ev("return __fake.length") === 0 && await ev("return pendingAppr&&pendingAppr.id") === "fake1", "early click on Answer in the terminal: nothing sent");
await sleep(GUARD); await click("#appr [data-term]");
check(JSON.stringify(await ev("return __fake")) === JSON.stringify([["/api/approve/release", null]]), "Answer in the terminal works after the guard");

// O2: a second click on the next card, once it is on screen
let [a, b] = await askTwo(cmd("first"), cmd("second"));
await shown(a); await sleep(GUARD); await click(YES);
check(await shown(b), "the second card follows the first");
await click(YES);
const secondAt = await ev("return [performance.now(), apArmAt, apEl.classList.contains('arming'), (pendingAppr||{}).detail]");
check((await settle(a))?.ok === true && await settle(b, 300) === null, "a second click on the next card does not answer it", JSON.stringify([a.done, b.done, secondAt]));
await sleep(GUARD); await click(NO);
check((await settle(b))?.ok === false, "the next card answers after its guard");

// O2: repeated keys never answer, inside or after the guard, with focus on a button or not
r = ask(cmd("repeat"));
await ev("hideAsk(); return 1");
await shown(r);
for (const when of ["inside", "after"]) {
  if (when === "after") await sleep(GUARD);
  for (const f of [YES, null]) { await focus(f); for (const k of ["Enter", "y", "n", "Escape"]) await press(k, true); }
  check(await settle(r, 200) === null, `repeated Enter, Y, N and Escape ${when} the guard: the card is still waiting`);
}
await focus(null); await press("n");
check((await settle(r))?.ok === false, "a fresh N after the guard answers no");

// O2: a press that began on one card does not answer the next
[a, b] = await askTwo(cmd("pressA"), cmd("pressB"));
await shown(a); await sleep(GUARD);
check(await shown(a), "the first card is on screen before the press");
let pYes = await at(YES);
await mouse("mousePressed", pYes);
check(await external(await cardId(), "no"), "the first card ends while the button is held");
check(await shown(b), "the next card is on screen before the release");
await sleep(GUARD);
await mouse("mouseReleased", pYes);
check(await settle(b, 300) === null, "a press that began on the first card does not answer the next");
await click(NO);
check((await settle(b))?.ok === false, "a fresh click answers the next card");
[a, b] = await askTwo(cmd("mixA"), cmd("mixB"));
check(await shown(a), "(mixed) the first card is on screen");
await sleep(GUARD); pYes = await at(YES);
await mouse("mousePressed", pYes);
check(await external(await cardId(), "no"), "(mixed) the first card ends while the button is held");
check(await shown(b), "(mixed) the next card is on screen");
await sleep(GUARD); await focus(YES); await press("Shift");   // a key that answers nothing, on the next card
await mouse("mouseReleased", pYes);
check(await settle(b, 300) === null, "a key on the next card does not vouch for a mouse press that began before it");
await click(NO);
check((await settle(b))?.ok === false, "(mixed) a fresh click answers the next card");
[a, b] = await askTwo(cmd("spaceA"), cmd("spaceB"));
check(await shown(a), "(Space) the first card is on screen");
await sleep(GUARD); await focus(YES);
await key("keyDown", " ");
check(await external(await cardId(), "no"), "(Space) the first card ends while the key is held");
check(await shown(b), "(Space) the next card is on screen");
await sleep(GUARD);
await key("keyUp", " ");
check(await settle(b, 300) === null, "a Space press that began on the first card does not answer the next");
await sleep(100); await click(NO);
check((await settle(b))?.ok === false, "(Space) a fresh click answers the next card");

// O2: two pointers at once keep their own press records (synthetic PointerEvents: CDP drives one mouse)
// (a release and its click in one task, as a browser sends them)
const ptr = (sel, types, pid) => ev(`const el=document.querySelector(${JSON.stringify(sel)});
  for(const t of ${JSON.stringify(types)}) el.dispatchEvent(new PointerEvent(t,{pointerId:${pid},pointerType:'touch',bubbles:true,cancelable:true,detail:t==='click'?1:0})); return 1`);
[a, b] = await askTwo(cmd("twoA"), cmd("twoB"));
check(await shown(a), "(two pointers) the first card is on screen");
await sleep(GUARD);
await ptr(YES, ["pointerdown"], 11);
check(await external(await cardId(), "no"), "(two pointers) the first card ends while pointer A is down");
check(await shown(b), "(two pointers) the next card is on screen");
await sleep(GUARD); await ev("__sentLog.length=0; return 1");
await ptr(NO, ["pointerdown"], 12);
await ptr(YES, ["pointerup", "click"], 11);
check(await settle(b, 300) === null && (await ev("return __sentLog.length")) === 0, "pointer A's release does not answer the card pointer B is pressing");
await ptr(NO, ["pointerup", "click"], 12);
check((await settle(b))?.ok === false, "pointer B, pressed and released on the next card, answers it");

// Space reaches a card button only when push-to-talk steps aside (Settings open; the ask box takes the key itself): then it must follow the same rules
const spaceOn = async () => { await ev("hideAsk(); settings(true); return 1"); await sleep(600); };
const spaceOff = () => ev("settings(false); return 1");
r = ask(cmd("space-works"));
check(await shown(r), "(Space) the card is on screen");
await sleep(GUARD); await spaceOn(); await focus(NO); await press(" ");
check((await settle(r))?.ok === false, "with push-to-talk aside, Space on a focused no answers no (the Space cases below are live)");
await spaceOff();
[a, b] = await askTwo(cmd("heldA"), cmd("heldB"));
check(await shown(a), "(held Space) the first card is on screen");
await sleep(GUARD); await spaceOn(); await focus(YES);
await key("keyDown", " ");
check(await external(await cardId(), "no"), "(held Space) the first card ends while Space is held");
check(await shown(b), "(held Space) the next card is on screen");
await sleep(GUARD); await focus(YES);
for (let i = 0; i < 3; i++) await key("keyDown", " ", true);   // the held key repeats over the next card
await key("keyDown", "Shift"); await key("keyUp", "Shift");     // another key pressed and released meanwhile
await key("keyUp", " ");
check(await settle(b, 300) === null, "a held Space that began on the first card does not answer the next");
await focus(null); await click(NO); await settle(b); await spaceOff();
await spaceOn();
r = ask(cmd("space-early"));
check(await shown(r), "(early Space) the card is on screen");
await focus(YES);
await key("keyDown", " ");
await sleep(GUARD);
await key("keyUp", " ");
check(await settle(r, 300) === null, "a Space pressed inside the guard and released after it does not answer");
await focus(null); await spaceOff(); await click(NO); await settle(r);

// O1: picture consent on top of a card: its keys don't reach the card, and the card arms when consent closes
r = ask(cmd("under-consent"));
check(await shown(r), "(consent) the card is on screen");
await sleep(GUARD); await ev("hideAsk(); document.activeElement.blur(); onEvent({t:'consent',nonce:'n224',receivers:['someone']}); return 1");
check(await waitFor("document.body.classList.contains('consent')"), "the consent dialog covers the card");
await sleep(700); await press("y");
check(await settle(r, 250) === null, "Y under the consent dialog does not answer the card");
await press("Escape");
check(await waitFor("!document.body.classList.contains('consent')"), "Escape closes the consent dialog");
await press("y"); await click(YES);
check(await settle(r, 300) === null, "a card that was under the consent dialog is held when it shows");
await sleep(GUARD); await click(NO);
check((await settle(r))?.ok === false, "the card that was under the consent dialog answers after its guard");

// O2: Enter on a focused "no" says no
r = ask(cmd("enter-no"));
await shown(r); await sleep(GUARD); await ev("hideAsk(); return 1");   // (an open ask box turns the card's shortcuts off)
check(!await ev("return ask.classList.contains('on')"), "the ask box is closed");
await focus(NO); await press("Enter");
check((await settle(r))?.ok === false, "Enter on a focused no answers no", JSON.stringify(r.done));

// O1: a card waiting in a hidden window arms when the window is shown
await ev("nixiHidden(); return 1");
r = ask(cmd("hidden"));
await shown(r); await sleep(700);
await ev("nixiShown(false); return 1");
await click(YES);
check(await settle(r, 300) === null, "a click just after the window is shown does nothing");
await sleep(GUARD); await click(NO);
check((await settle(r))?.ok === false, "the card answers after the guard");

for (const [name, hide, show] of [["the password prompt", "onEvent({t:'askpass',id:'pw224'});", "pwClose();"],
    ["a background tab", "Object.defineProperty(document,'hidden',{configurable:true,get:()=>true}); document.dispatchEvent(new Event('visibilitychange'));",
     "delete document.hidden; document.dispatchEvent(new Event('visibilitychange'));"]]) {
  r = ask(cmd("unseen"));
  await shown(r); await sleep(GUARD); await ev(hide + " return 1"); await sleep(700); await ev(show + " return 1");   // (armed first: covering it must hold it again)
  await ev("hideAsk(); document.activeElement.blur(); return 1"); await press("y"); await click(YES);
  check(await settle(r, 300) === null, `a card behind ${name} is held when it shows`);
  await sleep(GUARD); await click(NO);
  check((await settle(r))?.ok === false, `the card behind ${name} answers after its guard`);
}

// O5: a spoken "yes" is not held
await ev("__heard='yes'; __sentLog.length=0; return 1");
r = ask(cmd("voice"));
check(await shown(r) || r.done !== null, "the voice card is shown");
const sent = await ev("return __sentLog");
check((await settle(r, 2000))?.ok === true && sent.length === 1 && sent[0][1] === "yes" && sent[0][2] === true,
  "a spoken yes is sent while the card is still held, and the server takes it", JSON.stringify(sent));
await ev("__heard=''; return 1");

// #278: a spoken yes is all that was said; the old mode switch (true = Nixi mode) makes no difference
const SAID = {
  yes: ["yes", "Yes.", "yes please", "Yes, please!", "Yes, go ahead.", "yeah yeah", "hey Nixi, yes", "Hey, Nixi, yes.", "please, Nixi, yes",
    "yes, hey Nixi", "“Yes.”", "please do it", "approve it", "approved", "Yes — do it", "go ahead, Nixi", "yes go ahead"],
  no: ["no", "No, yes was a mistake", "don't ask again", "don’t ask again", "wait", "yes, but not now, stop", "do not approve it"],
  null: ["she said yes, I think", "approved it", "ok", "sure", "fine", "please", "go", "always", "yes always", "every time",
    "yes, and tell her I called", "yesterday", "can you approve the budget", "", "nixi", "hey nixi please", "send it",
    "I'll do it tomorrow", "go ahead and eat without me", "yes å", "yesyes"],
};
for (const bridged of [true, false]) {
  const wrong = await ev(`return Object.entries(${JSON.stringify(SAID)}).flatMap(([want,all])=>all.map(s=>[s,String(voiceAnswer(s,${bridged})),want])).filter(([,got,want])=>got!==want)`);
  check(wrong.length === 0, `spoken answers mean what they should (${bridged ? "Nixi" : "direct"} mode)`, JSON.stringify(wrong));
}
await ev(`__heard='she said yes, I think'; __sentLog.length=0; window.__chips=[];   // what the chip showed, and whether it could be seen
  window.__chipObs=new MutationObserver(()=>__chips.push([chip.textContent,chip.classList.contains('on')])); __chipObs.observe(chip,{attributes:true,childList:true}); return 1`);
r = ask(cmd("overheard"));
await shown(r);
check(await waitFor("__chips.some(([t,on])=>on&&/just “yes” or “no”/.test(t))"), "a yes inside a sentence: the page asks for just yes or no", JSON.stringify(await ev("__chipObs.disconnect(); return __chips")));
await sleep(GUARD);
check(r.done === null && await ev("return __sentLog.length===0&&!!pendingAppr&&apEl.classList.contains('on')"),
  "a yes inside a sentence: nothing is sent and the card stays open", JSON.stringify(r.done));
await ev("__heard=''; return 1");
if (r.done === null) await click(NO);
check((await settle(r))?.ok === false, "a yes inside a sentence: the card still takes a click on no", JSON.stringify(r.done));
await ev("__heard='yes please'; return 1");
r = ask(cmd("politely"));
check((await settle(r, 10000))?.ok === true, "yes please: the server gets a yes", JSON.stringify(r.done));
await ev("__heard=''; return 1");

// O3: who and where, and the beyond line, for each publisher
const BEYOND = "This may reach beyond your computer.";
const card = () => ev("return [$('#apQ').textContent, $('#apWho').textContent, getComputedStyle($('#apWho')).display]");
const said = async (r, name, q, who) => { const up = await shown(r); const c = await card();
  check(up && c[0] === q && c[1] === who && c[2] !== "none", name, JSON.stringify(c));
  await sleep(GUARD); await click(NO); await settle(r); };
await said(ask(`curl https://example.org/${++n}`), "Nixi's own command that may reach out", "Can I run this?", `${BEYOND} Nixi`);
await said(ask(cmd("local")), "Nixi's own local command: no beyond line", "Can I run this?", "Nixi");
r = { command: null, done: null };
r.p = fetch(server + "/api/approve", { method: "POST", headers: H, body: JSON.stringify({ tool: "Edit", input: { file_path: `${dir}/repo/.git/hooks/pre-commit`, old_string: "a", new_string: "b" } }) }).then(x => x.json()).then(j => (r.done = j));
check(await waitFor("pendingAppr&&pendingAppr.tool==='Edit'"), "an edit asks");
let c = await card();
check(c[0] === "Can I change this file?" && c[1] === "Nixi · hooks", "an edit that asks (a git hook) names the file's folder", JSON.stringify(c));
await sleep(GUARD); await click(NO); await settle(r);
await ev(`onEvent({t:'approve',id:'fake2',agent:'codex',tool:'Bash',project:'proj',detail:'curl x',say:'',confirm:'click',always:false,beyond:true,beyond_text:${JSON.stringify(BEYOND)}}); return 1`);
await waitFor("pendingAppr&&pendingAppr.id==='fake2'"); c = await card();
check(c[0] === "Can I run this?" && c[1] === `${BEYOND} Codex · proj`, "another agent's card names it and its project", JSON.stringify(c));
await ev("approvalGone('fake2'); return 1");
await ev(`onEvent({t:'approve',id:'fake3',tool:'Run curl',q:'Run curl?',detail:'curl x',say:'',confirm:null,always:false,beyond:true,beyond_text:${JSON.stringify(BEYOND)}}); return 1`);
await waitFor("pendingAppr&&pendingAppr.id==='fake3'"); c = await card();
check(c[0] === "Run curl?" && c[1] === `${BEYOND} Nixi`, "a bridge card keeps its question", JSON.stringify(c));
await ev("approvalGone('fake3'); return 1");

// anything still waiting: no
for (let i = 0; i < 5 && await ev("return !!pendingAppr"); i++) { const aid = await cardId(); if (aid && !aid.startsWith("fake")) await external(aid, "no"); else await ev("approvalGone(pendingAppr.id); return 1"); await sleep(100); }
check(exc.size === 0, "no page exceptions", [...exc].join(" ; "));
console.log(fails.length ? `${fails.length} failed: ${fails.join("; ")}` : "all passed");
await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
process.exit(fails.length ? 1 : 0);
