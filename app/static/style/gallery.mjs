// Every surface of Nixi with made-up data (#301), for the pictures (gallery.py) and the page test (tests/style_fit.mjs).
//   node gallery.mjs <cdp-port> <page-url> <out-folder> <dark|light> [surface ...]
// Headless Chromium without a GPU only, and never the live Nixi. Motion is reduced and Nixi himself is hidden, so that two
// pictures of the same surface are equal byte for byte unless its look changed.
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export const THEMES = {
  dark: { mode: "dark", background: "#141311", lighter_background: "#1f1d1a", darker_background: "#0c0b0a", foreground: "#f3e9d8", dark_foreground: "#b5a78e", bright_foreground: "#fff6e4", muted: "#8a7d68", selection: "#3a352d", accent: "#e9553a", red: "#c1352f", green: "#7a9a4a", yellow: "#d6903f", blue: "#35767e", cyan: "#5aa0a0" },
  light: { mode: "light", background: "#fbf1c7", lighter_background: "#f2e5bc", darker_background: "#ebdbb2", foreground: "#3c3836", dark_foreground: "#665c54", bright_foreground: "#282828", muted: "#7c6f64", selection: "#d5c4a1", accent: "#b57614", red: "#9d0006", green: "#79740e", yellow: "#b57614", blue: "#076678", cyan: "#427b58" },
};
const ROOM = { dark: "#2b2a28", light: "#dcd2ae" };          // behind him, where the desktop would be
const SKULL = { character: "skull", body: "#8a1f2b", pupL: "#ff8a4c", pupR: "#ff8a4c", whiteL: "#ffe9d6", whiteR: "#ffe9d6", skin: "none" };
const METERS = [{ label: "CPU", pct: 4, text: "8 of 32 threads busy", tone: "ok" }, { label: "Memory", pct: 41, text: "19 of 47 GB", tone: "ok" }, { label: "Disk", pct: 93, text: "120 GB free", tone: "bad" }];
const LONG = "Sicherungskopie der Benutzerverzeichnisse und der Datenbank, bevor das neue System am Donnerstagabend eingeschaltet wird";
const MAIL = [{ from: "Ada Lovelace", account: "ada@example.com", age: "5 min", subject: "Notes for Thursday", hear: "h1", reply: "r1" }, { from: "Grace Hopper", account: "ada@example.com", age: "2 h", subject: "Compiler review", hear: "h2", reply: "r2" }];
const HOST = { name: "p620", state: "up", badges: [{ k: "gen", v: "412" }], meters: METERS, lists: [{ title: "Failed", items: ["backup.service"], tone: "bad" }] };
const wa = o => ({ from_me: false, sender_name: "Clara Example", at: "14:18", text: "", kind: "text", caption: "", file_name: "", size: 0, edited: false, deleted: false, ...o });
// (any picture will do: black squares on white)
const QR = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="21" height="21"><path fill="#fff" d="M0 0h21v21H0z"/><path d="M0 0h7v7H0zM14 0h7v7h-7zM0 14h7v7H0zM9 2h3v3H9zM8 8h5v2H8zM15 9h4v2h-4zM9 13h2v6H9zM13 15h6v2h-6z"/></svg>');
const stage = o => `onEvent(${JSON.stringify({ t: "stage", v: 1, trust: "mechanic", ...o })})`;
const card = o => ({ open: stage(o), box: "#stg" });
const sky = (day, o) => ({ open: `window.__day=SIT.day; SIT.day=${day}; ` + stage({ kind: "weather", source: "open-meteo", at: "14:32", ...o }), close: "SIT.day=window.__day; stageClose()", box: "#stg" });
const panel = kind => ({ open: `await openPanel('${kind}')`, close: "closePanels()", box: "#panel" });
// another machine's question, in the server's own words
const asks = code => { const all = JSON.parse(readFileSync(new URL(`../../lang/${code}.json`, import.meta.url))), say = k => all.lines["visit." + k].replaceAll("{machine}", "P620");
  return { open: `onEvent(${JSON.stringify({ t: "visit_ask", id: "v" + code, cmd: "suspend", name: "P620", q: say("ask_suspend"), note: say("note_suspend") + " " + say("ask_busy"), hint: say("ask_hint") })})`, close: `approvalGone('v${code}')`, box: "#appr" }; };
const tab = name => ({ open: `setEl.classList.add('on'); document.querySelector('#tab-${name}').click()`, close: "closePanels()", box: "#set", w: 460, h: 560 });
const visit = e => `window.fetch=(f=>async(u,o)=>/api\\/(quick|say|tts|visit)/.test(u)?new Response(/quick/.test(u)?JSON.stringify({handled:true,visit:{id:JSON.parse(o.body).request_id,machine:'razer',name:'Razer',q:'load',call:'Razer?'}}):'{}',{status:/tts/.test(u)?204:200}):f(u,o))(window.styleFetch=window.fetch.bind(window)); muted=true; send('ask razer what the load is'); for(let i=0;i<100&&!visit;i++) await new Promise(r=>setTimeout(r,20)); onEvent({t:'visit',id:visit.id,machine:'razer',name:'Razer',q:'load',...${JSON.stringify(e)}}); clearInterval(visit.watch)`;   // it would close by itself, on a busy computer before the picture
const unvisit = "visitEnd(); window.fetch=window.styleFetch; muted=false; himSet(''); setYou('')";

