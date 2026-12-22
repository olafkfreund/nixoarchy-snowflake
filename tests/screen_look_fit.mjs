import { ev, eq, finish } from "./camera_fit.mjs";

for (const [phrase, follow, area] of [
  ["look at this window", false, "window"], ["what's on my screen", false, "window"],
  ["look at this region", false, "region"], ["how do I take a screenshot?", false, null],
  ["look at this window", true, null], ["watch my screen", false, null],
  ["look at that", false, "camera"]
]) {
  const actual = await ev(`reset(); info.bridge=true; await send(${JSON.stringify(phrase)}, {follow:${follow}});
    return [__ask.flatMap(b=>b.attach||[]), __cap.length];`);
  eq(actual, [area === "camera" ? [{kind:"camera"}] : area ? [{kind:"look",area}] : [], 0], phrase);
}
const quick = await ev(`reset(); info.bridge=true;
  window.__qa=info.quick_actions=[{label:'Screen',prompt:'describe',attach:'screen'}]; openPanel('actions');
  await new Promise(r=>setTimeout(r,100)); document.querySelector('[data-qa="0"]').click();
  await new Promise(r=>setTimeout(r,600)); return [__ask[0]?.attach, __cap.length];`);
eq(quick, [[{kind:"look",area:"window"}],0], "screen quick action");
const tags = await ev(`reset(); info.bridge=true;
  const tag=()=>[...document.querySelectorAll('g[display="inline"] text')].some(el=>el.textContent==="SCR");
  const fetch=window.fetch; let legacy,look;
  window.fetch=async(u,o)=>{
    if(u==='/api/ask'){
      const request_id=JSON.parse(o.body).request_id;
      onEvent({t:'saw',kind:'screen',request_id}); legacy=tag();
      onEvent({t:'saw',kind:'look',request_id}); look=tag();
    }
    return fetch(u,o);
  };
  try { await send("look at this window"); } finally { window.fetch=fetch; }
  return [legacy,look,tag()];`);
eq(tags,[false,true,false],"SCR appears only for a successful look and clears at turn end");
finish();
