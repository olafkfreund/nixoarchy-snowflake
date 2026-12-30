// Pins the page side of "Remember that…" in Nixi mode and standalone mode (#203 step 2).
//   node tests/remember_fit.mjs <cdp-port> <page-url>
// Needs a headless Chromium started with --disable-gpu (never a desktop browser, #138). Fails with `CUT <what>`, exit 1.
// Nothing reaches an agent: fetch is stubbed for /api/quick, /api/memory and /api/ask.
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
await send("Page.enable");
await send("Page.navigate", { url }); await sleep(4000);

const fails = [];
const check = (ok, what, got) => { if (!ok) { fails.push(what); console.log(`CUT  ${what}${got === undefined ? "" : "  → " + JSON.stringify(got)}`); } };
const eq = (got, want, what) => check(JSON.stringify(got) === JSON.stringify(want), what, got);

await ev(`
  window.__ask=[]; window.__mem=[]; window.__said=[]; window.__pokes=[]; window.__memReply={added:true}; window.__memStatus=200; window.__memDelay=0; window.__memThrow=false; window.__memRaw=null; window.__memOps=null;
  sfx=n=>{}; enqueue=()=>{}; say=m=>{ __said.push(String(m)); }; poke=(m,ms)=>{ __pokes.push([m,ms]); };
  const f0=window.fetch.bind(window);
  window.fetch=async(u,o)=>{ const s=String(u), body=o&&o.body?JSON.parse(o.body):{};
    if(/\\/api\\/quick/.test(s)) return new Response('{}');
    if(/\\/api\\/memory/.test(s)){ __mem.push(body); if(__memDelay) await new Promise(r=>setTimeout(r,__memDelay)); if(__memThrow) throw new TypeError('network'); return new Response(__memRaw??JSON.stringify(__memOps?.[body.op]??__memReply), {status:__memStatus}); }
    if(/\\/api\\/ask/.test(s)){ __ask.push(body); return new Response('data: {"t":"result","text":"ok"}\\n\\ndata: {"t":"done"}\\n\\n',{headers:{'X-Nixi-Route':'agent'}}); }
    const r=await f0(u,o); if(!/\\/api\\/state/.test(s)) return r;      // the page re-reads its state: keep flags under test
    const j=await r.json(); return {json:async()=>({...j,bridge:info.bridge,memory_count:info.memory_count})}; };   // (read at use: a reset between reply and use must win)
  window.reset=(bridge,reply,count,status=200)=>{ __ask.length=0; __mem.length=0; __said.length=0; __pokes.length=0; atts=[]; busy=false; __memOps=null;
    info.bridge=bridge; __memReply=reply; __memStatus=status; if(count!==undefined) info.memory_count=count; };
  return 1;`);

// 1. bridged: "Remember that I use Thunderbird" saves via /api/memory and confirms
{
  const r = await ev(`reset(true, {added:true}); await send("Remember that I use Thunderbird");
    return {mem:__mem, ask:__ask.length, said:__said, pokes:__pokes};`);
  eq(r, { mem: [{ op: "add", text: "I use Thunderbird" }], ask: 0, said: ["Got it — I'll remember that."], pokes: [["wink", 1300]] },
     'bridged: "Remember that I use Thunderbird" posts /api/memory add and confirms');
}

// 2. bridged: error reply is spoken with sad face, count kept, never "I already had that one!"
{
  const r = await ev(`reset(true, {added:false, error:"still working on the last one"}, 3); await send("Remember that I use Thunderbird");
    return {said:__said, pokes:__pokes, count:info.memory_count};`);
  eq(r, { said: ["still working on the last one"], pokes: [["sad", 1300]], count: 3 },
     "bridged: error reply says the error with poke('sad', 1300) and keeps memory_count");
}

