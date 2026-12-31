// The answer-stage frame (#144) fits the window the page asks for, shows markup as text, and stays still for reduced motion.
//   node tests/stages_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser: an animated page on a forced-GPU
// Chrome hung an AMD GPU twice, #138). The window is simulated: the page asks for stageWant[0] extra width, the real
// window then grows by that much split round Nixi (all to the right at the left screen edge, half each side in the
// middle, all to the left at the right edge), so each case sets the viewport to 340+want and tells the page how far
// he moved (nixiLayout). Exit 0 = pass.
const [port, url] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(), reqs = [];
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } if (m.method === "Network.requestWillBeSent") reqs.push(m.params?.request?.url || ""); });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
const view = (w, h = 460) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
await send("Page.enable"); await send("Network.enable");
await view(340);
await send("Page.navigate", { url }); await sleep(4500);
await ev("setInterval(()=>{ nextFidAt=1e15; },50); await post('/api/settings',{idle_mode:'off'}).then(r=>r.json()).then(j=>{info=j;}); if(window.setIdle) setIdle('full'); return 1");

const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) fails.push(name); };
const long = "x".repeat(120);
const FIX = {
  "commands (mechanic)": { t: "stage", v: 1, kind: "commands", trust: "mechanic", title: "Install Firefox", items: [{ label: "Install it", cmd: "nix profile install nixpkgs#firefox", token: "t1" }, { label: "Or just try it", cmd: "nix run nixpkgs#firefox", token: "t2" }] },
  "commands (guide)": { t: "stage", v: 1, kind: "commands", trust: "guide", items: [{ label: "Install it", cmd: "nix profile install nixpkgs#firefox", token: "t1" }] },
  "commands (yolo)": { t: "stage", v: 1, kind: "commands", trust: "yolo", items: [{ label: "List", cmd: "ls -la", token: "t1" }] },
  "commands (5 long)": { t: "stage", v: 1, kind: "commands", trust: "mechanic", title: long, items: Array.from({ length: 5 }, (_, i) => ({ label: long, cmd: "c".repeat(500), token: "t" + i })) },
  "place": { t: "stage", v: 1, kind: "place", trust: "mechanic", dest: long + long, mode: "walking", open: "o1", copy: "c1" },
  "video": { t: "stage", v: 1, kind: "video", trust: "mechanic", query: "<b>cats</b>", search: "s1", items: [1, 2, 3].map(i => ({ title: long, channel: "Chan", duration: "3:0" + i, play: "p" + i, thumb: "h" + i })) },
  "video (failed)": { t: "stage", v: 1, kind: "video", trust: "mechanic", query: "cats", search: "s1", items: [] },
  "weather": { t: "stage", v: 1, kind: "weather", source: "open-meteo", sky: "rain", heavy: true, temp: 4, feel: 1, wind: 14, dir: "SW", at: "14:32", day: true },
  "weather (empty)": { t: "stage", v: 1, kind: "weather", empty: true },
  "calendar": { t: "stage", v: 1, kind: "calendar", open: "o1", at: "09:55", events: [{ when: "10:40", title: long, join: "j1" }, ...[1, 2, 3].map(i => ({ when: "Wed 1" + i + ":00", title: long, join: i === 2 ? undefined : "j" + (i + 1) }))] },
  "calendar (off)": { t: "stage", v: 1, kind: "calendar", open: "o1", off: true, events: [] },
  "calendar (empty)": { t: "stage", v: 1, kind: "calendar", open: "o1", at: "09:55", events: [] },
  "status": { t: "stage", v: 1, kind: "status", term: "t0", sys_on: true, failed: Array.from({ length: 5 }, (_, i) => "unit-" + i + ".service"), failed_n: 7, sessions: Array.from({ length: 5 }, (_, i) => ({ title: long, status: "working", open: "s" + i })) },
  "status (empty)": { t: "stage", v: 1, kind: "status", term: "t0", sys_on: false, failed: [], failed_n: 0, sessions: [] },
  "day (full)": { t: "stage", v: 1, kind: "day", wd: "Wednesday", md: "28 Sep", at: "09:55", cal: "ok", next: { when: "10:40", title: long, in: "in 45 min", open: "n1", join: "j1" },
    rows: [["today", "Today", 12, "ok", "14:00", false], ["tasks", "Tasks", 9, "ok", "overdue", true], ["github", "GitHub", 11, "ok", "some-long-repository-name#1234", false]].map(([key, label, n, st, when, bad]) =>
      ({ key, label, n, st, items: Array.from({ length: 8 }, (_, i) => ({ when, title: long, bad: bad && i < 2, open: "o" + key + i })) })) },
  "day (stale and off)": { t: "stage", v: 1, kind: "day", wd: "Wednesday", md: "28 Sep", at: "09:55", cal: "stale@09:30", next: { when: "10:40", title: "Stand-up", in: "in 45 min", open: null, join: null },
    rows: [{ key: "today", label: "Today", n: 1, st: "stale@09:30", items: [{ when: "all day", title: "Release day", open: "o1" }] }, { key: "tasks", label: "Tasks", n: 0, st: "stale@09:55", items: [] }, { key: "github", label: "GitHub", n: 0, st: "off", items: [] }] },
  "day (empty)": { t: "stage", v: 1, kind: "day", wd: "Sunday", md: "1 Jan", at: "09:55", cal: "ok", next: null, rows: ["today", "tasks", "github"].map(key => ({ key, label: key, n: 0, st: "ok", items: [] })) },
  "facts": { t: "stage", v: 1, kind: "facts", trust: "mechanic", title: "Tides", token: "f1", points: ["Two highs a day", "Two lows a day", "Springs at new moon"], source: "NOAA" },
  "facts (5 long)": { t: "stage", v: 1, kind: "facts", trust: "mechanic", title: long, token: "f1", points: Array.from({ length: 5 }, () => long), source: long },
  "gauges": { t: "stage", v: 1, kind: "gauges", title: "System status", source: "p620", live: true, token: "c1", refresh: "r1", hosts: [{ name: "p620", state: "up", badges: [{ k: "gen", v: "412" }], meters: [{ label: "CPU", pct: 18, text: "4 cores" }, { label: "MEM", pct: null, text: "n/a" }, { label: "NET\u2193", pct: null, v: 1200, text: "1.2 kB/s" }], lists: [{ title: "Failed", items: ["x.service"], tone: "bad" }] }] },
  "gauges (3 hosts, 8 meters)": { t: "stage", v: 1, kind: "gauges", title: long, token: "c1", hosts: ["a", "b", "c"].map(n => ({ name: n.repeat(32), state: "stale", badges: Array.from({ length: 6 }, (_, i) => ({ k: "k" + i, v: long.slice(0, 60) })), meters: Array.from({ length: 8 }, (_, i) => ({ label: "M" + i, pct: i * 12, text: long.slice(0, 40) })), lists: [{ title: "L", items: Array.from({ length: 5 }, () => long.slice(0, 80)), tone: "bad" }] })) },
  "headlines": { t: "stage", v: 1, kind: "headlines", title: "News", source: "3 feeds \u00b7 1 couldn't be reached", copy: "c1", items: [{ title: "Kernel 6.19 released", source: "Hacker News", at: Math.floor(Date.now() / 1000) - 7200, open: "h1" }, { title: "Storm crosses the north", source: "BBC News", at: Math.floor(Date.now() / 1000) - 300, open: "h2" }, { title: "Local council budget", source: "The Guardian", at: null }] },
  "headlines (5 long)": { t: "stage", v: 1, kind: "headlines", title: long.slice(0, 80), source: long, copy: "c1", items: Array.from({ length: 5 }, (_, i) => ({ title: long, source: "Feed " + (i + 1), at: Math.floor(Date.now() / 1000) - (i + 1) * 3600, open: "h" + i })) },
  "headlines (5 stories, 3 clips)": { t: "stage", v: 1, kind: "headlines", title: long.slice(0, 80), source: long, copy: "c1", items: Array.from({ length: 5 }, (_, i) => ({ title: long, source: "Feed " + (i + 1), at: Math.floor(Date.now() / 1000) - (i + 1) * 3600, open: "h" + i })), clips: [1, 2, 3].map(i => ({ title: long, channel: "Chan " + i, duration: "3:0" + i, play: "p" + i, thumb: "th" + i })) },
};
const show = async (fx, ox) => {                       // the frame as drawn once the window has grown the way the page asked
  await ev(`stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(${JSON.stringify(fx)}); return 1`);
  await sleep(60);
  const want = await ev("return stageWant[0]");
  await view(340 + want);
  await ev(`window.nixiLayout(${ox(want)},0); return 1`);
  await sleep(700);
  // a line with words that takes up room but can't be seen: a class name used twice did that to every message (#302)
  const gone = await ev("return [...document.querySelectorAll('#stg .bd *')].filter(e=>[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())&&e.getClientRects().length&&!e.checkVisibility({opacityProperty:true,visibilityProperty:true})).map(e=>e.className+': '+e.textContent.slice(0,40))");
  if (gone.length) check(false, `${fx.kind}: every line can be seen`, gone.join(" | "));
  return { want, box: await ev(`const r=document.getElementById('stg').getBoundingClientRect(); return [r.left,r.top,r.right,r.bottom,innerWidth,innerHeight]`) };
};
const POS = { "Nixi at the left edge": w => 0, "Nixi in the middle": w => w / 2, "Nixi at the right edge": w => w };
for (const [pn, ox] of Object.entries(POS)) for (const [fn, fx] of Object.entries(FIX)) {
  const { want, box } = await show(fx, ox), [l, tp, r, b, W, H] = box, strip = [ox(want), ox(want) + 340];
  const inside = l >= 0 && r <= W && tp >= 0 && b <= H, clear = r <= strip[0] || l >= strip[1];
  check(want > 0 && inside && clear, `${fn} / ${pn}`, `box ${[l, tp, r, b].map(v => v.toFixed(0))} in ${W}x${H}, Nixi ${strip}`);
}

// CI Watch uses the same stage actions and a scoped presentation.
{
  const ciCard = (status, label, tone, at = null) => {
    const known = status !== "unavailable";
    return {t:"stage", v:1, kind:"headlines", title:"Nixi CI", copy:"ci1", items:[{
      title:known ? `${label} · abcdef0` : label, source:"GitHub Actions", at,
      ci:known ? {status,label,tone,commit:"abcdef0"} : {status,label,tone},
      ...(known ? {open:"run1"} : {}),
    }]};
  };
  for (const mode of ["dark", "light"]) {
    await ev(`applyThemeVars({mode:'${mode}',background:'${mode === "light" ? "#fff" : "#0d1117"}'}); return 1`);
    for (const [status,label,tone] of [["failure","Failed","bad"],["success","Passed","good"],
      ["queued","Queued","pending"],["running","Running","pending"],["unavailable","CI status unavailable","neutral"]]) {
      const known=status!=="unavailable";
      await show(ciCard(status,label,tone), w => 0);
      for (const width of [1140, 340]) {
        await view(width);
        await ev("window.nixiLayout(0,0); return 1");
        const r = await ev(`const f=$('#stg'), card=f.getBoundingClientRect(), bg=lumOf(getComputedStyle(f).backgroundColor);
          const nodes=[...f.querySelectorAll('.ci-label,.ci-icon,.ci-commit,.ci-source,.ci-age,.sb')];
          const measured=nodes.map(n=>{ const s=getComputedStyle(n), bbox=n.getBoundingClientRect();
            const front=lumOf(s.color), own=s.backgroundColor==='rgba(0, 0, 0, 0)'?bg:lumOf(s.backgroundColor);
            return [(Math.max(front,own)+.05)/(Math.min(front,own)+.05),bbox.left>=card.left&&bbox.right<=card.right&&bbox.top>=card.top&&bbox.bottom<=card.bottom]; });
          return {label:f.querySelector('.ci-label')?.textContent,symbol:f.querySelector('.ci-icon')?.textContent,
            commit:f.querySelector('.ci-commit')?.textContent, age:f.querySelector('.ci-age')?.textContent,
            dark:bg<.2, actions:[...f.querySelectorAll('.sb')].map(n=>n.textContent).join(','),
            fits:card.left>=-1&&card.right<=innerWidth+1&&card.bottom<=innerHeight&&measured.every(x=>x[1]),
            contrast:Math.min(...measured.map(x=>x[0])), date:getComputedStyle($('#stgDt')).display};`);
        check(r.label===label && !!r.symbol && r.commit===(known?"abcdef0":undefined) &&
          r.age===(known?"Time unknown":undefined) && r.actions===(known?"View run,Copy":"Copy") &&
          r.dark===(mode==="dark") && r.fits && r.contrast>=4.5 && r.date==="none",
        `CI ${mode}/${width}: ${label}, fits with contrast ≥ 4.5`, JSON.stringify(r));
      }
    }
  }
  await show(ciCard("failure","Failed","bad"), w => 0);
  await ev("$('#stgX').focus(); return 1");
  for (const type of ["keyDown","keyUp"]) await send("Input.dispatchKeyEvent", {type,key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  const focus = await ev("return [document.activeElement.textContent,getComputedStyle(document.activeElement).outlineStyle]");
  check(focus[0]==="View run" && focus[1]==="solid", "CI: keyboard focus reaches View run with a visible outline", JSON.stringify(focus));
  const restore = await ev(`stageTick(); stageHide(true); stageRestore(); $('#stgDt').textContent=pressDate();
    return [$('.ci-commit').textContent,$('.ci-age').textContent,getComputedStyle($('#stgDt')).display];`);
  check(restore.join() === "abcdef0,Time unknown,none", "CI: tick and restore preserve commit and unknown age", JSON.stringify(restore));
  await ev("stg.items[0].at=Math.floor(Date.now()/1000)-120; stageTick(); return 1");
  check(await ev("return $('.ci-age').textContent==='2 min ago' && $('.ci-commit').textContent==='abcdef0'"), "CI: tick updates age only");
  await show(ciCard("unavailable","CI status unavailable","neutral"), w => 0);
  check(await ev("return !$('#stg .ci-commit') && !$('#stg .ci-open')"), "CI: unavailable clears the commit and run action");
  await show(FIX.headlines, w => 0);
  check(await ev("return $('#stg').classList.contains('press') && !$('#stg').classList.contains('ci-card') && getComputedStyle($('#stgDt')).display!=='none'"),
    "CI: news restores its headline style and date");
  await ev("applyThemeVars(null); return 1");
}

// markup in a field is text
{ await show({ ...FIX.facts, title: "<b>x</b>", points: ["<b>y</b>", "<img src=x onerror=window.__pwn=1>"], source: "<i>s</i>" }, w => 0);
  const r = await ev(`const f=document.getElementById('stg'); return [f.querySelectorAll('b,i,img').length, document.getElementById('stgT').textContent, f.textContent.includes('<b>y</b>'), !!window.__pwn]`);
  check(r[0] === 0 && r[1] === "<b>x</b>" && r[2] && !r[3], "markup shows as text", JSON.stringify(r));
  await show({ ...FIX["commands (mechanic)"], items: [{ label: "<b>l</b>", cmd: "echo '<b>c</b>'", token: "t1" }] }, w => 0);
  const c = await ev(`const f=document.getElementById('stg'); return [f.querySelectorAll('b').length, f.querySelector('code').textContent]`);
  check(c[0] === 0 && c[1] === "echo '<b>c</b>'", "command markup shows as text", JSON.stringify(c)); }

// the map: fixed footnote, two buttons, the destination as text, a hat; the trail is drawn by dashoffset only under motion
{ await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  await show({ ...FIX.place, dest: "<b>Oslo</b>" }, w => 0);
  const m = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('map'), f.querySelectorAll('b').length, f.querySelector('.dst').textContent, document.getElementById('stgFn').textContent, [...f.querySelectorAll('.sb')].map(b=>b.textContent), document.getElementById('stgT').textContent, document.getElementById('hat').classList.contains('on'), getComputedStyle(f.querySelector('.tm')).animationName, getComputedStyle(f).fontFamily.length>0]`);
  check(m[0] && m[1] === 0 && m[2] === "<b>Oslo</b>" && /^A sketch, not the route/.test(m[3]) && m[4].join() === "Open in Google Maps,Copy address" && m[5] === "Trip preview" && m[6] && m[7] === "stgTrail", "map set", JSON.stringify(m));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await sleep(200);
  await show(FIX.place, w => 0);
  const r2 = await ev(`return getComputedStyle(document.querySelector('#stg .tm')).animationName`);
  check(r2 === "none", "map: trail still under reduced motion", r2);
  await send("Emulation.setEmulatedMedia", { features: [] }); }

// the cinema: numbered posters with Play, the search in the footer as text, popcorn; or the failure with a browser search
{ await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  await show(FIX.video, w => 0);
  const c = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('cinema'), f.querySelectorAll('b').length, document.getElementById('stgFn').textContent, [...f.querySelectorAll('.sb')].map(b=>b.textContent).join(), f.querySelectorAll('.pw').length, document.getElementById('pop').classList.contains('on'), getComputedStyle(f,'::before').animationName, getComputedStyle(f.querySelector('.pw'),'::before').content]`);
  check(c[0] && c[1] === 0 && c[2] === "Searched YouTube for: <b>cats</b>" && c[3] === "Play,Play,Play" && c[4] === 3 && c[5] && c[6] === "stgCurL" && c[7].includes("▶"), "cinema set", JSON.stringify(c));
  await show(FIX["video (failed)"], w => 0);
  check(await ev("return document.getElementById('stg').classList.contains('bare') && document.getElementById('stg').getBoundingClientRect().height < 250"), "cinema: empty state shrinks to its content");
  const e = await ev(`return [document.getElementById('stg').textContent.includes("Couldn't search right now"), [...document.querySelectorAll('#stg .sb')].map(b=>b.textContent).join()]`);
  check(e[0] && e[1] === "Search in browser", "cinema: failure offers a browser search", JSON.stringify(e));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await sleep(200);
  await show(FIX.video, w => 0);
  const r3 = await ev(`return getComputedStyle(document.getElementById('stg'),'::before').animationName`);
  check(r3 === "none", "cinema: curtains still under reduced motion", r3);
  await send("Emulation.setEmulatedMedia", { features: [] }); }

