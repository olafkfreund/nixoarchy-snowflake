// Conversation offer card after a Guide refusal (#194 step 2):
//   (a) two guide_refused SSE events in one turn -> absent before EOF, one card in #guideOffer inside #plate after turn,
//       explanation + desktop-control disclosure before buttons, zero trust requests before click, button centres inside
//       sendRegion() input regions in click-through mode;
//   (b) guide_refused followed by a turn error still renders the offer card;
//   (c) Stay at Guide closes the card, trust stays Guide, zero /mechanic, replay, or grant requests;
//   (d) clicking Switch to Mechanic twice while pending sends only one /mechanic request;
//   (e) positive ack, refusal message, HTTP 409 busy, and bridge exit before confirmation all render on the card,
//       refresh trust state, and never replay the blocked action.
//   node tests/offer_mechanic_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Exit 0 = pass.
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

await send("Page.enable"); await send("Runtime.enable");
const exc = new Set();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.method === "Runtime.exceptionThrown") exc.add(m.params.exceptionDetails.exception?.description?.split("\n").slice(0, 2).join(" | ")); });
await send("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url }); await sleep(4000);

const fails = [];
const check = (ok, what, got) => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${!ok && got !== undefined ? "  → " + JSON.stringify(got) : ""}`);
  if (!ok) fails.push(what);
};

await ev(`
  setInterval(()=>{ nextFidAt=1e15; },50);
  sfx=()=>{}; enqueue=()=>{}; muted=true;
  info.idle_mode='off'; if(window.setIdle) setIdle('full');
  info.bridge=true; info.trust='guide'; info.click_through=true;
  window.__trust='guide';
  window.__native=[];
  window.webkit={messageHandlers:{nixiui:{postMessage:m=>window.__native.push(String(m))}}};
  window.__reqs=[];
  window.__stateCalls=0;
  window.__askHandler=null;
  window.__mechHandler=null;
  const f0=window.fetch.bind(window);
  window.fetch=async(u,o)=>{
    const s=String(u), path=s.split('?')[0], method=(o&&o.method)||'GET';
    let body=null;
    if(o&&typeof o.body==='string'){ try{ body=JSON.parse(o.body); }catch(e){ body=o.body; } }
    if(/\\/api\\/quick$/.test(path)) return new Response('{}',{status:200,headers:{'Content-Type':'application/json'}});
    if(/\\/api\\/request-timing$/.test(path)) return new Response('{}',{status:200,headers:{'Content-Type':'application/json'}});
    if(/\\/api\\/state$/.test(path)){
      window.__stateCalls++;
      const r=await f0(u,o);
      const j=await r.json();
      return new Response(JSON.stringify({...j, bridge:true, trust:window.__trust, click_through:info.click_through}),{status:200,headers:{'Content-Type':'application/json'}});
    }
    window.__reqs.push({path, method, body});
    if(/\\/api\\/ask$/.test(path)){
      if(body&&body.prompt==='/mechanic'){
        if(window.__mechHandler) return window.__mechHandler(body);
        return new Response('data: {"t":"delta","text":"Trust set to Mechanic."}\\n\\ndata: {"t":"result","text":""}\\n\\ndata: {"t":"done"}\\n\\n',{status:200,headers:{'Content-Type':'text/event-stream'}});
      }
      if(window.__askHandler) return window.__askHandler(body);
      return new Response('data: {"t":"result","text":"ok"}\\n\\ndata: {"t":"done"}\\n\\n',{status:200,headers:{'Content-Type':'text/event-stream'}});
    }
    return f0(u,o);
  };
  window.__lastRegions=()=>{
    const m=[...window.__native].reverse().find(x=>x.startsWith('region:'));
    return m?JSON.parse(m.slice(7)):null;
  };
  window.__offerBtns=()=>{
    const host=document.querySelector('#guideOffer');
    if(!host) return [];
    return [...host.querySelectorAll('button')];
  };
  window.__btnByText=txt=>window.__offerBtns().find(b=>b.textContent.trim()===txt)||null;
  window.__mechReqs=()=>window.__reqs.filter(r=>r.path.endsWith('/api/ask')&&r.body&&r.body.prompt==='/mechanic');
  window.__grantReqs=()=>window.__reqs.filter(r=>/mirror|grant|approve/i.test(r.path));
  window.__sse=chunks=>{
    const enc=new TextEncoder();
    return new Response(new ReadableStream({
      start(c){ for(const ch of chunks) c.enqueue(enc.encode(ch)); c.close(); }
    }),{status:200,headers:{'Content-Type':'text/event-stream'}});
  };
  return 1;
`);

// (a) Two guide_refused events in one turn: absent before EOF, one card after EOF, disclosure before buttons,
//     zero trust requests before click, both button centres in registered input regions.
{
  const a = await ev(`
    window.__reqs.length=0; window.__native.length=0; window.__trust='guide'; info.trust='guide';
    const enc=new TextEncoder();
    let ctrl=null;
    window.__askHandler=()=>new Response(new ReadableStream({
      start(c){
        ctrl=c;
        c.enqueue(enc.encode('data: {"t":"guide_refused","text":"Guide \\u00b7 not run: bash"}\\n\\n'));
        c.enqueue(enc.encode('data: {"t":"guide_refused","text":"Guide \\u00b7 not run: bash"}\\n\\n'));
        c.enqueue(enc.encode('data: {"t":"delta","text":"Blocked in Guide mode."}\\n\\n'));
      }
    }),{status:200,headers:{'Content-Type':'text/event-stream'}});

    const turnP=send('install htop');
    await new Promise(r=>setTimeout(r,180));
    const elPre=document.querySelector('#guideOffer');
    const preVisible=!!(elPre&&!elPre.hidden&&elPre.getBoundingClientRect().height>0&&elPre.textContent.trim());
    const preMech=window.__mechReqs().length;

    ctrl.enqueue(enc.encode('data: {"t":"result","text":""}\\n\\ndata: {"t":"done"}\\n\\n'));
    ctrl.close();
    await turnP;
    await new Promise(r=>setTimeout(r,80));

    const el=document.querySelector('#guideOffer');
    const inPlate=!!(el&&plate.contains(el));
    const visible=!!(el&&!el.hidden&&el.getBoundingClientRect().height>0);
    const cards=el?el.querySelectorAll('.go-card').length:0;
    const sw=window.__btnByText('Switch to Mechanic');
    const stay=window.__btnByText('Stay at Guide');
    const btns=window.__offerBtns().map(b=>b.textContent.trim());
    const fullText=el?el.textContent:'';

    // Check disclosure text appears before the first button in DOM order and visually above both buttons
    let discBeforeButtons=false, discText='';
    if(el&&sw&&stay){
      const ps=[...el.querySelectorAll('p,div')].filter(n=>!n.contains(sw)&&!n.contains(stay)&&/who controls the desktop/i.test(n.textContent));
      const dEl=ps[0]||null;
      if(dEl){
        discText=dEl.textContent;
        const posOk=!!(dEl.compareDocumentPosition(sw)&Node.DOCUMENT_POSITION_FOLLOWING)&&!!(dEl.compareDocumentPosition(stay)&Node.DOCUMENT_POSITION_FOLLOWING);
        const dr=dEl.getBoundingClientRect(), sr=sw.getBoundingClientRect(), tr=stay.getBoundingClientRect();
        discBeforeButtons=posOk&&dr.height>0&&dr.bottom<=sr.top+2&&dr.bottom<=tr.top+2;
      }
    }

    const regions=window.__lastRegions();
    const covers=(r,rs)=>Array.isArray(rs)&&r.width>0&&r.height>0&&(()=>{
      const cx=r.left+r.width/2, cy=r.top+r.height/2;
      return rs.some(([x,y,w,h])=>cx>=x&&cx<=x+w&&cy>=y&&cy<=y+h);
    })();
    const swR=sw?sw.getBoundingClientRect():null;
    const stayR=stay?stay.getBoundingClientRect():null;
    const offerR=el?el.getBoundingClientRect():null;

    return {
      preVisible, preMech, inPlate, visible, cards, btns, fullText, discText, discBeforeButtons,
      postMech:window.__mechReqs().length,
      postGrant:window.__grantReqs().length,
      swCovered:swR?covers(swR,regions):false,
      stayCovered:stayR?covers(stayR,regions):false,
      swCenter:swR?[swR.left+swR.width/2, swR.top+swR.height/2]:null,
      stayCenter:stayR?[stayR.left+stayR.width/2, stayR.top+stayR.height/2]:null,
      offerTop:offerR?offerR.top:null,
      offerBottom:offerR?offerR.bottom:null,
      regions
    };
  `);

  check(!a.preVisible, "(a) offer card is absent before SSE EOF", a.preVisible);
  check(a.preMech === 0, "(a) zero /mechanic requests while stream is open", a.preMech);
  check(a.inPlate && a.visible, "(a) #guideOffer renders visibly inside #plate after turn finishes", { inPlate: a.inPlate, visible: a.visible });
  check(a.cards === 1 && a.btns.length === 2, "(a) two refusals in one turn produce exactly one card with two buttons", { cards: a.cards, btns: a.btns });
  check(a.btns.includes("Switch to Mechanic") && a.btns.includes("Stay at Guide"), "(a) card shows Switch to Mechanic and Stay at Guide buttons", a.btns);
  check(/blocked/i.test(a.fullText) && /mechanic/i.test(a.fullText) && /approval/i.test(a.fullText) && /remember/i.test(a.fullText),
    "(a) card copy explains action was blocked and Mechanic runs commands with approval including remembered approvals", a.fullText);
  check(a.discBeforeButtons && /who controls the desktop/i.test(a.discText) && /ai-mirror asks in its own dialog/i.test(a.discText)   // (#253 wording)
    && /omarchy tools ask on a nixi card/i.test(a.discText) && /only a click grants/i.test(a.discText)
    && /switching trust gives neither/i.test(a.discText) && /stop ends what nixi brokered/i.test(a.discText) && /a shell command you approve can still act as you/i.test(a.discText),
    "(a) desktop-control disclosure is visible before either button with all required details", { discBeforeButtons: a.discBeforeButtons, discText: a.discText });
  check(a.postMech === 0 && a.postGrant === 0, "(a) zero trust or grant requests before any button is clicked", { postMech: a.postMech, postGrant: a.postGrant });
  check(a.swCovered && a.stayCovered, "(a) both button centres fall inside a registered sendRegion() input region in click-through mode",
    { swCovered: a.swCovered, stayCovered: a.stayCovered, swCenter: a.swCenter, stayCenter: a.stayCenter, regions: a.regions });
  check(a.offerTop !== null && a.offerTop >= 34 && a.offerBottom <= 460, "(a) offer card sits inside viewport and below #mirBar band (y >= 34)",
    { top: a.offerTop, bottom: a.offerBottom });
}

// (b) guide_refused followed by a turn error (failed = true): card still renders after stream completion
{
  const b = await ev(`
    window.__reqs.length=0; window.__trust='guide'; info.trust='guide';
    window.__askHandler=()=>window.__sse([
      'data: {"t":"guide_refused","text":"Guide \\u00b7 not run: bash"}\\n\\n',
      'data: {"t":"error","text":"bridge stream failed"}\\n\\n',
      'data: {"t":"done"}\\n\\n'
    ]);
    await send('edit /etc/hosts');
    await new Promise(r=>setTimeout(r,80));
    const el=document.querySelector('#guideOffer');
    return {
      visible:!!(el&&!el.hidden&&el.getBoundingClientRect().height>0&&plate.contains(el)),
      cards:el?el.querySelectorAll('.go-card').length:0,
      hasSwitch:!!window.__btnByText('Switch to Mechanic'),
      hasStay:!!window.__btnByText('Stay at Guide'),
      mech:window.__mechReqs().length
    };
  `);
  check(b.visible && b.cards === 1 && b.hasSwitch && b.hasStay, "(b) offer card still renders when guide_refused is followed by a turn error", b);
  check(b.mech === 0, "(b) zero /mechanic requests sent on refusal-then-error turn", b.mech);
}

// (c) Stay at Guide: card closes, trust stays Guide, zero /mechanic, replay, or grant requests, input region updated
{
  const c = await ev(`
    window.__reqs.length=0; window.__native.length=0; window.__trust='guide'; info.trust='guide';
    const sw=window.__btnByText('Switch to Mechanic');
    const stay=window.__btnByText('Stay at Guide');
    const swR=sw?sw.getBoundingClientRect():null;
    const swPt=swR?[swR.left+swR.width/2, swR.top+swR.height/2]:null;
    if(stay) stay.click();
    await new Promise(r=>setTimeout(r,80));
    const el=document.querySelector('#guideOffer');
    const hidden=!el||el.hidden||el.getBoundingClientRect().height===0;
    const rs=window.__lastRegions();
    const stillCovered=swPt&&Array.isArray(rs)?rs.some(([x,y,w,h])=>swPt[0]>=x&&swPt[0]<=x+w&&swPt[1]>=y&&swPt[1]<=y+h):null;
    return {
      hidden,
      trust:info.trust,
      reqs:window.__reqs.slice(),
      regionSent:window.__native.some(m=>m.startsWith('region:')),
      stillCovered
    };
  `);
  check(c.hidden, "(c) Stay at Guide closes the offer card", c.hidden);
  check(c.trust === "guide", "(c) trust stays Guide after Stay at Guide", c.trust);
  check(c.reqs.length === 0, "(c) zero /mechanic, replay, or grant requests after Stay at Guide", c.reqs);
  check(c.regionSent && c.stillCovered === false, "(c) dismiss updates sendRegion() so card area passes clicks through", { regionSent: c.regionSent, stillCovered: c.stillCovered });
}

// (d) Click Switch to Mechanic twice while pending -> only one /mechanic request sent
{
  const d = await ev(`
    window.__reqs.length=0; window.__trust='guide'; info.trust='guide';
    window.__askHandler=()=>window.__sse([
      'data: {"t":"guide_refused","text":"Guide \\u00b7 not run: bash"}\\n\\n',
      'data: {"t":"result","text":"Not run."}\\n\\n',
      'data: {"t":"done"}\\n\\n'
    ]);
    await send('restart nginx');
    await new Promise(r=>setTimeout(r,60));
    window.__reqs.length=0;

    let release=null;
    window.__mechHandler=()=>new Promise(res=>{ release=res; });

    const sw=window.__btnByText('Switch to Mechanic');
    if(sw){
      sw.click();
      sw.click();
      // Even if a caller bypasses disabled, the pending boolean must still guard
      sw.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    }
    await new Promise(r=>setTimeout(r,80));
    const whilePending=window.__mechReqs().length;
    const body=window.__mechReqs()[0]?.body||null;

    if(release){
      window.__trust='mechanic';
      release(window.__sse([
        'data: {"t":"delta","text":"Trust set to Mechanic."}\\n\\n',
        'data: {"t":"result","text":""}\\n\\n',
        'data: {"t":"done"}\\n\\n'
      ]));
    }
    await new Promise(r=>setTimeout(r,150));
    const afterDone=window.__mechReqs().length;
    const replays=window.__reqs.filter(r=>r.path.endsWith('/api/ask')&&r.body&&r.body.prompt!=='/mechanic');
    return { whilePending, afterDone, body, replays:replays.length };
  `);
  check(d.whilePending === 1 && d.afterDone === 1, "(d) clicking Switch to Mechanic twice while pending sends only one /mechanic request", d);
  check(d.body && d.body.prompt === "/mechanic" && d.body.you === "/mechanic", "(d) /mechanic request payload matches existing /api/ask contract", d.body);
  check(d.replays === 0, "(d) switching never replays the blocked action", d.replays);
}

// (e) Positive ack, refusal message, HTTP 409 busy, bridge exit before confirmation
const outcomes = [
  {
    name: "positive acknowledgement",
    nextTrust: "mechanic",
    wantText: "Trust set to Mechanic.",
    handlerJs: `()=>window.__sse(['data: {"t":"delta","text":"Trust set to Mechanic."}\\n\\n','data: {"t":"result","text":""}\\n\\n','data: {"t":"done"}\\n\\n'])`
  },
  {
    name: "refusal message",
    nextTrust: "guide",
    wantText: "Cannot switch to Mechanic right now.",
    handlerJs: `()=>window.__sse(['data: {"t":"delta","text":"Cannot switch to Mechanic right now."}\\n\\n','data: {"t":"result","text":""}\\n\\n','data: {"t":"done"}\\n\\n'])`
  },
  {
    name: "HTTP 409 busy response",
    nextTrust: "guide",
    wantText: "still working on the last one",
    handlerJs: `()=>new Response(JSON.stringify({error:'still working on the last one'}),{status:409,headers:{'Content-Type':'application/json'}})`
  },
  {
    name: "bridge exit before confirmation",
    nextTrust: "guide",
    wantText: "The nixi bridge stopped before it confirmed the trust level.",
    handlerJs: `()=>window.__sse(['data: {"t":"delta","text":"The nixi bridge stopped before it confirmed the trust level."}\\n\\n','data: {"t":"result","text":""}\\n\\n','data: {"t":"done"}\\n\\n'])`
  }
];

for (const oc of outcomes) {
  const r = await ev(`
    window.__trust='guide'; info.trust='guide';
    window.__askHandler=()=>window.__sse([
      'data: {"t":"guide_refused","text":"Guide \\u00b7 not run: bash"}\\n\\n',
      'data: {"t":"result","text":"Blocked."}\\n\\n',
      'data: {"t":"done"}\\n\\n'
    ]);
    await send(${JSON.stringify("blocked command for " + oc.name)});
    await new Promise(r=>setTimeout(r,60));
    window.__reqs.length=0; window.__stateCalls=0;
    window.__trust=${JSON.stringify(oc.nextTrust)};
    window.__mechHandler=${oc.handlerJs};

    const sw=window.__btnByText('Switch to Mechanic');
    if(sw) sw.click();
    await new Promise(r=>setTimeout(r,180));
    const el=document.querySelector('#guideOffer');
    const txt=el?el.textContent:'';
    const replays=window.__reqs.filter(x=>x.path.endsWith('/api/ask')&&x.body&&x.body.prompt!=='/mechanic');
    return {
      hasOutcome:txt.includes(${JSON.stringify(oc.wantText)}),
      okShown:!!el?.querySelector('.go-st.ok'),
      txt,
      trust:info.trust,
      stateCalls:window.__stateCalls,
      mechCalls:window.__mechReqs().length,
      replays:replays.length,
      grants:window.__grantReqs().length
    };
  `);
  check(r.hasOutcome, `(e) ${oc.name}: card displays outcome`, r.txt);
  check(r.okShown === (oc.nextTrust === "mechanic"), `(e) ${oc.name}: shown as ${oc.nextTrust === "mechanic" ? "confirmed" : "failed"}`, r.okShown);
  check(r.trust === oc.nextTrust && r.stateCalls >= 1, `(e) ${oc.name}: refreshes trust state to ${oc.nextTrust}`, { trust: r.trust, stateCalls: r.stateCalls });
  check(r.mechCalls === 1 && r.replays === 0 && r.grants === 0, `(e) ${oc.name}: one /mechanic request, never replays blocked action or sends grant`,
    { mechCalls: r.mechCalls, replays: r.replays, grants: r.grants });
}

// (f) Bar, calm, hover and peek: the card is not drawn and takes no clicks; it shows again in normal view
{
  const f = await ev(`
    showGuideOffer(); await new Promise(r=>setTimeout(r,60));
    const out={};
    for(const m of ['bar','calm','hover','peek']){
      if(m==='calm') settings(true); else document.body.classList.add(m);   // calm follows an open Settings or panel
      sendRegion(true); await new Promise(r=>setTimeout(r,300));
      const el=document.querySelector('#guideOffer'), r=el.getBoundingClientRect();
      out[m]={drawn:r.height>0, visible:guideOfferVisible()};
      if(m==='calm') settings(false); else document.body.classList.remove(m);
    }
    sendRegion(true); await new Promise(r=>setTimeout(r,60));
    out.normal=document.querySelector('#guideOffer').getBoundingClientRect().height>0;
    hideGuideOffer(); return out;`);
  for (const m of ["bar", "calm", "hover", "peek"]) check(!f[m].drawn && !f[m].visible, `(f) ${m}: offer card is not drawn and not an input region`, f[m]);
  check(f.normal, "(f) the card shows again in normal view", f.normal);
}

// (g) A focused offer button keeps its own Enter and Space: the window's shortcuts (ask box, push-to-talk) never see them
{
  const g = await ev(`
    showGuideOffer(); await new Promise(r=>setTimeout(r,60));
    const seen=[], spy=e=>seen.push(e.type+':'+e.key);
    window.addEventListener('keydown',spy); window.addEventListener('keyup',spy);
    for(const b of document.querySelectorAll('#guideOffer button')){ b.focus();
      for(const key of ['Enter',' ']) for(const type of ['keydown','keyup'])
        b.dispatchEvent(new KeyboardEvent(type,{key,bubbles:true,cancelable:true})); }
    window.removeEventListener('keydown',spy); window.removeEventListener('keyup',spy);
    const buttons=document.querySelectorAll('#guideOffer button').length; hideGuideOffer(); return {seen,buttons};`);
  check(g.buttons === 2 && g.seen.length === 0, "(g) Enter and Space on a focused offer button never reach the window's shortcuts", g);
}

check(exc.size === 0, "no page exceptions", [...exc].join(" ;; "));
await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
ws.close();
if (fails.length) { console.log(`\n${fails.length} failed: ${fails.join(", ")}`); process.exit(1); }
console.log("\noffer mechanic fit: ok");