// 3. bridged: bare "Remember that." posts text "that" and speaks the server's error with sad face
{
  const r = await ev(`reset(true, {added:false, error:"What should I remember?"}); await send("Remember that.");
    return {mem:__mem, said:__said, pokes:__pokes};`);
  eq(r, { mem: [{ op: "add", text: "that" }], said: ["What should I remember?"], pokes: [["sad", 1300]] },
     'bridged: "Remember that." posts {op:"add",text:"that"} and says the error with poke(\'sad\', 1300)');
}

// 4. bridged: questions post /api/ask and never /api/memory add
for (const said of ["Remember what I use?", "Remember that I use Thunderbird?"]) {
  const r = await ev(`reset(true, {added:true}); await send(${JSON.stringify(said)});
    return {asked:__ask.length, prompt:__ask[0]&&__ask[0].prompt, adds:__mem.filter(b=>b.op==='add').length};`);
  eq(r, { asked: 1, prompt: said, adds: 0 }, `bridged: "${said}" posts /api/ask and never adds to /api/memory`);
}

// 5. not bridged: new fact confirms and updates memory_count
{
  const r = await ev(`reset(false, {added:{id:"a"}, items:[1,2]}, 0); await send("Remember that I use Thunderbird");
    return {mem:__mem, said:__said, pokes:__pokes, count:info.memory_count};`);
  eq(r, { mem: [{ op: "add", text: "I use Thunderbird" }], said: ["Got it — I'll remember that."], pokes: [["wink", 1300]], count: 2 },
     "not bridged: new fact confirms and sets memory_count to 2");
}

// 6. not bridged: duplicate says "I already had that one!" with wink
{
  const r = await ev(`reset(false, {added:null, items:[1]}, 1); await send("Remember that I use Thunderbird");
    return {said:__said, pokes:__pokes, count:info.memory_count};`);
  eq(r, { said: ["I already had that one!"], pokes: [["wink", 1300]], count: 1 },
     'not bridged: duplicate says "I already had that one!" with poke(\'wink\', 1300)');
}

// 7. bridged: "what do you remember?" explains where facts live, opens panel with add box, lists app notes
{
  const r = await ev(`reset(true, {added:true}, 3); __memOps={list:{items:[{id:"a", text:"I export", app:"gimp", label:"GIMP"}]}};
    await send("what do you remember?"); await new Promise(r=>setTimeout(r,50));
    return {
      said: __said,
      lists: __mem.filter(b=>b.op==='list').length,
      count: info.memory_count,
      open: panelKind === 'memory',
      hasBox: !!(document.querySelector('#memNew') && document.querySelector('#memAdd')),
      body: document.querySelector('#pBody')?.textContent || ""
    };`);
  eq(r.said, ["In Nixi mode general facts live in Nixi's learned facts; notes for one app are listed here. Say “remember that …” or “for this app, remember …” to add one."],
     'bridged: "what do you remember?" explains where facts live');
  eq(r.lists, 1, 'bridged: "what do you remember?" lists app notes once');
  eq(r.count, 1, 'bridged: "what do you remember?" counts app notes');
  check(r.open && r.hasBox && r.body.includes("notes for one app are listed here") && r.body.includes("I export") && r.body.includes("GIMP"),
        'bridged: memory panel shows explanation, add box and the app note', r);
}

// 8. bridged: add box shows 400 and 409 errors and 200 confirmation without list requests
{
  for (const [status, reply, text, wantMsg, wantPoke] of [
    [400, {added:false, error:"What should I remember?"}, "that", "What should I remember?", "sad"],
    [409, {added:false, error:"still working on the last one"}, "I use Thunderbird", "still working on the last one", "sad"],
    [200, {added:true}, "I use Thunderbird", "Saved.", "wink"]
  ]) {
    const r = await ev(`__mem.length=0; __pokes.length=0; __memReply=${JSON.stringify(reply)}; __memStatus=${status};
      document.querySelector('#memNew').value=${JSON.stringify(text)};
      document.querySelector('#memAdd').click();
      await new Promise(r=>setTimeout(r,50));
      return {
        lists: __mem.filter(b=>b.op==='list').length,
        adds: __mem.filter(b=>b.op==='add').map(b=>b.text),
        pokes: __pokes.map(p=>p[0]),
        body: document.querySelector('#pBody')?.textContent || ""
      };`);
    eq(r.lists, 0, `bridged add (${status}): makes no list request`);
    eq(r.adds, [text], `bridged add (${status}): sends exactly one add with the note`);
    eq(r.pokes, [wantPoke], `bridged add (${status}): pokes ${wantPoke}`);
    check(r.body.includes(wantMsg), `bridged add (${status}): shows "${wantMsg}"`, r.body);
  }
}