// the sky: day and night by SIT.day, the source and time as text, no buttons; the desk: a flip page, Join only with a link, markup as text
{ await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  await ev("SIT.day=true; return 1"); await show({ ...FIX.weather, source: "<b>x</b>" }, w => 0);
  const d = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('sky'), f.classList.contains('night'), f.querySelectorAll('b').length, document.getElementById('stgFn').textContent, f.querySelectorAll('.sb').length, f.querySelector('.tmp').textContent, f.textContent.includes('Wind 14 km/h SW')]`);
  check(d[0] && !d[1] && d[2] === 0 && d[3] === "<b>x</b> \u00b7 as of 14:32" && d[4] === 0 && d[5] === "4\u00b0C" && d[6], "sky set (day)", JSON.stringify(d));
  await ev("SIT.day=false; return 1"); await show(FIX.weather, w => 0);
  const n = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('night'), getComputedStyle(f).backgroundImage.includes('radial-gradient'), document.getElementById('stgFn').textContent]`);
  check(n[0] && n[1] && n[2] === "Open-Meteo \u00b7 as of 14:32", "sky set (night)", JSON.stringify(n));
  await ev("SIT.day=true; return 1");
  await show(FIX["weather (empty)"], w => 0);
  check(await ev("return document.getElementById('stg').textContent.includes('No weather reading yet')"), "sky: no reading says so");
  await show({ ...FIX["weather (empty)"], off: true }, w => 0);
  check(await ev("return document.getElementById('stg').textContent.includes('Weather is off')"), "sky: weather off says so");
  await show({ ...FIX.weather, sky: null }, w => 0);
  check(await ev("return ![...document.querySelectorAll('#stg svg circle')].some(c=>c.getAttribute('fill')==='#ffd23f')"), "sky: unknown sky draws no sun");
  await show({ ...FIX.weather, sky: "clear" }, w => 0);
  check(await ev("return [...document.querySelectorAll('#stg svg circle')].some(c=>c.getAttribute('fill')==='#ffd23f')"), "sky: clear draws a sun");
  await show({ ...FIX["calendar (empty)"], unread: true, at: null }, w => 0);
  check(await ev("return document.getElementById('stg').textContent.includes('couldn\\u2019t be read')"), "desk: calendar unread says so");
  check(await ev("const t=stageText({kind:'status',sessions:[],sys_on:true,failed:['a.service'],failed_n:3}), u=stageText({kind:'status',sessions:[],sys_on:false,failed:[]}); return t.includes('Failed services: a.service +2 more') && u.includes('Services not checked')"), "desk: status text has services");
  await show({ ...FIX.calendar, events: [{ when: "10:40", title: "<b>Stand-up</b>", join: "j1" }, { when: "Wed 11:00", title: "A" }, { when: "Wed 12:00", title: "B", join: "j3" }] }, w => 0);
  const c = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('desk'), f.querySelectorAll('b').length, f.querySelector('.pg .lb').textContent, [...f.querySelectorAll('.sb')].map(b=>b.textContent).join(), f.querySelectorAll('.tk').length, getComputedStyle(f.querySelector('.pg')).animationName]`);
  check(c[0] && c[1] === 0 && c[2] === "<b>Stand-up</b>" && c[3] === "Join,Join,Open calendar" && c[4] === 2 && c[5] === "stgFlip", "desk: calendar", JSON.stringify(c));
  await show(FIX["calendar (off)"], w => 0);
  check(await ev("return document.getElementById('stg').textContent.includes('Calendar is off') && [...document.querySelectorAll('#stg .sb')].map(b=>b.textContent).join()==='Open calendar'"), "desk: calendar off says so");
  await show(FIX.status, w => 0);
  const t = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('desk'), f.querySelectorAll('.it').length, [...f.querySelectorAll('.sb')].map(b=>b.textContent).filter((x,i,a)=>a.indexOf(x)===i).join(), f.querySelector('.src.bad').textContent]`);
  check(t[0] && t[1] === 5 && t[2] === "Open session,Open terminal" && /\+2 more$/.test(t[3]), "desk: status", JSON.stringify(t));
  await show(FIX["status (empty)"], w => 0);
  check(await ev("const x=document.getElementById('stg').textContent; return x.includes('No herdr sessions running') && x.includes('Services not checked')"), "desk: empty status");
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await sleep(200);
  await show(FIX.calendar, w => 0);
  check(await ev("return getComputedStyle(document.querySelector('#stg .pg')).animationName") === "none", "desk: flip still under reduced motion");
  await send("Emulation.setEmulatedMedia", { features: [] }); }

