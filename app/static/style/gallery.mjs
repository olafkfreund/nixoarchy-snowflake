// Every surface of Nixi with made-up data (#301), for the pictures (gallery.py) and the page test (tests/style_fit.mjs).
//   node gallery.mjs <cdp-port> <page-url> <out-folder> <dark|light> [surface ...]
// Headless Chromium without a GPU only, and never the live Nixi. Motion is reduced and Nixi himself is hidden, so that two
// pictures of the same surface are equal byte for byte unless its look changed.
import { writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export const THEMES = {
  dark: { mode: "dark", background: "#141311", lighter_background: "#1f1d1a", darker_background: "#0c0b0a", foreground: "#f3e9d8", dark_foreground: "#b5a78e", bright_foreground: "#fff6e4", muted: "#8a7d68", selection: "#3a352d", accent: "#e9553a", red: "#c1352f", green: "#7a9a4a", yellow: "#d6903f", blue: "#35767e", cyan: "#5aa0a0" },
  light: { mode: "light", background: "#fbf1c7", lighter_background: "#f2e5bc", darker_background: "#ebdbb2", foreground: "#3c3836", dark_foreground: "#665c54", bright_foreground: "#282828", muted: "#7c6f64", selection: "#d5c4a1", accent: "#b57614", red: "#9d0006", green: "#79740e", yellow: "#b57614", blue: "#076678", cyan: "#427b58" },
};
const ROOM = { dark: "#2b2a28", light: "#dcd2ae" };          // behind him, where the desktop would be
const SKULL = { character: "skull", body: "#8a1f2b", pupL: "#ff8a4c", pupR: "#ff8a4c", whiteL: "#ffe9d6", whiteR: "#ffe9d6", skin: "none" };
const METERS = [{ label: "CPU", pct: 4, text: "8 of 32 threads busy" }, { label: "Memory", pct: 41, text: "19 of 47 GB" }, { label: "Disk", pct: 93, text: "120 GB free" }];
const HOST = { name: "p620", state: "up", badges: [{ k: "gen", v: "412" }], meters: METERS, lists: [{ title: "Failed", items: ["backup.service"], tone: "bad" }] };
const wa = o => ({ from_me: false, sender_name: "Clara Example", at: "14:18", text: "", kind: "text", caption: "", file_name: "", size: 0, edited: false, deleted: false, ...o });
const stage = o => `onEvent(${JSON.stringify({ t: "stage", v: 1, trust: "mechanic", ...o })})`;
const card = o => ({ open: stage(o), box: "#stg" });
const panel = kind => ({ open: `await openPanel('${kind}')`, close: "closePanels()", box: "#panel" });
const tab = name => ({ open: `setEl.classList.add('on'); document.querySelector('#tab-${name}').click()`, close: "closePanels()", box: "#set", w: 460, h: 560 });
const visit = e => `window.fetch=(f=>async(u,o)=>/api\\/(quick|say|tts|visit)/.test(u)?new Response(/quick/.test(u)?JSON.stringify({handled:true,visit:{id:JSON.parse(o.body).request_id,machine:'razer',name:'Razer',q:'load',call:'Razer?'}}):'{}',{status:/tts/.test(u)?204:200}):f(u,o))(window.styleFetch=window.fetch.bind(window)); muted=true; send('ask razer what the load is'); for(let i=0;i<100&&!visit;i++) await new Promise(r=>setTimeout(r,20)); onEvent({t:'visit',id:visit.id,machine:'razer',name:'Razer',q:'load',...${JSON.stringify(e)}})`;
const unvisit = "visitEnd(); window.fetch=window.styleFetch; muted=false; himSet(''); setYou('')";

// name -> how to open it (page JS), how to close it, and the element that is the surface. w, h: the window it is drawn in.
// new: true while origin/main doesn't have it yet, so it has no picture from before
export const SURFACES = {
  commands: card({ kind: "commands", title: "Install Firefox", items: [{ label: "Install it", cmd: "nix profile install nixpkgs#firefox", token: "t1" }, { label: "Or just try it", cmd: "nix run nixpkgs#firefox", token: "t2" }] }),
  facts: card({ kind: "facts", title: "Tides", token: "f1", points: ["Two highs a day", "Two lows a day", "Springs at new moon"], source: "NOAA" }),
  gauges: card({ kind: "gauges", title: "System status", source: "p620", live: true, token: "c1", refresh: "r1", hosts: [HOST] }),
  ci: card({ kind: "headlines", title: "Checks", source: "GitHub", items: [{ title: "Checks failed on main", source: "nixi", at: null, open: "h1", ci: { status: "failure", label: "Failed", tone: "bad", commit: "4f2a9c1" } }] }),
  place: card({ kind: "place", dest: "Central Station, Oslo", mode: "walking", open: "o1", copy: "c1" }),
  video: card({ kind: "video", query: "cats", search: "s1", items: [1, 2, 3].map(i => ({ title: "A quiet morning with cats, part " + i, channel: "Channel", duration: "3:0" + i, play: "p" + i })) }),
  weather: card({ kind: "weather", source: "open-meteo", sky: "rain", heavy: true, temp: 4, feel: 1, wind: 14, dir: "SW", at: "14:32", day: true }),
  calendar: card({ kind: "calendar", open: "o1", at: "09:55", events: [{ when: "10:40", title: "Project review", join: "j1" }, { when: "Wed 11:00", title: "Stand-up", join: "j2" }, { when: "Wed 12:00", title: "Lunch with Clara" }] }),
  status: card({ kind: "status", term: "t0", sys_on: true, failed: ["backup.service"], failed_n: 1, sessions: [{ title: "Fix the login page", status: "working", open: "s0" }, { title: "Write the release notes", status: "waiting", open: "s1" }] }),
  day: card({ kind: "day", wd: "Wednesday", md: "28 Sep", at: "09:55", cal: "ok", next: { when: "10:40", title: "Project review", in: "in 45 min", open: "n1", join: "j1" },
    rows: [["today", "Today", 2, "14:00", false], ["tasks", "Tasks", 3, "overdue", true], ["github", "GitHub", 1, "nixi#12", false]].map(([key, label, n, when, bad]) => ({ key, label, n, st: "ok", items: Array.from({ length: n }, (_, i) => ({ when, title: "Something to do " + (i + 1), bad: bad && i < 1, open: "o" + key + i })) })) }),
  headlines: card({ kind: "headlines", title: "News", source: "3 feeds \u00b7 1 couldn't be reached", copy: "c1", items: [{ title: "Kernel 6.19 released", source: "Hacker News", at: null, open: "h1" }, { title: "Storm crosses the north", source: "BBC News", at: null, open: "h2" }, { title: "Local council budget", source: "The Guardian", at: null }] }),
  mail: card({ kind: "mail", has_prev: false, rows: [{ from: "Ada Lovelace", subject: "Notes for Thursday", at: "09:20", open: "m1" }, { from: "Grace Hopper", subject: "Compiler review", at: "08:02", open: "m2" }] }),
  phone_pick: card({ kind: "phone_call_pick", title: "Which number?", button: "Call", rows: [{ token: "pk1", name: "Ada Lovelace", label: "mobile", masked: "\u20261234" }, { token: "pk2", name: "Grace Hopper", label: "work", masked: "\u20265678" }] }),
  phone_confirm: card({ kind: "phone_call_confirm", title: "Call", token: "cf1", name: "Ada Lovelace", label: "mobile", number: "+4700001234", button: "Call" }),
  wa_chats: card({ kind: "wa_chats", card: "wc1", title: "WhatsApp chats", rows: [{ name: "Clara Example", is_group: false, last_at: "14:20", unread: 2, last_preview: "See you soon", open: "w1" }, { name: "Bram Sample", is_group: false, last_at: "12:05", unread: 0, last_preview: "Thanks!", open: "w2" }] }),
  wa_thread: card({ kind: "wa_thread", card: "wc2", title: "WhatsApp", is_group: false, reply: "r", file: "f", summary: "s", suggest: "g", messages: [wa({ text: "Are we still on for lunch?" }), wa({ from_me: true, sender_name: "Me", at: "14:19", text: "Yes! 12:30 at the usual place" })] }),
  wa_draft: card({ kind: "wa_draft", card: "wc3", title: "WhatsApp reply", draft: "d1", name: "Clara Example", text: "On my way" }),
  visit: { open: visit({ case: "answer", look: SKULL, lines: [{ who: "guest", text: "37 percent processor use, and 13 of 47 gigabytes of memory are free." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer", meters: [{ label: "CPU", pct: 37 }] }] } }), close: unvisit, box: "#stg" },
  visit_long: { open: visit({ case: "answer", look: { ...SKULL, body: "#101318", pupL: "#1c2230", pupR: "#1c2230" }, lines: [{ who: "guest", text: "Drei Dienste sind ausgefallen: datensicherung-taeglich.service, zertifikatserneuerung.service und benutzerverzeichnis-synchronisierung.service. Der Rechner ist seit siebzehn Tagen eingeschaltet, und die Festplatte ist zu dreiundneunzig Prozent belegt." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer", meters: [{ label: "Arbeitsspeicherauslastung", pct: 93 }] }] } }), close: unvisit, box: "#stg" },
  visit_away: { open: visit({ case: "away", lines: [{ who: "me", text: "Razer is on, but its Nixi isn't running." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer" }] } }), close: unvisit, box: "#stg" },
  visit_gone: { open: visit({ case: "gone", lines: [{ who: "me", text: "I can't reach Razer." }] }), close: unvisit, box: "#stg" },
  visit_here: { open: `onEvent(${JSON.stringify({ t: "visited", name: "P620", line: "P620 asked how busy this machine is.", look: SKULL })})`, box: "#stg" },
  tab: { open: stage({ kind: "facts", title: "Tides", token: "f1", points: ["Two highs a day"], source: "NOAA" }) + "; await new Promise(r=>setTimeout(r,400)); stageHide(true)", close: "stageHide(false)", box: "#stgTab" },
  handset: { open: "onEvent({t:'call',id:'c1',gen:1,phase:'ringing',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:['answer','reject'],note:''})", close: "onEvent({t:'call',id:'c1',gen:2,phase:'ended',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:[],note:''}); await new Promise(r=>setTimeout(r,2600))", box: "#handset", want: "callWant[0]" },
  history: panel("history"), memory: panel("memory"), actions: panel("actions"),
  set_look: tab("look"), set_voice: tab("voice"), set_brain: tab("brain"), set_plugins: tab("plugins"), set_phone: tab("phone"), set_more: tab("more"),
  menu: { open: "menu(true)", close: "menu(false)", box: "#menu", whole: true }   /* its buttons stand around a point */,
  typebox: { open: "showAsk?.(); input.value='ask razer what the load is'; input.blur()", close: "input.value=''; hideAsk()", box: "#ask" },
  approve: { open: "onEvent({t:'approve',id:'a1',agent:'codex',tool:'Bash',project:'proj',detail:'nix flake check',say:'Codex wants to run a command',confirm:'click',always:false})", close: "approvalGone('a1')", box: "#appr" },
  grant: { open: "onEvent({t:'grant',id:'g1',scope:'agent-desktop',agent:'Codex',life:'chat',allow:true})", close: "approvalGone('g1')", box: "#appr" },
  caption: { open: "capShow(); setYou('is p620 ok?'); himSet('No failed services. On for 7 days.')", close: "himSet(''); setYou('')", box: "#cap" },
  chip: { open: "tick('14:05 P620 asked if all is well here.')", close: "clearTimeout(chipT); chip.className=''", box: "#chip" },
};

export const sleep = ms => new Promise(r => setTimeout(r, ms));
export async function connect(port, url, mode) {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener("open", r, { once: true }));
  let id = 0; const pend = new Map();
  ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
  const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async js => { const r = await cdp("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text); return r.result?.result?.value; };
  const view = (w, h = 460) => cdp("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await cdp("Page.enable"); await view(340);
  await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await cdp("Page.navigate", { url: url.replace("/#", "/?native=1#") });
  for (let i = 0; i < 60; i++) { await sleep(250); if (await ev("return typeof info==='object'&&!!info&&!!info.look&&typeof onEvent==='function'").catch(() => false)) break; }
  await sleep(1200);
  await ev(`const T=${JSON.stringify(THEMES[mode])}; setInterval(()=>{ nextFidAt=1e15; info.theme=T; info.visit_scene=true; },20); await new Promise(r=>setTimeout(r,60));
    applyLook({...info.look,character:'skull',follow_theme:true}); clearTimeout(chipT); chip.className=''; if(window.setIdle) setIdle('full');
    document.documentElement.style.background='${ROOM[mode]}'; const s=document.createElement('style'); s.textContent='#stage *,#goo{visibility:hidden!important}*{caret-color:transparent!important;transition:none!important}body:not(#x)>*:not(.styled){opacity:0!important}'; document.head.append(s); return 1`);
  // opens a surface and says where it is; `false`: this page has no such surface
  const open = async name => { const s = SURFACES[name]; await view(s.w || 340, s.h || 460); await ev("window.nixiLayout(0,0); stageClose(); return 1"); await sleep(260);
    await ev(s.open + "; return 1"); await sleep(120);
    if (/stgT?|handset/.test(s.box)) { const w = (await ev(`return ${s.want || "stageWant[0]"}`)) || 420; await view(340 + w); await ev("window.nixiLayout(0,0); return 1"); }
    await sleep(650);
    await ev(`document.querySelectorAll('.styled').forEach(e=>e.classList.remove('styled')); let e=document.querySelector('${s.box}'); while(e.parentElement!==document.body) e=e.parentElement; e.classList.add('styled'); return 1`); await sleep(s.wait || 300);
    return ev(`const b=${s.whole ? "{left:24,top:24,width:innerWidth-48,height:innerHeight-58}" : `document.querySelector('${s.box}').getBoundingClientRect()`}, c=getComputedStyle(document.querySelector('${s.box}')); return b.width&&c.visibility!=='hidden'&&+c.opacity>.5?[b.left,b.top,b.width,b.height,innerWidth,innerHeight]:false`); };
  const close = async name => { await ev((SURFACES[name].close || "stageClose()") + "; return 1"); await sleep(320); };
  return { cdp, ev, view, open, close };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [port, url, out, mode, ...only] = process.argv.slice(2), page = await connect(port, url, mode); let bad = 0;
  for (const name of only.length ? only : Object.keys(SURFACES)) {
    try { const b = await page.open(name); if (!b) throw new Error("it is not on the screen");
      const x = Math.max(0, b[0] - 24), y = Math.max(0, b[1] - 24);
      const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x, y, width: Math.min(b[4], b[0] + b[2] + 24) - x, height: Math.min(b[5], b[1] + b[3] + 34) - y, scale: 1 } });
      writeFileSync(`${out}/${name}-${mode}.png`, Buffer.from(r.result.data, "base64"));
    } catch (e) { bad++; console.log("FAIL", mode, name, String(e).slice(0, 200)); }
    await page.close(name).catch(() => {});
  }
  process.exit(bad ? 1 : 0);
}