// 9. not bridged (O4): "what do you remember?" counts local notes, panel lists them, add box refreshes list
{
  const r = await ev(`reset(false, {items:[{id:"1", text:"I use Vim"}]}, 1); await send("what do you remember?");
    await new Promise(r=>setTimeout(r,50));
    const first = { said: [...__said], lists: __mem.filter(b=>b.op==='list').length, body: document.querySelector('#pBody')?.textContent || "" };
    __mem.length=0; __memReply={added:{id:"2", text:"I use Nix"}, items:[{id:"1", text:"I use Vim"}, {id:"2", text:"I use Nix"}]};
    document.querySelector('#memNew').value="I use Nix";
    document.querySelector('#memAdd').click();
    await new Promise(r=>setTimeout(r,50));
    return { first, adds: __mem.filter(b=>b.op==='add').map(b=>b.text), listsAfter: __mem.filter(b=>b.op==='list').length, bodyAfter: document.querySelector('#pBody')?.textContent || "" };`);
  eq(r.first.said, ["I have 1 note — here they are."], 'not bridged: "what do you remember?" says count');
  check(r.first.lists >= 1 && r.first.body.includes("I use Vim"), 'not bridged: panel lists seeded note', r.first);
  check(r.listsAfter >= 1 && r.bodyAfter.includes("I use Nix"), 'not bridged: add-box save refreshes list', r);
  eq(r.adds, ["I use Nix"], 'not bridged: the add box sends exactly one add with the note');
}

// 10. bridged: a save that fails or can't be read says so and keeps the draft; one save at a time; a late reply keeps a newer draft
{
  const run = (setup, text, between="") => ev(`reset(true, {added:true}, 3); await send("what do you remember?"); await new Promise(r=>setTimeout(r,50));
    __mem.length=0; __pokes.length=0; __memThrow=false; __memRaw=null; __memDelay=0; ${setup}
    document.querySelector('#memNew').value=${JSON.stringify(text)};
    document.querySelector('#memAdd').click(); ${between}
    await new Promise(r=>setTimeout(r,(__memDelay||0)+80));
    return { adds: __mem.filter(b=>b.op==='add').length, pokes: __pokes.map(p=>p[0]),
      draft: document.querySelector('#memNew')?.value, status: document.querySelector('#memStatus')?.textContent || "" };`);
  for (const [name, setup] of [["a network failure", "__memThrow=true;"], ["an unreadable reply", "__memRaw='<html>oops';"]]) {
    const r = await run(setup + " document.querySelector('#memStatus').textContent='Saved.';", "I use Thunderbird");
    check(!r.status.includes("Saved.") && /confirm/i.test(r.status), `bridged add, ${name}: says it couldn't confirm the save`, r);
    eq(r.draft, "I use Thunderbird", `bridged add, ${name}: keeps the draft`);
    eq(r.pokes, ["sad"], `bridged add, ${name}: pokes sad`);
  }
  let r = await run("__memDelay=150;", "I use Thunderbird", "document.querySelector('#memAdd').click();");
  eq(r.adds, 1, "bridged add: a second click while saving sends nothing");
  r = await run("__memDelay=150;", "I use Thunderbird", "document.querySelector('#memNew').value='and Firefox';");
  eq(r.draft, "and Firefox", "bridged add: a late success keeps a newer draft");
  check(r.status.includes("Saved."), "bridged add: the late success still confirms", r);
}