// the day desk: a date tab that flips once, a Next card with Join, three rows that open a detail view in the same frame
{ await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  const D = FIX["day (full)"];
  await show({ ...D, wd: "<b>Wed</b>", next: { ...D.next, title: "<b>Stand-up</b>" }, rows: D.rows.map((r, i) => i ? r : { ...r, items: r.items.map(x => ({ ...x, title: "<i>t</i>" })) }) }, w => 0);
  const d = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('desk'), f.querySelectorAll('b,i').length, f.querySelector('.pgd').textContent, f.querySelector('.nxl').textContent, [...f.querySelectorAll('.nxa .sb')].map(b=>b.textContent).join(), f.querySelectorAll('.rw').length, [...f.querySelectorAll('.rwc')].map(x=>x.textContent).join(), getComputedStyle(f.querySelector('.pg')).animationName, document.getElementById('stgT').textContent, document.getElementById('wtc').classList.contains('on'), f.querySelectorAll('.rw')[0].querySelectorAll('.rwl').length]`);
  check(d[0] && d[1] === 0 && d[2] === "<b>Wed</b>" && d[3] === "<b>Stand-up</b>" && d[4] === "Join,Open" && d[5] === 3 && d[6] === "12,9,11" && d[7] === "stgFlip" && d[8] === "Your day" && d[9] && d[10] === 2, "day desk: layout and markup as text", JSON.stringify(d));
  await show({ ...D, rows: D.rows.map(r => ({ ...r, items: r.items.slice(0, 2).map(x => ({ ...x, title: "Short title" })) })), next: { ...D.next, title: "Stand-up" } }, w => 0);
  const nf = await ev("const b=document.querySelector('#stg .bd'); return [b.scrollHeight, b.clientHeight]");
  check(nf[0] <= nf[1], "day desk: a normal day shows all three rows without scrolling", JSON.stringify(nf));
  await show({ ...D, wd: "<b>Wed</b>", next: { ...D.next, title: "<b>Stand-up</b>" }, rows: D.rows.map((r, i) => i ? r : { ...r, items: r.items.map(x => ({ ...x, title: "<i>t</i>" })) }) }, w => 0);
  await ev("document.querySelectorAll('#stg .rw')[1].click(); return 1"); await sleep(80);
  const v = await ev(`const f=document.getElementById('stg'), r=f.getBoundingClientRect(); return [f.querySelectorAll('.tk').length, [...f.querySelectorAll('.sb')].map(b=>b.textContent).filter((x,i,a)=>a.indexOf(x)===i).join(), f.querySelectorAll('.tt.od').length, f.textContent.includes('+ 1 more'), r.height, f.querySelectorAll('.pg').length, f.querySelector('.bd').scrollHeight>=f.querySelector('.bd').clientHeight]`);
  check(v[0] === 8 && v[1] === "Open,\u2190 Day" && v[2] === 2 && v[3] && v[4] <= 440 && v[5] === 0, "day desk: detail view", JSON.stringify(v));
  await ev("[...document.querySelectorAll('#stg .sb')].find(b=>b.textContent.includes('Day')).click(); return 1"); await sleep(80);
  check(await ev("const f=document.getElementById('stg'); return f.querySelectorAll('.rw').length===3 && getComputedStyle(f.querySelector('.pg')).animationName==='none'"), "day desk: back to the day, no second flip");
  await show(FIX["day (stale and off)"], w => 0);
  const o = await ev(`const f=document.getElementById('stg'); return [[...f.querySelectorAll('.rwm')].map(x=>x.textContent).join('|'), [...f.querySelectorAll('.nxa .sb')].length, f.querySelectorAll('.rwc')[2].textContent]`);
  check(o[0] === "couldn\u2019t refresh \u00b7 09:30|couldn\u2019t refresh \u00b7 09:55|not set up" && o[1] === 0 && o[2] === "", "day desk: stale and off rows say so", JSON.stringify(o));
  await show(FIX["day (empty)"], w => 0);
  check(await ev("const x=document.getElementById('stg').textContent; return x.includes('Nothing else timed today') && x.includes('Nothing')"), "day desk: empty day");
  check(await ev("return ['phone_call_gateway','phone_call_pick','phone_call_confirm'].every(k=>stageText({kind:k,title:'Call',rows:[{name:'Anna Test',masked:'…1234'}],name:'Anna Test',number:'+4700000000'})==='')"), "phone call cards: never in the text fallback");
  check(await ev("const t=stageText(" + JSON.stringify(FIX["day (stale and off)"]) + "); return t.includes('GitHub: not set up') && t.includes('Next: 10:40 Stand-up') && t.includes('Release day')"), "day desk: text fallback");
  check(await ev("const t=stageText({kind:'day',wd:'Wed',md:'4 Nov',next:{when:'now',title:'Stand-up',in:'now'},rows:[]}); return t.includes('Next: now Stand-up') && !t.includes('now)')"), "day desk: an event under way says now once");
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await sleep(200);
  await show(D, w => 0);
  check(await ev("return getComputedStyle(document.querySelector('#stg .pg')).animationName") === "none", "day desk: flip still under reduced motion");
  await send("Emulation.setEmulatedMedia", { features: [] }); }

// trust notes and Run
{ for (const [k, run, note] of [["commands (guide)", false, /Guide doesn't run commands/], ["commands (mechanic)", true, /Mechanic/], ["commands (yolo)", true, /YOLO/]]) {
    await show(FIX[k], w => 0);
    const r = await ev(`return [[...document.querySelectorAll('#stg .sb')].find(b=>b.textContent==='Run').disabled, document.getElementById('stgFn').textContent]`);
    check(r[0] === !run && note.test(r[1]), `Run and its note: ${k}`, JSON.stringify(r)); } }

// a refused command shows its message on the running item (with the token, and without it)
{ await show(FIX["commands (mechanic)"], w => 0);
  const r = await ev(`stageStatus({token:'t2',state:'running'}); stageStatus({token:'t2',state:'other'}); const a=document.querySelectorAll('#stg .st')[1].textContent;
    stageStatus({token:'t1',state:'running'}); stageStatus({state:'other'}); return [a, document.querySelectorAll('#stg .st')[0].textContent, document.querySelectorAll('#stg .st')[1].textContent]`);
  const m = "Nixi tried to run something else — stopped.";
  check(r[0] === m && r[1] === m && r[2] === m, "'other' shows on the running item", JSON.stringify(r)); }

// ← only when there is an earlier stage to go back to
{ await show(FIX["commands (mechanic)"], w => 0);
  const a = await ev("return document.getElementById('stgBack').hidden");
  await show({ ...FIX["commands (mechanic)"], has_prev: true }, w => 0);
  const b = await ev("return document.getElementById('stgBack').hidden");
  check(a === true && b === false, "back button only with has_prev", JSON.stringify([a, b])); }

// a stage the page can't show now (fullscreen) is not lost: it becomes caption text
{ await ev("stageClose(); await new Promise(r=>setTimeout(r,320)); SIT.fullscreen=true; himSet(''); return 1");
  for (const [k, want] of [["commands (mechanic)", ["1. Install it: nix profile install nixpkgs#firefox", "2. Or just try it: nix run nixpkgs#firefox"]], ["facts", ["Tides", "Two highs a day", "Source: NOAA"]]]) {
    await ev(`himSet(''); onEvent(${JSON.stringify(FIX[k])}); await new Promise(r=>setTimeout(r,500)); return 1`);
    const r = await ev("return [stgState, document.getElementById('stg').classList.contains('on'), document.getElementById('him').textContent.replace(/\\s+/g,' ')]");
    check(r[0] === "closed" && !r[1] && want.every(w => r[2].includes(w)), `declined stage becomes a caption: ${k}`, JSON.stringify(r)); }
  await ev("SIT.fullscreen=false; himSet(''); return 1"); }

// what the page tells the server about visibility, inertness, and the window's keys
await ev("window.__acts=[]; const of=window.fetch; window.fetch=(u,o)=>{ if(String(u).includes('/api/stage/act')) __acts.push(JSON.parse(o.body).act); return of(u,o); }; return 1");
const acts = () => ev("return __acts.slice()");
{ await ev("stageClose(); await new Promise(r=>setTimeout(r,320)); __acts.length=0; return 1");
  await show(FIX["commands (mechanic)"], w => 0);
  check((await acts()).includes("shown"), "a drawn stage reports shown", JSON.stringify(await acts()));
  const i0 = await ev("return [document.getElementById('stg').inert, document.getElementById('stgTab').inert]");
  check(i0[0] === false && i0[1] === true, "open: frame live, tab inert", JSON.stringify(i0));
  // Enter and Space on a focused stage button don't reach the window's shortcuts (ask box, recording)
  const k = await ev(`const b=document.querySelector('#stg .sb'); b.focus(); let ran=0; b.addEventListener('click',()=>ran++);
    for(const key of ['Enter',' ']) b.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}));
    await new Promise(r=>setTimeout(r,200)); return [ask.classList.contains('on'), !!rec]`);
  check(k[0] === false && k[1] === false, "Enter/Space in a stage button don't trigger window shortcuts", JSON.stringify(k));
  // Settings open (body.calm) hides the frame: say so, and say shown again when it is back
  await ev("__acts.length=0; setEl.classList.add('on'); await new Promise(r=>setTimeout(r,1000)); return 1");
  const a1 = await acts();
  await ev("setEl.classList.remove('on'); await new Promise(r=>setTimeout(r,1000)); return 1");
  const a2 = await acts();
  check(a1.at(-1) === "hidden" && a2.at(-1) === "shown", "calm reports hidden, then shown", JSON.stringify([a1, a2]));
  // a stage that arrives while calm is a caption, not a frame, and the old frame is put away locally (no close sent)
  await ev("__acts.length=0; himSet(''); setEl.classList.add('on'); await new Promise(r=>setTimeout(r,500)); return 1");
  await ev(`onEvent(${JSON.stringify(FIX["facts"])}); await new Promise(r=>setTimeout(r,500)); return 1`);
  const d = await ev("return [stgState, stgTimer, document.getElementById('stg').inert, document.getElementById('him').textContent.replace(/\\s+/g,' ').includes('Two highs a day')]");
  const a3 = await acts();
  await ev("setEl.classList.remove('on'); await new Promise(r=>setTimeout(r,800)); return 1");
  check(d[0] === "closed" && d[1] === null && d[2] === true && d[3] && !a3.includes("close") && !a3.includes("shown"), "declined replacement: old frame gone locally, no close, no shown", JSON.stringify([d, a3]));
  // shrunk to the tab: the frame is inert and the tab is live; restoring flips it back
  await show(FIX["commands (mechanic)"], w => 0);
  const t1 = await ev("document.getElementById('stgT').textContent='Missed call from Somebody Long'; stageHide(true); await new Promise(r=>setTimeout(r,300)); const b=document.getElementById('stgTab'); return [document.getElementById('stg').inert, b.inert, b.offsetWidth, stageWant[0]]");
  check(350 + t1[2] <= 340 + Math.floor(t1[3] / 2), "tab fits in half its size request (the window splits it evenly, so it was clipped at 300)", JSON.stringify(t1));
  check(t1[2] >= 140, "tab keeps its width when the window has no room beside the face (a one-letter column, #114 follow-up)", JSON.stringify(t1));
  await ev("stageRestore(); await new Promise(r=>setTimeout(r,400)); return 1");
  const t2 = await ev("return [document.getElementById('stg').inert, document.getElementById('stgTab').inert]");
  check(t1[0] === true && t1[1] === false && t2[0] === false && t2[1] === true, "tab state is inert-correct both ways", JSON.stringify([t1, t2])); }

// motion: the flourish runs normally, and not at all under reduced motion
{ await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  await show(FIX["commands (mechanic)"], w => 0);
  const on = await ev(`return [document.getElementById('stg').classList.contains('go'), getComputedStyle(document.querySelector('#stg .ul path')).animationName, getComputedStyle(document.getElementById('chalk')).display]`);
  check(on[0] && on[1] === "stgUl" && on[2] !== "none", "flourish runs by default", JSON.stringify(on));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await sleep(200);
  await show(FIX["commands (mechanic)"], w => 0);
  const off = await ev(`return [document.getElementById('stg').classList.contains('go'), getComputedStyle(document.querySelector('#stg .ul path')).animationName, getComputedStyle(document.getElementById('chalk')).display, document.querySelectorAll('#stg .it.pt').length, getComputedStyle(document.getElementById('stg')).transform]`);
  check(!off[0] && off[1] === "none" && off[2] === "none" && off[3] === 0 && (off[4] === "none" || off[4] === "matrix(1, 0, 0, 1, 0, 0)"), "reduced motion: a fade only", JSON.stringify(off));
  await send("Emulation.setEmulatedMedia", { features: [] }); }

// Location (#152): the map card's unset and "From" states, and the settings section
{ await show({ ...FIX.place, dest: "@home", unset: "home", open: undefined, copy: undefined }, w => 0);
  const u = await ev(`const f=document.getElementById('stg'); return [f.querySelector('.dst').textContent, [...f.querySelectorAll('.sb')].map(b=>b.textContent).join(), f.classList.contains('map')]`);
  check(u[0] === "Set Home in Nixi\u2019s settings" && u[1] === "Settings" && u[2], "map: unset Home asks for settings, no Maps button", JSON.stringify(u));
  await ev(`[...document.querySelectorAll('#stg .sb')].find(b=>b.textContent==='Settings').click(); return 1`); await sleep(400);
  const o = await ev(`return [setEl.classList.contains('on'), document.querySelector('#set .tab[data-tab=voice]').classList.contains('on'), !!document.getElementById('locRow')]`);
  check(o[0] && o[1] && o[2], "map: Settings opens the Location section", JSON.stringify(o));
  await ev(`settings(false); return 1`); await sleep(300);
  await show({ ...FIX.place, dest: "Oslo", from: "<b>Lisbon</b>" }, w => 0);
  const fr = await ev(`const f=document.getElementById('stg'); return [document.getElementById('stgFn').textContent, f.querySelectorAll('b').length, [...f.querySelectorAll('.sb')].map(b=>b.textContent).join()]`);
  check(fr[0] === "From <b>Lisbon</b> \u00b7 a sketch, not the route" && fr[1] === 0 && fr[2] === "Open in Google Maps,Copy address", "map: footnote names where from, as text", JSON.stringify(fr));
  await ev(`settings(true,'voice'); await locLoad(); return 1`);
  const l = await ev(`const w=document.getElementById('locWifi'); return [document.getElementById('locNow').textContent, [...document.querySelectorAll('#locChips button')].map(b=>b.textContent).join(), (w.style.display==='none')===!(loc.wifi&&loc.wifi.device), document.getElementById('locHome').placeholder]`);
  check(/^Now: /.test(l[0]) && l[1] === "Home,Work,Auto" && l[2], "settings: Location section draws, Wi-Fi block follows the device", JSON.stringify(l));
  await ev(`await locAct({act:'set',place:'home',name:'<b>x</b>'}); return 1`);
  const w = await ev(`return [document.getElementById('locErr').textContent, document.getElementById('locHome').value, document.querySelectorAll('#locRow b').length]`);
  check(w[0] === "needs nixarchy-location (update nixarchy)" && w[2] === 0, "settings: a write without the command says what to update", JSON.stringify(w));
  // suggestions: an answer to an old question is dropped, and picking puts the name in the field
  const sg = await ev(`const mk=(n)=>({name:n,admin:'',country:'',latitude:1,longitude:2}); const i=document.getElementById('locHome');
    locSug.home=[mk('Oxford'),mk('Oslo')]; locIdx.home=-1; locSugShow('home');
    const g0=locGen.home; locAsk('home','ox'); const stale=g0!==locGen.home;
    locDrop('home'); const dropped=locGen.home>g0+1 && document.getElementById('locHomeSug').children.length===0;
    locSug.home=[mk('Oxford'),mk('Oslo')]; locSugShow('home'); locPick('home',1);
    return [stale, dropped, i.value, document.getElementById('locHomeSug').children.length]`);
  check(sg[0] && sg[1] && sg[2] === "Oslo" && sg[3] === 0, "settings: stale suggestions are ignored, a pick fills the field", JSON.stringify(sg));
  await ev(`settings(false); return 1`); }

// the system board (#166): the term set, the in-place update and the refresh loop
{ const G = FIX.gauges, upd = (cpu, extra = {}) => ({ ...G, t: "stage_update", hosts: [{ ...G.hosts[0], meters: [{ label: "CPU", pct: cpu, text: "4 cores" }, ...G.hosts[0].meters.slice(1)], ...extra }] });
  const motion = v => send("Emulation.setEmulatedMedia", { features: v ? [{ name: "prefers-reduced-motion", value: v }] : [] });
  await ev("window.__ref=[]; window.__ans={ok:true}; window.__delay=0; const of2=window.fetch; window.fetch=(u,o)=>{ if(String(u).includes('/api/stage/act')&&o&&o.body&&JSON.parse(o.body).act==='refresh'){ __ref.push(JSON.parse(o.body).token); return new Promise(r=>setTimeout(()=>r(new Response(JSON.stringify(__ans))),__delay)); } return of2(u,o); }; GAUGE_MS=600000; return 1");
  const refs = () => ev("return __ref.length"), fast = ms => ev(`clearInterval(gaugeRef.t); gaugeRef.t=setInterval(gaugeLoop,${ms}); __ref.length=0; return 1`);
  await motion("no-preference");
  await show(G, w => 0);
  const r = await ev(`const f=document.getElementById('stg'), w=f.querySelector('.tmw'); return [f.classList.contains('term'), f.getBoundingClientRect().width, f.querySelectorAll('.tmh').length, f.querySelector('.tmn').textContent, w.getAttribute('aria-label'), w.getAttribute('role'), [...f.querySelectorAll('.tmv')].map(x=>x.textContent).join(), f.querySelector('.tms').getAttribute('aria-hidden'), f.querySelector('.tmli.bad .tmit').textContent, document.getElementById('stgFn').textContent, [...f.querySelectorAll('.sb')].map(b=>b.textContent).join(), getComputedStyle(f).fontFamily.includes('JetBrains')||getComputedStyle(f).fontFamily.includes('monospace'), getComputedStyle(w).animationName, getComputedStyle(f.querySelector('.tmh')).animationName, getComputedStyle(f.querySelector('.tmbar i')).animationName]`);
  check(r[0] && r[1] === 340 && r[2] === 1 && r[3] === "┤ p620 ├" && r[4] === "CPU 18 percent" && r[5] === "group" && r[6] === "18%,—,—" && r[7] === "true" && r[8] === "x.service" && r[9] === "Source: p620" && r[10] === "Copy" && r[11] && r[12] === "stgRow" && r[13] === "stgPow" && r[14] === "stgBar", "term: a gauges stage renders", JSON.stringify(r));
  check(await ev(`const t=stageText(${JSON.stringify(G)}); return t.includes('System status') && t.includes('CPU: 18% · 4 cores') && t.includes('MEM: n/a')`), "term: text fallback has a line per meter");
  check(await ev(`const t=stageText(${JSON.stringify(G)}); return t.includes('Failed: x.service')`), "term: text fallback keeps the failed-unit list");
  // in place: the same nodes, new numbers, no entrance, focus and timers untouched
  await ev("document.querySelector('#stg .sb').focus(); window.__row=document.querySelector('#stg .tmw'); window.__t0=[stgUse,stgQuiet,stgTimer,document.getElementById('stg').className]; return 1");
  await ev(`onEvent(${JSON.stringify(upd(77, { badges: [{ k: "gen", v: "413" }] }))}); return 1`);
  const u = await ev(`const f=document.getElementById('stg'); return [document.querySelector('#stg .tmw')===__row, __row.querySelector('.tmv').textContent, __row.getAttribute('aria-label'), __row.querySelector('.tms').textContent.length, f.querySelector('.tmg').textContent, document.activeElement===document.querySelector('#stg .sb'), stgUse===__t0[0]&&stgQuiet===__t0[1]&&stgTimer===__t0[2], f.className===__t0[3], f.getAnimations({subtree:true}).filter(a=>a.playState==='running').length, f.querySelectorAll('.tmh').length]`);
  check(u[0] && u[1] === "77%" && u[2] === "CPU 77 percent" && u[3] === 2 && u[4] === "gen 413" && u[5] && u[6] && u[7] && u[8] === 0 && u[9] === 1, "term: stage_update changes values in place", JSON.stringify(u));
  const extra = { ...G, t: 'stage_update', hosts: [{ ...G.hosts[0], meters: [...G.hosts[0].meters, { label: 'DISK', pct: 42 }] }, { name: 'razer', meters: [{ label: 'CPU', pct: 9 }] }] };
  await ev(`onEvent(${JSON.stringify(extra)}); return 1`);
  const added = await ev("const f=document.getElementById('stg'); return [f.querySelectorAll('.tmh').length, f.querySelector('[data-label=DISK] .tmv')?.textContent, f.classList.contains('go'), f.querySelectorAll('.sb').length, gaugeHist['p620\\0CPU'].length, stgTimer===__t0[2]]");
  check(added[0] === 2 && added[1] === '42%' && !added[2] && added[3] === 1 && added[4] === 3 && added[5], "term: new meter and host rebuild without entrance or duplicate Copy", JSON.stringify(added));
  await ev(`onEvent(${JSON.stringify({ ...extra, hosts: [extra.hosts[0]] })}); return 1`);
  check(await ev("return document.querySelectorAll('#stg .tmh').length===1 && !document.getElementById('stg').classList.contains('go') && document.querySelectorAll('#stg .sb').length===1"), "term: a removed host disappears without entrance");
  await ev(`onEvent({...${JSON.stringify(upd(5))}, refresh: "other"}); return 1`);
  check(await ev("return __row.querySelector('.tmv').textContent") === "77%", "term: an update for another board is ignored");
  await ev(`stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(${JSON.stringify(upd(5))}); return 1`);
  check(await ev("return __row.querySelector('.tmv').textContent") === "77%", "term: an update with no board open is ignored");
  await show(FIX.facts, w => 0);
  await ev(`onEvent(${JSON.stringify(upd(5))}); return 1`);
  check(await ev("return [document.getElementById('stgT').textContent, document.querySelectorAll('#stg .tmh').length]").then(x => x.join()) === "Tides,0", "term: an update over another kind of board changes nothing");
  // the refresh loop
  await ev("__ans={ok:true,skipped:true}; return 1");
  await show(G, w => 0); await fast(40); await sleep(1800);
  check(await refs() === 24 && await ev("return [gaugeRef===null, stgState]").then(x => x.join()) === "true,open", "loop: stops after 24 (a skipped answer carries on)", String(await refs()));
  await ev("__ans={ok:true}; return 1");
  await show(G, w => 0); await fast(60); await sleep(250);
  const c0 = await ev("stageClose(); return __ref.length"); await sleep(300);
  check(c0 > 0 && await refs() === c0 && await ev("return gaugeRef===null"), "loop: stops on close", String(c0));
  await show(G, w => 0); await fast(200); await sleep(300);
  await ev("stgUse=performance.now()-100000; return 1"); await sleep(1200);
  check(await ev("return stgState") === "open", "loop: a refreshing board holds for 2 min, not 30 s");
  await ev("stgUse=performance.now()-130000; return 1"); await sleep(1300);
  const c1 = await refs(); await sleep(500);
  check(await ev("return [stgState, gaugeRef===null]").then(x => x.join()) === "tab,true" && await refs() === c1, "loop: stops on collapse after 2 min", String(c1));
  await show(G, w => 0); await fast(60); await sleep(250);
  await ev("Object.defineProperty(document,'hidden',{get:()=>true,configurable:true}); return 1"); await sleep(150);
  const h0 = await refs(); await sleep(400); const h1 = await refs();
  await ev("delete document.hidden; return 1"); await sleep(300);
  check(h0 > 0 && h1 === h0 && await refs() > h1, "loop: none while document.hidden, back when shown", JSON.stringify([h0, h1, await refs()]));
  await show(G, w => 0); await fast(60); await sleep(250);
  await ev("setEl.classList.add('on'); return 1"); await sleep(1200);      // Settings open: the page reports hidden, stgPosted goes false
  const p0 = await refs(), pf = await ev("return stgPosted"); await sleep(400);
  const p1 = await refs(); await ev("setEl.classList.remove('on'); return 1"); await sleep(1200);
  check(p0 > 0 && pf === false && p1 === p0 && await refs() > p1, "loop: none while stgPosted is false, back after", JSON.stringify([p0, pf, p1, await refs()]));
  await show(G, w => 0);
  await ev("clearInterval(gaugeRef.t); __ans={ok:false,error:'locked'}; gaugeLoop(); return 1"); await sleep(40);
  check(await ev("return gaugeRef!==null && gaugeRef.failed===1"), "loop: one failed answer keeps refreshing");
  await ev("__ans={ok:true}; gaugeLoop(); return 1"); await sleep(40);
  check(await ev("return gaugeRef!==null && gaugeRef.failed===0"), "loop: a successful answer resets failures");
  await ev("__ans={ok:false,error:'locked'}; gaugeLoop(); return 1"); await sleep(40);
  check(await ev("return gaugeRef!==null && gaugeRef.failed===1"), "loop: first failure after success keeps refreshing");
  await ev("gaugeLoop(); return 1"); await sleep(40);
  check(await ev("return gaugeRef===null"), "loop: stops after two consecutive failed answers");
  check(await ev(`const g={...${JSON.stringify(G)}}; delete g.refresh; return 1`) && (await show({ ...G, refresh: undefined }, w => 0), await ev("return gaugeRef===null")), "loop: nothing without a refresh token");
  // an answer that arrives after close changes nothing (not even a newer board's loop)
  await ev("__ans={ok:false}; __delay=300; return 1");
  await show(G, w => 0); await fast(60); await sleep(120);
  await ev("stageClose(); return 1"); await show(G, w => 0); await sleep(500);
  check(await ev("return [gaugeRef!==null, stgState]").then(x => x.join()) === "true,open", "loop: a late answer after close leaves the new board alone");
  await ev("__delay=0; __ans={ok:true}; stageClose(); return 1"); await sleep(320);
  // reduced motion: no animation at all
  await motion("reduce"); await sleep(200);
  await show(G, w => 0);
  const m = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('go'), getComputedStyle(f.querySelector('.tmw')).animationName, getComputedStyle(f.querySelector('.tmh')).animationName, getComputedStyle(f.querySelector('.tmbar i')).animationName]`);
  check(!m[0] && m[1] === "none" && m[2] === "none" && m[3] === "none", "term: reduced motion has no animation", JSON.stringify(m));
  await motion(null);
  // colours: the fallbacks when the theme is off, the theme's when on
  await ev("applyThemeVars(null); return 1"); await show(G, w => 0);
  const col = () => ev(`const f=document.getElementById('stg'); return [getComputedStyle(f.querySelector('.tmli.bad .tmit')).color, getComputedStyle(f.querySelector('.tmn')).color, getComputedStyle(f).color, getComputedStyle(f).backgroundColor]`);
  const c2 = await col();
  check(c2[0] === "rgb(224, 108, 117)" && c2[1] === "rgb(97, 175, 239)" && c2[2] === "rgb(215, 218, 224)" && /0\.96|0\.9\d/.test(c2[3]), "term: fallback colours with the theme off", JSON.stringify(c2));
  await ev("applyThemeVars({background:'#101010',foreground:'#eeeeee',darker_background:'#000000',accent:'#00ff00',red:'#ff0000',green:'#00ff00',yellow:'#ffff00'}); return 1");
  const c3 = await col();
  check(c3[0] === "rgb(255, 0, 0)" && c3[1] === "rgb(0, 255, 0)" && c3[2] === "rgb(238, 238, 238)", "term: the theme's colours with it on", JSON.stringify(c3));
  await ev("applyThemeVars({background:'#fff',foreground:'#222',darker_background:'#fff',accent:'#36f',red:'#f66',green:'#6f6',yellow:'#ff6'}); return 1");
  const c4 = await col();
  check(c4[0] === "rgb(224, 108, 117)" && c4[2] === "rgb(215, 218, 224)" && await ev("return document.getElementById('stg').classList.contains('fixed')"), "term: a light theme gets the fixed dark palette", JSON.stringify(c4));
  await ev("applyThemeVars(null); stageClose(); return 1"); await sleep(320);

  // fleet board (#168): compact peer panels, expand, down/stale lines, ask line, Settings toggle, toast, stageText
  const F3 = {
    t: "stage", v: 1, kind: "gauges", title: "System status", source: "p620", live: true, token: "c1", refresh: "r1",
    hosts: [
      { name: "p620", state: "up", badges: [{ k: "rev", v: "a1b2c3d" }], meters: [{ label: "CPU", pct: 18, text: "4 cores" }, { label: "MEM", pct: 40, text: "6 GB" }], lists: [{ title: "Failed", items: ["a.service"], tone: "bad" }] },
      { name: "p510", state: "up", badges: [{ k: "rev", v: "a1b2c3d" }], meters: [{ label: "CPU", pct: 12, text: "8 cores" }, { label: "MEM", pct: 25, text: "4 GB" }], lists: [{ title: "Failed (system)", items: ["b.service", "c.service"], tone: "bad" }] },
      { name: "razer", state: "up", badges: [{ k: "rev", v: "≠ f00baa1", tone: "warn" }], meters: [{ label: "CPU", pct: 5, text: "8 cores" }], lists: [{ title: "Failed (system)", items: ["none"], tone: "ok" }] },   // what nix-status sends for a healthy peer: not "1 failed"
    ],
  };
  await show(F3, w => 0);
  const f1 = await ev(`const ps=[...document.querySelectorAll('#stg .tmh')]; return [ps.length, !ps[0].classList.contains('cmp')&&!ps[0].hasAttribute('aria-expanded'), ps[1].classList.contains('cmp')&&ps[1].getAttribute('aria-expanded')==='false'&&ps[1].getAttribute('role')==='button'&&ps[1].tabIndex===0, ps[2].classList.contains('cmp')&&ps[2].getAttribute('aria-expanded')==='false', getComputedStyle(ps[1].querySelector('.tms')).display==='none'&&getComputedStyle(ps[1].querySelector('.tmli')).display==='none', ps[1].querySelector('.tmfc').textContent, ps[2].querySelector('.tmfc').textContent, ps[1].querySelector('.tmw').innerText.includes('12%')]`);
  check(f1[0] === 3 && f1[1] && f1[2] && f1[3] && f1[4] && f1[5] === "2 failed" && f1[6] === "0 failed" && f1[7], "fleet: one full + two compact hosts render", JSON.stringify(f1));

  // Enter on a compact panel expands it and sets aria-expanded; expanding another collapses the first; stays expanded after stage_update
  await ev(`const p1=document.querySelectorAll('#stg .tmh')[1]; p1.focus(); p1.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true})); return 1`);
  const f2 = await ev(`const ps=[...document.querySelectorAll('#stg .tmh')]; return [ps[1].classList.contains('exp'), ps[1].getAttribute('aria-expanded'), getComputedStyle(ps[1].querySelector('.tms')).display!=='none', getComputedStyle(ps[1].querySelector('.tmli')).display!=='none', getComputedStyle(ps[1].querySelector('.tmfc')).display==='none', ps[1].querySelector('.tms').textContent.length>0]`);
  check(f2[0] && f2[1] === "true" && f2[2] && f2[3] && f2[4] && f2[5], "fleet: Enter on a compact panel expands it and sets aria-expanded", JSON.stringify(f2));
  await ev(`onEvent(${JSON.stringify({ ...F3, t: "stage_update", hosts: [F3.hosts[0], { ...F3.hosts[1], meters: [{ label: "CPU", pct: 55, text: "8 cores" }, F3.hosts[1].meters[1]] }, F3.hosts[2]] })}); return 1`);
  const f3 = await ev(`const ps=[...document.querySelectorAll('#stg .tmh')]; return [ps[1].classList.contains('exp'), ps[1].getAttribute('aria-expanded'), ps[1].querySelector('.tmv').textContent, ps[1].querySelector('.tms').textContent.length]`);
  check(f3[0] && f3[1] === "true" && f3[2] === "55%" && f3[3] === 2, "fleet: an expanded panel stays expanded after stage_update", JSON.stringify(f3));
  await ev(`document.querySelectorAll('#stg .tmh')[2].click(); return 1`);
  const f3b = await ev(`const ps=[...document.querySelectorAll('#stg .tmh')]; return [ps[1].getAttribute('aria-expanded'), ps[2].getAttribute('aria-expanded')]`);
  check(f3b[0] === "false" && f3b[1] === "true", "fleet: expanding another peer collapses the first", JSON.stringify(f3b));

  // down and stale hosts render as single lines with no meter rows, and stageText lists all hosts
  const F4 = {
    ...F3,
    hosts: [
      F3.hosts[0],
      { name: "p510", state: "stale", badges: [{ k: "status", v: "asking…" }], meters: [{ label: "CPU", pct: 0 }], lists: [] },
      { name: "razer", state: "down", badges: [{ k: "last", v: "not seen yet" }], meters: [{ label: "CPU", pct: 0 }], lists: [] },
      { name: "t480", state: "down", badges: [{ k: "last", v: "14:20" }], meters: [], lists: [] },
    ],
  };
  await show(F4, w => 0);
  const f4 = await ev(`const ps=[...document.querySelectorAll('#stg .tmh')]; return [ps[1].querySelectorAll('.tmw').length, ps[2].querySelectorAll('.tmw').length, ps[1].innerText.trim(), ps[2].innerText.trim(), ps[3].innerText.trim()]`);
  check(f4[0] === 0 && f4[1] === 0 && f4[2] === "┤ p510 ├ asking…" && f4[3] === "┤ razer ├ unreachable · not seen yet" && f4[4] === "┤ t480 ├ unreachable · last seen 14:20", "fleet: down and stale hosts render as single lines with no meter rows", JSON.stringify(f4));
  const st = await ev(`return stageText(${JSON.stringify(F4)})`);
  check(st.includes("p620 CPU: 18%") && st.includes("p510: asking…") && st.includes("razer: unreachable · not seen yet") && st.includes("t480: unreachable · last seen 14:20") && st.indexOf("p620") < st.indexOf("p510"), "fleet: stageText lists all hosts with down/stale as one line", st);

  // ask line conditions, "Show them" posts peers_on, no ask line once peers_asked, Settings row and toast
  await ev(`window.__setPosts=[]; const of3=window.fetch; window.fetch=(u,o)=>{ if(String(u).includes('/api/settings')&&o&&o.body){ const b=JSON.parse(o.body); __setPosts.push(b); Object.assign(info,b); return Promise.resolve(new Response(JSON.stringify(info))); } return of3(u,o); }; return 1`);
  await ev("info.peers_configured=true; info.peers_on=false; info.peers_asked=false; return 1");
  await show(G, w => 0);
  const a1 = await ev(`const a=document.querySelector('#stg .tmask'); return [!!a, a&&a.textContent, a&&a.querySelectorAll('button').length]`);
  check(a1[0] && a1[1].includes("Your other machines") && a1[1].includes("Show them") && a1[1].includes("Not now") && a1[2] === 2, "fleet: ask line appears when peers_configured && !peers_on && !peers_asked", JSON.stringify(a1));
  await ev(`document.querySelector('#stg .tmask button').click(); return 1`);
  const a2 = await ev(`return [!!document.querySelector('#stg .tmask'), __setPosts.at(-1), info.peers_on, info.peers_asked]`);
  check(!a2[0] && a2[1]?.peers_on === true && a2[1]?.peers_asked === true && a2[2] === true && a2[3] === true, "fleet: 'Show them' posts peers_on and hides the ask line", JSON.stringify(a2));
  await ev("info.peers_on=false; info.peers_asked=true; return 1");
  await show(G, w => 0);
  check(await ev("return !document.querySelector('#stg .tmask')"), "fleet: no ask line once peers_asked");
  await ev("info.peers_configured=false; info.peers_asked=false; renderSettings(); const h0=document.getElementById('peersRow').hidden; info.peers_configured=true; info.peers_on=true; renderSettings(); const h1=document.getElementById('peersRow').hidden, c1=document.getElementById('peersSw').checked; onEvent({t:'toast',text:'Other machines are off'}); window.__h=[h0,h1,c1,document.getElementById('chip').textContent]; return 1");
  const s1 = await ev("return window.__h");
  check(s1[0] === true && s1[1] === false && s1[2] === true && s1[3] === "Other machines are off", "fleet: Settings toggle visibility/binding and toast handler", JSON.stringify(s1));
  await ev("stageClose(); return 1"); await sleep(320); }

