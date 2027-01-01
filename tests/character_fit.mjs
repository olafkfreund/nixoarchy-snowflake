// Characters (#178): the registry contract in the page (CHARACTERS, BODY, setCharacter), and what each character must hold to.
//   node tests/character_fit.mjs <cdp-port> <page-url> char <id>          one character's cases (exit 77 = id not in CHARACTERS)
//   node tests/character_fit.mjs <cdp-port> <page-url> new <id>           same contract plus native size and signature motion
//   node tests/character_fit.mjs <cdp-port> <page-url> pixels <base-url> [id]  here vs the same character on origin/main
// Needs a headless Chromium started with --disable-gpu (never a desktop browser: an animated page on a forced-GPU
// Chrome hung an AMD GPU twice, #138). Exit 0 = pass.
const [port, url, mode, arg, pixelId='snowflake'] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));

class Tab {
  static async open() {
    const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
    const tab = new Tab(t); await new Promise(r => tab.ws.addEventListener("open", r, { once: true }));
    await tab.send("Page.enable"); await tab.send("Emulation.setDeviceMetricsOverride", { width: 340, height: 460, deviceScaleFactor: 1, mobile: false });
    return tab;
  }
  constructor(t) {
    this.t = t; this.ws = new WebSocket(t.webSocketDebuggerUrl); this.id = 0; this.pend = new Map();
    this.ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && this.pend.has(m.id)) { this.pend.get(m.id)(m); this.pend.delete(m.id); } });
  }
  send(method, params = {}) { return new Promise(r => { const i = ++this.id; this.pend.set(i, r); this.ws.send(JSON.stringify({ id: i, method, params })); }); }
  async ev(js) { const r = await this.send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; }
  async load(method, params) {
    const previous = await this.ev("return performance.timeOrigin");
    await this.send(method, params);
    const deadline = Date.now() + 20000;
    while (Date.now() < deadline) {
      if (await this.ev(`return performance.timeOrigin!==${previous} && document.readyState==='complete' && typeof post==='function'`)) {
        await this.ev("if(typeof initialState==='undefined') await refresh(); else await initialState; return 1");
        return;
      }
      await sleep(100);
    }
    throw new Error('Nixi did not load before the character checks');
  }
  go(url) { return this.load("Page.navigate", { url }); }
  close() { return fetch(`http://127.0.0.1:${port}/json/close/${this.t.id}`, { signal: AbortSignal.timeout(5000) }).catch(() => {}); }
}
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); return ok; };
// what a failing check saw (#179): written only when NIXI_FIT_ARTIFACTS is set, and never throws into a check
const EV = process.env.NIXI_FIT_ARTIFACTS || "";
const evidence = async (name, build) => {
  if (!EV) return;
  const tag = String(name).replace(/[^A-Za-z0-9._-]+/g, "_");
  let files;
  try { files = await build(); } catch (e) { console.log(`evidence not written: ${tag}: ${e.message}`); return; }
  const fs = await import("node:fs");
  try { fs.mkdirSync(EV, { recursive: true }); } catch (e) { console.log(`evidence not written: ${tag}: ${e.message}`); return; }
  for (const [f, data] of Object.entries(files || {})) {
    let v = data;
    if (typeof v === "function") try { v = await v(); } catch (e) { console.log(`evidence not written: ${tag}/${f}: ${e.message}`); continue; }   // (one failed capture keeps the rest)
    if (v == null) continue;
    try { fs.writeFileSync(`${EV}/${tag}-${f}`, v); } catch (e) { console.log(`evidence not written: ${tag}/${f}: ${e.message}`); }
  }
};
const shot = async tab => Buffer.from((await tab.send("Page.captureScreenshot", { format: "png" })).result.data, "base64");
const done = async (...tabs) => { for (const t of tabs) await t.close(); console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall ok"); process.exit(fails.length ? 1 : 0); };

// ---------- the pixel comparison: the same state drawn by this page and by origin/main ----------
if (mode === "pixels") {
  // a fixed clock and a fixed dice; the rAF loop is ours (frame(ts) is called by hand), animations and transitions are off
  const PRE = `(()=>{ let T=1000; performance.now=()=>T; Date.now=()=>1.7e12+T; Math.random=()=>.5;
    window.__setT=v=>{ T=v; };
    const f0=window.fetch.bind(window); window.fetch=(u,o)=>String(u).includes('/api/click-key')?Promise.resolve(new Response('{}',{status:403})):f0(u,o);   /* #179: a used server must not be spoiled (its note draws in the bar) */
    window.__raf=[]; window.requestAnimationFrame=cb=>{ window.__raf.push(cb); return window.__raf.length; };
    document.addEventListener('DOMContentLoaded',()=>{ const s=document.createElement('style');
      s.textContent='*,*::before,*::after{transition:none!important;animation:none!important}#fx,#fxBack,#flash,#orbBack,#orbFront,#paint,#micBars,#lock{display:none!important}'; document.head.append(s); }); })();`;
  const STATES = {
    idle: "transientUntil=0;",
    happy: "poke('happy',1e12);",
    surprised: "poke('surprised',1e12);",
    bar: "transientUntil=0; document.body.classList.add('bar','bar-done','e-top');",
    music: "transientUntil=0; info.look_music=true; info.look_beat=false; SIT.music=true; sitOn.music=true;",
  };
  const shoot = async (u) => {
    const tab = await Tab.open();
    await tab.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await tab.send("Animation.enable"); await tab.send("Animation.setPlaybackRate", { playbackRate: 0 });
    await tab.send("Page.addScriptToEvaluateOnNewDocument", { source: PRE });
    await tab.go(u);
    const out = {};
    for (const [name, js] of Object.entries(STATES)) {
      await tab.ev(`document.body.classList.remove('bar','bar-done','e-top'); ORBS.length=0;
        for(const k of Object.keys(SIT)) if(typeof SIT[k]==='boolean') SIT[k]=false; SIT.weather=null; SIT.day=true;
        AMB={sys:[],cal:null,weather:null}; attnPend=null; AM=null; propOn=null; FID=null; lowFx=true;
        applyLook({body:'#1b2a4a',pupL:'#3e5993',pupR:'#3e5993',whiteL:'#ffffff',whiteR:'#ffffff',skin:'none',skinColor:'',link:true,random:false,follow_theme:false,character:${JSON.stringify(pixelId)}});
        if(BODY!==CHARACTERS[${JSON.stringify(pixelId)}]) throw Error('wrong character');
        ${js}
        // timers parked far in the future, the eyes open; then settle the springs on a fixed 16 ms clock
        nextBlink=nextFidAt=saccadeAt=idleSwapAt=1e15; openAt=0; lastMouse=-1e9; lastActive=1000; lastTs=0;
        let ts=1000; for(let i=0;i<700;i++){ ts+=16; __setT(ts); nextBlink=nextFidAt=saccadeAt=idleSwapAt=1e15; frame(ts); }
        __setT(20000); frame(20000); __raf.length=0; return 1`);
      await sleep(250);
      out[name] = { png: (await tab.send("Page.captureScreenshot", { format: "png" })).result.data,
        opacity: name === "music" ? await tab.ev("return +SIT_P.hf.getAttribute('opacity')") : null };
    }
    await tab.ev(`info.look={...LOOK,character:${JSON.stringify(pixelId)}}; renderSettings(); settings(true,'look'); return 1`);
    await sleep(300);
    const tile = await tab.ev(`const el=document.querySelector('#characterGrid [data-character=${JSON.stringify(pixelId)}]'); if(!el) throw Error('missing tile');
      el.style.cssText='all:initial;display:block;box-sizing:border-box;width:78px;height:82px;padding:6px;background:#222;color:#222;font:11px/1.2 sans-serif';   // the same plain frame for both: this compares the drawing, style_fit checks the frame
      el.scrollIntoView({block:'center'}); const grid=$('#characterGrid'), y=el.getBoundingClientRect().y;
      grid.style.position='relative'; grid.style.top=(Math.round(y)-y)+'px';   // whole pixel: text above the grid may move it, and a fraction changes the tile's antialiasing (#223)
      const r=el.getBoundingClientRect(); return {x:r.x,y:r.y,width:r.width,height:r.height,scale:1};`);
    out.tile = {png:(await tab.send("Page.captureScreenshot",{format:"png",clip:tile})).result.data};
    await tab.close(); return out;
  };
  const mine = await shoot(url), base = await shoot(arg);
  const cmp = await Tab.open();
  for (const name of [...Object.keys(STATES),'tile']) {
    const r = await cmp.ev(`const px=async b=>{ const bm=await createImageBitmap(await (await fetch('data:image/png;base64,'+b)).blob()); const c=new OffscreenCanvas(bm.width,bm.height).getContext('2d'); c.drawImage(bm,0,0); return c.getImageData(0,0,bm.width,bm.height); };
      const a=await px(${JSON.stringify(mine[name].png)}), b=await px(${JSON.stringify(base[name].png)}); const sz=[[a.width,a.height],[b.width,b.height]]; if(a.width!==b.width||a.height!==b.height) return [-1,0,0,...sz];
      let off=0, worst=0; for(let i=0;i<a.data.length;i+=4){ const d=Math.max(Math.abs(a.data[i]-b.data[i]),Math.abs(a.data[i+1]-b.data[i+1]),Math.abs(a.data[i+2]-b.data[i+2])); if(d>${pixelId === 'devil' || name === "music" ? 0 : 8}) off++; if(d>worst) worst=d; }
      return [off,a.width*a.height,worst,...sz];`);
    const lim = pixelId === 'devil' || name === "music" ? 0 : 8;
    if (!check(r[0] >= 0 && (name === "music" ? mine[name].opacity === 1 && base[name].opacity === 1 : true) && (pixelId === 'devil' || name === 'music' ? r[0] === 0 : r[0] <= r[1] * 0.0005),
      `${pixelId} pixels match origin/main: ${name}`, `${r[0]} of ${r[1]} px off by >${pixelId === 'devil' || name === "music" ? 0 : 8} (worst ${r[2]})${name === "music" ? `, opacity ${mine[name].opacity}/${base[name].opacity}` : ""}`)) await evidence(`${pixelId}-${name}`, async () => {
      let mask = null, maskErr = null;   // (a failed mask keeps the PNGs and the counts)
      if (r[0] >= 0) try { mask = await cmp.ev(`const px=async b=>{ const bm=await createImageBitmap(await (await fetch('data:image/png;base64,'+b)).blob()); const c=new OffscreenCanvas(bm.width,bm.height).getContext('2d'); c.drawImage(bm,0,0); return c.getImageData(0,0,bm.width,bm.height); };
        const a=await px(${JSON.stringify(mine[name].png)}), b=await px(${JSON.stringify(base[name].png)}), m=new ImageData(a.width,a.height); let n=0;
        for(let i=0;i<a.data.length;i+=4){ const d=Math.max(Math.abs(a.data[i]-b.data[i]),Math.abs(a.data[i+1]-b.data[i+1]),Math.abs(a.data[i+2]-b.data[i+2])); if(d>${lim}){ m.data[i]=255; m.data[i+3]=255; n++; } }
        const c=new OffscreenCanvas(a.width,a.height); c.getContext('2d').putImageData(m,0,0); const u=new Uint8Array(await (await c.convertToBlob({type:'image/png'})).arrayBuffer());
        let s=''; for(let i=0;i<u.length;i+=32768) s+=String.fromCharCode(...u.subarray(i,i+32768)); return [btoa(s),n];`); } catch (e) { maskErr = e.message; }
      return { "mine.png": Buffer.from(mine[name].png, "base64"), "base.png": Buffer.from(base[name].png, "base64"),
        "diff.png": () => { if (maskErr) throw new Error(maskErr); return mask && Buffer.from(mask[0], "base64"); },
        "counts.json": JSON.stringify({ off: r[0], total: r[1], worst: r[2], mineSize: r[3], baseSize: r[4], threshold: lim,
          opacity: name === "music" ? [mine[name].opacity, base[name].opacity] : null, maskOff: mask && mask[1], maskError: maskErr }) };
    });
  }
  await done(cmp);
}

// ---------- #213: a plugin character's label, clip and removal (the test server serves plug:fixture) ----------
if (mode === "plugpage") {
  const tab = await Tab.open();
  await tab.go(url);
  const r = await tab.ev(`const bad=[], c=CHARACTERS['plug:fixture']; if(!c) return ['no plug:fixture'];
    setCharacter('devil'); applyLook({...LOOK, character:'plug:fixture'}); await new Promise(r=>setTimeout(r,400));
    if(BODY!==c) bad.push('BODY'); if(document.querySelector('#body>path.ball').getAttribute('fill')!=='#778899') bad.push('flat fill');
    if($('#stage').style.getPropertyValue('--rim')) bad.push('inherited rim');
    if(getComputedStyle($('#rim')).stroke==='rgb(92, 10, 28)') bad.push('devil rim');
    if(document.getElementById('rim').getAttribute('fill')!=='none') bad.push('rim filled');
    const clipped=(inner,where)=>{ if(!inner) return bad.push('no nested svg '+where);   // dots past each edge of x ±96, y -120…+100
      for(const [cx,cy] of [[-130,0],[130,0],[0,-150],[0,130]]){ const d=sv('circle',{cx,cy,r:20,fill:'#ff00ff'},inner), r=d.getBoundingClientRect();
        if(r.width&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===d) bad.push(where+' dot '+cx+','+cy+' not clipped'); d.remove(); } };
    clipped(document.querySelector('#body>.nix>svg'),'stage');
    renderSettings();
    const b=document.querySelector('#characterGrid [data-character="plug:fixture"]');
    if(!b) bad.push('not in the grid'); else { settings(true,'look'); await new Promise(r=>setTimeout(r,300));
      const g=document.querySelector('#characterGrid [data-character="plug:fixture"]'); g.scrollIntoView({block:'center'}); await new Promise(r=>setTimeout(r,100));
      if(!g.getBoundingClientRect().width) bad.push('grid not shown'); clipped(g.querySelector('g[data-part="body"]>svg'),'grid'); if(g.querySelector('path[data-part="body"]')?.getAttribute('fill')!=='#778899') bad.push('grid flat fill'); if(!b.textContent.includes('<b>x</b>')) bad.push('label not text'); if(b.querySelector('b')) bad.push('label is markup'); }
    info.look={...(info.look||{}),character:'plug:fixture',random:true}; syncLook(true);   // random colours: a changed plugin is still redrawn
    info.plugin_characters=info.plugin_characters.map(p=>({...p,fill:'#112233'})); syncLook();
    if(BODY!==CHARACTERS['plug:fixture']||document.querySelector('#body>path.ball').getAttribute('fill')!=='#112233') bad.push('random mode kept the old art');
    info.plugin_characters=[]; syncLook(); renderSettings();
    if(Object.keys(CHARACTERS).some(k=>k.startsWith('plug:'))) bad.push('plug: left in CHARACTERS');
    if(document.querySelector('#characterGrid [data-character^="plug:"]')) bad.push('plug: left in the grid');
    if(BODY===c) bad.push('still drawn');
    return bad;`);
  check(r.length === 0, "plug:fixture: label as text, art clipped, gone after the plugin goes", r.join(", "));
  await done(tab);
}

if (mode === "attachment") {
  const tab = await Tab.open();
  await tab.go(url);
  const r = await tab.ev(`
    const read = (skin, scale) => {
      setCharacter(skin);
      ZOOM.nk=scale;
      document.documentElement.style.setProperty('--nk', scale);
      nixiAttachment('active', 1);
      const data=attachmentFace();
      const shape=skin==='skull'?$('#body .tJaw'):$('#body > .ball');
      const b=shape.getBBox(), m=$('#body').getScreenCTM();
      const point=new DOMPoint(0,b.y+b.height-(skin==='skull'?1:5)).matrixTransform(m);
      const art=$('#body > .nix').getBoundingClientRect();
      return {data,x:point.x,y:point.y,top:art.top};
    };
    const skull=read('skull',.75), big=read('skull',1.25), robot=read('robot',.75);
    const reports=[];
    window.webkit={messageHandlers:{nixiui:{postMessage:msg=>{
      if(msg.startsWith('attachment-face:')) reports.push(JSON.parse(msg.slice(16))[1]!==null);
    }}}};
    document.body.classList.add('menu'); reportAttachment();
    document.body.classList.remove('menu'); reportAttachment();
    $('#musCard').hidden=false; reportAttachment();
    $('#musCard').hidden=true; reportAttachment();
    return {skins:{skull,big,robot},reports};`);
  for (const [skin, result] of Object.entries(r.skins)) {
    const [x, y, headroom, gap, width] = result.data;
    check(Math.abs(x-result.x)<1 && Math.abs(y-result.y)<3 && y-headroom<=result.top && gap>0 && gap<width,
      `${skin} face and frame join in the same coordinates`, JSON.stringify(result));
  }
  check(r.skins.big.data[3] > r.skins.skull.data[3] && r.skins.big.data[1] > r.skins.skull.data[1],
    "companion scale updates the gap and the vertical attachment point");
  check(JSON.stringify(r.reports) === '[false,true,false,true]',
    "opening the menu or Now Playing suspends attachment until it closes", JSON.stringify(r.reports));
  await done(tab);
}

// ---------- the per-character cases ----------
const newFace = mode === "new";
if (mode !== "char" && !newFace) { console.log("usage: character_fit.mjs <cdp> <url> (char|new) <id> | pixels <base-url>"); process.exit(2); }
const ID = arg;
const page = new URL(url);
if (newFace) page.searchParams.set("native", "1");
const tab = await Tab.open();
const ev = js => tab.ev(js);
await tab.go(page.href);
if (!(await ev(`return typeof CHARACTERS!=='undefined' && !!CHARACTERS[${JSON.stringify(ID)}]`))) {
  console.log(`no character "${ID}" in CHARACTERS`); await tab.close(); process.exit(77);
}
const boxHelpers = `window.uni=(a,b)=>a?[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[2],b[2]),Math.max(a[3],b[3])]:b;
  window.hit=(a,b)=>a[0]<b[2]-.01&&b[0]<a[2]-.01&&a[1]<b[3]-.01&&b[1]<a[3]-.01;
  window.bodyBox=el=>{ const b=el.getBBox(), m=document.getElementById('body').getScreenCTM().inverse().multiply(el.getScreenCTM());
    const p=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>{ const q=new DOMPoint(x,y).matrixTransform(m); return [q.x,q.y]; });
    return [Math.min(...p.map(q=>q[0])),Math.min(...p.map(q=>q[1])),Math.max(...p.map(q=>q[0])),Math.max(...p.map(q=>q[1]))]; };`;
const prep = async () => {
  await ev(`${boxHelpers} window.__id=${JSON.stringify(ID)}; setInterval(()=>{ nextFidAt=1e15; },50); window.__hold=null;
    await post('/api/settings',{idle_mode:'off'}).then(r=>r.json()).then(j=>{info=j;});
    if(window.setIdle) setIdle('full'); return 1`);
  if (newFace) await ev(`window.zoomMessages=[]; window.webkit={messageHandlers:{nixiui:{postMessage:msg=>{
    if(!msg.startsWith('zoom:')) return;
    const size=Number(msg.slice(5)); zoomMessages.push(size);
    // Model an uncapped native window with 14 px card text, so page zoom is 1 and nk is the companion size.
    nixiZoom({page:1,nk:size,size,cardPx:14,cardText:1,monW:1920});
  }}}}; return 1`);
};
const reload = async () => {
  await tab.load("Page.reload");
  await prep();
};
await prep();
await ev("applyLook({...LOOK, character:__id}); return 1");

// 1. the registry entry has the whole contract
{
  const r = await ev(`const c=CHARACTERS[__id], A=['head','face','neck','base','left','right'], bad=[];
    if(typeof c.label!=='string'||!c.label) bad.push('label'); if(typeof c.ball!=='string'||!c.ball) bad.push('ball');
    if(typeof c.back!=='string') bad.push('back'); if(typeof c.front!=='string') bad.push('front');
    if(__id.startsWith('plug:')&&!(Array.isArray(c.nodes?.back)&&Array.isArray(c.nodes?.front)&&c.nodes.back.length>1)) bad.push('nodes'); if(typeof c.gloss!=='boolean') bad.push('gloss');
    if(!Array.isArray(c.faceBox)||c.faceBox.length!==4||!c.faceBox.every(Number.isFinite)) bad.push('faceBox');
    if(!Number.isFinite(c.cupX)) bad.push('cupX'); if(typeof c.band!=='string'||!c.band) bad.push('band');
    if(!A.every(k=>Array.isArray(c.anchors?.[k])&&c.anchors[k].length===2&&c.anchors[k].every(Number.isFinite))) bad.push('anchors');
    if(__id==='snowflake'&&(!A.every(k=>c.anchors[k][0]===0&&c.anchors[k][1]===0)||c.pivot!==76||c.shadow!==62||!c.gloss||c.cupX!==88||c.band!=='M-84 -20C-100 -144 100 -144 84 -20')) bad.push('snowflake numbers');
    if(c.anchors?.face&&(c.anchors.face[0]||c.anchors.face[1])) bad.push('face anchor is not [0,0]');
    if(!Number.isFinite(c.pivot)) bad.push('pivot'); if(!Number.isFinite(c.shadow)) bad.push('shadow'); if(!(c.fits instanceof Set)) bad.push('fits');
    if(!(c.touch===null||typeof c.touch==='string')) bad.push('touch');
    setCharacter(__id==='robot'?'devil':'robot'); setCharacter(__id); if(BODY!==c) bad.push('BODY');
    if(![...SIT_P.bd.querySelectorAll('path')].every(p=>p.getAttribute('d')===c.band)) bad.push('band d');
    if(document.querySelector('#body>path.ball').getAttribute('d')!==c.ball||document.getElementById('rim').getAttribute('d')!==c.ball) bad.push('d');
    if(!document.querySelector('#body>.bfront')) bad.push('no .bfront');
    if([...document.querySelectorAll('#body>ellipse')].some(e=>(e.getAttribute('display')==='none')===c.gloss)) bad.push('gloss display');
    return bad;`);
  check(r.length === 0, `${ID}: registry entry and setCharacter`, r.join(", "));
}

// 2. both eyes stay inside faceBox and clear of every .avoid, in each mood, at the full talk swell and at the gaze extremes
{
  const states = [["idle", "transientUntil=0; gazeHook=null;"], ["happy", "poke('happy',1e9); gazeHook=null;"], ["surprised", "poke('surprised',1e9); gazeHook=null;"],
    ["talk swell", "window.__rms=window.__rms||rms; rms=()=>1; poke('talking',1e9); gazeHook=null;"],
    ...[["left", -14, 0], ["right", 14, 0], ["up", 0, -10], ["down", 0, 10]].map(([n, x, y]) => [`gaze ${n}`, `transientUntil=0; window.gazeHook=()=>[${x},${y}];`])];
  const r = await ev(`const c=CHARACTERS[__id], [fx,fy,fw,fh]=c.faceBox, out=[], evs={}, __ev=${JSON.stringify(!!EV && ID === "einstein")}; setCharacter(__id);
    const safe=f=>{ try{ return f(); }catch(e){ return 'error: '+e.message; } };   // (#179: a diagnostic read never throws into the check)
    const avoid=[...document.querySelectorAll('#body .avoid')].map(e=>[e,bodyBox(e)]);
    for(const [n,js] of ${JSON.stringify(states)}){ new Function(js)(); if(js.includes('rms=')) rms=()=>1; else if(window.__rms) rms=window.__rms;
      await new Promise(r=>setTimeout(r,1400)); let u=null;
      const hitS=new Map(); if(__ev) evs[n]=[];
      for(let i=0;i<10;i++){ for(const e of [E.pL,E.pR]){ const b=bodyBox(e); if(b[2]-b[0]<=1) continue; u=uni(u,b);
          // the eye's real shape against each .avoid's real shape (a box round a leaning oval has empty corners)
          const l=e.getBBox(); for(const [a,ab] of avoid){ if(!hit(b,ab)) continue; const m=a.getScreenCTM().inverse().multiply(e.getScreenCTM());
            for(let x=l.x;x<=l.x+l.width&&!hitS.has(a);x+=1) for(let y=l.y;y<=l.y+l.height;y+=1){ const p=new DOMPoint(x,y); if(!e.isPointInFill(p)) continue; const q=p.matrixTransform(m);
              if(a.isPointInFill(q)||a.isPointInStroke(q)){ hitS.set(a,[x,y]); break; } } } }
        if(__ev) evs[n].push({i, L:safe(()=>bodyBox(E.pL)), R:safe(()=>bodyBox(E.pR)), lastTs:safe(()=>lastTs), now:safe(()=>performance.now()),
          prevMood:safe(()=>prevMood), transientUntil:safe(()=>transientUntil), gx:safe(()=>[G.gx.x,G.gx.v]), gy:safe(()=>[G.gy.x,G.gy.v]),
          hook:safe(()=>window.gazeHook?window.gazeHook(0,0,'idle',0):null), talk:safe(()=>JSON.parse(JSON.stringify(talk))),
          openAt:safe(()=>openAt), nextBlink:safe(()=>nextBlink), lids:safe(()=>Object.fromEntries(Object.keys(S.L).map(k=>[k,[S.L[k].x,S.R[k].x]])))});
        await new Promise(r=>setTimeout(r,60)); }
      const inside=u&&u[0]>=fx-.5&&u[1]>=fy-.5&&u[2]<=fx+fw+.5&&u[3]<=fy+fh+.5, hs=[...hitS.keys()].map(e=>[e,bodyBox(e)]), hits=hs.length;
      out.push([n,!!u,inside,hits,u&&u.map(v=>+v.toFixed(1)).join(',')+hs.map(([e,b])=>' | '+e.tagName+'.'+(e.getAttribute('class')||'')+' '+b.map(v=>v.toFixed(1)).join(',')).join('')]); }
    if(window.__rms) rms=window.__rms; gazeHook=null; transientUntil=0; return [out,avoid.length,evs];`);
  let eyesFailed = false;
  for (const [n, seen, inside, hits, box] of r[0]) if (!check(seen && inside && hits === 0, `${ID}: eyes inside faceBox, clear of .avoid (${n})`, `eyes ${box}${hits ? `, ${hits} .avoid hit` : ""}`)) {
    eyesFailed = true; await evidence(`${ID}-eyes-${n}`, async () => ({ "samples.json": JSON.stringify(r[2][n] ?? null, null, 1) }));
  }
  if (eyesFailed) await evidence(`${ID}-eyes`, async () => ({ "page-end.png": () => shot(tab) }));   // (taken after every state has run)
}

if (process.env.CHARACTER_ONLY === "face") await done(tab);   // (a quick run of just the face box)
// Cups may cover the case, ears and wings, but their ink must clear the face and marks.
if (ID !== "snowflake" && (!newFace || await ev("return BODY.fits.has('headphones')"))) {
  const r = await ev(`setCharacter(__id); idleSwapAt=nextFidAt=1e15; const on=()=>{ SIT.music=true; info.look_music=info.look_beat=true; }; on(); const hold=setInterval(on,60);   // (a refresh replaces info)
    await new Promise(r=>setTimeout(r,4800)); const out=[], [fx,fy,fw,fh]=BODY.faceBox;
    for(const gaze of [0,-14,14]) for(const lift of [0,1]){
      gazeHook=()=>[gaze,0]; if(lift) poke('talking',1e9); else transientUntil=0;
      await new Promise(r=>setTimeout(r,1400));
      for(const sway of [0,-28,28]) for(const bt of [0,1]){
        on(); const ts=lastTs+16; beat=bt?1+.016*8:0; beatAt=bt?ts:-1e9;
        G.sitLift.x=lift; G.sitLift.v=0; G.sitW.x=sway/.9784; G.sitW.v=0;
        frame(ts);
        const left=SIT_P.cL.getAttribute('transform'), head=SIT_P.hf.getAttribute('transform');
        if(lift&&bt&&(!left.includes('rotate(-20.00)')||!left.includes('scale(1.070)'))) out.push([gaze,lift,sway,bt,'left cup '+left]);
        if(Math.abs(sway)===28&&(m=>!(m&&Math.abs(+m[1]-Math.sign(sway)*7)<=.05))(head.match(/rotate\\((-?[\\d.]+)\\)/))) out.push(   // (±0.05°: other springs step in the same frame, #146)
          [gaze,lift,sway,bt,'head sway '+head]);
        const marks=[...document.querySelectorAll('#body .avoid')].map(bodyBox);
        for(const [side,cu] of [['left',SIT_P.cL],['right',SIT_P.cR]]){
          const m=document.getElementById('body').getScreenCTM().inverse().multiply(cu.firstChild.getScreenCTM());
          for(let i=0;i<48;i++){
            const a=i*2*Math.PI/48, p=new DOMPoint(18.5*Math.cos(a),29.5*Math.sin(a)).matrixTransform(m);
            if((p.x>fx&&p.x<fx+fw&&p.y>fy&&p.y<fy+fh)||marks.some(b=>p.x>b[0]&&p.x<b[2]&&p.y>b[1]&&p.y<b[3])) out.push([gaze,lift,sway,bt,side+' cup '+p.x.toFixed(2)+','+p.y.toFixed(2)]);
          }
        }
      }
    }
    clearInterval(hold); gazeHook=null; transientUntil=0; SIT.music=false; info.look_music=false; return out;`);
  check(r.length === 0, `${ID}: headphone cups clear face and marks`, r.slice(0,8).map(x=>x.join('/')).join('; '));
}

// 3. the whole body fits his window area
{
  const b = await ev(`setCharacter(__id); let u=null; for(const e of document.querySelectorAll('#body>path.ball,#body>.nix,#body>.bfront')){ try{ const x=bodyBox(e); if(x[2]>x[0]) u=uni(u,x); }catch(e){} } return u;`);
  // (decision 5 is the limit for new art: Snowflake's lambdas reach ±149 by design, and its surface case covers the window)
  check(ID === "snowflake" ? !!b : b && b[0] >= -96 && b[2] <= 96 && b[1] >= -120 && b[3] <= 100, `${ID}: body within x ±96, y -120…+100`, b && b.map(v => v.toFixed(0)).join(","));
}

// 4. switching while frost and the glint show: Snowflake only
{
  const r = await ev(`const fr=document.getElementById('frost'), nx=()=>document.querySelector('#body>.nix'), out={};
    setCharacter('snowflake'); onEvent({t:'ambient',sys:[],cal:null,weather:'cold',glint:true});
    out.on=[fr.getAttribute('display')!=='none', nx().classList.contains('glint')];
    setCharacter(__id);
    out.sw=[fr.getAttribute('display')!=='none', nx().classList.contains('glint')];
    onEvent({t:'ambient',sys:[],cal:null,weather:'cold',glint:true});
    out.again=[fr.getAttribute('display')!=='none', nx().classList.contains('glint')];
    setCharacter('snowflake'); out.back=[fr.getAttribute('display')!=='none'];
    onEvent({t:'ambient',sys:[],cal:null,weather:'cold',glint:true}); out.back.push(nx().classList.contains('glint'));
    AMB={sys:[],cal:null,weather:null}; renderCue(); setCharacter(__id); return out;`);
  check(r.on.join() === "true,true", `${ID}: frost and glint show on Snowflake`, r.on.join());
  if (ID !== "snowflake") {
    check(r.sw.join() === "false,false" && r.again.join() === "false,false", `${ID}: switching to it removes frost and glint, and they stay off`, `${r.sw} / ${r.again}`);
    check(r.back.join() === "true,true", `${ID}: both come back on switching to Snowflake`, r.back.join());
  }
}

// 5. a saved character and its anchors survive a reload and a colour change (applyLook)
{
  const open = `await setLook({character:'snowflake'}); settings(true,'look'); await new Promise(r=>setTimeout(r,250));`;
  const grid = `const grid=()=>[...document.querySelectorAll('#characterGrid button')], tile=()=>grid().find(b=>b.dataset.character===__id);`;
  if (newFace) {
    await ev(open + grid + `const previous=tile().previousElementSibling; previous.scrollIntoView({block:'center'}); previous.focus(); return 1`);
    for (const [key, virtual] of [["Tab", 9], ["Enter", 13]]) {
      for (const type of ["keyDown", "keyUp"]) {
        const text = key === "Enter" && type === "keyDown" ? { text: "\r", unmodifiedText: "\r" } : {};
        await tab.send("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: virtual, nativeVirtualKeyCode: virtual, ...text });
      }
      if (key === "Tab") check(await ev(grid + "return document.activeElement===tile()"), `${ID}: Tab reaches its gallery tile`);
    }
  }
  const row = await ev(`${newFace ? "" : open} ${grid} ${newFace ? "" : "tile().focus(); tile().click();"}
    let reached=false;
    for(let i=0;i<50;i++){
      const selected=tile();
      if(document.activeElement===selected&&selected.getAttribute('aria-pressed')==='true'){
        selected.scrollIntoView({block:'center',behavior:'instant'}); const r=selected.getBoundingClientRect();
        reached=selected.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
        if(reached) break;
      }
      await new Promise(r=>setTimeout(r,50)); }
    const saved=(await (await fetch('/api/state',{headers:hdr()})).json()).look?.character;
    const now=tile();
    const drawn=grid().filter(b=>b.querySelector('svg path[data-part="body"]')?.getAttribute('d')===CHARACTERS[b.dataset.character].ball).length;
    return {count:grid().length, total:Object.keys(CHARACTERS).length, drawn, reached, live:BODY===CHARACTERS[__id], saved, pressed:now?.getAttribute('aria-pressed'), focused:document.activeElement===now};`);
  check(row.count===row.total && row.total>=4 && row.drawn===row.total && row.reached && row.live && row.saved===ID && row.pressed==="true" && row.focused, `${ID}: Character row previews, picks, saves and keeps focus`, JSON.stringify(row));
  if (newFace) {
    const gallery = await ev(grid + `return grid().filter(b=>['moth','deep-sea-diver','pocket-storm','porcelain-ghost','ember','wax-seal'].includes(b.dataset.character)).map(b=>b.textContent.trim())`);
    check(gallery.join("|") === "Moth|Deep-Sea Diver|Pocket Storm|Porcelain Ghost|Ember|Wax Seal", `${ID}: six labeled gallery tiles in order`, gallery.join(", "));
    await ev(`nextBlink=idleSwapAt=saccadeAt=1e15; gazeHook=()=>[0,0]; transientUntil=0; wake();
      await setLook({whiteL:'#ffdeb0',whiteR:'#bdedfa',pupL:'#385412',pupR:'#603284',link:false,random:false,follow_theme:false}); return 1`);
    await sleep(1200);
    const eyes = await ev(grid + `const parts=['whiteL','whiteR','pupL','pupR'], nodes=parts.map(p=>tile().querySelector('[data-part="'+p+'"]'));
      const live=[E.pL,E.pR,E.hlL,E.hlR], colors=els=>els.map(e=>getComputedStyle(e).fill);
      const idle=MOODS.idle, top=BODY.idleLid, lid=top&&[0,1].every(i=>{
        const s=i===0?-1:1, outline=v=>toD(eyePts(1,{...idle,top:v},s).map(([x,y])=>[s*EYE.cx+x,EYE.cy+y]));
        return nodes[i].getAttribute('d')===outline(top)&&nodes[i].getAttribute('d')!==outline(0)&&
          Math.abs((i===0?S.L:S.R).top.x-top)<.006&&Math.abs(live[i].getBBox().y-nodes[i].getBBox().y)<1;
      });
      return {live:colors(live),tile:colors(nodes),lid};`);
    const expected = "rgb(255, 222, 176)|rgb(189, 237, 250)|rgb(56, 84, 18)|rgb(96, 50, 132)";
    check(eyes.live.join("|")===expected && eyes.tile.join("|")===expected, `${ID}: custom sclera and pupils in live face and tile`, JSON.stringify(eyes));
    if (ID === "ember") check(eyes.lid, `${ID}: same resting lid in live eyes and gallery`, JSON.stringify(eyes));
  }
  await ev(`settings(false); return 1`);
  const wx = await ev(`await new Promise(r=>setTimeout(r,200)); return [document.querySelector('#wx').getAttribute('transform'), Math.max(CHARACTERS[__id].anchors.head[1],-3)];`);
  check(wx[0].endsWith(` ${wx[1]})`), `${ID}: the weather stays at his head, frame after frame`, String(wx));
  const anc = `const c=CHARACTERS[__id], w=[...document.querySelectorAll('#body .anc')], bad=[]; if(BODY!==c) bad.push('BODY'); if(document.querySelector('#body>path.ball').getAttribute('d')!==c.ball) bad.push('d');
    if(!w.length) bad.push('no .anc wrappers');
    for(const e of w){ const a=e.dataset.a, want=c.anchors[a]; if(!want){ bad.push('unknown anchor '+a); continue; }
      const m=(e.getAttribute('transform')||'').match(/-?[\\d.]+(?:e-?\\d+)?/g)||[0,0]; if(Math.abs(m[0]-want[0])>.01||Math.abs((m[1]||0)-want[1])>.01) bad.push(a+' '+m.join(' ')); }
    return bad;`;
  if (!newFace) await ev(`await post('/api/settings',{look:{character:__id}}); return 1`);
  await reload();
  if (newFace) check(await ev("return info.look.character===__id&&BODY===CHARACTERS[__id]"), `${ID}: keyboard selection survives a full page reload`);
  await ev("applyLook({...LOOK, skin:'halo'}); return 1");
  check((await ev(`${anc}`)).length === 0, `${ID}: saved character and its anchors kept after a reload`, (await ev(anc)).join(", "));
  await ev(`applyLook({...LOOK, body:'#aa3322', skin:'crown'}); return 1`);
  const after = await ev(anc);
  check(after.length === 0, `${ID}: character and anchors kept after a colour change`, after.join(", "));
  await ev(`applyLook({...LOOK, skin:'none'}); return 1`);
}

// A saved skin stays saved when this body cannot wear it, and returns on Snowflake.
if (ID === "snowflake" || ID === "robot") {
  const r = await ev(`settings(true,'look'); const tiles=()=>[...document.querySelectorAll('#skinGrid button')], crown=()=>document.querySelector('#accFront .anc[data-fit="crown"]'); const out={};
    await setLook({character:'snowflake',skin:'none'}); out.snow=tiles().map(b=>b.dataset.skin);
    if(__id==='robot'){
      await setLook({character:'robot',skin:'none'}); out.robot=tiles().map(b=>b.dataset.skin);
      await setLook({skin:'crown'}); sitOn.night=sitOn.party=sitOn.cold2=false; out.hidden=[info.look.skin,tiles().find(b=>b.dataset.skin==='none')?.classList.contains('on'),
        !!document.querySelector('#partChips [data-part="skin"]'),wxHat(),crown()?.style.display];
      await setLook({skin:'bow'}); await slash('/skin crown'); out.slash=[info.look.skin,chip.textContent,chip.classList.contains('bad')];
      await setLook({skin:'crown'}); await setLook({character:'snowflake'});
      out.restored=[crown()?.style.display==='',
        tiles().find(b=>b.dataset.skin==='crown')?.classList.contains('on')];
    }
    await setLook({character:__id,skin:'none'}); settings(false); return out;`);
  if (ID === "snowflake") check(["none","halo","crown","sprout","bow"].every(k=>r.snow.includes(k)), `${ID}: all five skin tiles show`, r.snow.join());
  else {
    check(!r.robot.includes("crown") && !r.robot.includes("sprout"), `${ID}: crown and sprout tiles hidden`, r.robot.join());
    check(r.hidden.join() === "crown,true,false,false,none", `${ID}: saved crown is unworn`, r.hidden.join());
    check(r.slash.join() === "bow,crown doesn't fit Robot,true", `${ID}: /skin crown leaves bow saved`, r.slash.join());
    check(r.restored.join() === "true,true", `${ID}: saved crown returns on Snowflake`, r.restored.join());
  }
}

// 6. the bar state: every .ball child of #body is invisible
{
  const r = await ev(`setCharacter(__id); document.body.classList.add('bar','bar-done','e-top'); await new Promise(r=>setTimeout(r,1600));
    const o=[...document.querySelectorAll('#body>.ball,#body>ellipse')].map(e=>getComputedStyle(e).opacity); document.body.classList.remove('bar','bar-done','e-top'); return o;`);
  check(r.length >= 4 && r.every(v => v === "0"), `${ID}: bar state, every .ball child has opacity 0`, r.join());
}

// 7. the touch: it runs, only transform and opacity, paused under body.still, none under reduced motion; still follows the clock
{
  const touch = await ev(`return CHARACTERS[__id].touch`);
  if (touch) {
    const q = `const els=[...document.querySelectorAll('#body .${touch}')]; const st=e=>getComputedStyle(e);`;
    const r = await ev(`${q} document.body.classList.remove('still'); await new Promise(r=>setTimeout(r,200));
      const run=els.map(e=>[st(e).animationName,st(e).animationPlayState]); document.body.classList.add('still'); await new Promise(r=>setTimeout(r,200));
      const paused=els.map(e=>st(e).animationPlayState); document.body.classList.remove('still');
      const props=new Set(); for(const s of document.styleSheets) for(const rule of s.cssRules) if(rule.type===CSSRule.KEYFRAMES_RULE&&els.some(e=>st(e).animationName===rule.name)) for(const k of rule.cssRules) for(const p of k.style) props.add(p);
      return {n:els.length,run,paused,props:[...props]};`);
    check(r.n > 0 && r.run.every(([n, p]) => n !== "none" && p === "running"), `${ID}: touch .${touch} runs`, JSON.stringify(r.run));
    check(r.paused.every(p => p === "paused"), `${ID}: touch paused under body.still`, r.paused.join());
    check(r.props.length > 0 && r.props.every(p => p === "transform" || p === "opacity"), `${ID}: touch animates transform and opacity only`, r.props.join());
    await tab.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await sleep(300);
    const rm = await ev(`${q} return els.map(e=>st(e).animationName)`);
    await tab.send("Emulation.setEmulatedMedia", { features: [] });
    check(rm.length > 0 && rm.every(n => n === "none"), `${ID}: no touch animation under reduced motion`, rm.join());
  } else check(await ev(`return document.querySelectorAll('#body [class*=tCursor],#body [class*=tAntenna],#body [class*=tTail],#body [class*=tHair],#body [class*=tJaw]').length===0`), `${ID}: no touch (null) draws none`);
  // body.still: not at startup, not 1 s after wake(), set after 60 s of nobody there (the clock faked through performance.now)
  await reload();
  const s0 = await ev(`return document.body.classList.contains('still')`);
  await ev(`wake(); lastUser=performance.now(); return 1`); await sleep(1100);
  const s1 = await ev(`return document.body.classList.contains('still')`);
  const s2 = await ev(`const o=performance.now.bind(performance); performance.now=()=>o()+61000; await new Promise(r=>setTimeout(r,1200)); const v=document.body.classList.contains('still'); performance.now=o; return v;`);
  check(s0 === false && s1 === false && s2 === true, `${ID}: body.still not at startup / 1 s after wake(), set after 60 s idle`, `${s0} ${s1} ${s2}`);
}

// 8. contrast: each class="accent" (a fixed colour, which must have a stroke) against its stroke, at least 3:1
{
  const r = await ev(`setCharacter(__id); const rgb=s=>{ const m=(s||'').match(/rgba?\\(([^)]+)\\)/); if(!m) return null; const p=m[1].split(',').map(Number); return p.length>3&&p[3]===0?null:p.slice(0,3); };
    const L=c=>{ const f=v=>{ v/=255; return v<=.03928?v/12.92:((v+.055)/1.055)**2.4; }; return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2]); };
    const bad=[]; let n=0; for(const e of document.querySelectorAll('#body>.nix .accent,#body>.bfront .accent,#body>.nix.accent,#body>.bfront.accent')){ const s=getComputedStyle(e), f=rgb(s.fill), k=rgb(s.stroke); n++;
      if(!f||!k||!(parseFloat(s.strokeWidth)>0)){ bad.push(e.tagName+' accent has no literal fill or no stroke ('+s.fill+' / '+s.stroke+')'); continue; } const a=L(f), b=L(k), cr=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
      if(cr<3) bad.push(e.tagName+' '+s.fill+' on '+s.stroke+' '+cr.toFixed(2)); }
    return {n,bad};`);
  if (ID !== "snowflake" && !ID.startsWith("plug:")) check(r.n >= 1, `${ID}: at least one .accent is marked`, `${r.n} found`);
  check(r.bad.length === 0, `${ID}: fixed accents vs their outline are at least 3:1 (${r.n} checked)`, r.bad.join("; "));
}

// 9. Native size controls and the six signatures, sampled in screen coordinates.
if (newFace) {
  await ev(`window.screenBox=e=>{ const r=e.getBoundingClientRect(); return r.width&&r.height?[r.left,r.top,r.right,r.bottom]:null; };
    window.screenBody=()=>[...document.querySelectorAll('#body>path.ball,#body>.nix,#body>.bfront,#face')].map(screenBox).filter(Boolean).reduce(uni,null);
    await post('/api/settings',{reactions:false}).then(r=>r.json()).then(j=>{info=j;});
    muted=true; return 1`);
  const selectors = {
    moth: ".moth-antenna", "deep-sea-diver": ".diver-bubble", "pocket-storm": ".storm-seam",
    "porcelain-ghost": ".ghost-hem", ember: ".ember-seam", "wax-seal": ".wax-seal-ring",
  };
  const sample = `window.motionFrame=(sel)=>{
    const items=$$('#body '+sel), badge=AMX.mk, mark=AMX.C, ring=AMX.ring;
    const [x,y]=E.body.getAttribute('transform').match(/scale\\(([^,]+),([^)]+)\\)/).slice(1).map(Number);
    const ratio=x/y, squash=(ratio-1)/(1+1.05*ratio), bs=[screenBox(mark),screenBox(ring)];
    const style=e=>getComputedStyle(e), matrix=e=>new DOMMatrix(style(e).transform==='none'?undefined:style(e).transform);
    const sameScale=e=>{ const m=E.body.getScreenCTM().inverse().multiply(e.getScreenCTM());
      return Math.abs(m.a-1)<.0001&&Math.abs(m.d-1)<.0001&&Math.abs(m.b)<.0001&&Math.abs(m.c)<.0001; };
    return {mood:prevMood, body:screenBody(), signature:signature||0, styles:items.map(e=>[style(e).fill,matrix(e).b,matrix(e).f,+style(e).opacity]),
      squash, spring:G.jelly.x, together:items.concat(E.pL,E.pR).every(sameScale),
      badge:+badge.getAttribute('opacity'), badgeActive:badge.getAttribute('pointer-events')==='all'&&AM?.kind==='ask',
      badgeClear:bs.every(b=>b&&[E.pL,E.pR,...items].map(screenBox).filter(Boolean).every(e=>!hit(b,e))),
      badgeBox:bs.filter(Boolean).reduce(uni,null), pending:!!attnPend, reaction:!!RX};
  }; return 1`;
  await ev(sample);
  const fitsWindow = b => b && b[0]>=3 && b[1]>=3 && b[2]<=337 && b[3]<=457;
  const cssMedia = value => tab.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value }] });
  const ask = "info.reactions=false; onEvent({t:'attention',kind:'ask',from:'claude',name:'Claude',text:'needs a check'});";
  const speak = on => `onEvent({t:'spk${on ? "" : "_done"}',id:1000000000,at:0,dur:5});`;
  const setup = `const wait=ms=>new Promise(r=>setTimeout(r,ms)), f=()=>motionFrame(${JSON.stringify(selectors[ID])});
    AM=null; G.agent.x=G.agent.v=0; AMX.mk.setAttribute('opacity','0'); attnPend=FID=null; transientUntil=0;
    SIT.fullscreen=SIT.cpu_hot=false; wake(); nextFidAt=idleSwapAt=nextBlink=saccadeAt=1e15; await wait(650);`;
  for (const size of [60, 100]) {
    const point = await ev(`settings(true,'look'); await new Promise(r=>setTimeout(r,400));
      const b=$('#sizeChips [data-size="${size}"]'); b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect();
      return {x:r.x+r.width/2,y:r.y+r.height/2};`);
    for (const type of ["mousePressed", "mouseReleased"]) {
      await tab.send("Input.dispatchMouseEvent", { type, ...point, button:"left", clickCount:1 });
    }
    const zoom = await ev(`for(let i=0;i<50&&zoomMessages.at(-1)!==${size}/100;i++) await new Promise(r=>setTimeout(r,50));
      const selected=$('#sizeChips [data-size="${size}"]').getAttribute('aria-pressed');
      const saved=(await (await fetch('/api/state',{headers:hdr()})).json()).size;
      const tile=$('#characterGrid [data-character="'+__id+'"]');
      tile.focus(); tile.scrollIntoView({block:'center'}); const r=tile.getBoundingClientRect();
      const tileReachable=document.activeElement===tile&&tile.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
      settings(false); await new Promise(r=>setTimeout(r,750));
      return [selected,saved,zoomMessages.at(-1),getComputedStyle($('#stage')).transform,tileReachable];`);
    check(zoom[0]==="true" && zoom[1]===size/100 && zoom[2]===size/100 && zoom[3]===`matrix(${size/100}, 0, 0, ${size/100}, 0, 0)`,
      `${ID}: ${size}% size control saves and scales the native stage`, JSON.stringify(zoom));
    check(zoom[4], `${ID}: gallery tile stays reachable at ${size}%`);
    for (const reduced of [false, true]) {
      await cssMedia(reduced ? "reduce" : "no-preference");
      const label = `${ID} at ${size}%${reduced ? " with reduced motion" : ""}`;
      let trigger;
      if (ID === "moth" || ID === "pocket-storm") {
        trigger = `const before=f(); ${ask}
          const pulse=[]; const start=attnPend.at;
          while(performance.now()-start<730){ pulse.push(f()); await new Promise(r=>requestAnimationFrame(r)); }
          return {before,pulse,after:f()};`;
      } else if (ID === "deep-sea-diver") {
        trigger = `const before=f(); FID={name:'yawn',t0:performance.now(),dur:FIDGETS.yawn.dur};
          await wait(900); const early=f(); await wait(750); const during=f(); await wait(1450);
          return {before,early,during,after:f()};`;
      } else if (ID === "porcelain-ghost") {
        trigger = `const before=f(); lastActive-=80000; await wait(500); const sleepy=f();
          wake(); await wait(180); const during=f(); await wait(500);
          return {before,sleepy,during,after:f()};`;
      } else if (ID === "ember") {
        trigger = `const before=f(); ${speak(true)} await wait(420); const during=f();
          ${speak(false)} await wait(420); return {before,during,after:f()};`;
      } else {
        trigger = `const before=f(); poke('surprised',600); const pulse=[], start=performance.now();
          while(performance.now()-start<520){ pulse.push(f()); await new Promise(r=>requestAnimationFrame(r)); }
          await wait(580); return {before,pulse,after:f()};`;
      }
      const frames = await ev(setup + trigger);
      const { before, during, after, sleepy, early, pulse = [] } = frames;
      const all = [before, early, sleepy, during, ...pulse, after].filter(Boolean);
      const diagnostic = JSON.stringify({before:before.styles, during:during?.styles, after:after.styles,
        peak:Math.max(...all.map(f=>f.signature))});
      check(all.every(f=>fitsWindow(f.body)), `${label}: body stays in the viewport at rest and through its signature`,
        JSON.stringify(all.find(f=>!fitsWindow(f.body))?.body));
      const unchanged = (a,b) => JSON.stringify(a.styles)===JSON.stringify(b.styles);
      const green = s => Number(s.match(/^rgb\(\d+, (\d+), /)?.[1]);
      if (ID === "moth" || ID === "pocket-storm") {
        const active = pulse.filter(f=>f.signature>.7);
        const animated = ID === "moth" ? f=>f.styles.length===2&&f.styles.every((s,i)=>Math.abs(s[1])>.04&&Math.sign(s[1])===2*i-1)
          : f=>green(f.styles[0][0])>green(before.styles[0][0])+20;
        check(before.styles.length===(ID==="moth"?2:1) && before.signature===0 && after.signature===0 && unchanged(before,after) &&
          (reduced ? pulse.every(f=>f.signature===0&&unchanged(before,f)) : active.some(animated)),
          `${label}: fresh ask ${ID==="moth"?"perks both antennae":"brightens the seam"} only during its pulse`, diagnostic);
        const visible = [...pulse,after].filter(f=>f.badge>=.25);
        check(after.pending && after.badge>=.8 && visible.every(f=>f.badgeActive&&f.badgeClear&&fitsWindow(f.badgeBox)&&!f.reaction),
          `${label}: ask badge stays visible, clear of eyes and moving art, with decorative reactions disabled`,
          JSON.stringify({opacity:after.badge, pending:after.pending, blocked:visible.find(f=>!f.badgeClear)?.badgeBox}));
        if (!reduced) {
          const reset = await ev(setup + `${ask} await wait(160); const moving=f().signature;
            setCharacter('snowflake'); setCharacter(__id); await wait(40);
            return [moving,f().signature,f().pending];`);
          check(reset[0]>.5 && reset[1]===0 && reset[2], `${label}: switching faces clears the old ask pulse`, JSON.stringify(reset));
        }
      } else if (ID === "deep-sea-diver") {
        check(before.styles.length===1 && [before,early,after].every(f=>f.styles[0][3]===0) && during.mood==="idle" &&
          (reduced ? unchanged(before,during) : during.styles[0][2]<-8&&during.styles[0][3]>.5), `${label}: a single bubble rises only on yawn`, diagnostic);
      } else if (ID === "porcelain-ghost") {
        check(before.styles.length===1 && sleepy.mood==="sleepy" && during.mood==="idle" && after.mood==="idle" &&
          unchanged(before,sleepy) && unchanged(before,after) && (reduced ? unchanged(before,during) : during.styles[0][2]<-1),
          `${label}: hem lifts once on waking and settles`, diagnostic);
      } else if (ID === "ember") {
        check(before.styles.length===1 && during.mood==="talking" && after.mood==="idle" && unchanged(before,after) &&
          (reduced ? unchanged(before,during) : green(during.styles[0][0])>green(before.styles[0][0])+30),
          `${label}: seam brightens only while speaking`, diagnostic);
      } else {
        const extra = f=>f.squash-f.spring, surprises=pulse.filter(f=>f.mood==="surprised");
        check(before.styles.length===1 && surprises.some(f=>f.spring<-.01) && all.every(f=>f.together) &&
          Math.abs(extra(before))<.001 && Math.abs(extra(after))<.001 && Math.abs(after.squash)<.01 &&
          (reduced ? pulse.every(f=>Math.abs(extra(f))<.001) :
            surprises.some(f=>extra(f)<-.01) && surprises.some(f=>extra(f)>.002)),
          `${label}: eyes and body share the ordinary squash and Wax Seal springs back`,
          JSON.stringify({extra:[Math.min(...all.map(extra)),Math.max(...all.map(extra))],after:after.squash}));
      }
      if (ID === "moth") {
        const wings = await ev(setup + `const wings=$$('#body .moth-wing'), css=wings.map(e=>getComputedStyle(e).animationName);
          const take=ms=>{ for(const e of wings) for(const a of e.getAnimations()) a.currentTime=ms;
            return [wings.map(e=>getComputedStyle(e).transform),screenBody()]; };
          const [rest]=take(5300), [peak,box]=take(5760), [end]=take(6200);
          document.body.classList.add('still'); const paused=wings.map(e=>getComputedStyle(e).animationPlayState); document.body.classList.remove('still');
          const tile=$('#characterGrid [data-character="moth"]');
          return {css,rest,peak,end,box,paused,gallery:tile?[...tile.querySelectorAll('.moth-wing')].map(e=>getComputedStyle(e).animationName):[]};`);
        check(wings.css.length===2 && wings.gallery.join()==="none,none" && fitsWindow(wings.box) && wings.rest.join()===wings.end.join() &&
          (reduced ? wings.css.every(n=>n==="none")&&wings.peak.join()===wings.rest.join() :
            wings.css.every(n=>n==="moth-twitch")&&wings.paused.every(p=>p==="paused")&&wings.peak.every((v,i)=>v!==wings.rest[i])),
          `${label}: idle wing twitch is brief, live-only and pauses when still`, JSON.stringify(wings));
      }
    }
  }
  await cssMedia("no-preference");
  await ev(setup + "return 1");
}

