// The visual style on the page (#301): text can be read, nothing is cut, the surface is on the screen, and it is still with reduced motion.
//   node tests/style_fit.mjs <cdp-port> <page-url> <dark|light> <surface ...>
// The same audit runs on made-up windows first: a check that can't fail proves nothing. Headless Chromium without a GPU only.
import { connect, sleep, SURFACES } from "../app/static/style/gallery.mjs";
const [port, url, mode, ...names] = process.argv.slice(2), page = await connect(port, url, mode, false), { ev, cdp } = page;
const SCENES = ["weather", "place", "video"];
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${mode} ${name}${ok || !extra ? "" : "  " + extra}`); if (!ok) fails.push(name); };

// what is wrong with the surface at `sel`, as a list of sentences
async function audit(sel) {
  await ev(`const box=document.querySelector(${JSON.stringify(sel)}), out=[], texts=[], q=[]; window.__a={out,texts};
    const r=box.getBoundingClientRect(); if(r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight) out.push('outside: '+[r.left,r.top,r.right,r.bottom].map(Math.round)+' in '+innerWidth+'x'+innerHeight);
    for(const a of box.getAnimations({subtree:true})) if(a.playState==='running'&&a.transitionProperty!=='opacity') out.push('moves: '+(a.animationName||a.transitionProperty)+' on '+(a.effect.target.className?.baseVal??a.effect.target.className));
    for(const e of [box,...box.querySelectorAll('*')]) for(const n of e.childNodes){ if(n.nodeType!==3||!n.data.trim()||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
      const g=document.createRange(); g.selectNodeContents(n); const c=getComputedStyle(e), what='"'+n.data.trim().slice(0,30)+'"'; let op=1, dis=!!e.closest(':disabled,[aria-disabled=true]');
      const R=g.getBoundingClientRect(), b={left:R.left,right:R.right,top:R.top,bottom:R.bottom}; if(!R.width||e.closest('style,script')) continue;
      for(let p=e;p;p=p.parentElement){ const s=getComputedStyle(p); op*=+s.opacity; if(p===document.body) break;
        if(p.namespaceURI!=='http://www.w3.org/1999/xhtml') continue; const k=p.getBoundingClientRect();
        for(const [o,lo,hi] of [[s.overflowX,'left','right'],[s.overflowY,'top','bottom']]){ if(/auto|scroll/.test(o)){ b[lo]=Math.max(b[lo],k[lo]); b[hi]=Math.min(b[hi],k[hi]); }   // it scrolls there: from here on the scroller itself must be in view
          else if(/hidden|clip/.test(o)&&lo==='left'&&s.textOverflow==='ellipsis') b.right=Math.min(b.right,k.right);   // what is behind the … isn't drawn
          else if(/hidden|clip/.test(o)&&(b[lo]<k[lo]-1.5||b[hi]>k[hi]+1.5)) out.push('cut: '+what); } }
      if(!dis) for(const l of g.getClientRects()){ const x=Math.max(l.left,b.left), y=Math.max(l.top,b.top);   // only the part that isn't scrolled away
        texts.push({what,color:e.namespaceURI.endsWith('svg')?c.fill:c.color,op,l:x,t:y,w:Math.min(l.right,b.right)-x,h:Math.min(l.bottom,b.bottom)-y}); } }
    for(const e of box.querySelectorAll('input,textarea')) if(e.placeholder&&!e.value&&!e.disabled&&e.checkVisibility({opacityProperty:true,visibilityProperty:true})){ const k=e.getBoundingClientRect(), c=getComputedStyle(e,'::placeholder');   // the hint of an empty field is text too
      texts.push({what:'"'+e.placeholder.slice(0,30)+'"',color:c.color,op:+c.opacity,l:k.left+4,t:k.top+4,w:k.width-8,h:k.height-8}); }
    const s=document.createElement('style'); s.id='__a'; s.textContent='::placeholder{color:transparent!important}*{color:transparent!important;text-shadow:none!important;transition:none!important}svg text,svg tspan{fill:transparent!important}'; document.head.append(s); return 1`);
  await sleep(60); const png = (await cdp("Page.captureScreenshot", { format: "png" })).result.data;
  return ev(`document.getElementById('__a').remove(); const {out,texts}=window.__a, i=new Image(); i.src='data:image/png;base64,${png}'; await i.decode();
    const v=document.createElement('canvas'); v.width=i.width; v.height=i.height; const x=v.getContext('2d',{willReadFrequently:true}); x.drawImage(i,0,0);
    const lum=c=>{ const f=c.map(n=>{ n/=255; return n<=.04045?n/12.92:((n+.055)/1.055)**2.4; }); return .2126*f[0]+.7152*f[1]+.0722*f[2]; };
    for(const t of texts){ const l=Math.max(0,Math.ceil(t.l)), y=Math.max(0,Math.ceil(t.t)), w=Math.floor(Math.min(innerWidth,t.l+t.w))-l, h=Math.floor(Math.min(innerHeight,t.t+t.h))-y; if(w<2||h<2) continue;
      const m=t.color.match(/[\\d.]+/g).map(Number).map((n,j)=>j<3&&t.color.startsWith('color(srgb')?n*255:n), al=(m[3]??1)*t.op, d=x.getImageData(l,y,w,h).data, cs=[];
      for(let k=0;k<d.length;k+=4){ const bg=[d[k],d[k+1],d[k+2]], a=lum(bg.map((n,j)=>m[j]*al+n*(1-al))), b=lum(bg); cs.push((Math.max(a,b)+.05)/(Math.min(a,b)+.05)); }
      cs.sort((a,b)=>a-b); const c=cs[Math.floor(cs.length*.1)]; if(c<4.5) out.push('weak: '+t.what+' '+c.toFixed(1)+' to 1'); }
    return [...new Set(out)]`);
}

// a button that a long name pushed out of the card: the audit above lets it pass, because the room scrolls
const SIDE = `const r=document.querySelector('#stgBd').getBoundingClientRect(); return [...document.querySelectorAll('#stg button')].filter(b=>b.getClientRects().length).map(b=>[b.textContent,b.getBoundingClientRect()]).filter(([,b])=>b.left<r.left-1||b.right>r.right+1).map(([t,b])=>t+' '+[b.left,b.right].map(Math.round)+' in '+[r.left,r.right].map(Math.round))`;
const sample = async (inner, css = "") => { await ev(`document.getElementById('__s')?.remove(); const d=document.createElement('div'); d.id='__s'; d.setAttribute('data-styled',''); d.style.cssText='position:fixed;left:20px;top:20px;width:200px;height:60px;overflow:hidden;background:#0a0d15;color:#f2f4fa;font:14px sans-serif;z-index:99;${css}'; d.innerHTML=${JSON.stringify(inner)}; document.body.append(d); return 1`); await sleep(80); return audit("#__s"); };
for (const [name, inner, css, want] of [["a good window", "Two highs a day", "", null], ["weak contrast", "<p style='color:#3a4152'>Two highs a day</p>", "", /^weak/], ["a weak heading", "<b style='font-size:26px;color:#6c6f78'>Tides</b>", "", /^weak/], ["weak on a gradient", "Two highs a day", "background:linear-gradient(90deg,#0a0d15,#e8ecf5)", /^weak/],
  ["a weak hint in a field", "<input placeholder='Ask him' style='background:#0a0d15'><style>#__s ::placeholder{color:#3a4152}</style>", "", /^weak/], ["a mixed colour", "<p style='color:color-mix(in srgb,#ffffff 90%,#0a0d15)'>Two highs a day</p>", "", null], ["a weak mixed colour", "<p style='color:color-mix(in srgb,#ffffff 20%,#0a0d15)'>Two highs a day</p>", "", /^weak/],
  ["what is chosen in a panel", "<div class='pn on' style='position:static;transition:none'>" + [["chips"], ["seg"], ["voices"], ["tabs"], ["skins"]].map(([c]) => `<div class='${c}'><button class='on'>Chosen ${c}</button><button>Other ${c}</button></div>`).join("") + "<button class='btn pri'>Save</button><div class='opt on'><b>Guide</b><small>He explains</small></div><div class='el-v on'><div class='el-vt'><b>Alice</b><small>Cloud</small></div></div><div class='verr'>It did not work</div></div>", "width:300px;height:auto;color:var(--text);", null],
  ["cut text", "<div style='height:200px'></div>below", "", /^cut/], ["cut on the side", "<nobr>" + "word ".repeat(30) + "</nobr>", "", /^cut/], ["text that scrolls", "<div style='height:200px'></div>below", "overflow:auto;", null],
  ["cut below, but it scrolls sideways", "<div style='height:200px'></div>below", "overflow-x:auto;overflow-y:hidden;", /^cut/], ["a scroller that is cut itself", "<div style='height:200px'></div><div style='overflow:auto;height:40px'>below</div>", "", /^cut/], ["off the screen", "Two highs a day", "left:-40px;", /^outside/], ["something that moves", "<style>@keyframes __m{to{opacity:.9}}</style><b style='animation:__m 1s infinite'>Tides</b>", "", /^moves/]]) {
  const got = await sample(inner, css); check(want ? got.some(x => want.test(x)) : !got.length, `sample, ${name}: ${want ? "it is found" : "nothing is found"}`, got.join(" | "));
}
await ev("document.getElementById('__s').remove(); return 1");

// the small pieces: where the frame and the accent are on the page, and which accent it has to be
const SMALL = { chip: "", stgTab: "", phoneDone: "", remChip: "", musChip: "", musCard: "", ask: "", ask__empty: "", atts: " .at", menu: " .mb", moreB: "", nixiB: "", chip__work: "", guideOffer: " #guideOffer", lock: "" };
for (const name of names) {
  // what moves while it opens, not only once it has settled. A fade is fine
  await ev("window.__mv=new Set(); window.__mt=setInterval(()=>{ for(const a of document.getAnimations()) if(a.playState==='running'&&a.transitionProperty!=='opacity'&&a.effect.target.closest("+JSON.stringify(SURFACES[name].box)+")) __mv.add((a.animationName||a.transitionProperty)+' on '+(a.effect.target.id||a.effect.target.className?.baseVal||a.effect.target.className)); },8); return 1");
  const b = await page.open(name), mv = await ev("clearInterval(__mt); return [...__mv].join(', ')"); check(!!b, `${name} is on the screen`); check(!mv, `${name} opens without moving`, mv);
  // a card is the shared window, and nothing of its old look is left on it
  if (b && SURFACES[name].box === "#stg" && !name.startsWith("visit")) { const c = await ev(`const f=document.querySelector('#stg'), on=(q,c)=>{ const e=f.querySelector(q), r=e.getBoundingClientRect(); return e.classList.contains(c)&&r.width>0&&r.height>0; };
      return {plate:on('#stgT','nw-plate'), room:on('#stgBd','nw-room'), sill:on('footer','nw-sill'), close:on('#stgX','nw-x'), buttons:[...f.querySelectorAll('.sb:not(.nw-b)')].length, cls:[...f.classList].filter(c=>!['nw','scene','slim','bare','on','go','l'].includes(c)).join(), hidden:[...f.querySelectorAll('[hidden]')].filter(e=>e.getClientRects().length).length, nw:f.classList.contains('nw'), scene:f.classList.contains('scene')}`);
    check(c.nw && c.plate && c.room && c.sill && c.close && !c.buttons && !c.hidden && !c.cls && c.scene === SCENES.includes(name.split("__")[0]), `${name} is the shared window`, JSON.stringify(c)); }
  if (b && name in SMALL) { const c = await ev(`const e=document.querySelector(${JSON.stringify(SURFACES[name].box + SMALL[name])}), c=getComputedStyle(e), p=document.createElement('i'), v=n=>{ p.style.color='var('+n+')'; return getComputedStyle(p).color; }; document.body.append(p);
      const r={back:c.backgroundColor===v('--nw-frame'), edge:c.borderTopColor===v(${/guideOffer|lock/.test(name)}?'--warn':'--nw-acc'), ink:c.color===v('--nw-ink')}; p.remove(); return r`);
    check(c.back && c.edge && c.ink, `${name} is the small shape`, JSON.stringify(c)); }
  if (b) { const bad = await audit(SURFACES[name].box); check(!bad.length, name, bad.join(" | ")); }
  if (b && SURFACES[name].box === "#stg") { const out = await ev(SIDE); check(!out.length, `${name} keeps its buttons inside`, out.join(" | ")); }
  await page.close(name);
}
// the template: what everybody copies has to pass itself
await page.view(920, 700); await cdp("Page.navigate", { url: new URL("/style/template.html", url).href }); await sleep(600);
const n = await ev("[...document.querySelectorAll('.nw')].forEach((e,i)=>e.id='t'+i); return document.querySelectorAll('.nw').length"); check(n === 3, "the template has a scene, a card and a question", n);
for (let i = 0; i < n; i++) { const bad = await audit("#t" + i); check(!bad.length, `template ${i + 1}`, bad.join(" | ")); }
console.log(fails.length ? `${fails.length} failed` : "all ok"); process.exit(fails.length ? 1 : 0);