// the press set (#167): newsprint look, small-caps source + age, Tab reaches each Open, reduced motion, no external requests
{ const now = Math.floor(Date.now() / 1000), H = { ...FIX.headlines, items: FIX.headlines.items.map((it, i) => ({ ...it, at: [now - 7200, now - 300, null][i] })) };   // (times set here: the fixture is built minutes earlier)
  const motion = v => send("Emulation.setEmulatedMedia", { features: v ? [{ name: "prefers-reduced-motion", value: v }] : [] });
  const key = async k => { await send("Input.dispatchKeyEvent", { type: "keyDown", key: k, code: k, windowsVirtualKeyCode: k === "Tab" ? 9 : 27 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: k, code: k, windowsVirtualKeyCode: k === "Tab" ? 9 : 27 }); };
  await motion("no-preference");
  reqs.length = 0;
  await show(H, w => 0);
  const p = await ev(`const f=document.getElementById('stg'), r=f.querySelector('.prw'); return [f.classList.contains('press'), f.getBoundingClientRect().width, document.getElementById('stgT').textContent, document.getElementById('stgDt').textContent.length>0, getComputedStyle(f.querySelector('header')).borderBottomStyle, f.querySelectorAll('.prw').length, [...f.querySelectorAll('.prm')].map(x=>x.textContent).join('|'), getComputedStyle(f.querySelector('.prt')).fontFamily.includes('Georgia'), getComputedStyle(f.querySelector('.prm')).fontVariantCaps, document.getElementById('stgFn').textContent, getComputedStyle(f).animationName, getComputedStyle(f.querySelector('.bd')).animationName, getComputedStyle(r).animationName, f.querySelectorAll('.prws').length]`);
  check(p[0] && p[1] === 340 && p[2] === "News" && p[3] && p[4] === "double" && p[5] === 3 && p[6] === "Hacker News \u00b7 2 h ago|BBC News \u00b7 5 min ago|The Guardian \u00b7 time unknown" && p[7] && p[8] === "small-caps" && p[9] === "3 feeds \u00b7 1 couldn't be reached" && p[10] === "stgSlip" && p[11] === "stgUnfold" && p[12] === "stgRow" && p[13] === 0, "press: a headlines stage renders with source and age per row", JSON.stringify(p));
  await show({ ...H, clips: [] }, w => 0);
  check(await ev("return document.querySelectorAll('#stg .prws, #stg .prwh').length") === 0, "press: clips:[] (or no clips) renders no Watch heading");
  await show(H, w => 0);
  const cr = await ev(`const f=document.getElementById('stg'), bg=lumOf(getComputedStyle(f).backgroundColor), ratio=c=>{ const l=lumOf(c); return (Math.max(bg,l)+.05)/(Math.min(bg,l)+.05); }; return [ratio(getComputedStyle(f.querySelector('.prt')).color), ratio(getComputedStyle(f.querySelector('.prm')).color), ratio(getComputedStyle(f.querySelector('.sb')).color)]`);
  check(cr.every(x => x >= 4.5), "press: contrast >= 4.5:1", JSON.stringify(cr));
  // Tab reaches each Open button in order, and Open posts /api/stage/act {token, act:"open"}
  await ev("document.getElementById('stgX').focus(); return 1");
  await key("Tab"); const f1 = await ev("return [document.activeElement.tagName, document.activeElement.getAttribute('aria-label')]");
  await key("Tab"); const f2 = await ev("return [document.activeElement.tagName, document.activeElement.getAttribute('aria-label')]");
  await ev("window.__openAct=null; const of3=window.fetch; window.fetch=(u,o)=>{ if(String(u).includes('/api/stage/act')&&o?.body){ const b=JSON.parse(o.body); if(b.act==='open') __openAct=b; } return of3(u,o); }; document.querySelector('#stg .prw .sb').click(); return 1");
  await sleep(60);
  const act = await ev("return __openAct");
  check(f1[0] === "BUTTON" && f1[1] === "Open: Kernel 6.19 released" && f2[0] === "BUTTON" && f2[1] === "Open: Storm crosses the north" && act?.token === "h1" && act?.act === "open", "press: Tab reaches each Open and Open posts its token", JSON.stringify([f1, f2, act]));
  // clips via stage_update (#174): Watch rows appear, focused story Open keeps focus, stgUse resets, Tab reaches Play, empty length has no " · ", 404 poster hidden
  const CLIPS = [
    { title: "World roundup", channel: "BBC News", duration: "4:12", play: "cp1", thumb: "ct1" },
    { title: "Live briefing", channel: "Sky News", duration: "", play: "cp2", thumb: "ct2" },
    { title: "Evening report", channel: "Channel 4", duration: "9:05", play: "cp3", thumb: "ct3" },
  ];
  await ev("const b=document.querySelector('#stg .prw .sb'); b.focus(); window.__sRow=document.querySelector('#stg .prw'); stgUse=performance.now()-20000; window.__u0=stgUse; return 1");
  await ev(`onEvent(${JSON.stringify({ ...H, t: "stage_update", clips: CLIPS })}); return 1`);
  await sleep(120);
  const cu = await ev(`const f=document.getElementById('stg'), cs=[...f.querySelectorAll('.pvc')]; return [f.querySelector('.prwh')?.textContent, getComputedStyle(f.querySelector('.prwh')).fontVariantCaps, cs.length, document.querySelector('#stg .prw')===__sRow, document.activeElement===__sRow.querySelector('.sb'), stgUse>__u0+10000, stg.clips?.length, cs.map(r=>r.querySelector('.prm').textContent).join('|'), cs.map(r=>r.querySelector('.sb').getAttribute('aria-label')).join('|'), cs.map(r=>getComputedStyle(r).animationDelay).join(','), cs.map(r=>getComputedStyle(r).animationName).join(','), cs.reduce((n,r)=>n+r.querySelectorAll('img.po').length,0), cs[0].querySelector('.pw').getBoundingClientRect().width, Math.round(cs[0].querySelector('.pw').getBoundingClientRect().height)]`);
  check(cu[0] === "Watch" && cu[1] === "normal" && cu[2] === 3 && cu[3] && cu[4] && cu[5] && cu[6] === 3 && cu[7] === "BBC News \u00b7 4:12|Sky News|Channel 4 \u00b7 9:05" && cu[8] === "Play: World roundup|Play: Live briefing|Play: Evening report" && cu[9] === "0s,0.04s,0.08s" && cu[10] === "stgRow,stgRow,stgRow" && cu[11] === 0 && cu[12] === 96 && cu[13] === 54, "press: stage_update adds Watch clips, keeps focus, resets stgUse, hides 404 posters, omits separator for empty length", JSON.stringify(cu));
  const cr2 = await ev(`const f=document.getElementById('stg'), w=f.querySelector('.prws'), r=(a,b)=>{ const x=lumOf(a), y=lumOf(b); return (Math.max(x,y)+.05)/(Math.min(x,y)+.05); }, bg=getComputedStyle(w).backgroundColor, sb=getComputedStyle(f.querySelector('.pvc .sb')); return [r(getComputedStyle(f.querySelector('.prwh')).color,bg), r(getComputedStyle(f.querySelector('.pvc .prt')).color,bg), r(getComputedStyle(f.querySelector('.pvc .prm')).color,bg), r(sb.color,sb.backgroundColor), bg]`);
  check(cr2.slice(0,4).every(x => x >= 4.5) && cr2[4] === "rgb(15, 15, 15)", "press: Watch is YouTube-dark with contrast >= 4.5:1 (Play text on its red)", JSON.stringify(cr2));
  await ev("document.querySelectorAll('#stg .prw:not(.pvc) .sb')[1].focus(); return 1");
  await key("Tab"); const p1 = await ev("return document.activeElement.getAttribute('aria-label')");
  await key("Tab"); const p2 = await ev("return document.activeElement.getAttribute('aria-label')");
  await key("Tab"); const p3 = await ev("return document.activeElement.getAttribute('aria-label')");
  await ev("window.__playAct=null; const of4=window.fetch; window.fetch=(u,o)=>{ if(String(u).includes('/api/stage/act')&&o?.body){ const b=JSON.parse(o.body); if(b.act==='play') __playAct=b; } return of4(u,o); }; document.querySelector('#stg .pvc .sb').click(); return 1");
  await sleep(60);
  const pact = await ev("return __playAct");
  check(p1 === "Play: World roundup" && p2 === "Play: Live briefing" && p3 === "Play: Evening report" && pact?.token === "cp1" && pact?.act === "play", "press: Tab reaches each Play and Play posts its token", JSON.stringify([p1, p2, p3, pact]));
  // stage_update with another copy token is ignored
  await ev(`onEvent(${JSON.stringify({ ...H, t: "stage_update", copy: "other", clips: [{ title: "Wrong", channel: "X", duration: "1:00", play: "px", thumb: "tx" }] })}); return 1`);
  check(await ev("return document.querySelectorAll('#stg .pvc').length===3 && document.querySelector('#stg .pvc .prt').textContent==='World roundup'"), "press: stage_update with another copy is ignored");
  // minute-tick refreshes ages without touching clip metadata; stageText formats headline and clip lines; 30 s collapse and Esc close
  const ageUpd = await ev("stg.items[1].at=Math.floor(Date.now()/1000)-420; stageTick(); return [document.querySelectorAll('#stg .prw:not(.pvc) .prm')[1].textContent, document.querySelector('#stg .pvc .prm').textContent]");
  check(ageUpd[0] === "BBC News \u00b7 7 min ago" && ageUpd[1] === "BBC News \u00b7 4:12", "press: minute tick refreshes age and keeps clip metadata", JSON.stringify(ageUpd));
  check(await ev(`const t=stageText(${JSON.stringify(H)}); return t.includes('Kernel 6.19 released \u2014 Hacker News, 2 h ago') && t.includes('Storm crosses the north \u2014 BBC News, 5 min ago') && t.includes('Local council budget \u2014 The Guardian, time unknown') && !t.includes('Watch:')`), "press: stageText branch formats headline \u2014 source, age");
  const stClips = await ev(`return stageText(${JSON.stringify({ ...H, clips: [{ title: "A", channel: "BBC", duration: "4:12" }, { title: "B", channel: "Sky", duration: "" }, { title: "C", channel: "", duration: "1:00" }, { title: "D", channel: "", duration: "" }] })})`);
  check(stClips.includes("Watch:\nA \u2014 BBC, 4:12\nB \u2014 Sky\nC \u2014 1:00\nD\n3 feeds"), "press: stageText uses the shared clip line format", stClips);
  await ev("stgUse=performance.now()-31000; stageTick(); return 1");
  check(await ev("return stgState") === "tab", "press: collapses to its tab after 30 s");
  await ev("stageRestore(); return 1"); await sleep(200);
  await key("Escape"); await sleep(60);
  check(await ev("return stgState") === "closed", "press: Esc closes");
  // stage_update after close changes nothing
  await ev(`onEvent(${JSON.stringify({ ...H, t: "stage_update", clips: [{ title: "After close", channel: "X", duration: "1:00", play: "px", thumb: "tx" }] })}); return 1`);
  check(await ev("return stgState==='closed' && document.querySelector('#stg .pvc .prt')?.textContent==='World roundup'"), "press: stage_update after close changes nothing");
  // reduced motion: no animation (including Watch rows on stage and stage_update)
  await motion("reduce"); await sleep(200);
  await show({ ...H, items: [{ title: "<img src='https://feeds.bbci.co.uk/x.png'>", source: "<b>BBC News</b>", at: null, open: "h1" }], clips: [{ title: "<b>Clip</b>", channel: "<i>Ch</i>", duration: "1:00", play: "cp1", thumb: "ct1" }] }, w => 0);
  await ev(`onEvent(${JSON.stringify({ ...H, t: "stage_update", clips: [{ title: "<b>Clip</b>", channel: "<i>Ch</i>", duration: "1:00", play: "cp1", thumb: "ct1" }] })}); return 1`);
  await sleep(60);
  const rm = await ev(`const f=document.getElementById('stg'); return [f.classList.contains('go'), f.querySelector('.prws').classList.contains('go'), getComputedStyle(f).animationName, getComputedStyle(f.querySelector('.bd')).animationName, getComputedStyle(f.querySelector('.prw')).animationName, getComputedStyle(f.querySelector('.pvc')).animationName, f.querySelectorAll('img,b,i').length]`);
  check(!rm[0] && !rm[1] && rm[2] === "none" && rm[3] === "none" && rm[4] === "none" && rm[5] === "none" && rm[6] === 0, "press: reduced motion has no animation and markup stays text", JSON.stringify(rm));
  const orig = new URL(url).origin + "/";
  const thumbReqs = reqs.filter(u => u.includes("/api/stage/thumb/"));
  const ext = reqs.filter(u => u && !u.startsWith(orig) && !u.startsWith("data:") && !u.startsWith("about:"));
  const yt = reqs.filter(u => /youtube\.com|ytimg\.com/i.test(u));
  check(thumbReqs.length >= 3 && thumbReqs.every(u => u.startsWith(orig)) && ext.length === 0 && yt.length === 0, "press: posters come from page origin and no request goes to youtube.com or ytimg.com", JSON.stringify({ thumbs: thumbReqs.length, ext, yt }));
  // consent card shows the YouTube line when c.videos is true, and omits it when false
  const cons = await ev(`plugConsent({id:'news',name:'News',sha256:'abc',what:'Headlines',runs:'run',network:true,videos:true,reads:[],config:'/tmp/news.json'}); const t1=document.querySelector('#plugCons pre').textContent;
    plugConsent({id:'news',name:'News',sha256:'abc',what:'Headlines',runs:'run',network:true,videos:false,reads:[],config:''}); const t2=document.querySelector('#plugCons pre').textContent;
    plugConsent(null); return [t1, t2]`);
  check(cons[0].includes("Searches YouTube for news clips (on by default; turn off in its settings)") && !cons[1].includes("Searches YouTube"), "press: consent card shows the YouTube line when videos is true", JSON.stringify(cons));
  await motion(null); await ev("stageClose(); return 1"); await sleep(320); }

