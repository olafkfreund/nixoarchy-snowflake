// The visual style on the page (#301): text can be read, nothing is cut, the surface is on the screen, and it is still with reduced motion.
//   node tests/style_fit.mjs <cdp-port> <page-url> <dark|light> <surface ...>
// The same audit runs on made-up windows first: a check that can't fail proves nothing. Headless Chromium without a GPU only.
import { connect, sleep, SURFACES } from "../app/static/style/gallery.mjs";
const [port, url, mode, ...names] = process.argv.slice(2), page = await connect(port, url, mode), { ev, cdp } = page;
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${mode} ${name}${ok || !extra ? "" : "  " + extra}`); if (!ok) fails.push(name); };

// what is wrong with the surface at `sel`, as a list of sentences
async function audit(sel) {
  await ev(`const box=document.querySelector(${JSON.stringify(sel)}), out=[], texts=[], q=[]; window.__a={out,texts};
    const r=box.getBoundingClientRect(); if(r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight) out.push('outside: '+[r.left,r.top,r.right,r.bottom].map(Math.round)+' in '+innerWidth+'x'+innerHeight);
    for(const a of box.getAnimations({subtree:true})) if(a.playState==='running') out.push('moves: '+(a.animationName||a.transitionProperty)+' on '+(a.effect.target.className?.baseVal??a.effect.target.className));
    for(const e of [box,...box.querySelectorAll('*')]) for(const n of e.childNodes){ if(n.nodeType!==3||!n.data.trim()||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
      const g=document.createRange(); g.selectNodeContents(n); const c=getComputedStyle(e), what='"'+n.data.trim().slice(0,30)+'"'; let op=1, scrolls=false, dis=!!e.closest(':disabled,[aria-disabled=true]');
      const b=g.getBoundingClientRect(); if(!b.width||e.closest('style,script')) continue;
      for(let p=e;p;p=p.parentElement){ const s=getComputedStyle(p); op*=+s.opacity; if(p===document.body) break;
        if(p.namespaceURI!=='http://www.w3.org/1999/xhtml') continue; const k=p.getBoundingClientRect();
        for(const [o,lo,hi,kl,kh] of [[s.overflowX,b.left,b.right,k.left,k.right],[s.overflowY,b.top,b.bottom,k.top,k.bottom]]){ if(/auto|scroll/.test(o)) scrolls=true;
          else if(/hidden|clip/.test(o)&&!scrolls&&s.textOverflow!=='ellipsis'&&(lo<kl-1.5||hi>kh+1.5)) out.push('cut: '+what); } }
      if(!dis) for(const l of g.getClientRects()) texts.push({what,color:e.namespaceURI.endsWith('svg')?c.fill:c.color,op,l:l.left,t:l.top,w:l.width,h:l.height,big:parseFloat(c.fontSize)>=24||(parseFloat(c.fontSize)>=18.6&&+c.fontWeight>=700)}); }
    const s=document.createElement('style'); s.id='__a'; s.textContent='*{color:transparent!important;text-shadow:none!important;transition:none!important}svg text,svg tspan{fill:transparent!important}'; document.head.append(s); return 1`);
  await sleep(60); const png = (await cdp("Page.captureScreenshot", { format: "png" })).result.data;
  return ev(`document.getElementById('__a').remove(); const {out,texts}=window.__a, i=new Image(); i.src='data:image/png;base64,${png}'; await i.decode();
    const v=document.createElement('canvas'); v.width=i.width; v.height=i.height; const x=v.getContext('2d',{willReadFrequently:true}); x.drawImage(i,0,0);
    const lum=c=>{ const f=c.map(n=>{ n/=255; return n<=.04045?n/12.92:((n+.055)/1.055)**2.4; }); return .2126*f[0]+.7152*f[1]+.0722*f[2]; };
    for(const t of texts){ const l=Math.max(0,Math.ceil(t.l)), y=Math.max(0,Math.ceil(t.t)), w=Math.floor(Math.min(innerWidth,t.l+t.w))-l, h=Math.floor(Math.min(innerHeight,t.t+t.h))-y; if(w<2||h<2) continue;
      const m=t.color.match(/[\\d.]+/g).map(Number), al=(m[3]??1)*t.op, d=x.getImageData(l,y,w,h).data, cs=[];
      for(let k=0;k<d.length;k+=4){ const bg=[d[k],d[k+1],d[k+2]], a=lum(bg.map((n,j)=>m[j]*al+n*(1-al))), b=lum(bg); cs.push((Math.max(a,b)+.05)/(Math.min(a,b)+.05)); }
      cs.sort((a,b)=>a-b); const c=cs[Math.floor(cs.length*.1)]; if(c<(t.big?3:4.5)) out.push('weak: '+t.what+' '+c.toFixed(1)+' to 1'); }
    return [...new Set(out)]`);
}

const sample = async (inner, css = "") => { await ev(`document.getElementById('__s')?.remove(); const d=document.createElement('div'); d.id='__s'; d.className='styled'; d.style.cssText='position:fixed;left:20px;top:20px;width:200px;height:60px;overflow:hidden;background:#0a0d15;color:#f2f4fa;font:14px sans-serif;z-index:99;${css}'; d.innerHTML=${JSON.stringify(inner)}; document.body.append(d); return 1`); await sleep(80); return audit("#__s"); };
for (const [name, inner, css, want] of [["a good window", "Two highs a day", "", null], ["weak contrast", "<p style='color:#3a4152'>Two highs a day</p>", "", /^weak/], ["weak on a gradient", "Two highs a day", "background:linear-gradient(90deg,#0a0d15,#e8ecf5)", /^weak/],
  ["cut text", "<div style='height:200px'></div>below", "", /^cut/], ["cut on the side", "<nobr>" + "word ".repeat(30) + "</nobr>", "", /^cut/], ["text that scrolls", "<div style='height:200px'></div>below", "overflow:auto;", null],
  ["off the screen", "Two highs a day", "left:-40px;", /^outside/], ["something that moves", "<style>@keyframes __m{to{opacity:.9}}</style><b style='animation:__m 1s infinite'>Tides</b>", "", /^moves/]]) {
  const got = await sample(inner, css); check(want ? got.some(x => want.test(x)) : !got.length, `sample, ${name}: ${want ? "it is found" : "nothing is found"}`, got.join(" | "));
}
await ev("document.getElementById('__s').remove(); return 1");

for (const name of names) {
  const b = await page.open(name); check(!!b, `${name} is on the screen`);
  if (b) { const bad = await audit(SURFACES[name].box); check(!bad.length, name, bad.join(" | ")); }
  await page.close(name);
}
// the template: what everybody copies has to pass itself
await page.view(920, 700); await cdp("Page.navigate", { url: new URL("/style/template.html", url).href }); await sleep(600);
const n = await ev("[...document.querySelectorAll('.nw')].forEach((e,i)=>e.id='t'+i); return document.querySelectorAll('.nw').length"); check(n === 3, "the template has a scene, a card and a question", n);
for (let i = 0; i < n; i++) { const bad = await audit("#t" + i); check(!bad.length, `template ${i + 1}`, bad.join(" | ")); }
console.log(fails.length ? `${fails.length} failed` : "all ok"); process.exit(fails.length ? 1 : 0);
