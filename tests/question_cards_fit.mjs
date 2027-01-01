// What the cards that ask for a decision do, whatever they look like (#301): what each button sends, that all text is there, and that no control got smaller.
//   node tests/question_cards_fit.mjs <cdp-port> <page-url> <dark|light>     (light: only what can be read and clicked)
// A real pointer and real keys; what the page would send is caught in the page, so nothing is allowed anywhere. Headless Chromium without a GPU only.
import { connect, sleep, SURFACES } from "../app/static/style/gallery.mjs";
const [port, url, mode] = process.argv.slice(2), page = await connect(port, url, mode), { ev, cdp } = page;
const fails = [], check = (ok, name, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok || !extra ? "" : "  " + extra}`); if (!ok) fails.push(name); };
const same = (a, b, name) => check(JSON.stringify(a) === JSON.stringify(b), name, JSON.stringify(a));
await ev(`window.__sent=[]; const f0=window.fetch.bind(window); window.fetch=(u,o)=>{ const s=String(u); if(!/companion-plugins|askpass/.test(s)||!o||!o.body) return f0(u,o);
  __sent.push([s.replace(/^.*\\/api\\//,''),JSON.parse(o.body)]); return Promise.resolve(new Response(JSON.stringify({ok:true,items:[]}),{status:200})); }; return 1`);
const sent = () => ev("return __sent.splice(0)");
const at = sel => ev(`const b=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.left+b.width/2,b.top+b.height/2]`);
const mouse = async sel => { const [x, y] = await at(sel); for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); await sleep(250); };
const key = async (k, code, text) => { await cdp("Input.dispatchKeyEvent", { type: "keyDown", key: k, code: k, windowsVirtualKeyCode: code, text }); await cdp("Input.dispatchKeyEvent", { type: "keyUp", key: k, code: k, windowsVirtualKeyCode: code }); await sleep(250); };

// every visible control, as [width, height] when the cards got their first look; it may grow, never shrink
const WAS = {
  appr: {"no": [32, 24], "yes": [37, 24], "term": [129, 24]},
  appr__long: {"always": [54, 24], "no": [32, 24], "yes": [37, 24], "term": [129, 24]},
  appr__grant: {"deny": [46, 24], "allow": [46, 24]},
  appr__signin: {"snot": [60, 24], "sgo": [66, 24]},
  appr__signin_lent: {"saway": [74, 24], "sdone": [46, 24]},
  appr__visit_nb: {"deny": [46, 24], "allow": [46, 24]},
  appr__visit_pl: {"deny": [46, 24], "allow": [46, 24]},
  consentCard: {"close": [16, 18], "no": [34, 24], "yes": [38, 24]},
  consentCard__long: {"close": [16, 18], "no": [34, 24], "yes": [38, 24]},
  pwbox: {"pwIn": [177, 32], "no": [52, 32], "submit": [45, 32]},
  plugCons: {"Allow": [46, 24], "Cancel": [40, 24]},
};
const SIZES = `const e=document.querySelector(BOX); return Object.fromEntries([...e.querySelectorAll('button,input')].filter(b=>b.getClientRects().length).map(b=>[b.dataset.ans||b.dataset.consent||b.dataset.pw||(b.hasAttribute('data-term')?'term':b.closest('#pwbox')&&b.type==='submit'?'submit':b.id||b.textContent),[Math.round(b.offsetWidth),Math.round(b.offsetHeight)]]))`;
// the words that must be there, in full, and on the screen or reachable by scrolling their own box
const WORDS = {
  appr: ["Can I run this?", "Codex · proj", "nix flake check", "voice can't confirm sends", "Answer in the terminal"],
  appr__long: ["This can reach beyond this computer.", "a-project-with-a-long-name", "step 1:", "step 60:"],
  appr__grant: ["Let the agent use its own desktop?", "Codex · this conversation", "Stop (Super+Shift+Esc) ends it at once.", "Allow", "Deny"],
  appr__signin: ["Please sign in", "Firefox: Sign in to your account", "Site: accounts.example.com", "The page needs you to sign in.", "Show me", "Not now"],
  appr__signin_lent: ["Sign in, then click Done", "Nixi does not see your password or codes", "Put it away", "Done"],
  appr__visit_nb: ["P620 spør: sette denne maskinen i dvale?", "P620 kan ikke vekke den igjen. Det gjør du her. Jeg holder på med noe.", "Klikk Allow eller Deny innen ett minutt"],
  appr__visit_pl: ["P620 pyta: uśpić ten komputer?", "P620 nie może go potem obudzić. Zrobisz to tutaj. Jestem w trakcie pracy.", "Kliknij Allow lub Deny w ciągu minuty"],
  consentCard: ["Who will receive this picture", "Codex", "A video tool", "New: A video tool", "Yes", "No"],
  consentCard__long: ["Sicherungskopie der Benutzerverzeichnisse und der Datenbank, bevor das neue System am Donnerstagabend eingeschaltet wird", "x".repeat(60)],
  pwbox: ["He needs root for this", "typed straight to sudo — never saved", "cancel", "allow"],
  plugCons: ["Let Tides run a program?", "Shows the tides.", "It runs: tides.py", "It can use the internet", "Cancel", "Allow"],
};
const seen = {};
for (const name of Object.keys(WORDS)) {
  const box = SURFACES[name].box, b = await page.open(name); check(!!b, `${name} is on the screen`); if (!b) continue;
  // (only text that is drawn: nothing around it is see-through, and neither is its own colour. style_fit.mjs measures the contrast)
  const text = await ev(`const out=[], w=document.createTreeWalker(document.querySelector('${box}'),NodeFilter.SHOW_TEXT); while(w.nextNode()){ const e=w.currentNode.parentElement; let o=1; for(let p=e;p;p=p.parentElement) o*=+getComputedStyle(p).opacity;
    if(e.checkVisibility({visibilityProperty:true})&&o>.9&&!/, 0(\\.\\d+)?\\)$/.test(getComputedStyle(e).color)) out.push(w.currentNode.data); } return out.join(' ').replace(/\\s+/g,' ')`), gone = WORDS[name].filter(w => !text.includes(w)); check(!gone.length, `${name} has all its words`, gone.join(" | "));
  const cut = await ev(`return [...document.querySelector('${box}').querySelectorAll('*')].filter(e=>e.checkVisibility()&&getComputedStyle(e).textOverflow==='ellipsis'&&e.scrollWidth>e.clientWidth).map(e=>e.textContent)`); check(!cut.length, `${name} shortens nothing`, cut.join(" | "));
  // each control is in the window, and the pointer reaches it
  const hit = await ev(`return [...document.querySelector('${box}').querySelectorAll('button,input')].filter(b=>b.getClientRects().length).filter(b=>{ const r=b.getBoundingClientRect(), t=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2); return r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight||!(t===b||b.contains(t)); }).map(b=>b.textContent||b.id)`);
  check(!hit.length, `${name}: every control can be clicked`, hit.join(" | "));
  const now = seen[name] = await ev(SIZES.replace("BOX", JSON.stringify(box))), was = WAS[name] || {};
  const less = Object.keys(was).filter(k => !now[k] || now[k][0] < was[k][0] || now[k][1] < was[k][1]); check(!!WAS[name] && !less.length, `${name}: no control is missing or smaller`, less.map(k => `${k} ${was[k]} → ${now[k]}`).join(" | "));
  if (name === "appr__long") { const r = await ev("const p=document.querySelector('#apCmd'); const over=p.scrollHeight>p.clientHeight+50; p.scrollTop=1e6; return [over, p.scrollTop+p.clientHeight>=p.scrollHeight-2]"); same(r, [true, true], "a long command scrolls to its last line"); }
  await page.close(name);
}
if (process.env.NIXI_SIZES) console.log("SIZES " + JSON.stringify(seen));

if (mode === "light") { console.log(fails.length ? `${fails.length} failed` : "all ok"); process.exit(fails.length ? 1 : 0); }

// the plugin question: Allow answers for the plugin it shows now
await page.open("plugCons"); await sent();
await ev("plugConsent({id:'b',sha256:'bb',name:'Birds',what:'Shows birds.',runs:'birds.py',network:false}); document.querySelector('#plugCons').scrollIntoView(); return 1"); await sleep(200);
const PB = n => `#plugCons button:nth-of-type(${n})`;
await mouse(PB(2)); same((await sent()).filter(x => x[0].endsWith("consent")), [["companion-plugins/consent", { consent: true, id: "b", sha256: "bb" }]], "Allow sends the plugin on the card, not the one before it");
await ev("plugConsent({id:'c',sha256:'cc',name:'Clouds',what:'Shows clouds.',runs:'c.py',network:false}); document.querySelector('#plugCons').scrollIntoView(); return 1"); await sleep(200);
await mouse(PB(1)); same([await sent(), await ev("return document.querySelector('#plugCons').classList.contains('on')")], [[], false], "Cancel sends nothing and closes it");
await page.close("plugCons");

// the password
const ask = async () => { await ev("askPass({id:'p9'}); return 1"); await sleep(700); }, off = () => ev("return [!pwEl.classList.contains('on'),pwIn.value,pwReq===null]");
await ask(); check(await ev("return document.activeElement===pwIn"), "the password field has the keyboard");
await cdp("Input.insertText", { text: "made-up" }); await key("Enter", 13, "\r"); same(await sent(), [["askpass/answer", { id: "p9", pw: "made-up" }]], "Enter sends it once"); same(await off(), [true, "", true], "and nothing of it stays");
await ask(); await cdp("Input.insertText", { text: "made-up" }); await key("Escape", 27); same(await sent(), [["askpass/answer", { id: "p9", pw: null }]], "Escape says no, without the word"); same(await off(), [true, "", true], "and nothing of it stays after Escape");
await ask(); await cdp("Input.insertText", { text: "made-up" }); await mouse('#pwbox [data-pw="no"]'); same(await sent(), [["askpass/answer", { id: "p9", pw: null }]], "cancel says no, without the word"); same(await off(), [true, "", true], "and nothing of it stays after cancel");
await ask(); await key("Enter", 13, "\r"); same([await sent(), await ev("return pwEl.classList.contains('on')")], [[], true], "an empty field sends nothing"); await ev("pwClose(); return 1");
console.log(fails.length ? `${fails.length} failed` : "all ok"); process.exit(fails.length ? 1 : 0);