// A typed question must outlive the microphone it interrupts (#188).
{ await ev(`window.__micFetch=window.fetch; window.__micSend=send; window.__sends=[]; window.__posts=[];
    window.__streams=[]; window.__recordings=[]; window.__results=[]; window.__delayQuick=false; window.__delayCapture=false; window.__delayResume=false;
    window.__frame=(i,e)=>__streams[i].enqueue(new TextEncoder().encode('data: '+JSON.stringify(e)+'\\n\\n'));
    window.__start=mode=>{ const i=__recordings.length; __recordings.push(startRec(mode).then(v=>{__results[i]=v; return v})); return i; };
    send=(t,o)=>{ __sends.push([t,o]); return __micSend(t,o); };
    window.fetch=(u,o)=>{ const p=new URL(String(u),location.href).pathname;
      if(!['/api/listen','/api/quick','/api/ask','/api/follow','/api/listen/stop','/api/sleep','/api/capture','/api/resume','/api/history'].includes(p)) return __micFetch(u,o);
      const b=o?.body&&JSON.parse(o.body);
      if(p==='/api/listen') return Promise.resolve(new Response(new ReadableStream({start(c){__streams.push(c)}})));
      if(p==='/api/quick'){ if(__delayQuick) return new Promise(r=>{__quickResolve=()=>r(new Response('{}'))}); return Promise.resolve(new Response('{}')); }
      if(p==='/api/ask'){ __posts.push([p,b]); return Promise.resolve(new Response(new ReadableStream({start(c){c.close()}}))); }
      if(['/api/follow','/api/listen/stop','/api/sleep'].includes(p)){ __posts.push([p,b]); return Promise.resolve(new Response('{}')); }
      if(p==='/api/capture'){ __posts.push([p,b]); if(__delayCapture) return new Promise(r=>{__captureResolve=()=>r(new Response(JSON.stringify({kind:'screen',label:'screen'})))}); return Promise.resolve(new Response(JSON.stringify({kind:'screen',label:'screen'}))); }
      if(p==='/api/resume'){ __posts.push([p,b]); if(__delayResume) return new Promise(r=>{__resumeResolve=()=>r(new Response(JSON.stringify(info)))}); return Promise.resolve(new Response(JSON.stringify(info))); }
      if(p==='/api/history') return Promise.resolve(new Response(JSON.stringify({items:[{you:'Earlier question',him:'Earlier answer',session:'s1',cwd:'/tmp',ts:Date.now()/1000}]}))); };
    return 1`);
  const poll = async js => { for(let n=0;n<100;n++){ if(await ev(`return !!(${js})`)) return true; await sleep(20); } return false; };
  const reset = () => ev(`if(rec) stopRec(true); rec=null; transcribing=false; follow=false; busy=false; hiddenNow=false;
    input.value=''; hideAsk(); stageClose(); closePanels(); atts=[]; renderAtts();
    document.body.classList.remove('busy','bar','calm'); setEl.classList.remove('on');
    info.hover=false; SIT.fullscreen=false; SIT.locked=false; pendingAppr=null;
    await Promise.resolve(); await Promise.resolve(); __sends.length=0; __posts.length=0; return 1`);
  const begin = async mode => { const i=await ev(`return __start(${JSON.stringify(mode)})`); check(await poll(`__streams.length>${i}`), `mic stream ${i} opened`); return i; };
  const frame = (i,e) => ev(`__frame(${i},${JSON.stringify(e)}); return 1`);
  const close = async i => { await ev(`__streams[${i}].close(); return 1`); return poll(`Object.hasOwn(__results,${i})`); };
  const stage = JSON.stringify(FIX.facts);

  await reset();
  let i=await begin('auto'); await frame(i,{t:'open'});
  await ev(`showAsk(); onEvent(${stage}); return 1`);
  check(await ev("return rec===null && stgState==='open' && ask.classList.contains('on')"), 'typed question opens board while old mic stream is live');
  check(await poll("__posts.some(x=>x[0]==='/api/listen/stop'&&x[1].cancel===true)"), 'dropping an open mic stops it');
  await close(i); await reset();

  i=await begin('auto'); await frame(i,{t:'open'});
  await ev(`onEvent(${stage}); return 1`);
  check(await ev("return !!rec && stgState==='closed' && himEl.textContent.includes('Two highs a day')"), 'real listening keeps board in caption');
  await close(i); await reset();

  for(const event of [{t:'open'},{t:'speech'},{t:'note',text:'late note'},{t:'transcribing'},{t:'text',text:'late words'},{t:'error',text:'late error'}]){
    i=await begin('auto'); await ev("showAsk(); return 1");
    const before=await ev("return [youEl.textContent,himEl.textContent,__sends.length]");
    await frame(i,event);
    if(event.t==='open') check(await poll("__posts.some(x=>x[0]==='/api/listen/stop'&&x[1].cancel===true)"), 'a mic dropped before it opened is stopped when it does');
    check(await close(i), `cancelled ${event.t} stream completes`);
    const after=await ev("return [youEl.textContent,himEl.textContent,__sends.length,rec,chip.textContent]");
    check(after[0]===before[0] && after[1]===before[1] && after[2]===before[2] && after[3]===null && !after[4].includes('late note'), `cancelled ${event.t} changes no caption and sends nothing`, JSON.stringify(after));
    await reset();
  }

  for(const action of ['Escape','hide']){
    i=await begin('auto'); await frame(i,{t:'open'}); await frame(i,{t:'transcribing'});
    check(await poll('transcribing'), `${action}: transcription started`);
    if(action==='hide') await ev("nixiHidden(); return 1");
    else await ev("dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',code:'Escape',bubbles:true})); return 1");
    await frame(i,{t:'text',text:'discarded speech'}); await close(i);
    check(await ev("return __sends.length===0 && rec===null"), `${action} during transcription discards text`);
    await reset();
  }

  i=await begin('auto'); await frame(i,{t:'open'}); await close(i);
  check(await ev("return himEl.textContent.includes(\"didn't catch that\") && __sends.length===0"), 'empty recording shows silent mic caption');
  await reset();
  i=await begin('auto'); await frame(i,{t:'text',text:'spoken question?'}); await close(i);
  check(await poll("__sends.some(x=>x[0]==='spoken question?')"), 'completed recording sends its text');
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy'); await reset();

  { const n=await ev("__recordings.push(null); return __streams.length");   // (begin() numbers streams by __recordings)
    await ev("dispatchEvent(new KeyboardEvent('keydown',{key:' ',code:'Space',bubbles:true})); return 1");
    check(await poll(`__streams.length>${n}`), 'Space starts a push-to-talk recording');
    await ev("dispatchEvent(new KeyboardEvent('keydown',{key:' ',code:'Space',repeat:true,bubbles:true})); return 1");
    check(await ev("return rec?.mode==='ptt' && !ask.classList.contains('on')"), 'holding Space keeps the recording and the box shut');
    await ev(`dispatchEvent(new KeyboardEvent('keyup',{key:' ',code:'Space',bubbles:true})); __streams[${n}].close(); return 1`);
    await poll('!rec'); await reset(); }

  i=await begin('approve'); await ev("showAsk(); return 1");
  check(await ev("return rec?.mode==='approve'"), 'ask box spares approval recording');
  await frame(i,{t:'text',text:'yes'}); await close(i);
  check(await ev(`return __results[${i}]==='yes'`), 'approval recording returns its text');
  await reset();

  i=await begin('auto'); await ev("__delayQuick=true; send('Typed question?'); return 1");
  check(await poll('!!window.__quickResolve'), 'send waits for quick answer');
  check(await ev("return rec===null && __posts.every(x=>x[0]!=='/api/ask')"), 'send drops mic before quick answer');
  await ev("__quickResolve(); __delayQuick=false; return 1");
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy'); await close(i); await reset();

  await ev("openPanel('history'); return 1");
  check(await poll("!!document.querySelector('#pBody [data-h=cont]')"), 'history row loaded');
  i=await begin('auto'); await ev("__delayResume=true; document.querySelector('#pBody [data-h=cont]').click(); return 1");
  check(await poll('!!__resumeResolve'), 'continue waits for resume');
  check(await ev("return rec===null"), 'continue drops mic before resume answer');
  await ev("__resumeResolve(); __delayResume=false; return 1");
  check(await poll("youEl.textContent==='Earlier question' && himEl.textContent==='Earlier answer'"), 'continue restores caption');
  await frame(i,{t:'text',text:'old speech'}); await close(i);
  check(await ev("return youEl.textContent==='Earlier question' && himEl.textContent==='Earlier answer' && __sends.length===0"), 'old stream cannot replace resumed caption or send');
  await reset();

  await ev("info.quick_actions=[{label:'Screen task',prompt:'Describe the display?',attach:'screen'}]; openPanel('actions'); return 1");
  i=await begin('auto'); await ev("__delayCapture=true; document.querySelector('#pBody [data-qa]').click(); return 1");
  check(await poll('!!__captureResolve'), 'Quick action waits for capture');
  await frame(i,{t:'text',text:'old voice question?'}); await close(i);
  await ev("__captureResolve(); __delayCapture=false; return 1");
  check(await poll("__sends.length===1"), 'Quick action sends after capture');
  check(await ev("return __sends.length===1 && __sends[0][0]==='Describe the display?'"), 'Quick action sends only its prompt');
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy'); await reset();

  i=await begin('auto'); await ev("__captureResolve=null; __delayCapture=true; document.querySelector('#menu [data-a=look]').click(); return 1");
  check(await poll('!!__captureResolve'), 'Look waits for capture');
  await frame(i,{t:'text',text:'old look speech?'}); await close(i);
  await ev("__captureResolve(); __delayCapture=false; return 1");
  check(await poll("ask.classList.contains('on')"), 'Look opens ask box');
  check(await ev("return __sends.length===0"), 'Look sends no question');
  await reset();

  await ev("follow=true; send('Follow question?'); return 1");   // (no mic open: only the window can trigger the drop)
  check(await poll("__posts.some(x=>x[0]==='/api/follow'&&x[1].act==='cancel')"), 'ordinary send cancels follow-up');
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy'); await reset();
  await ev("follow=true; send('Follow question?',{follow:true}); return 1");
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy');
  check(await ev("return !__posts.some(x=>x[0]==='/api/follow'&&x[1].act==='cancel')"), 'follow send preserves follow-up');
  await reset();

  await ev("showAsk(); showAsk(); hideAsk(); hideAsk(); return 1");
  check(await poll("__posts.filter(x=>x[0]==='/api/follow'&&x[1].act==='hold').length===2"), 'hold posts arrived');
  check(await ev("return JSON.stringify(__posts.filter(x=>x[0]==='/api/follow'&&x[1].act==='hold').map(x=>x[1].on))==='[true,false]'"), 'ask box posts one hold each way');
  await reset(); await ev("showAsk(); return 1");
  await ev("onEvent({t:'wake',follow:true,text:'follow words'}); return 1");
  check(await ev("return __sends.length===0"), 'follow wake cannot send with ask box open');
  await ev("onEvent({t:'wake',text:'hey Nixi what time is it?'}); return 1");
  check(await poll("__sends.some(x=>x[0]==='hey Nixi what time is it?')"), 'hey Nixi still works with ask box open');
  await poll("__posts.some(x=>x[0]==='/api/ask')"); await poll('!busy'); await reset();
  await ev("window.fetch=__micFetch; send=__micSend; return 1");
}