const DAYLONG = { kind: "day", wd: "Donnerstag", md: "31. Dezember", at: "09:55", cal: "ok", next: { when: "10:40", title: LONG, in: "in 45 min", open: "n1", join: "j1" },
  rows: [["today", "Today", "stale@09:30"], ["tasks", "Tasks", "ok"], ["github", "GitHub", "ok"]].map(([key, label, st]) => ({ key, label, st, n: 12, items: [1, 2, 3, 4, 5].map(i => ({ when: "overdue", title: LONG, bad: i < 2, open: "o" + key + i })) })) };
// the page asks for its state every 30 seconds, and a note closes when MeetingAI is off: that answer says it is on
const meeting = note => ({ open: `info.meetingai_on=info.ambient_calendar=true; window.fetch=(f=>async(u,o)=>u.includes('meeting/note')?new Response(JSON.stringify(${JSON.stringify(note)})):/api\\/state/.test(u)?new Response(JSON.stringify({...await (await f(u,o)).json(),meetingai_on:true,ambient_calendar:true})):f(u,o))(window.styleFetch=window.fetch.bind(window)); ` + stage({ kind: "meeting_note", title: "Project review", ref: {} }), close: "stageClose(); window.fetch=window.styleFetch", box: "#stg" });

// The key is the surface's name in surfaces.md, with _ for a colon; key__variant is one more picture of it.
// The page hides some parts again at once while their feature is off: hold() keeps one on the screen, drop() lets go
const hold = q => `{ const e=document.querySelector('${q}'); e.removeAttribute('hidden'); Object.defineProperty(e,'hidden',{get:()=>false,set(){},configurable:true}); }`;
const drop = q => `{ const e=document.querySelector('${q}'); delete e.hidden; e.hidden=true; }`;
// name -> how to open it (page JS), how to close it, and the element that is the surface. w, h: the window it is drawn in.
// after: what to press once it has loaded. new: true while origin/main doesn't have it yet, so it has no picture from before
export const SURFACES = {
  // these two first: they stay away for some seconds after an answer or an event
  code: { open: "info.bridge=false; info.code_panel=true; busy=true; CP.result({id:'c1',text:'all checks passed',is_error:false}); CP.tool({t:'tool',id:'c1',name:'Bash',input:{command:'nix flake check',description:'Check the flake'}}); await new Promise(r=>setTimeout(r,900))", close: "busy=false; CP.done(); await new Promise(r=>setTimeout(r,900))", box: "#code", w: 800 },
  mailPop: { open: "mailPop({key:'k1',app:'mail',summary:'Notes for Thursday',category:'mail',title:'Ada Lovelace'}); await new Promise(r=>setTimeout(r,900))", close: "mailPopClear()", box: "#mailPop", w: 800 },
  commands: card({ kind: "commands", title: "Install Firefox", items: [{ label: "Install it", cmd: "nix profile install nixpkgs#firefox", token: "t1" }, { label: "Or just try it", cmd: "nix run nixpkgs#firefox", token: "t2" }] }),
  commands__long: card({ kind: "commands", trust: "guide", has_prev: true, title: LONG, items: [1, 2, 3, 4].map(i => ({ label: LONG, cmd: "nix run github:example/" + "a-very-long-name-".repeat(6) + i + " -- --all", token: "t" + i })) }),
  facts: card({ kind: "facts", title: "Tides", token: "f1", points: ["Two highs a day", "Two lows a day", "Springs at new moon"], source: "NOAA" }),
  facts__long: card({ kind: "facts", title: LONG, has_prev: true, token: "f1", points: [1, 2, 3, 4, 5].map(i => i + ". " + LONG), source: LONG }),
  free: { ...card({kind:"free", title:"Machine load", source:"Read at 14:05", label:"least busy", best:0, hosts:[{name:"razer", look:SKULL, meters:METERS.slice(0,2)}, {name:"p620", reason:"Waiting for a reading…"}]}), new:true },
  free__long: { ...card({kind:"free", title:"Machine load", source:"Read at 14:05", label:"least busy", best:0, hosts:Array.from({length:6},(_,i)=>({name:i?"desktop-with-a-long-host-name-"+i:"razer", look:i%2?null:SKULL, meters:METERS.slice(0,2)}))}), new:true },
  gauges: card({ kind: "gauges", title: "System status", source: "p620", live: true, token: "c1", refresh: "r1", hosts: [HOST] }),
  gauges__long: card({ kind: "gauges", title: LONG, has_prev: true, source: LONG, live: true, token: "c1", refresh: "r1", hosts: [
    { ...HOST, badges: [{ k: "gen", v: "412" }, { k: "rev", v: "\u2260 f00baa1", tone: "warn" }], meters: [{ label: "Arbeitsspeicherauslastung", pct: 100, tone: "bad", text: "nur noch 120 MB von 64 GB frei" }, { label: "NET\u2193", pct: null, text: "1.2 kB/s" }, { label: "CPU", pct: 71, tone: "warn", text: "22 of 32 threads busy" }], lists: [{ title: "Failed", items: ["benutzerverzeichnis-synchronisierung-taeglich.service"], tone: "bad" }] },
    { ...HOST, name: "razer" }, { name: "p510", state: "stale", badges: [], meters: [], lists: [] }, { name: "t480", state: "down", badges: [{ k: "last", v: "14:20" }], meters: [], lists: [] }] }),
  headlines__ci: card({ kind: "headlines", title: "Checks", source: "GitHub", items: [{ title: "Checks failed on main", source: "nixi", at: null, open: "h1", ci: { status: "failure", label: "Failed", tone: "bad", commit: "4f2a9c1" } }] }),
  headlines__ci_long: card({ kind: "headlines", title: LONG, has_prev: true, items: [{ title: LONG, source: "github.com/example/" + "a-very-long-name-".repeat(5), at: null, open: "h1", ci: { status: "running", label: LONG, tone: "pending", commit: "4f2a9c1" } }], copy: "c1" }),
  headlines__long: card({ kind: "headlines", title: LONG, has_prev: true, source: LONG, copy: "c1", items: [1, 2, 3].map(i => ({ title: LONG, source: "Verwaltung der Nachrichten " + i, at: null, open: "h" + i })) }),
  headlines__clips: card({ kind: "headlines", title: "News", source: "3 feeds", copy: "c1", items: [{ title: "Kernel 6.19 released", source: "Hacker News", at: null, open: "h1" }], clips: [1, 2].map(i => ({ title: i > 1 ? LONG : "World roundup", channel: "BBC News", duration: "4:1" + i, play: "p" + i, thumb: "none" })) }),
  place: card({ kind: "place", dest: "Central Station, Oslo", mode: "walking", open: "o1", copy: "c1" }),
  video: card({ kind: "video", query: "cats", search: "s1", items: [1, 2, 3].map(i => ({ title: "A quiet morning with cats, part " + i, channel: "Channel", duration: "3:0" + i, play: "p" + i })) }),
  place__long: card({ kind: "place", has_prev: true, dest: LONG + ", " + LONG, mode: "public transport", from: LONG, open: "o1", copy: "c1" }),
  place__unset: card({ kind: "place", unset: "work" }),
  video__long: card({ kind: "video", has_prev: true, query: LONG, search: "s1", items: [1, 2, 3].map(i => ({ title: LONG, channel: "Verwaltung der Nachrichten", duration: "1:03:0" + i, play: "p" + i })) }),
  video__none: card({ kind: "video", query: "cats", search: "s1", items: [] }),
  weather: sky(true, { sky: "partly", temp: 14, feel: 12, wind: 14, dir: "SW" }),
  weather__night: sky(false, { sky: "clear", temp: 4, feel: 1, wind: 14, dir: "SW" }),
  weather__long: sky(true, { sky: "rain", heavy: true, temp: -14, feel: -21, wind: 104, dir: "south-west", at: "Donnerstag, 31. Dezember, 14:32" }),
  weather__snow: sky(false, { sky: "snow", temp: -4, feel: -11, wind: 24, dir: "N" }),
  weather__none: { ...card({ kind: "weather", empty: true, off: true }) },
  calendar: card({ kind: "calendar", open: "o1", at: "09:55", events: [{ when: "10:40", title: "Project review", join: "j1" }, { when: "Wed 11:00", title: "Stand-up", join: "j2" }, { when: "Wed 12:00", title: "Lunch with Clara" }] }),
  calendar__long: card({ kind: "calendar", open: "o1", at: "09:55", has_prev: true, events: [1, 2, 3, 4].map(i => ({ when: "Donnerstag 1" + i + ":00", title: LONG, join: "j" + i })) }),
  status: card({ kind: "status", term: "t0", sys_on: true, failed: ["backup.service"], failed_n: 1, sessions: [{ title: "Fix the login page", status: "working", open: "s0" }, { title: "Write the release notes", status: "waiting", open: "s1" }] }),
  status__long: card({ kind: "status", term: "t0", sys_on: true, failed: [1, 2, 3, 4, 5].map(i => `benutzerverzeichnis-synchronisierung-${i}.service`), failed_n: 9, sessions: [1, 2, 3, 4].map(i => ({ title: LONG, status: "waiting for an answer", open: "s" + i })) }),
  day__long: card(DAYLONG),
  day__list: { open: stage(DAYLONG) + "; document.querySelectorAll('#stg .rw')[1].click()", box: "#stg" },
  day: card({ kind: "day", wd: "Wednesday", md: "28 Sep", at: "09:55", cal: "ok", next: { when: "10:40", title: "Project review", in: "in 45 min", open: "n1", join: "j1" },
    rows: [["today", "Today", 2, "14:00", false], ["tasks", "Tasks", 3, "overdue", true], ["github", "GitHub", 1, "nixi#12", false]].map(([key, label, n, when, bad]) => ({ key, label, n, st: "ok", items: Array.from({ length: n }, (_, i) => ({ when, title: "Something to do " + (i + 1), bad: bad && i < 1, open: "o" + key + i })) })) }),
  headlines: card({ kind: "headlines", title: "News", source: "3 feeds \u00b7 1 couldn't be reached", copy: "c1", items: [{ title: "Kernel 6.19 released", source: "Hacker News", at: null, open: "h1" }, { title: "Storm crosses the north", source: "BBC News", at: null, open: "h2" }, { title: "Local council budget", source: "The Guardian", at: null }] }),
  mail: card({ kind: "mail", has_prev: false, rows: MAIL }),
  mail__long: card({ kind: "mail", rows: [1, 2, 3, 4].map(i => ({ from: "Verwaltung der Benutzerverzeichnisse <verwaltung@example.com>", account: "benutzerverzeichnis@example.com", age: "2 h", subject: LONG, hear: "h" + i, reply: "r" + i })) }),
  mail__reply: { open: stage({ kind: "mail", rows: MAIL }) + `; document.querySelectorAll('#stg .it')[1].querySelectorAll('button')[1].click(); { const c=mailCard, d=c.el; c.ta.value='Yes, noon works.'; mailReview(c,d.querySelector('.mrev'),d.querySelector('.mmsg'),{draft:'d1',account:'ada@example.com',to:['reply@example.com'],cc:[],subject:'Re: Compiler review',body:'Yes, noon works.',from:'grace@example.com',reply_to_differs:true}); d.scrollIntoView(); document.activeElement.blur(); }`, box: "#stg" },
  phone_call_pick: card({ kind: "phone_call_pick", title: "Which number?", button: "Call", rows: [{ token: "pk1", name: "Ada Lovelace", label: "mobile", masked: "\u20261234" }, { token: "pk2", name: "Grace Hopper", label: "work", masked: "\u20265678" }] }),
  phone_call_confirm: card({ kind: "phone_call_confirm", title: "Call", token: "cf1", name: "Ada Lovelace", label: "mobile", number: "+4700001234", button: "Call" }),
  wa_chats: card({ kind: "wa_chats", card: "wc1", title: "WhatsApp chats", rows: [{ name: "Clara Example", is_group: false, last_at: "14:20", unread: 2, last_preview: "See you soon", open: "w1" }, { name: "Bram Sample", is_group: false, last_at: "12:05", unread: 0, last_preview: "Thanks!", open: "w2" }] }),
  wa_thread: card({ kind: "wa_thread", card: "wc2", title: "WhatsApp", is_group: false, reply: "r", file: "f", summary: "s", suggest: "g", messages: [wa({ from_me: true, sender_name: "Me", at: "14:19", text: "Yes! 12:30 at the usual place" }), wa({ text: "Are we still on for lunch?" })] }),
  wa_draft: card({ kind: "wa_draft", card: "wc3", title: "WhatsApp reply", draft: "d1", name: "Clara Example", text: "On my way" }),
  visit: { open: visit({ case: "answer", look: SKULL, lines: [{ who: "guest", text: "37 percent processor use, and 13 of 47 gigabytes of memory are free." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer", meters: [{ label: "CPU", pct: 37 }] }] } }), close: unvisit, box: "#stg" },
  visit__long: { open: visit({ case: "answer", look: { ...SKULL, body: "#101318", pupL: "#1c2230", pupR: "#1c2230" }, lines: [{ who: "guest", text: "Drei Dienste sind ausgefallen: datensicherung-taeglich.service, zertifikatserneuerung.service und benutzerverzeichnis-synchronisierung.service. Der Rechner ist seit siebzehn Tagen eingeschaltet, und die Festplatte ist zu dreiundneunzig Prozent belegt." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer", meters: [{ label: "Arbeitsspeicherauslastung", pct: 93 }] }] } }), close: unvisit, box: "#stg" },
  visit__away: { open: visit({ case: "away", lines: [{ who: "me", text: "Razer is on, but its Nixi isn't running." }], card: { v: 1, kind: "gauges", title: "Razer", hosts: [{ ...HOST, name: "razer" }] } }), close: unvisit, box: "#stg" },
  visit__gone: { open: visit({ case: "gone", lines: [{ who: "me", text: "I can't reach Razer." }] }), close: unvisit, box: "#stg" },
  visit__here: { open: `onEvent(${JSON.stringify({ t: "visited", name: "P620", line: "P620 asked how busy this machine is.", look: SKULL })})`, box: "#stg" },
  why: { ...card({ kind: "why", own: true, title: "Written by Claude on Razer", text: "The processor was busy and hot when the readings were taken. That may explain why the fan sped up.", rows: ["CPU 92%", "CPU 86 °C", "3100 RPM"], source: "Read at 14:05" }), new: true },
  why__long: { ...card({ kind: "why", own: true, title: "Odpowiedź napisana przez Claude na Home-server", text: "W chwili pomiaru procesor był mocno obciążony i miał wysoką temperaturę. Wentylator mógł przyspieszyć, żeby go schłodzić.\n\nOdczyt pokazuje tylko jeden moment. Nie da się z niego ustalić, czy temperatura i obroty od dłuższego czasu utrzymują się na tym poziomie.", rows: ["CPU 92%", "RAM 73%", "CPU 86 °C", "GPU 67 °C", "3100 RPM", "3000 RPM", "1200 RPM", "render-worker01 52%", "compiler-test02 23%", "desktop-shell03 12%"], source: "Odczyt z 14:05" }), new: true },
  stgTab: { open: stage({ kind: "facts", title: "Tides", token: "f1", points: ["Two highs a day"], source: "NOAA" }) + "; await new Promise(r=>setTimeout(r,400)); stageHide(true)", close: "stageHide(false)", box: "#stgTab" },
  handset: { open: "onEvent({t:'call',id:'c1',gen:1,phase:'ringing',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:['answer','reject'],note:''})", close: "onEvent({t:'call',id:'c1',gen:2,phase:'ended',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:[],note:''}); await new Promise(r=>setTimeout(r,2600))", box: "#handset", want: "callWant[0]" },
  panel_history: panel("history"),
  panel_memory: panel("memory"),
  panel_memory__saved: { ...panel("memory"), open: "info.bridge=true; await openPanel('memory'); window.styleFetch=window.fetch; window.fetch=async()=>new Response('{\"added\":true}'); document.querySelector('#memNew').value='Vim'; document.querySelector('#memAdd').click()", close: "window.fetch=window.styleFetch; info.bridge=false; closePanels()" },
  panel_actions: panel("actions"),
  panel_plugins: panel("plugins"),
  panel_reply: { ...panel("reply"), open: "lastAnswer='## Tides\\n\\nTwo highs a day.\\n\\n```bash\\nnix flake check\\n```'; await openPanel('reply')" },
  set_look: tab("look"),
  set_voice: tab("voice"),
  set_voice__error: { ...tab("voice"), after: "document.querySelector('#langErr').textContent='The speech model could not be downloaded.'", close: "document.querySelector('#langErr').textContent=''; closePanels()" },
  set_brain: tab("brain"),
  set_plugins: tab("plugins"),
  set_plugins__rows: { ...tab("plugins"), after: "plugRender({items:[{id:'a',name:'Tides',version:'1.2',source:'folder',error:'plugin.json is not valid',caps:['Reads the web']},{id:'b',name:'Notes',version:'2.0',source:'folder',enabled:true,note:'Waits for a newer Nixi',caps:['Shows a card'],config:'2 values',config_note:'one is missing'}]})", close: "plugRender({items:[]}); closePanels()" },
  set_phone: tab("phone"),
  set_more: tab("more"),
  menu: { open: "menu(true)", close: "menu(false)", box: "#menu", whole: true }   /* its buttons stand around a point */,
  ask__empty: { open: "showAsk?.(); input.value=''; input.blur()", close: "hideAsk()", box: "#ask" },
  ask: { open: "showAsk?.(); input.value='ask razer what the load is'; input.blur()", close: "input.value=''; hideAsk()", box: "#ask" },
  appr: { open: "onEvent({t:'approve',id:'a1',agent:'codex',tool:'Bash',project:'proj',detail:'nix flake check',say:'Codex wants to run a command',confirm:'click',always:false})", close: "approvalGone('a1')", box: "#appr" },
  appr__long: { open: `onEvent({t:'approve',id:'a2',agent:'codex',tool:'Bash',project:'a-project-with-a-long-name',beyond:true,beyond_text:'This can reach beyond this computer.',detail:Array.from({length:60},(_,i)=>'step '+(i+1)+': nix build .#nixosConfigurations.example.config.system.build.toplevel --no-link').join('\\n'),say:'',confirm:'click',always:true})`, close: "approvalGone('a2')", box: "#appr" },
  appr__signin: { open: "onEvent({t:'signin',id:'s1',phase:'ask',app:'Firefox',title:'Sign in to your account',host:'accounts.example.com',reason:'The page needs you to sign in.'})", close: "signinEnd(null)", box: "#appr" },
  appr__signin_lent: { open: "onEvent({t:'signin',id:'s2',phase:'lent',app:'Firefox',title:'Sign in to your account',host:'accounts.example.com',reason:''})", close: "signinEnd(null)", box: "#appr" },
  appr__visit_nb: asks("nb"),
  appr__visit_pl: asks("pl"),
  appr__grant: { open: "onEvent({t:'grant',id:'g1',scope:'agent-desktop',agent:'Codex',life:'chat',allow:true})", close: "approvalGone('g1')", box: "#appr" },
  cap: { open: "capShow(); setYou('is p620 ok?'); himSet('No failed services. On for 7 days.')", close: "himSet(''); setYou('')", box: "#cap" },
  chip__work: { open: "chipT=null; busy=true; workT0=performance.now(); workWhat='reading app.py'; workChip()", close: "busy=false; workChip()", box: "#chip" },
  chip: { open: "tick('14:05 P620 asked if all is well here.')", close: "clearTimeout(chipT); chip.className=''", box: "#chip" },
  stg: { ...card({ kind: "facts", title: "Tides", token: "f1", has_prev: true, points: ["Two highs a day"], source: "NOAA" }) },
  meeting_note: meeting({ state: "ready", id: "m1", title: "Project review", text: "We agreed on the date. Ada writes the summary.", choices: [], items: [{ id: 1, text: "Send the summary", source_line: 2 }] }),
  meeting_note__long: meeting({ state: "ready", id: "m1", title: LONG, text: (LONG + ". ").repeat(6), choices: [], sessions: [], items: [1, 2].map(i => ({ id: i, text: LONG, source_line: i })) }),
  meeting_note__draft: { ...meeting({ state: "ready", id: "m1", title: "Project review", text: "We agreed on the date.", choices: [], sessions: ["review"], items: [{ id: 1, text: "Send the summary", source_line: 2 }] }), after: "[...document.querySelectorAll('#stg .sb')].find(b=>b.textContent==='Prepare draft').click()" },
  phone_pick: card({ kind: "phone_pick", title: "Which phone?", do: "ring", ring_label: "Ring", send_label: "Send", devices: [{ id: "d1", name: "Pixel" }, { id: "d2", name: "Tablet" }] }),
  phone_sms: card({ kind: "phone_sms", title: "New texts", reply_label: "Reply", rows: [{ name: "Ada Lovelace", last: "See you at ten", reply: "r1" }] }),
  phone_threads: card({ kind: "phone_threads", title: "Texts", reply_label: "Reply", open_label: "Open", rows: [{ name: "Ada Lovelace", last: "See you at ten", reply: "r1", open: "o1" }, { name: "Grace Hopper", last: "Thanks!", reply: "r2", open: "o2" }] }),
  phone_thread: card({ kind: "phone_thread", title: "Ada Lovelace", reply_label: "Reply", reply: "r1", messages: [{ name: "Ada Lovelace", body: "See you at ten" }, { outgoing: true, name: "Me", body: "On my way" }] }),
  phone_notes: card({ kind: "phone_notes", title: "On your phone", reply_label: "Reply", rows: [{ title: "Lunch?", app: "Messages", text: "Are we still on for lunch?", reply: "r1" }] }),
  phone_note_draft: card({ kind: "phone_note_draft", title: "Reply", app: "Messages", app_title: "Lunch?", text: "Yes, at noon", draft: "d1", send_label: "Send" }),
  phone_missed: card({ kind: "phone_missed", title: "Missed call", name: "Ada Lovelace", reply: "r1", reply_label: "Text back" }),
  phone_draft: card({ kind: "phone_draft", title: "Text", draft: "d1", name: "Ada Lovelace", number: "+4700001234", text: "On my way", send_label: "Send" }),
  phone_call_gateway: card({ kind: "phone_call_gateway", title: "Which phone?", button: "Call", rows: [{ token: "g1", name: "Pixel", label: "", masked: "\u20261111" }] }),
  phone_screen: card({ kind: "phone_screen", title: "Phone screen", text: "Inbox\n3 unread", from_phone: true }),
  wa_pair: card({ kind: "wa_pair", card: "wc4", title: "Pair WhatsApp", state: "unpaired" }),
  wa_file: card({ kind: "wa_file", card: "wc5", title: "Send file on WhatsApp", draft: "f1", name: "Clara Example", file_name: "report.pdf", size: 2048, text: "Here is the file" }),
  wa_summary: card({ kind: "wa_summary", card: "wc6", title: "WhatsApp summary", text: "They agreed to meet at 15:00.", suggested: true, reply: "r1" }),
  phone_pick__long: card({ kind: "phone_pick", title: LONG, has_prev: true, do: "ring", ring_label: "Zadzwoń na ten telefon", send_label: "Send", devices: [1, 2, 3, 4].map(i => ({ id: "d" + i, name: LONG })) }),
  phone_sms__long: card({ kind: "phone_sms", title: LONG, has_prev: true, reply_label: "Odpowiedz", rows: [1, 2, 3].map(i => ({ name: LONG, last: LONG, reply: "r" + i })) }),
  phone_threads__long: card({ kind: "phone_threads", title: LONG, has_prev: true, reply_label: "Odpowiedz", open_label: "Otwórz rozmowę", rows: [1, 2, 3].map(i => ({ name: LONG, last: LONG, reply: "r" + i, open: "o" + i })) }),
  phone_thread__long: card({ kind: "phone_thread", title: LONG, has_prev: true, reply_label: "Odpowiedz", reply: "r1", messages: [1, 2, 3].map(i => ({ outgoing: i === 2, name: LONG, body: LONG + " https://example.com/" + "a-very-long-name-".repeat(5) })) }),
  phone_notes__long: card({ kind: "phone_notes", title: LONG, has_prev: true, reply_label: "Odpowiedz", rows: [1, 2, 3].map(i => ({ title: LONG, app: "Verwaltung der Nachrichten", text: LONG, reply: "r" + i })) }),
  phone_note_draft__long: card({ kind: "phone_note_draft", title: LONG, has_prev: true, app: "Verwaltung der Nachrichten", app_title: LONG, text: LONG, draft: "d1", send_label: "Wyślij odpowiedź" }),
  phone_missed__long: card({ kind: "phone_missed", title: LONG, has_prev: true, name: LONG, reply: "r1", reply_label: "Odpowiedz wiadomością" }),
  phone_draft__long: card({ kind: "phone_draft", title: LONG, has_prev: true, draft: "d1", name: LONG, number: "+4700001234", text: LONG, send_label: "Wyślij" }),
  phone_call_gateway__long: card({ kind: "phone_call_gateway", title: LONG, has_prev: true, button: "Zadzwoń", rows: [1, 2, 3].map(i => ({ token: "g" + i, name: LONG, label: "", masked: "\u20261111" })) }),
  phone_call_pick__long: card({ kind: "phone_call_pick", title: LONG, has_prev: true, button: "Zadzwoń", rows: [1, 2, 3].map(i => ({ token: "p" + i, name: LONG, label: "mobile", masked: "\u20261234" })) }),
  phone_call_confirm__long: card({ kind: "phone_call_confirm", title: LONG, has_prev: true, token: "cf1", name: LONG, label: "mobile", number: "+4700001234", button: "Zadzwoń" }),
  phone_screen__long: card({ kind: "phone_screen", title: LONG, has_prev: true, text: (LONG + "\n").repeat(9), from_phone: true }),
  wa_pair__code: card({ kind: "wa_pair", card: "wc8", title: "Pair WhatsApp", state: "pairing", png: QR }),
  wa_chats__long: card({ kind: "wa_chats", card: "wc9", title: LONG, has_prev: true, rows: [1, 2, 3, 4, 5, 6, 7, 8].map(i => ({ name: i + " " + LONG, is_group: i === 2, last_at: "31/12/2026", unread: i % 2 ? 128 : 0, last_preview: LONG, open: "w" + i })) }),
  wa_thread__group: card({ kind: "wa_thread", card: "wc10", title: "Climbing club", is_group: true, reply: "r", messages: ["Ada Lovelace", "Grace Hopper", "Alan Turing", "Katherine Johnson", "Linus Pauling", "Mary Shelley"].map((n, i) => wa({ sender_name: n, text: "Who brings the rope?", at: "14:1" + i })).concat(wa({ from_me: true, sender_name: "Me", at: "14:19", text: "I do" })).reverse() })   /* newest first, as the bridge sends them */,
  wa_thread__long: card({ kind: "wa_thread", card: "wc11", title: LONG, has_prev: true, is_group: false, reply: "r", file: "f", summary: "s", suggest: "g", messages: [wa({ text: LONG, at: "31/12/2026", edited: true }), wa({ from_me: true, text: LONG + " https://example.com/" + "a-very-long-name-".repeat(5) }), wa({ kind: "audio", voice: true, file_name: "benutzerverzeichnis".repeat(5) + ".ogg", size: 20480, download: "dl1", play: "pl1", caption: LONG }), wa({ kind: "audio", voice: true, download: "dl2", play: "pl2" }), wa({ deleted: true })] }),
  wa_draft__long: card({ kind: "wa_draft", card: "wc12", title: LONG, has_prev: true, draft: "d1", group: true, name: LONG, text: LONG, send_label: "Wyślij do grupy" }),
  wa_file__long: card({ kind: "wa_file", card: "wc13", title: LONG, has_prev: true, draft: "f2", name: LONG, file_name: "benutzerverzeichnis-".repeat(5) + "2026.pdf", size: 20480, text: LONG, choose_label: "Wybierz inny plik", send_label: "Wyślij plik" }),
  wa_summary__long: card({ kind: "wa_summary", card: "wc14", title: LONG, has_prev: true, text: (LONG + ". ").repeat(6), suggested: true, reply: "r1", use_label: "Użyj jako odpowiedzi" }),
  wa_new__long: card({ kind: "wa_new", card: "wc15", title: LONG, has_prev: true, name: LONG, open: "o1", open_label: "Otwórz rozmowę" }),
  wa_new: card({ kind: "wa_new", card: "wc7", title: "New WhatsApp message: open?", name: "Clara Example", open: "o1" }),
  guideOffer: { open: "capShow(); himSet('I need Mechanic for that.'); showGuideOffer(); guideOfferEl.hidden=false; cap.classList.remove('off')", close: "hideGuideOffer(); himSet('')", box: "#plate", h: 620 },
  plugCons: { open: "setEl.classList.add('on'); document.querySelector('#tab-plugins').click(); await new Promise(r=>setTimeout(r,250)); plugConsent({id:'tides',sha256:'0',name:'Tides',what:'Shows the tides.',runs:'tides.py',network:true}); document.querySelector('#plugCons').scrollIntoView()", close: "plugConsent(null); closePanels()", box: "#plugCons", w: 460, h: 560 },
  consentCard__long: { open: `onEvent({t:'consent',nonce:'n2',receivers:['Codex','${LONG}','A video tool','Another tool with a name of its own','x'.repeat(60)],new:['${LONG}','x'.repeat(60)]})`, close: "consentLapse(pendingConsent)", box: "#consentCard" },
  consentCard: { open: "onEvent({t:'consent',nonce:'n1',receivers:['Codex','A video tool'],new:['A video tool']})", close: "consentLapse(pendingConsent)", box: "#consentCard" },
  pwbox: { open: "askPass({id:'p1'})", close: "pwClose()", box: "#pwbox" },
  lock: { open: "lockShow()", close: "lockEl.remove(); lockEl=null", box: "#lock" },
  musChip: { open: hold("#musChip"), close: drop("#musChip"), box: "#musChip" },
  musCard: { open: hold("#musCard"), close: drop("#musCard"), box: "#musCard" },
  remChip: { open: "remEl.hidden=false; remUntil=1e15", close: "remClose()", box: "#remChip" },
  phoneDone: { open: hold("#phoneDone") + "document.querySelector('#phoneDone').textContent='Tell my phone when done'", close: drop("#phoneDone"), box: "#phoneDone" },
  atts: { open: "showAsk?.(); atts.push({kind:'clip',label:'clipboard'}); renderAtts(); input.blur()", close: "atts.length=0; renderAtts(); hideAsk()", box: "#atts" },
  wk: { open: "capShow(); himSet('One moment.'); document.querySelector('#wk').textContent='working: Bash'", close: "document.querySelector('#wk').textContent=''; himSet('')", box: "#wk" },
  moreB: { open: "busy=true; capShow(); himSet('Two highs a day.'); moreEl.classList.add('on')", close: "busy=false; moreEl.classList.remove('on'); himSet('')", box: "#moreB" },
  nixiB: { open: "busy=true; document.body.classList.add('nixi'); capShow(); himSet('Two highs a day.'); nixiEl.classList.add('on')", close: "busy=false; document.body.classList.remove('nixi'); nixiEl.classList.remove('on'); himSet('')", box: "#nixiB" },
  mirBar: { open: "document.querySelector('#mirBar').style.cssText='display:flex;left:20px;top:200px;width:300px'", close: "document.querySelector('#mirBar').style.cssText=''", box: "#mirBar" },
  barPill: { open: "document.body.classList.add('bar','e-top')", close: "document.body.classList.remove('bar','e-top')", box: "#barPill" },
  callPill: { open: "document.body.classList.add('bar'); onEvent({t:'call',id:'c2',gen:1,phase:'ringing',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:['answer','reject'],note:''})", close: "onEvent({t:'call',id:'c2',gen:2,phase:'ended',path:'host',who:'Ada Lovelace',number:null,answered_at:null,audio_here:false,muted:false,volume:null,keys:[],note:''}); await new Promise(r=>setTimeout(r,2600)); document.body.classList.remove('bar')", box: "#callPill" },
};

export const sleep = ms => new Promise(r => setTimeout(r, ms));
// still: also switch transitions off and hold a guest's eyes still, for pictures. The page test leaves them on and watches them
export async function connect(port, url, mode, still = true) {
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
  const css = `#stage *,#goo{visibility:hidden!important}*{caret-color:transparent!important;${still ? "transition:none!important" : ""}}${still ? "#code.on{transform:translate(24px,60px)!important}.vg g:has([data-part^=pup]){transform:none!important}" : ""}body:not(#x)>*:not([data-styled]){opacity:0!important}`;
  await ev(`const T=${JSON.stringify(THEMES[mode])}; setInterval(()=>{ nextFidAt=1e15; info.theme=T; info.visit_scene=true; },20); await new Promise(r=>setTimeout(r,60));
    applyLook({...info.look,character:'skull',follow_theme:true}); clearTimeout(chipT); chip.className=''; if(window.setIdle) setIdle('full');
    document.documentElement.style.background='${ROOM[mode]}'; const s=document.createElement('style'); s.textContent=${JSON.stringify(css)}; document.head.append(s); return 1`);
  // opens a surface and says where it is; `false`: this page has no such surface
  const open = async name => { const s = SURFACES[name]; await view(s.w || 340, s.h || 460); await ev("window.nixiLayout(0,0); stageClose(); return 1"); await sleep(260);
    await ev(s.open + "; return 1"); await sleep(120); if (s.after) await ev(s.after + "; return 1");
    if (/stgT?|handset/.test(s.box)) { const w = (await ev(`return ${s.want || "stageWant[0]"}`)) || 420; await view(340 + w); await ev("window.nixiLayout(0,0); return 1"); }
    // a question makes the page ask for a larger window: give it that, and let it place the card again
    if (/appr|consentCard/.test(s.box)) { const [w, h] = await ev(`return ${s.box === "#appr" ? "cardWant" : "consentWant"}.map(Math.ceil)`); await view(340 + w, 460 + h); await ev(`window.nixiLayout(0,0); ${s.box === "#appr" ? "fitCard()" : "consentPlace()"}; return 1`); }
    await sleep(650);
    await ev(`document.querySelectorAll('[data-styled]').forEach(e=>e.removeAttribute('data-styled')); let e=document.querySelector('${s.box}'); while(e.parentElement!==document.body) e=e.parentElement; e.setAttribute('data-styled',''); return 1`); await sleep(s.wait || 300);
    for (let i = 0; ; i++) { const b = await ev(`const b=${s.whole ? "{left:24,top:24,width:innerWidth-48,height:innerHeight-58}" : `document.querySelector('${s.box}').getBoundingClientRect()`}, c=getComputedStyle(document.querySelector('${s.box}')); return b.width&&c.visibility!=='hidden'&&+c.opacity>.5?[b.left,b.top,b.width,b.height,innerWidth,innerHeight]:false`); if (b || i > 9) return b; await sleep(200); } };   // (a busy computer draws it later)
  const close = async name => { await ev((SURFACES[name].close || "stageClose()") + "; return 1"); await sleep(320); };
  return { cdp, ev, view, open, close };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [port, url, out, mode, ...only] = process.argv.slice(2), page = await connect(port, url, mode); let bad = 0;
  for (const name of only.length ? only : Object.keys(SURFACES)) {
    try { let b = await page.open(name);
      if (!b) { await page.close(name); b = await page.open(name); }           // once more: a busy computer can be too late the first time
      if (!b) throw new Error("it is not on the screen");
      const x = Math.max(0, b[0] - 24), y = Math.max(0, b[1] - 24);
      const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x, y, width: Math.min(b[4], b[0] + b[2] + 24) - x, height: Math.min(b[5], b[1] + b[3] + 34) - y, scale: 1 } });
      writeFileSync(`${out}/${name}-${mode}.png`, Buffer.from(r.result.data, "base64"));
    } catch (e) { bad++; console.log("FAIL", mode, name, String(e).slice(0, 200)); }
    await page.close(name).catch(() => {});
  }
  process.exit(bad ? 1 : 0);
}
