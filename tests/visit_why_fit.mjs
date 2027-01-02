// Headless Chromium without a GPU. Feed the events to the page and record its outgoing calls.
import assert from "node:assert/strict";
import { connect, sleep } from "../app/static/style/gallery.mjs";

const [port, url, cards, answer] = process.argv.slice(2);
const questions = JSON.parse(cards), failures = [];
function check(actual, expected, message) {
  try { assert.deepEqual(actual, expected); }
  catch (e) { failures.push(message); console.error(`FAIL ${message}\n${e.message}`); }
}
for (const theme of ["dark", "light"]) {
  const { ev, view, cdp } = await connect(port, url, theme, false);
  for (const question of questions) {
    const note = question.note + "\n" + "CPU 100.0123456789 °C\n".repeat(4) + "last reading";
    await ev(`onEvent(${JSON.stringify({ ...question, note })}); return 1`);
    check(await ev("return [$('#apQ').textContent,$('#apCmd').textContent,$('#apHint').textContent,getComputedStyle($('#apCmd')).whiteSpace]"),
          [question.q, note, question.hint, "pre-wrap"], `${theme} ${question.id}: every line in the existing box`);
    await sleep(400);
    check(await ev(`const b=$('#apCmd'), r=document.createRange(), n=b.firstChild; b.scrollTop=b.scrollHeight; r.setStart(n,n.length-12); r.setEnd(n,n.length);
      const last=r.getBoundingClientRect(), box=b.getBoundingClientRect(), card=apEl.getBoundingClientRect(), in_=(x,y)=>x.top>=y.top-1&&x.bottom<=y.bottom+1&&x.left>=y.left-1&&x.right<=y.right+1;
      return [last.height>0,in_(last,box),in_(box,card),card.bottom<=innerHeight+1,b.scrollWidth<=b.clientWidth]`), [true, true, true, true, true], `${theme} ${question.id}: the last row can be seen`);
    await ev(`approvalGone('${question.id}'); return 1`);
  }
  const command = { ...questions[0], why: undefined, cmd: "lock", id: "cmd", note: "x".repeat(250) };
  await ev(`onEvent(${JSON.stringify(command)}); return 1`);
  check(await ev("return $('#apCmd').textContent.length"), 200, "the command still has its old limit");
  await ev("approvalGone('cmd'); return 1");
  await view(1140);
  await ev(`window.nixiLayout(200,0); window.calls=[]; window.said=[]; window.drawLine=null;
    const f=window.fetch.bind(window); window.fetch=(u,o)=>{ if(o?.method==='POST') calls.push([new URL(u,location.href).pathname,o.body]); return f(u,o); };
    enqueue=(text,opts)=>{ said.push(text); window.drawLine=()=>opts.on(0,.1); }; return 1`);
  const body = answer + "\n" + "A long answer from the remote desk. ".repeat(25) + "Last word.";
  const card = { kind: "why", title: "Written by Claude on " + "razer-".repeat(5) + "pc", text: body,
    rows: questions[0].note.split("\n"), source: "Read at 14:05" };
  const say = "I've written it down.";
  for (const mode of ["scene", "off", "notch"]) {
    await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: mode === "scene" ? "no-preference" : "reduce" }] });
    await ev(`clearInterval(window.whySceneTimer); window.whySceneTimer=setInterval(()=>{info.visit_scene=${mode !== "off"};},10);
      info.visit_scene=${mode !== "off"}; document.body.classList.toggle('bar',${mode === "notch"});
      localStorage.setItem(visitKey('razer'),visitDay()); visitStart({id:'${mode}',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'ask razer why its fan is loud');
      onEvent(${JSON.stringify({ t: "visit", id: mode, q: "why_fan", case: "answer", look: { character: "skull" }, lines: [{ who: "guest", text: say }], card })}); return 1`);
    check(await ev("return said.splice(0)"), [say], `${theme} ${mode}: only the fixed sentence is spoken`);
    check(await ev("return stg?.kind==='why'"), false, "the answer waits until the visitor finishes");
    await ev("drawLine(); return 1"); await sleep(1350);
    if (mode === "notch") {
      check(await ev("return !visit&&!$('#stg').getClientRects().length"), true, "the notch keeps the answer out of its caption");
      await ev("document.body.classList.remove('bar'); return 1");
    }
    check(await ev(`const b=$('#stgBd'); return [stg?.kind,$('#stgT').textContent,b.textContent,
      b.scrollHeight>b.clientHeight,!!b.querySelector('b,a'),$('#stgFn').textContent,pendingAppr!==null]`),
      ["why", card.title, body + card.rows.join(""), true, false, card.source, false], `${theme} ${mode}: literal text and every reading, in a scrolling card`);
    check(await ev(`const b=$('#stgBd'); b.scrollTop=b.scrollHeight; return b.scrollTop>0`), true, "the readings at the bottom can be reached");
    check(await ev(`const p=$('#stgT'); return p.scrollWidth<=p.clientWidth&&p.scrollHeight<=p.clientHeight`),
          true, "the full machine name is visible on the plate");
    check(await ev(`stgUse=performance.now()-31000; stageTick(); return stgState`), "open", "the answer stays");
    check(await ev(`$('#stgX').click(); return [stgState,$('#stgBd').textContent]`), ["closed", ""], "close removes the answer");
    check(await ev(`return calls.every(([p,b])=>!b?.includes('lock the screen')&&!/\\/api\\/(ask|quick|say|tts|stage\\/act|visit\\/allow)$/.test(p))`),
          true, "the text reaches no route or approval");
  }
  for (const [name, on, off] of [["fullscreen", "SIT.fullscreen=true", "SIT.fullscreen=false"], ["another question", "pendingAppr={id:'x'}", "pendingAppr=null"]]) {
    await ev(`info.visit_scene=false; visitStart({id:'held ${name}',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'question'); ${on};
      onEvent(${JSON.stringify({ t: "visit", id: "held " + name, q: "why_fan", case: "answer", look: { character: "skull" }, lines: [{ who: "guest", text: say }], card })}); drawLine(); return 1`);
    await sleep(1500); check(await ev("return [!!visit,stgState]"), [false, "closed"], `${theme} ${name}: nothing is drawn over it`);
    await ev(`${off}; return 1`); await sleep(900);
    check(await ev("return [stg?.kind,stgState]"), ["why", "open"], `${theme} ${name}: the answer comes afterwards`);
    await ev("$('#stgX').click(); return 1");
  }
  for (const [name, end] of [["stop", "onEvent({t:'visit_end'})"], ["a new visit", "visitStart({id:'next',machine:'razer',name:'Razer',q:'load',call:'Razer?'},'question'); visitEnd()"]]) {
    await ev(`info.visit_scene=false; SIT.fullscreen=true; visitStart({id:'dropped ${name}',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'question');
      onEvent(${JSON.stringify({ t: "visit", id: "dropped " + name, q: "why_fan", case: "answer", look: { character: "skull" }, lines: [{ who: "guest", text: say }], card })}); drawLine(); return 1`);
    await sleep(1200); await ev(`${end}; SIT.fullscreen=false; return 1`); await sleep(900);
    check(await ev("return stgState"), "closed", `${theme}: a waiting answer is dropped by ${name}`);
  }
  await ev(`info.visit_scene=true; visitStart({id:'waiting',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'question');
    onEvent({t:'visit',id:'waiting',q:'why_fan',case:'asking',more:true,lines:[]}); $('#stgX').click(); return 1`);
  check(await ev("return calls.some(([p,b])=>p==='/api/visit/end'&&JSON.parse(b).id==='waiting')"), true, "closing the waiting window cancels");
  await ev(`visitStart({id:'unload',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'question');
    window.dispatchEvent(new Event('pagehide')); return 1`);
  check(await ev("return calls.some(([p,b])=>p==='/api/visit/end'&&JSON.parse(b).id==='unload')"), true, "leaving the page cancels");
  check(await ev(`const start=visitAt; window.limit=0; visitAt=(ms,f)=>{ if(ms>20000){ window.limit=ms; window.expire=f; } else start(ms,f); };
    visitStart({id:'timeout',machine:'razer',name:'Razer',q:'why_fan',call:'Razer?'},'question');
    onEvent({t:'visit',id:'timeout',q:'why_fan',case:'asking',more:true,lines:[]});
    if(window.expire) expire(); visitAt=start; return [limit,!!visit]`), [110000, false], "progress cannot extend the 110-second wait");
}
process.exit(failures.length ? 1 : 0);