// Slide-over in narrow windows (#112): the card slides over Nixi just enough to stay inside the monitor.
{ const showIn = async (fx, w, ox, h = 460) => {
    await ev(`stageClose(); await new Promise(r=>setTimeout(r,320)); onEvent(${JSON.stringify(fx)}); return 1`);
    await sleep(60);
    await view(w, h);
    await ev(`window.nixiLayout(${ox},0); return 1`);
    await sleep(420);
    return ev(`const f=document.getElementById('stg'), r=f.getBoundingClientRect(); return {left:r.left,top:r.top,right:r.right,bottom:r.bottom,W:innerWidth,H:innerHeight,side:stgSide,in:f.style.getPropertyValue('--stgIn'),k:fitK}`);
  };
  for (const [ox, side] of [[100, "r"], [260, "l"]]) for (const k of ["facts", "headlines"]) {
    const b = await showIn(FIX[k], 700, ox);
    check(b.side === side && b.left >= 0 && b.right <= b.W && parseFloat(b.in) > 0, `narrow 700 ox=${ox} (${side}): ${k} stays inside`, JSON.stringify(b));
  }
  // A real mouse click on a shifted card button (over the strip) posts its action.
  await showIn(FIX.facts, 700, 100);
  const pt = await ev("window.__clickAct=null; const of5=window.fetch; window.__of5=of5; window.fetch=(u,o)=>{ if(String(u).includes('/api/stage/act')&&o?.body){ const b=JSON.parse(o.body); if(b.token) __clickAct=b; } return of5(u,o); }; const r=document.querySelector('#stg .sb').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]");
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: pt[0], y: pt[1], button: "left", clickCount: 1 });
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pt[0], y: pt[1], button: "left", clickCount: 1 });
  await sleep(80);
  const cAct = await ev("window.fetch=window.__of5; return __clickAct");
  check(cAct?.token === "f1" && cAct?.act === "copy", "narrow: real click on shifted card button triggers its action", JSON.stringify([pt, cAct]));
  // Resize without a new nixiLayout recalculates the shift via the resize listener.
  const in0 = await ev("return document.getElementById('stg').style.getPropertyValue('--stgIn')");
  await view(640, 460); await sleep(120);
  const rz = await ev("const f=document.getElementById('stg'), r=f.getBoundingClientRect(); return {left:r.left,right:r.right,W:innerWidth,in:f.style.getPropertyValue('--stgIn')}");
  check(rz.in !== in0 && parseFloat(rz.in) === parseFloat(in0) + 60 && rz.left >= 0 && rz.right <= rz.W, "narrow: resize listener recalculates --stgIn", JSON.stringify([in0, rz]));
  // At height 400 (fitK < 1), the card is still inside.
  for (const [ox, side] of [[100, "r"], [260, "l"]]) {
    const h4 = await showIn(FIX.facts, 650, ox, 400);
    check(h4.k < 1 && h4.side === side && h4.left >= -0.5 && h4.right <= h4.W + 0.5 && h4.top >= -0.5 && h4.bottom <= h4.H + 0.5, `narrow height 400 (fitK<1) ox=${ox}: card inside`, JSON.stringify(h4));
  }
  // News on the left with 370 px of room: shifted by 30, not clipped.
  const nwL = await showIn(FIX.headlines, 710, 370);
  check(nwL.side === "l" && nwL.in === "30px" && Math.round(nwL.left) === 0 && nwL.right <= nwL.W, "narrow: News on the left with 370 px room is shifted by 30, not clipped", JSON.stringify(nwL));
  // A 300 px window narrower than the card: its left edge is at the window's left.
  for (const [ox, side] of [[0, "r"], [200, "l"]]) {
    const n3 = await showIn(FIX.facts, 300, ox);
    check(n3.side === side && Math.abs(n3.left) < 0.5, `narrow 300 px window ox=${ox} (${side}): left edge at 0`, JSON.stringify(n3));
  }
  // Collapse to the tab, and close with no resize: --stgIn is 0px, and #stgTab's rectangle matches its pre-change place for that side.
  for (const [ox, side, tabLeft] of [[100, "r", 450], [260, "l", 100]]) {
    await showIn(FIX["commands (mechanic)"], 700, ox);
    const tb = await ev("stageHide(true); await new Promise(r=>setTimeout(r,260)); const tr=document.getElementById('stgTab').getBoundingClientRect(); return [stgSide, document.getElementById('stg').style.getPropertyValue('--stgIn'), Math.round(tr.left), Math.round(tr.top)]");
    check(tb[0] === side && tb[1] === "0px" && tb[2] === tabLeft && tb[3] === 96, `narrow collapse to tab (${side}): --stgIn is 0px and #stgTab is unshifted`, JSON.stringify(tb));
    const cl = await ev("stageRestore(); await new Promise(r=>setTimeout(r,360)); const openIn=document.getElementById('stg').style.getPropertyValue('--stgIn'); stageClose(); return [openIn, document.getElementById('stg').style.getPropertyValue('--stgIn')]");
    check(parseFloat(cl[0]) > 0 && cl[1] === "0px", `narrow close with no resize (${side}): --stgIn resets to 0px`, JSON.stringify(cl));
  }
  // Room to spare: #stg at 350 / -400 as today.
  const spR = await showIn(FIX.facts, 1140, 0);
  const spL = await showIn(FIX.facts, 1140, 800);
  check(spR.side === "r" && spR.in === "0px" && Math.round(spR.left) === 350 && spL.side === "l" && spL.in === "0px" && Math.round(spL.left) === 400, "room to spare: #stg at 350 / -400 as today", JSON.stringify([spR, spL]));
}