// 11. both app phrasings post app + text, and the reply names the app (#261)
for (const [said, app, text] of [["In GIMP, remember I export with Ctrl+Shift+E.", "GIMP", "I export with Ctrl+Shift+E"],
                                 ["For this app, remember that I sort by date", "this app", "I sort by date"]]) {
  const r = await ev(`reset(true, {added:{id:"a", label:"GIMP"}, items:[1]}, 0); await send(${JSON.stringify(said)});
    return {mem:__mem, ask:__ask.length, said:__said, count:info.memory_count};`);
  eq(r, { mem: [{ op: "add", app, text }], ask: 0, said: ["Got it — I'll remember that for GIMP."], count: 1 }, `"${said}" saves an app note`);
}

// 12. an unresolved app goes to the agent as said; a plain "remember" is unchanged; questions never save
{
  let r = await ev(`reset(true, {added:false, unresolved:true}); await send("In five minutes, remember to call mum");
    return {mem:__mem, ask:__ask.length, prompt:__ask[0]&&__ask[0].prompt, said:__said.filter(s=>/remember|Got it/.test(s))};`);
  eq(r, { mem: [{ op: "add", app: "five minutes", text: "to call mum" }], ask: 1, prompt: "In five minutes, remember to call mum", said: [] },
     "an unresolved app is the agent's turn");
  r = await ev(`reset(true, {added:true}); await send("Remember that in the evening I read"); return {mem:__mem, said:__said};`);
  eq(r, { mem: [{ op: "add", text: "in the evening I read" }], said: ["Got it — I'll remember that."] }, "a plain remember is unchanged");
  for (const said of ["In GIMP do you remember the shortcut", "In GIMP, remember what I said", "In GIMP, do you remember this?"]) {
    r = await ev(`reset(true, {added:true}); await send(${JSON.stringify(said)}); return {adds:__mem.filter(b=>b.op==='add').length, ask:__ask.length};`);
    eq(r, { adds: 0, ask: 1 }, `"${said}" saves nothing`);
  }
}

// 13. Nixi mode: the panel lists app notes as text and deletes one by id
{
  const r = await ev(`reset(true, {added:true}, 0); __memOps={list:{items:[{id:"a", text:"<img src=x> note", app:"gimp", label:"GIMP"}]}, del:{removed:1, items:[]}};
    await openPanel('memory'); await new Promise(r=>setTimeout(r,50));
    const shown={text:document.querySelector('#memList .note span')?.textContent, img:!!document.querySelector('#memList img')};
    __memOps.list={items:[]}; __mem.length=0; document.querySelector('#memList [data-del]').click(); for(let i=0;i<60&&(__mem.length<2||document.querySelector('#memList .note'));i++) await new Promise(r=>setTimeout(r,50));
    return {shown, mem:__mem, rows:document.querySelectorAll('#memList .note').length};`);
  eq(r, { shown: { text: "<img src=x> note", img: false }, mem: [{ op: "del", id: "a" }, { op: "list" }], rows: 0 },
     "bridged: panel lists an app note as text and deletes it");
}