// 10. the surface: every look / skin / prop in fits stays inside 340 × 460, at rest and through a bounce
{
  await ev(`window.wxSleep=ms=>new Promise(r=>setTimeout(r,ms)); window.raf2=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    window.wxSet=async o=>{ clearInterval(window.__hold);
      const hold=()=>{ for(const k of Object.keys(SIT)) if(typeof SIT[k]==='boolean') SIT[k]=false; Object.assign(SIT,{day:o.day!==false,weather:o.kind||null,heavy:false,windy:false,lean:0,party:false,meeting:!!o.meeting,cold:o.cold||0});
        Object.assign(info,{look_weather:true,look_party:true,look_meeting:true}); lowFx=false; nextFidAt=1e15; };
      hold(); window.__hold=setInterval(hold,50);
      const want={rain:0,snow:0,clear:0,partly:0,cloudy:0,windy:false,party:false,meeting:!!o.meeting,night:0,cold2:(o.cold||0)>=2};
      if(${newFace}) want.cold1=(o.cold||0)>=1;
      if(o.kind) want[o.kind]=true;
      for(let i=0;i<400;i++){ if(Object.keys(want).every(k=>sitOn[k]===!!want[k])){ await wxSleep(1200); return 1; } await wxSleep(50); }
      throw new Error('looks did not settle '+JSON.stringify(sitOn)); }; return 1`);
  const fits = new Set(await ev(`setCharacter(__id); return [...BODY.fits]`));
  if (ID === "skull") {
    await ev(`window.tieFit=()=>{
      const tie=SIT_P.tie, parts=[...tie.querySelectorAll('path')].slice(0,2), teeth=$('#body .tJaw');
      const jaw=Math.max(bodyBox($('#rim'))[3],bodyBox(teeth)[3]);
      // The knot, blade and rim use round joins. Pad the projected boxes for their strokes.
      const matrix=el=>el.getScreenCTM(), scale=m=>Math.max(Math.hypot(m.a,m.c),Math.hypot(m.b,m.d));
      const bodyInv=matrix($('#body')).inverse();
      const gap=bodyBox(parts[0])[1]-1.25*scale(bodyInv.multiply(matrix(parts[0])))-jaw-1;
      const visible=+tie.getAttribute('opacity')>.95&&getComputedStyle(tie.parentElement).display!=='none'&&
        parts.length===2&&parts.every(el=>{
          const r=el.getBoundingClientRect(), stroke=1.25*scale(matrix(el));
          return r.width>3&&r.height>3&&r.left-stroke>=3&&r.top-stroke>=3&&r.right+stroke<=337&&r.bottom+stroke<=457;
        });
      return [visible,+gap.toFixed(2)];
    }; return 1`);
    for (const [label, rain, reduced] of [
      ["rest and bounce", false, false],
      ["halo and rain", true, false],
      ["halo, rain and reduced motion", true, true],
    ]) {
      if (reduced) await tab.send("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value:"reduce"}]});
      const result = await ev(`applyLook({...LOOK,skin:'${rain ? "halo" : "none"}'});
        transientUntil=0; wake(); await wxSet({meeting:true,kind:${rain ? "'rain'" : "null"}});
        const cues=(!${rain}||(SKIN_PARTS.halo?.getBoundingClientRect().width>0&&
          WX.rain.g.getAttribute('display')!=='none'&&+WX.rain.g.getAttribute('opacity')>.9))&&REDUCED.matches===${reduced};
        const __ev=${JSON.stringify(!!EV)}, evs=[], safe=f=>{ try{ return f(); }catch(e){ return 'error: '+e.message; } };   // (#179: never throws into the check)
        const rec=(kind,fit)=>{ if(__ev) evs.push({kind, fit:safe(()=>[...fit]), lastTs:safe(()=>lastTs), now:safe(()=>performance.now()), prevMood:safe(()=>prevMood),
          transientUntil:safe(()=>transientUntil), tilt:safe(()=>[G.tilt.x,G.tilt.v]), gx:safe(()=>[G.gx.x,G.gx.v]), gy:safe(()=>[G.gy.x,G.gy.v])}); };
        const rest=tieFit(), bounce=[]; rec('rest',rest);
        if(!${reduced}) {
          poke('happy',1500);
          const start=performance.now();
          while(performance.now()-start<1400) {
            await new Promise(r=>requestAnimationFrame(r));
            if(prevMood==='happy'){ bounce.push(tieFit()); rec('happy',bounce[bounce.length-1]); }
          }
        }
        const samples=[rest,...bounce];
        return {cues,motion:${reduced}||bounce.length>0,visible:samples.every(([visible])=>visible),
          gap:Math.min(...samples.map(([,gap])=>gap)), happy:bounce.length, samples:__ev?evs:undefined};`);
      const { samples: tieSamples, ...shown } = result;
      const tieA = check(result.cues && result.motion && result.visible, "skull: both parts of the meeting tie are in frame at " + label, JSON.stringify(shown));
      const tieB = check(result.gap >= 1 && result.gap <= 10, "skull: meeting tie clears the jaw at " + label, `minimum gap ${result.gap} body units`);
      if (!(tieA && tieB)) await evidence(`skull-${label}`, async () => ({ "samples.json": JSON.stringify({ ...shown, samples: tieSamples ?? null }, null, 1), "page.png": () => shot(tab) }));
    }
    await tab.send("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value:"no-preference"}]});
    const ordinary = await ev(`setCharacter('snowflake');
      const anchor=SIT_P.tie.closest('.anc'), placement=SIT_P.tie.parentElement;
      const transform=[anchor.getAttribute('transform'),placement===anchor?'':placement.getAttribute('transform')||''];
      setCharacter('skull'); return transform;`);
    check(ordinary[0]==="translate(0 0)"&&ordinary[1]==="", "skull: switching characters restores Snowflake's tie placement", ordinary);
    await ev("applyLook({...LOOK,skin:'none'}); await wxSet({}); return 1");
    check(await ev("return +SIT_P.tie.getAttribute('opacity')<.05"), "skull: the tie fades after the meeting ends");
    // #184: the scarf and the tie sit under his teeth, even with the jaw at its lowest (fxJawO drops it 4 units)
    await ev(`const jaw=()=>$('#body .tJaw');
      window.jawLow=on=>{ jaw().style.cssText=on?'animation:none!important;transform:translateY(4px)':''; };
      const pts=(el,n)=>{ const m=$('#body').getScreenCTM().inverse().multiply(el.getScreenCTM()), len=el.getTotalLength();
        return Array.from({length:n},(_,i)=>el.getPointAtLength(len*i/(n-1)).matrixTransform(m)); };
      const unit=el=>{ const m=$('#body').getScreenCTM().inverse().multiply(el.getScreenCTM()); return Math.max(Math.hypot(m.a,m.b),Math.hypot(m.c,m.d)); };
      // the smallest gap, body units, from each tooth's painted bottom to the painted top of paths over its x-range
      window.clears=(paths,stroke)=>{ const teeth=[...jaw().querySelectorAll('path')]; if(teeth.length!==6) return {gap:-99,n:0,teeth:teeth.length};
        const over=paths.flatMap(el=>pts(el,200).map(q=>({x:q.x,y:q.y-stroke/2*unit(el)}))); let gap=Infinity, n=0;
        for(const t of teeth){ const tp=pts(t,64), x0=Math.min(...tp.map(q=>q.x)), x1=Math.max(...tp.map(q=>q.x)), bottom=Math.max(...tp.map(q=>q.y))+.75*unit(t);
          const above=over.filter(q=>q.x>=x0&&q.x<=x1); if(!above.length) continue;
          n++; gap=Math.min(gap,Math.min(...above.map(q=>q.y))-bottom); }
        return {gap:+gap.toFixed(2),n,teeth:teeth.length}; };
      window.inFrame=el=>{ const r=el.getBoundingClientRect(), m=el.getScreenCTM(), s=1.25*Math.max(Math.hypot(m.a,m.b),Math.hypot(m.c,m.d));
        return r.width>3&&r.height>3&&r.left-s>=3&&r.top-s>=3&&r.right+s<=337&&r.bottom+s<=457; };
      window.zoomTo=async k=>{ ZOOM.nk=k; document.documentElement.style.setProperty('--nk',k); let a='';
        for(let i=0;i<20;i++){ await wxSleep(100); const b=getComputedStyle($('#stage')).transform; if(b===a) break; a=b; } };
      return 1`);
    // O4: the meeting tie, jaw at its lowest
    const tie = await ev(`await wxSet({meeting:true}); for(let i=0;i<80&&+SIT_P.tie.getAttribute('opacity')<.95;i++) await wxSleep(50);
      jawLow(true); await raf2(); const r=clears([...SIT_P.tie.querySelectorAll('path')].slice(0,2),2.5); jawLow(false); await wxSet({}); return r;`);
    check(tie.gap >= 1 && tie.n > 0, "skull: the tie clears his teeth with the jaw open", JSON.stringify(tie));
    // O1, O2: the weather scarf, at two sizes, at rest and with the jaw at its lowest; in frame through a bounce
    for (const size of [.75, 1.25]) {
      const r = await ev(`await zoomTo(${size}); await wxSet({cold:1}); for(let i=0;i<80&&+SIT_P.sc.getAttribute('opacity')<.95;i++) await wxSleep(50);
        const band=SIT_P.sc.querySelector('path'), out={on:+SIT_P.sc.getAttribute('opacity')>.95};
        out.rest=clears([band],2.5); jawLow(true); await raf2(); out.low=clears([band],2.5); jawLow(false);
        const shown=()=>+SIT_P.sc.getAttribute('opacity')>.95&&inFrame(band)&&inFrame(SIT_P.scT);
        const tails=new Set(), frames=[shown()]; let happy=0;
        if(!REDUCED.matches){ poke('happy',1500); const t0=performance.now();
          while(performance.now()-t0<1400){ await new Promise(r=>requestAnimationFrame(r)); if(prevMood!=='happy') continue;
            happy++; tails.add(SIT_P.scT.getAttribute('transform')); frames.push(shown()); } }
        out.frame=frames.every(Boolean); out.frames=frames.length; out.happy=happy; out.swings=REDUCED.matches||(happy>0&&tails.size>1); return out;`);
      const teeth = check(r.on && r.rest.gap >= 1 && r.rest.n === 6, `skull: the scarf clears his teeth at ${size} (rest)`, JSON.stringify(r.rest))
        & check(r.on && r.low.gap >= 1 && r.low.n === 6, `skull: the scarf clears his teeth at ${size} (jaw open)`, JSON.stringify(r.low));
      const look = check(r.on && r.frame && r.swings, `skull: the scarf band and tail are in frame and the tail swings at ${size}`, JSON.stringify({on:r.on,frame:r.frame,frames:r.frames,happy:r.happy,swings:r.swings}));
      if (!(teeth && look)) await evidence(`skull-scarf-${size}`, async () => ({ "result.json": JSON.stringify(r, null, 1), "page.png": () => shot(tab) }));
    }
    await ev("await wxSet({}); await zoomTo(1); return 1");
    // O3: every other character keeps its scarf at its own neck anchor
    const others = await ev(`const bad=[];
      for(const [k,c] of Object.entries(CHARACTERS)){ if(k==='skull'||!bodyFits(c,'scarf')) continue; setCharacter(k);
        const [dx,dy]=c.anchors.neck||[0,0], a=SIT_P.sc.closest('.anc'), t=a.getAttribute('transform'), p=a.firstElementChild.getAttribute('transform')||'';
        if(t!==\`translate(\${dx} \${dy})\`||p) bad.push(k+': '+t+' '+p); }
      setCharacter('skull'); return bad;`);
    check(others.length === 0, "skull: every other character keeps its scarf at its neck anchor", others.join(", "));
    if (fails.length) await done(tab);
  }
  const cases = [];
  const night = "plug:night-shift";
  const clear = "clearInterval(__hold); for(const k of Object.keys(SIT)) if(typeof SIT[k]==='boolean') SIT[k]=false; SIT.weather='';";
  if (fits.has(night) || ID === "skull") cases.push({
    fit: night, name: "Night Shift", wait: 1500, el: `$('#accFront [data-fit="${night}"] > svg > g')`,
    on: `${clear} applyLook({...LOOK,skin:'${night}'});`, after: "applyLook({...LOOK, skin:'none'});"
  });
  const LOOKS = { tie: ["meeting", "SIT_P.tie", null], headphones: ["music", "SIT_P.hb", "SIT_P.hf"], shades: ["fullscreen", "SIT_P.sh", null], glasses: ["coding", "SIT_P.lensL", "SIT_P.lensR"], nightcap: ["night", "SIT_P.nc", null], party: ["party", "SIT_P.ph", null] };
  for (const [fit, [sit, el, also]] of Object.entries(LOOKS)) if (fits.has(fit)) cases.push({ fit, name: fit, wait: 4800, el, also,
    on: `${clear} await new Promise(r=>setTimeout(r,8500)); __hold=setInterval(()=>{ for(const k of Object.keys(SIT)) if(typeof SIT[k]==='boolean') SIT[k]=false; SIT.${sit}=true; info.look_${sit}=true; info.look_beat=true; beat=1; beatAt=performance.now(); },60);` });
  for (const skin of ["halo", "crown", "sprout", "bow"]) if (fits.has(skin)) cases.push({ fit: skin, name: `skin ${skin}`, wait: 1500, el: "document.getElementById('accFront')", also: "document.getElementById('accBack')",
    on: `${clear} applyLook({...LOOK, skin:'${skin}'});` + (skin === "halo" ? "const h=SKIN_PARTS.halo, set=h.setAttribute.bind(h); window.__haloPins=0;\n      h.setAttribute=(k,v)=>{ if(k==='transform'){ window.__haloPins++; v='translate(0,'+(-HALO_FLOAT)+')'; } return set(k,v); };\n      h.setAttribute('transform','');" : ""),
    ...(skin === "halo" ? { guard: "const h=SKIN_PARTS.halo; if(!h) return [false,'no halo drawn']; const attr=h.getAttribute('transform'), style=h.style.transform, pins=window.__haloPins; const ok=h.isConnected&&!style&&attr==='translate(0,'+(-HALO_FLOAT)+')'&&pins>1; return [ok,'transform='+attr+', style='+style+', pins='+pins];" } : {}),
    after: "applyLook({...LOOK, skin:'none'});" });
  for (const [fit, o, el, also] of [["scarf", { cold: 1 }, "SIT_P.sc", null], ["beanie", { cold: 2 }, "SIT_P.bn", null]]) if (fits.has(fit)) cases.push({ fit, name: fit, wait: 4000, el, also, on: `await wxSet(${JSON.stringify(o)});` });
  for (const cat of ["chat", "feed"]) if (fits.has(cat)) cases.push({ fit: cat, name: cat, wait: 1500, el: `SIT_P.${cat}.g`, on: `${clear} propOn={cat:'${cat === "chat" ? "chat" : "video"}',t0:performance.now(),until:performance.now()+60000,n:3};`, after: "propOn=null;" });
  if (newFace) {
    const untested = [...fits].filter(f=>f!=="none"&&!cases.some(c=>c.fit===f));
    check(fits.has("none") && untested.length===0, `${ID}: every advertised accessory has a fit case`, untested.join(", "));
  }
  for (const [n, o] of [["rain", { kind: "rain" }], ["clear day", { kind: "clear" }], ["cloudy", { kind: "cloudy" }]]) cases.push({ name: `weather ${n}`, noBounce: true, wait: 100, el: "({getBoundingClientRect:()=>window.__wxU})", after: "WXT=null;",
    on: `await wxSet(${JSON.stringify(o)}); let u=null;
      for(const t of [0,3.5,7,10.5,13.9]){ WXT=t; await raf2(); await wxSleep(60);
        for(const g of document.getElementById('wx').children){ if(g.tagName!=='g'||g.getAttribute('display')==='none') continue; const r=g.getBoundingClientRect(); if(!r.width||!r.height) continue;
          u=u?{left:Math.min(u.left,r.left),top:Math.min(u.top,r.top),right:Math.max(u.right,r.right),bottom:Math.max(u.bottom,r.bottom)}:{left:r.left,top:r.top,right:r.right,bottom:r.bottom}; } }
      window.__wxU=u?{...u,width:u.right-u.left,height:u.bottom-u.top}:{left:0,top:0,right:0,bottom:0,width:0,height:0};` });
  const box = (e, requireVisible) => `(()=>{ const e=${e}; if(!e) return null;
    ${requireVisible ? "for(let n=e;n instanceof Element&&n.id!=='body';n=n.parentElement){ const s=getComputedStyle(n); if(s.display==='none'||s.visibility==='hidden'||+s.opacity<.15) return null; }" : ""}
    const r=e.getBoundingClientRect(); return r.width&&r.height?[r.left,r.top,r.right,r.bottom]:null; })()`;
  const headphoneInk = `if(+SIT_P.hf.getAttribute('opacity')<.9) return [null,null];   // (not drawn: never a pass)
    const bounds=(pts,pad=0)=>[Math.min(...pts.map(p=>p.x))-pad,Math.min(...pts.map(p=>p.y))-pad,Math.max(...pts.map(p=>p.x))+pad,Math.max(...pts.map(p=>p.y))+pad];
    const path=SIT_P.bd.querySelector('path'), pm=path.getScreenCTM(), len=path.getTotalLength();
    const band=bounds(Array.from({length:60},(_,i)=>path.getPointAtLength(len*i/59).matrixTransform(pm)),5*Math.max(Math.hypot(pm.a,pm.b),Math.hypot(pm.c,pm.d)));
    const cups=[SIT_P.cL,SIT_P.cR].map(cu=>{ const m=cu.firstChild.getScreenCTM(); return bounds(Array.from({length:48},(_,i)=>{ const a=i*2*Math.PI/48; return new DOMPoint(18.5*Math.cos(a),29.5*Math.sin(a)).matrixTransform(m); })); });
    return [band,...cups];`;
  for (const c of cases) {
    await ev(c.on + " return 1"); await sleep(c.wait);
    let worst = null; const grow = b => { for (const r of b) if (r) worst = worst ? [Math.min(worst[0], r[0]), Math.min(worst[1], r[1]), Math.max(worst[2], r[2]), Math.max(worst[3], r[3])] : r; };
    const requireVisible = newFace || c.fit === night;
    const sample = c.name === "headphones" ? headphoneInk : `const a=${box(c.el, requireVisible)}, b=${c.also ? box(c.also, requireVisible) : "null"}; return [a,b];`;
    if (requireVisible && c.fit === "glasses") {
      // The coding signal is debounced and waits for the ambient focus layer.
      const deadline = Date.now() + 5000;
      while (Date.now() < deadline && !(await ev(sample)).every(Boolean)) await sleep(100);
    }
    const atRest = [];
    for (let i = 0; i < 6; i++) {
      const boxes = await ev(sample);
      grow(boxes);
      if (requireVisible) atRest.push(...boxes);
      await sleep(120);
    }
    if (!c.noBounce) {
      const during = (start, ms, active) => ev(`${start}; const out=[]; const t0=performance.now();
        while(performance.now()-t0<${ms}){ if(${requireVisible ? active : "true"}) out.push(...(()=>{${sample}})());
          await new Promise(r=>requestAnimationFrame(r)); } return out;`);
      const bounce = await during("poke('happy',1500)", 1400, "prevMood==='happy'");
      grow(bounce); await sleep(1200);
      const endMood = requireVisible ? "transientUntil=0; wake(); " : "";
      const roll = await during(endMood + "FID={name:'roll',t0:performance.now(),dur:FIDGETS.roll.dur}; FIDGETS.roll.start&&FIDGETS.roll.start(FID)", 2600,
        "FID?.name==='roll'&&performance.now()-FID.t0>100");
      grow(roll); await ev("FID=null; return 1");
      if (requireVisible) {
        const drawn = boxes => c.fit==="glasses" ? [0,1].every(side=>boxes.some((b,i)=>b&&i%2===side)) : boxes.some(Boolean);
        const visibility = [atRest,bounce,roll].map(drawn);
        check(visibility.every(Boolean), `${ID}: ${c.name} is drawn at rest, in a bounce and in a roll`, visibility.join(", "));
      }
    }
    const ok = worst && worst[0] >= 3 && worst[1] >= 3 && worst[2] <= 337 && worst[3] <= 457;
    check(!!ok, `${ID}: ${c.name} fits 340 × 460`, worst ? worst.map(v => v.toFixed(0)).join(",") : "not drawn");
    if (c.guard) { const [g, d] = await ev(c.guard); check(g, `${ID}: ${c.name} stays pinned at the float's top`, d); }
    if (c.after) await ev(c.after + " return 1");
  }
  await ev("clearInterval(__hold); WXT=null; return 1");
}
await done(tab);