// Phone call cards (#121): gateway picker, number picker, and confirm card fit, ignore untrusted clicks and Enter/Space, and post {token} with CLICKKEY on a trusted pointer click.
{ const CALL_FIX = {
    "phone_call_gateway": { t: "stage", v: 1, kind: "phone_call_gateway", title: "Which phone?", button: "Call", rows: [{ token: "gw1", name: "Pixel", label: "", masked: "\u20261111" }, { token: "gw2", name: "Work phone", label: "", masked: "\u20262222" }] },
    "phone_call_pick": { t: "stage", v: 1, kind: "phone_call_pick", title: "Which number?", button: "Call", rows: [{ token: "pk1", name: "Ada Lovelace", label: "mobile", masked: "\u20261234" }, { token: "pk2", name: "Grace Hopper", label: "work", masked: "\u20265678" }] },
    "phone_call_confirm": { t: "stage", v: 1, kind: "phone_call_confirm", title: "Call", token: "cf1", name: "Ada Lovelace", label: "mobile", number: "+4700001234", button: "Call" },
  };
  for (const [pn, ox] of Object.entries(POS)) for (const [fn, fx] of Object.entries(CALL_FIX)) {
    const { want, box } = await show(fx, ox), [l, tp, r, b, W, H] = box, strip = [ox(want), ox(want) + 340];
    const inside = l >= 0 && r <= W && tp >= 0 && b <= H, clear = r <= strip[0] || l >= strip[1];
    check(want > 0 && inside && clear, `${fn} / ${pn}`, `box ${[l, tp, r, b].map(v => v.toFixed(0))} in ${W}x${H}, Nixi ${strip}`);
  }
  await ev(`window.__callPosts=[]; window.__callAns={ok:true,say:'Looking up your contacts\\u2026'}; const ofCall=window.fetch;
    window.fetch=(u,o)=>{ const p=new URL(String(u),location.href).pathname;
      if(p.startsWith('/api/phone/call-')||p==='/api/phone/dial'){ __callPosts.push([p,JSON.parse(o.body),!!(o.headers&&o.headers['X-Nixi-Click'])]); return Promise.resolve(new Response(JSON.stringify(__callAns))); }
      return ofCall(u,o); }; window.__ofCall=ofCall; return 1`);
  const keyPress = async (k, code, vk, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: k, code, windowsVirtualKeyCode: vk, ...(type === "keyDown" && text ? { text } : {}) }); };
  const mouseClick = async (x, y) => {
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  };
  for (const [fn, fx, route, tok, ans, stay] of [
    ["phone_call_gateway", CALL_FIX.phone_call_gateway, "/api/phone/call-gateway", "gw1", { ok: true, say: "Looking up your contacts\u2026" }, false],
    ["phone_call_pick", CALL_FIX.phone_call_pick, "/api/phone/call-pick", "pk1", { ok: false, say: "That card has expired. Ask again." }, false],
    ["phone_call_confirm", CALL_FIX.phone_call_confirm, "/api/phone/dial", "cf1", { ok: false, say: "The call didn't start. Check your phone." }, true],
  ]) {
    await show(fx, w => 0);
    await ev(`__callPosts.length=0; __callAns=${JSON.stringify(ans)};
      const b=document.querySelector('#stg .sb');
      b.click();
      b.dispatchEvent(new PointerEvent('click',{bubbles:true,cancelable:true,pointerType:'mouse'}));
      b.focus(); return 1`);
    await keyPress("Enter", "Enter", 13, "\r");
    await keyPress(" ", "Space", 32, " ");
    await sleep(80);
    const before = await ev("return [__callPosts.length, document.querySelector('#stg .sb').disabled]");
    check(before[0] === 0 && before[1] === false, `${fn}: untrusted clicks and Enter/Space do not post`, JSON.stringify(before));
    const [x, y] = await ev("const r=document.querySelector('#stg .sb').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]");
    await mouseClick(x, y);
    await sleep(80);
    const after = await ev("const f=document.getElementById('stg'); return [__callPosts.slice(), f.classList.contains('desk'), f.textContent.includes(__callAns.say), f.querySelector('.sb').disabled]");
    check(after[0].length === 1 && after[0][0][0] === route && after[0][0][1]?.token === tok && after[0][0][2] === true && after[1] && after[2] && after[3] === (stay || ans.ok), `${fn}: trusted click posts token with CLICKKEY and shows say`, JSON.stringify(after));
  }
  await ev("window.fetch=window.__ofCall; stageClose(); return 1");
  await sleep(320);
}