// 14. a refused secret (#279): said and shown in both modes, the panel keeps the draft, and nothing reaches the agent
{
  const NO = "I don't keep passwords, keys or card numbers. A password manager is the place for those.";
  const refused = JSON.stringify({ added: false, error: NO });
  for (const bridged of [true, false]) {
    const mode = bridged ? "bridged" : "not bridged";
    for (const said of ["Remember my PIN is 4821", "/remember my password is hunter2?"]) {
      const r = await ev(`reset(${bridged}, ${refused}, 1, 400); await send(${JSON.stringify(said)});
        return {adds:__mem.map(b=>[b.op,b.text]), ask:__ask.length, said:__said, count:info.memory_count};`);
      eq(r, { adds: [["add", said.replace(/^\/?remember /i, "")]], ask: 0, said: [NO], count: 1 }, `${mode}: "${said}" is refused and stays here`);
    }
    const r = await ev(`reset(${bridged}, ${refused}, 1, 400); __memOps={list:{items:[]}}; await openPanel('memory'); await new Promise(r=>setTimeout(r,50));
      __mem.length=0; __pokes.length=0; __memDelay=0; __memOps=null; document.querySelector('#memNew').value='my PIN is 4821'; document.querySelector('#memAdd').click();
      await new Promise(r=>setTimeout(r,80));
      return {ops:__mem.map(b=>b.op), pokes:__pokes.map(p=>p[0]), draft:document.querySelector('#memNew').value, status:document.querySelector('#memStatus')?.textContent};`);
    eq(r, { ops: ["add"], pokes: ["sad"], draft: "my PIN is 4821", status: NO }, `${mode}: the panel shows the refusal and keeps the draft`);
  }
  // /remember is a note whatever it looks like, and alone it only says how to use it
  for (const [said, text] of [["/remember my blog project is in /tmp", "my blog project is in /tmp"], ["/remember x?", "x?"], ["/remember that I use Vim.", "I use Vim"]]) {
    const r = await ev(`reset(false, {added:{id:"a"}, items:[1]}, 0); await send(${JSON.stringify(said)}); return {mem:__mem, ask:__ask.length};`);
    eq(r, { mem: [{ op: "add", text }], ask: 0 }, `"${said}" is a note`);
  }
  eq(await ev(`reset(false, {added:true}); await send("/remember"); return {mem:__mem, ask:__ask.length};`), { mem: [], ask: 0 }, "/remember alone sends nothing");
  // direct mode: a project name refused as a secret goes nowhere else; a folder that isn't there falls through as before
  for (const [said, reply, asked] of [["Remember my PIN 4821 project is in /tmp", refused, 0], ["Note my PIN 4821 project is in /tmp", refused, 0],
                                      ["Note my blog project is in /nowhere", '{"error":"that folder doesn\'t exist"}', 1]]) {
    const r = await ev(`reset(false, {added:true}, 1); const f1=window.fetch; window.__proj=0;
      window.fetch=async(u,o)=>{ if(!/\\/api\\/projects/.test(String(u))) return f1(u,o); __proj++; return new Response(${JSON.stringify(reply)},{status:400}); };
      try{ await send(${JSON.stringify(said)}); }finally{ window.fetch=f1; }
      return {proj:__proj, mem:__mem.length, ask:__ask.length, said:__said.filter(s=>/don't keep passwords/.test(s)).length};`);
    eq(r, { proj: 1, mem: 0, ask: asked, said: asked ? 0 : 1 }, `not bridged: "${said}" ${asked ? "is the agent's turn" : "is refused and goes nowhere else"}`);
  }
  // direct mode: a duplicate only refreshes the list; a network failure says so and keeps the draft
  for (const [what, setup, want] of [["a duplicate", "__memReply={added:null,items:[]};", { ops: ["add", "list"], pokes: ["wink"], draft: "" }],
                                     ["a network failure", "__memThrow=true;", { ops: ["add"], pokes: ["sad"], draft: "I use Vim" }]]) {
    const r = await ev(`reset(false, {items:[]}, 0); __memThrow=false; __memDelay=0; await openPanel('memory'); __mem.length=0; __pokes.length=0; ${setup}
      document.querySelector('#memNew').value='I use Vim'; document.querySelector('#memAdd').click(); await new Promise(r=>setTimeout(r,120)); __memThrow=false;
      return {ops:__mem.map(b=>b.op), pokes:__pokes.map(p=>p[0]), draft:document.querySelector('#memNew').value};`);
    eq(r, want, `not bridged: the panel after ${what}`);
  }
}

ws.close();
if (fails.length) { console.log(`${fails.length} cut`); process.exit(1); }
console.log("remember fit: ok");