// WhatsApp cards (#126): the seven cards fit, wa_* never reaches stageText, untrusted clicks and Enter/Space do not post, trusted pointer clicks post with CLICKKEY, and file staging uploads on change or drop.
{ const WA_QR = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";
  const WA_FIX = {
    "wa_pair": { t: "stage", v: 1, kind: "wa_pair", card: "wc_pair", title: "Pair WhatsApp", png: WA_QR, expires_at: 180 },
    "wa_chats": { t: "stage", v: 1, kind: "wa_chats", card: "wc_chats", title: "WhatsApp chats", rows: [{ name: "Clara Example", is_group: false, last_at: "14:20", unread: 2, last_preview: "See you soon", open: "wchat1" }, { name: "Bram Sample", is_group: false, last_at: "12:05", unread: 0, last_preview: "Thanks!", open: "wchat2" }] },
    "wa_thread": { t: "stage", v: 1, kind: "wa_thread", card: "wc_thread", title: "WhatsApp", is_group: false, reply: "wrep1", file: "wfile1", summary: "wsum1", suggest: "wsug1",
      messages: [
        { from_me: false, sender_name: "Clara Example", at: "14:18", text: "Hello there", kind: "text", caption: "", file_name: "", size: 0, edited: true, deleted: false },
        { from_me: true, sender_name: "Me", at: "14:19", text: "", kind: "text", caption: "", file_name: "", size: 0, edited: false, deleted: true },
        { from_me: false, sender_name: "Clara Example", at: "14:20", text: "", kind: "voice message", caption: "", file_name: "", size: 0, edited: false, deleted: false, download: "wdl1", play: "wplay1" },
        { from_me: false, sender_name: "Clara Example", at: "14:21", text: "", kind: "document", caption: "Project notes", file_name: "notes.txt", size: 420, edited: false, deleted: false, download: "wdl2" },
      ] },
    "wa_draft": { t: "stage", v: 1, kind: "wa_draft", card: "wc_draft", title: "WhatsApp reply", draft: "wdraft1", name: "Clara Example", text: "On my way" },
    "wa_file": { t: "stage", v: 1, kind: "wa_file", card: "wc_file", title: "Send file on WhatsApp", draft: "wfdraft1", name: "Clara Example", file_name: "report.pdf", size: 2048, text: "Here is the file" },
    "wa_summary": { t: "stage", v: 1, kind: "wa_summary", card: "wc_sum", title: "WhatsApp summary", text: "They agreed to meet at 15:00.", suggested: true, reply: "wsrep1" },
    "wa_new": { t: "stage", v: 1, kind: "wa_new", card: "wc_new", title: "New WhatsApp message: open?", name: "Clara Example", open: "wopen1" },
  };
  for (const [pn, ox] of Object.entries(POS)) for (const [fn, fx] of Object.entries(WA_FIX)) {
    const { want, box } = await show(fx, ox), [l, tp, r, b, W, H] = box, strip = [ox(want), ox(want) + 340];
    const inside = l >= 0 && r <= W && tp >= 0 && b <= H, clear = r <= strip[0] || l >= strip[1];
    check(want > 0 && inside && clear, `${fn} / ${pn}`, `box ${[l, tp, r, b].map(v => v.toFixed(0))} in ${W}x${H}, Nixi ${strip}`);
  }

  // wa_* never reaches stageText or the fullscreen caption fallback
  check(await ev(`return ${JSON.stringify(Object.values(WA_FIX))}.every(fx=>stageText(fx)==='')`), "wa_* cards: never in stageText");
  await ev(`stageClose(); await new Promise(r=>setTimeout(r,320)); SIT.fullscreen=true; himSet(''); onEvent(${JSON.stringify(WA_FIX.wa_thread)}); await new Promise(r=>setTimeout(r,400)); return 1`);
  check(await ev("const ok=stgState==='closed'&&himEl.textContent===''; SIT.fullscreen=false; return ok"), "wa_* cards: declined stage never becomes a caption");

  // wa_pair: QR image, 20 s refresh, and state messages for off/unpaired/relink/outdated/locked
  for (const [st, expected] of [["off", "WhatsApp is off"], ["unpaired", "WhatsApp isn't paired"], ["relink", "WhatsApp needs relinking"], ["outdated", "WhatsApp needs an update"], ["locked", "Unlock your computer to use WhatsApp."]]) {
    await show({ t: "stage", v: 1, kind: "wa_pair", card: "wc_" + st, title: "WhatsApp", state: st }, w => 0);
    check(await ev(`return document.getElementById('stg').textContent.includes(${JSON.stringify(expected)}) && !document.querySelector('#stg img.wa-qr')`), `wa_pair state: ${st}`);
  }

  // wa_thread: direct chat vs group chat content and buttons
  await show(WA_FIX.wa_thread, w => 0);
  const thDirect = await ev(`const f=document.getElementById('stg'), t=f.textContent; return [f.classList.contains('wa'), t.includes('edited'), t.includes('deleted'), t.includes('voice message'), t.includes('Project notes'), [...f.querySelectorAll('.bd .sb')].map(b=>b.textContent).join(), [...f.querySelectorAll('.acts .sb')].map(b=>b.textContent).join()]`);
  check(thDirect[0] && thDirect[1] && thDirect[2] && thDirect[3] && thDirect[4] && thDirect[5] === "Download,Play,Download" && thDirect[6] === "Reply,Send a file,Summarise,Suggest a reply", "wa_thread (direct): captions, edited, deleted, voice message, Download and 4 direct actions", JSON.stringify(thDirect));
  await show({ ...WA_FIX.wa_thread, is_group: true, file: undefined, summary: undefined, suggest: undefined, messages: WA_FIX.wa_thread.messages.map(({ play, ...m }) => m) }, w => 0);   // (the server mints Reply only for groups, no Play, #142)
  const thGroup = await ev(`const f=document.getElementById('stg'); return [[...f.querySelectorAll('.bd .sb')].map(b=>b.textContent).join(), [...f.querySelectorAll('.acts .sb')].map(b=>b.textContent).join()]`);
  check(thGroup[0] === "Download,Download" && thGroup[1] === "Reply", "wa_thread (group): Download per file and Reply only", JSON.stringify(thGroup));
  await show({ ...WA_FIX.wa_draft, group: true, name: "Family Example" }, w => 0);
  check(await ev("return document.querySelector('#stg .mcard .mln').textContent==='To the group: Family Example'"), "wa_draft (group): names the group");

  await ev(`window.__waPosts=[]; window.__waAns={ok:true,result:'sent',say:'Message sent.'}; const ofWa=window.fetch;
    window.fetch=async(u,o)=>{ const url=new URL(String(u),location.href), p=url.pathname;
      if(p.startsWith('/api/wa/')){
        const isStage=p==='/api/wa/stage';
        const body=isStage?await new Response(o.body).text():(o&&o.body?JSON.parse(o.body):null);
        __waPosts.push({path:p,query:url.search,method:o?.method||'GET',body,click:!!(o?.headers&&o.headers['X-Nixi-Click']),fname:o?.headers&&o.headers['X-Nixi-File-Name']||''});
        return new Response(JSON.stringify(__waAns));
      }
      return ofWa(u,o); }; window.__ofWa=ofWa; return 1`);

  await show(WA_FIX.wa_thread, w => 0);
  await ev("__waPosts.length=0; const b=[...document.querySelectorAll('#stg .acts .sb')].find(b=>b.textContent==='Summarise'); b.click(); b.focus(); return 1");
  check(await ev("return __waPosts.length===0"), "wa_summary: synthetic click does not post");
  await send("Input.dispatchKeyEvent", {type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13,text:"\r"});
  await send("Input.dispatchKeyEvent", {type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
  await sleep(80);
  check(await ev("return __waPosts.length===1 && __waPosts[0].path==='/api/wa/summary' && __waPosts[0].click"), "wa_summary: trusted keyboard activation sends click key");

  // wa_pair is refreshed only by server stage events
  await show(WA_FIX.wa_pair, w => 0);
  await ev("__waPosts.length=0; return 1");
  check(await ev("return __waPosts.length===0 && !!document.querySelector('#stg img.wa-qr')"), "wa_pair: QR renders without page polling");

  // wa_chats click opens thread; wa_summary Use as reply opens reply draft; wa_new Open opens thread
  await show(WA_FIX.wa_chats, w => 0);
  await ev("__waPosts.length=0; __waAns={ok:true}; document.querySelector('#stg .wa-row').click(); return 1");
  await sleep(60);
  check(await ev("return __waPosts.length===1 && __waPosts[0].path==='/api/wa/thread' && __waPosts[0].query==='?token=wchat1'"), "wa_chats: clicking a row requests /api/wa/thread");
  await show(WA_FIX.wa_summary, w => 0);
  await ev("__waPosts.length=0; document.querySelector('#stg .acts .sb').click(); return 1");
  await sleep(60);
  check(await ev("return __waPosts.length===1 && __waPosts[0].path==='/api/wa/reply' && __waPosts[0].body?.token==='wsrep1'"), "wa_summary: Use as reply posts token to /api/wa/reply");
  await show(WA_FIX.wa_new, w => 0);
  await ev("__waPosts.length=0; document.querySelector('#stg .acts .sb').click(); return 1");
  await sleep(60);
  check(await ev("return __waPosts.length===1 && __waPosts[0].path==='/api/wa/thread' && __waPosts[0].query==='?token=wopen1'"), "wa_new: Open requests /api/wa/thread");

  // wa_file: upload on change or drop posts bytes to /api/wa/stage?draft=<id> with X-Nixi-Click and X-Nixi-File-Name
  await show(WA_FIX.wa_file, w => 0);
  await ev(`__waPosts.length=0; __waAns={ok:true,name:'note.txt',size:5};
    const dt=new DataTransfer(); dt.items.add(new File(['hello'],'note.txt',{type:'text/plain'}));
    document.querySelector('#stg .wa-drop').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:dt})); return 1`);
  await sleep(80);
  const stgPost = await ev("return [__waPosts.slice(), document.getElementById('stg').textContent.includes('note.txt')]");
  check(stgPost[0].length === 1 && stgPost[0][0].path === "/api/wa/stage" && stgPost[0][0].query === "?draft=wfdraft1" && stgPost[0][0].body === "hello" && stgPost[0][0].click === true && stgPost[0][0].fname === "note.txt" && stgPost[1], "wa_file: drop uploads bytes to /api/wa/stage with CLICKKEY and file name", JSON.stringify(stgPost));

  await show({ ...WA_FIX.wa_file, file_name: undefined }, w => 0);
  check(await ev("return document.querySelector('#stg .mact .sb:last-child').disabled"), "wa_file: Send starts disabled without confirmed stage");
  await ev(`__waPosts.length=0; __waAns={ok:false}; const dt=new DataTransfer(); dt.items.add(new File(['hello'],'zażółć.txt'));
    const inp=document.querySelector('#stg input[type=file]'); inp.files=dt.files; inp.dispatchEvent(new Event('change',{bubbles:true})); return 1`);
  await sleep(80);
  check(await ev("return __waPosts.length===1 && __waPosts[0].fname===encodeURIComponent('zażółć.txt') && document.querySelector('#stg .mact .sb:last-child').disabled"), "wa_file: Polish change-event filename is encoded and failed upload keeps Send disabled");
  await ev(`document.querySelector('#stg .mcard textarea').value='Edited caption'; onEvent(${JSON.stringify(WA_FIX.wa_file)}); return 1`);
  check(await ev("return document.querySelector('#stg .mcard textarea').value==='Edited caption' && document.querySelector('#stg .mact .sb:last-child').disabled"), "wa_file: rerender keeps caption and failed upload remains disabled");
  await show(WA_FIX.wa_draft, w => 0);
  await ev(`document.querySelector('#stg .mcard textarea').value='Edited reply'; onEvent(${JSON.stringify({ ...WA_FIX.wa_draft, result: 'not_sent' })}); return 1`);
  check(await ev("return document.querySelector('#stg .mcard textarea').value==='Edited reply'"), "wa_draft: not_sent rerender keeps edited reply");

  const keyPress = async (k, code, vk, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: k, code, windowsVirtualKeyCode: vk, ...(type === "keyDown" && text ? { text } : {}) }); };
  const mouseClick = async (x, y) => {
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  };

  // Trusted click rules for Send, Send file, and Download
  for (const [fn, fx, sel, route, expectedBody, ans] of [
    ["wa_draft (Send)", WA_FIX.wa_draft, "#stg .mact .sb", "/api/wa/send", { draft: "wdraft1", text: "On my way" }, { ok: true, result: "sent", say: "Message sent." }],
    ["wa_file (Send file)", WA_FIX.wa_file, "#stg .mact .sb:last-child", "/api/wa/send-file", { draft: "wfdraft1", text: "Here is the file" }, { ok: false, result: "unknown", say: "May have been sent: check your phone." }],
    ["wa_thread (Download)", WA_FIX.wa_thread, "#stg .bd .sb", "/api/wa/download", { token: "wdl2" }, { ok: true, say: "Done." }],   // the bridge sends newest first and the card shows oldest at the top, so the first Download is the last fixture row
  ]) {
    await ev("stg=null; waUploadState.clear(); return 1");
    await show(fx, w => 0);
    await ev(`__waPosts.length=0; __waAns=${JSON.stringify(ans)};
      const b=document.querySelector(${JSON.stringify(sel)});
      b.click();
      b.dispatchEvent(new PointerEvent('click',{bubbles:true,cancelable:true,pointerType:'mouse'}));
      b.focus(); return 1`);
    await keyPress("Enter", "Enter", 13, "\r");
    await keyPress(" ", "Space", 32, " ");
    await sleep(80);
    const before = await ev(`return [__waPosts.length, document.querySelector(${JSON.stringify(sel)}).disabled]`);
    check(before[0] === 0 && before[1] === false, `${fn}: untrusted clicks and Enter/Space do not post`, JSON.stringify(before));
    const [x, y] = await ev(`const r=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]`);
    await mouseClick(x, y);
    await sleep(80);
    const after = await ev(`const f=document.getElementById('stg'); return [__waPosts.slice(), f.textContent.includes(${JSON.stringify(ans.say)}), document.querySelector(${JSON.stringify(sel)}).disabled]`);
    check(after[0].length === 1 && after[0][0].path === route && JSON.stringify(after[0][0].body) === JSON.stringify(expectedBody) && after[0][0].click === true && after[1] && after[2] === true, `${fn}: trusted click posts right body with CLICKKEY and shows say`, JSON.stringify(after));
  }

  // wa_thread Play (#138): untrusted clicks never post; a trusted click posts its token with the click key and shows Stop;
  // Stop posts /api/wa/stop; only the end event of this play's own id turns it back to Play
  await ev("stg=null; waUploadState.clear(); return 1");
  await show(WA_FIX.wa_thread, w => 0);
  const waBtns = "return [...document.querySelectorAll('#stg .bd .sb')].map(b=>b.textContent).join()";
  const playAt = () => ev("const b=[...document.querySelectorAll('#stg .bd .sb')].find(b=>b.textContent==='Play'||b.textContent==='Stop'); b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]");
  await ev(`__waPosts.length=0; __waAns={ok:true,id:7}; const b=[...document.querySelectorAll('#stg .bd .sb')].find(b=>b.textContent==='Play');
    b.click(); b.dispatchEvent(new PointerEvent('click',{bubbles:true,cancelable:true,pointerType:'mouse'})); return 1`);
  check(await ev("return __waPosts.length===0"), "wa_thread (Play): untrusted clicks do not post");
  let [px, py] = await playAt(); await mouseClick(px, py); await sleep(80);
  const p1 = await ev(`return [__waPosts.slice(), (()=>{ ${waBtns} })()]`);
  check(p1[0].length === 1 && p1[0][0].path === "/api/wa/play" && JSON.stringify(p1[0][0].body) === JSON.stringify({ token: "wplay1" }) && p1[0][0].click === true && p1[1] === "Download,Stop,Download",
        "wa_thread (Play): trusted click posts the token with the click key and shows Stop", JSON.stringify(p1));
  [px, py] = await playAt(); await mouseClick(px, py); await sleep(80);
  const p2 = await ev(`return [__waPosts.slice(), (()=>{ ${waBtns} })()]`);
  check(p2[0].length === 2 && p2[0][1].path === "/api/wa/stop" && p2[0][1].click === true && p2[1] === "Download,Play,Download", "wa_thread (Stop): trusted click posts stop and shows Play", JSON.stringify(p2));
  await ev("__waAns={ok:true,id:9}; return 1");
  [px, py] = await playAt(); await mouseClick(px, py); await sleep(80);
  await ev("onEvent({t:'wa_voice',playing:false,id:8}); return 1");
  const p3 = await ev(waBtns);
  await ev("onEvent({t:'wa_voice',playing:false,id:9}); return 1");
  const p4 = await ev(waBtns);
  check(p3 === "Download,Stop,Download" && p4 === "Download,Play,Download", "wa_thread (Play): a stale end event is ignored, its own end shows Play", JSON.stringify([p3, p4]));

  // Settings: WhatsApp row visibility, Pair, and trusted click on Unlink and forget
  await ev("stageClose(); await new Promise(r=>setTimeout(r,320)); info.whatsapp_available=false; info.whatsapp_bridge=false; settings(true,'phone'); return 1");
  await sleep(200);
  check(await ev("return document.getElementById('waRow').hidden===true"), "settings: WhatsApp row hidden when bridge is not installed");
  await ev("info.whatsapp_available=true; info.whatsapp_on=true; renderSettings(); __waPosts.length=0; __waAns={ok:true}; return 1");
  check(await ev("return document.getElementById('waRow').hidden===false && document.getElementById('waSw').checked===true"), "settings: WhatsApp row shown when bridge is installed");
  await ev(`const b=document.getElementById('waForget');
    b.click();
    b.dispatchEvent(new PointerEvent('click',{bubbles:true,cancelable:true,pointerType:'mouse'}));
    b.focus(); return 1`);
  await keyPress("Enter", "Enter", 13, "\r");
  await keyPress(" ", "Space", 32, " ");
  await sleep(80);
  check(await ev("return __waPosts.length===0 && info.whatsapp_on===true"), "settings (Unlink and forget): untrusted clicks and Enter/Space do not post");
  const [fx, fy] = await ev("const r=document.getElementById('waForget').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]");
  await mouseClick(fx, fy);
  await sleep(80);
  const fAfter = await ev("return [__waPosts.slice(), info.whatsapp_on, document.getElementById('waSw').checked]");
  check(fAfter[0].length === 1 && fAfter[0][0].path === "/api/wa/forget" && fAfter[0][0].click === true && fAfter[1] === false && fAfter[2] === false, "settings (Unlink and forget): trusted click posts /api/wa/forget with CLICKKEY and turns off switch", JSON.stringify(fAfter));

  await ev("settings(false); window.fetch=window.__ofWa; stageClose(); return 1");
  await sleep(320);
}

// MeetingAI stays in this page. Only a reviewed draft reaches the synthetic clipboard.
{
  await show({...FIX.calendar,events:[{when:"10:00",title:"Fixture sync",meeting:"calendar-token"}]},w=>0);
  await ev(`info.meetingai_on=true; info.ambient_calendar=true; stageBuild(stg);
    window.meetCalls=[]; window.meetClip=[]; window.meetFetch=window.fetch;
    window.fetch=(u,o)=>{ if(u==='/api/meeting/note'){ meetCalls.push(JSON.parse(o.body));
      return Promise.resolve(new Response(JSON.stringify({state:'ready',id:'m2',title:'Fixture sync',text:'<b>Source</b>',
        items:[{id:'a7',text:'Draft example',source_line:4}],sessions:['alpha','beta']}))); } return meetFetch(u,o); };
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async t=>meetClip.push(t)}});
    window.meetButton=t=>[...document.querySelectorAll('#stg button')].find(b=>b.textContent===t);
    meetButton('Meeting notes').click();`);
  await sleep(350);
  check(await ev("return meetCalls.length===1&&meetCalls[0].token==='calendar-token'&&document.querySelector('#stg pre').textContent==='<b>Source</b>'"),"meeting click loads exact source");
  await ev(`meetButton('Prepare draft').click(); document.querySelector('#stg select').value='herdr:beta';
    document.querySelector('#stg textarea').value='Edited example'; meetButton('Review draft').click();`);
  check(await ev("return !!meetButton('Review draft')&&!meetClip.length"),"synthetic approval does nothing");
  const clickMeeting=async label=>{
    const [x,y]=await ev(`const b=meetButton(${JSON.stringify(label)}); b.scrollIntoView({block:'nearest'}); const r=b.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]`);
    for(const type of ["mousePressed","mouseReleased"]) await send("Input.dispatchMouseEvent",{type,x,y,button:"left",clickCount:1});
  };
  await clickMeeting("Review draft");
  check(await ev("return document.querySelector('#stgBd').textContent.includes('Copy for Herdr session · beta')&&!meetClip.length"),"exact destination shown before copy");
  await clickMeeting("Copy reviewed draft");
  check(await ev("return meetClip.length===1&&meetClip[0]==='Edited example\\nMeetingAI meeting m2 · action a7 · line 4'&&meetCalls.length===1"),"copy preserves edited text and source");
  await ev("stageHide(false); window.fetch=meetFetch; delete navigator.clipboard; info.meetingai_on=false; info.ambient_calendar=false; return 1");
}

await send("Target.closeTarget", { targetId: t.id }).catch(() => {});
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall pass");
process.exit(fails.length ? 1 : 0);
