"""Page tests for picture consent card, replay, nonce memory, voice refusal, and Settings (#210 step 5).

Stubs /api/consent, /api/capture, /api/ask, and /api/events in-process so step 5 runs independently of
app/server.py. Starts Chromium only through _browser.start_browser. Skipped without node and chromium.
"""
import http.server
import json
import queue
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from _browser import start_browser

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "app/static/index.html"
BROWSER = shutil.which("chromium") or shutil.which("chromium-browser")

_CDP_JS = r"""
const [cdpPort, pageUrl, baseUrl] = process.argv.slice(1);
const t = await (await fetch(`http://127.0.0.1:${cdpPort}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0;
const pend = new Map();
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
});
const send = (method, params = {}) => new Promise(r => {
  const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params }));
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async js => {
  const r = await send("Runtime.evaluate", { expression: `(async()=>{${js}})()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
  return r.result?.result?.value;
};
const view = (w, h) => send("Emulation.setDeviceMetricsOverride", {
  width: w, height: h, screenWidth: 1920, screenHeight: 1080, deviceScaleFactor: 1, mobile: false,
});
const key = async (k, opts = {}) => {
  const text = k === "Enter" ? "\r" : k === " " ? " " : undefined;
  await send("Input.dispatchKeyEvent", {type: text ? "keyDown" : "rawKeyDown", key:k, ...opts, text});
  await send("Input.dispatchKeyEvent", {type:"keyUp", key:k, ...opts});
};
const clickSel = async sel => {
  const r = await ev(`const el=document.querySelector(${JSON.stringify(sel)}); if(!el) return null; el.scrollIntoView({block:'center',inline:'nearest'}); const b=el.getBoundingClientRect(); return [b.left+b.width/2, b.top+b.height/2];`);
  if (!r) throw new Error("missing element to click: " + sel);
  for (const type of ["mousePressed", "mouseReleased"]) {
    await send("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", clickCount: 1 });
  }
};
const ctl = async (path, body) => {
  const r = await fetch(`${baseUrl}${path}`, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  return r.json();
};
const waitFor = async (fn, ms = 4000, step = 40) => {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (await fn()) return true;
    await sleep(step);
  }
  return false;
};
const waitEv = (expr, ms = 4000) => waitFor(() => ev(`return !!(${expr})`), ms);
const waitCalls = (pred, ms = 4000) => waitFor(async () => pred(await ctl("/__test/calls")), ms);

const exc = [];
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") {
    exc.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  }
});

const fails = [];
const check = (ok, name, extra = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`);
  if (!ok) fails.push(extra ? `${name}: ${extra}` : name);
};

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setFocusEmulationEnabled", { enabled: true });
await view(700, 800);
await send("Page.navigate", { url: pageUrl });
let faint = "";                                      // the shared stylesheet arrives with the page (#301)
for (let i = 0; i < 40 && !faint; i++) { await sleep(100); faint = await ev("return getComputedStyle(document.documentElement).getPropertyValue('--faint').trim()").catch(() => ""); }
if (faint !== "#6e6e6e") throw new Error("style/nixi.css did not load: --faint is '" + faint + "'");

const ready = await waitEv("typeof send==='function' && typeof shoot==='function' && typeof settings==='function' && info && info.cwd", 10000);
if (!ready) throw new Error("page did not initialize");

// Wait until /api/events SSE stream is connected
const sseReady = await waitFor(async () => (await ctl("/__test/calls")).sse_clients >= 1, 5000);
if (!sseReady) throw new Error("SSE event bus did not connect");

// Install a clock/timer shim for long consent timers (>= 50s) and track voiceAnswer calls.
await ev(`
  muted = true;
  window.__clockOffset = 0;
  const _realDateNow = Date.now.bind(Date);
  Date.now = () => _realDateNow() + window.__clockOffset;
  window.__longTimers = new Map();
  let _ltId = 900000;
  const _realST = window.setTimeout.bind(window);
  const _realCT = window.clearTimeout.bind(window);
  window.setTimeout = (fn, ms, ...args) => {
    if (typeof fn === 'function' && Number(ms) >= 50000) {
      const tid = ++_ltId;
      window.__longTimers.set(tid, { fn, args, fireAt: Date.now() + Number(ms) });
      return tid;
    }
    return _realST(fn, ms, ...args);
  };
  window.clearTimeout = tid => {
    if (window.__longTimers.has(tid)) { window.__longTimers.delete(tid); return; }
    return _realCT(tid);
  };
  window.__advanceClock = ms => {
    window.__clockOffset += ms;
    const now = Date.now();
    for (const [tid, t] of [...window.__longTimers.entries()]) {
      if (t.fireAt <= now) {
        window.__longTimers.delete(tid);
        t.fn(...t.args);
      }
    }
  };
  window.__voiceAnswerCalls = 0;
  const _origVA = voiceAnswer;
  voiceAnswer = (...a) => { window.__voiceAnswerCalls++; return _origVA(...a); };
  return 1;
`);

const cardOpen = () => ev("const el=document.querySelector('#consentCard'); return !!(el && el.classList.contains('on'))");
const resetCase = async (cfg = {}) => {
  await ctl("/__test/reset", cfg);
  await ev(`
    atts = []; renderAtts(); setLive(false);
    himSet(''); setYou('');
    window.__voiceAnswerCalls = 0;
    return 1;
  `);
};
const shownNothingSent = () => ev(`
  const h = (document.querySelector('#him')?.textContent || '');
  const c = (document.querySelector('#chip')?.textContent || '');
  return /nothing was sent/i.test(h) || /nothing was sent/i.test(c);
`);

// =========================================================================
// 1. Yes posts the nonce and repeats the held request once (+ card content, XSS safety, fit, keyboard)
// =========================================================================
{
  const xssName = '<img src=x onerror="window.__consentXss=1">Anthropic';
  await resetCase({
    capture_mode: "consent_once",
    consent_payload: { receivers: [xssName, "OpenAI"], new: ["OpenAI"], nonce: "n-yes-1" },
  });
  await ev("window.__shootP = shoot('window'); return 1;");
  const opened = await waitFor(cardOpen, 2000);
  check(opened, "Yes posts the nonce and repeats the held request once (card shown)");

  if (opened) {
    const dom = await ev(`
      const c = document.querySelector('#consentCard');
      const items = [...c.querySelectorAll('#consentList li, #consentList .consent-rcv')].map(n => n.textContent.trim());
      return {
        text: c.textContent,
        items,
        imgs: c.querySelectorAll('img').length,
        xss: !!window.__consentXss,
      };
    `);
    check(dom.items.length === 2 && dom.items[0].includes(xssName) && dom.items[1].includes("OpenAI"),
      "card names one line per receiver as text", JSON.stringify(dom));
    check(dom.imgs === 0 && !dom.xss, "receiver names are text, never HTML", JSON.stringify(dom));
    check(/new/i.test(dom.text) && dom.text.includes("OpenAI"), "card shows what is new", dom.text);

    // Fit at small and large sizes
    await sleep(450);
    for (const [w, h] of [[340, 460], [440, 520], [700, 800], [900, 900]]) {
      await view(w, h);
      await sleep(80);
      const fit = await ev(`
        const c = document.querySelector('#consentCard');
        const r = c.getBoundingClientRect();
        const yes = c.querySelector('[data-consent="yes"]')?.getBoundingClientRect();
        const no = c.querySelector('[data-consent="no"]')?.getBoundingClientRect();
        return {
          l: r.left, t: r.top, r: r.right, b: r.bottom, vw: innerWidth, vh: innerHeight,
          overflow: c.scrollWidth > c.clientWidth + 1,
          yesOk: !!(yes && yes.width > 0 && yes.height > 0 && yes.right <= innerWidth + 1 && yes.bottom <= innerHeight + 1),
          noOk: !!(no && no.width > 0 && no.height > 0 && no.right <= innerWidth + 1 && no.bottom <= innerHeight + 1),
        };
      `);
      check(fit.l >= -1 && fit.t >= -1 && fit.r <= fit.vw + 1 && fit.b <= fit.vh + 1 && !fit.overflow && fit.yesOk && fit.noOk,
        `consent card fits at ${w}x${h}`, JSON.stringify(fit));
    }
    await view(700, 800);
    await sleep(80);

    // Keyboard reachability: focus is inside card / buttons are focusable, Yes works via click
    const kb = await ev(`
      const c = document.querySelector('#consentCard');
      const yes = c.querySelector('[data-consent="yes"]');
      const no = c.querySelector('[data-consent="no"]');
      no.focus();
      const noFocused = document.activeElement === no;
      yes.focus();
      const yesFocused = document.activeElement === yes;
      return { role: c.getAttribute('role'), noFocused, yesFocused };
    `);
    check(kb.role === "dialog" && kb.noFocused && kb.yesFocused, "card is reachable by keyboard", JSON.stringify(kb));

    await ev("document.querySelector('[data-consent=no]').focus(); return 1");
    await key("Tab", {code:"Tab", windowsVirtualKeyCode:9});
    await key("Enter", {code:"Enter", windowsVirtualKeyCode:13});
    if(!await waitCalls(c => c.consent_posts.length === 1)) throw new Error("Enter did not submit the focused Yes");
    await sleep(100);
    check(await cardOpen(), "a click refusal keeps the question open");
    if (await cardOpen()) await clickSel('#consentCard [data-consent="yes"]');
    const res = await ev("return await Promise.race([window.__shootP,sleep(3000).then(()=>false)]);");
    const calls = await ctl("/__test/calls");
    check(
      calls.consent_posts.length === 2 && calls.consent_posts.every(p => p.body.nonce === "n-yes-1" && p.click === "stub-click")
      && calls.consent_posts[0].token === "stub"
      && calls.capture_posts.length === 2 && res && res.kind === "window" && !(await cardOpen()),
      "Yes posts the nonce and repeats the held request once",
      JSON.stringify({ calls: { cp: calls.consent_posts, cap: calls.capture_posts.length }, res })
    );
  }
}

// =========================================================================
// 2. Card shown by bus event alone repeats nothing
// =========================================================================
{
  await resetCase({});
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-bus-only" });
  const opened = await waitFor(cardOpen, 2000);
  check(opened, "bus event alone shows card");
  if (opened) {
    await clickSel('#consentCard [data-consent="yes"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await sleep(100);
    const calls = await ctl("/__test/calls");
    check(
      calls.consent_posts.length === 1 && calls.consent_posts[0].body.nonce === "n-bus-only"
      && calls.capture_posts.length === 0 && calls.ask_posts.length === 0,
      "bus event alone repeats nothing after Yes",
      JSON.stringify(calls)
    );
  }
}

// =========================================================================
// 3. Bus event + /api/capture for the same nonce in BOTH arrival orders (Yes and No)
// =========================================================================
{
  // Order A: HTTP answer first, then bus event -> Yes
  await resetCase({
    capture_mode: "consent_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-both-a-yes" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-both-a-yes" });
    await sleep(100);
    const cardCount = await ev("return document.querySelectorAll('#consentCard.on').length;");
    await clickSel('#consentCard [data-consent="yes"]');
    const res = await ev("return await window.__p;");
    const calls = await ctl("/__test/calls");
    check(cardCount === 1 && calls.consent_posts.length === 1 && calls.consent_posts[0].body.nonce === "n-both-a-yes"
      && calls.capture_posts.length === 2 && !!(res && res.kind === "window"),
      "HTTP first then bus (same nonce) -> one card, Yes posts nonce once and replays capture once",
      JSON.stringify({ cardCount, cp: calls.consent_posts, caps: calls.capture_posts.length }));
  } else {
    check(false, "HTTP first then bus (same nonce) -> card opened");
  }

  // Order B: Bus event first, then HTTP answer -> Yes
  await resetCase({
    capture_mode: "consent_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-both-b-yes" },
  });
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-both-b-yes" });
  const openedB = await waitFor(cardOpen, 2000);
  if (openedB) {
    await ev("window.__p = shoot('window'); return 1;");
    await waitCalls(c => c.capture_posts.length === 1);
    await sleep(100);
    const cardCount = await ev("return document.querySelectorAll('#consentCard.on').length;");
    await clickSel('#consentCard [data-consent="yes"]');
    const res = await ev("return await window.__p;");
    const calls = await ctl("/__test/calls");
    check(cardCount === 1 && calls.consent_posts.length === 1 && calls.consent_posts[0].body.nonce === "n-both-b-yes"
      && calls.capture_posts.length === 2 && !!(res && res.kind === "window"),
      "bus first then HTTP (same nonce) -> one card, Yes posts nonce once and replays capture once",
      JSON.stringify({ cardCount, cp: calls.consent_posts, caps: calls.capture_posts.length }));
  } else {
    check(false, "bus first then HTTP (same nonce) -> card opened");
  }

  // Order A & B with No
  for (const [label, busFirst, nonce] of [
    ["HTTP first then bus -> No", false, "n-both-a-no"],
    ["bus first then HTTP -> No", true, "n-both-b-no"],
  ]) {
    await resetCase({
      capture_mode: "consent_once",
      consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce },
    });
    if (busFirst) {
      await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce });
      await waitFor(cardOpen, 2000);
      await ev("window.__p = shoot('window'); return 1;");
      await waitCalls(c => c.capture_posts.length === 1);
    } else {
      await ev("window.__p = shoot('window'); return 1;");
      await waitFor(cardOpen, 2000);
      await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce });
    }
    await sleep(80);
    if (await cardOpen()) {
      await clickSel('#consentCard [data-consent="no"]');
      const res = await ev("return await window.__p;");
      const calls = await ctl("/__test/calls");
      const noNonce = !calls.consent_posts.some(p => "nonce" in p.body);
      check(res === false && noNonce && calls.capture_posts.length === 1 && await shownNothingSent(),
        label, JSON.stringify({ res, cp: calls.consent_posts, caps: calls.capture_posts.length }));
    } else {
      check(false, label + " (card opened)");
    }
  }
}

// =========================================================================
// 4. Held-back answer arriving AFTER decision: /api/capture (Yes & No)
// =========================================================================
{
  // Yes before /api/capture answers
  await resetCase({
    capture_mode: "hold_consent",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-cap-yes" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  await waitCalls(c => c.capture_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-cap-yes" });
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await clickSel('#consentCard [data-consent="yes"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await ctl("/__test/release", {});
    const res = await ev("return await window.__p;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(res && res.kind === "window" && calls.capture_posts.length === 2 && !(await cardOpen()),
      "held-back /api/capture after Yes replays once with no second card",
      JSON.stringify({ res, caps: calls.capture_posts.length, open: await cardOpen() }));
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back /api/capture after Yes (card opened)");
  }

  // No before /api/capture answers
  await resetCase({
    capture_mode: "hold_consent",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-cap-no" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  await waitCalls(c => c.capture_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-cap-no" });
  const openedN = await waitFor(cardOpen, 2000);
  if (openedN) {
    await clickSel('#consentCard [data-consent="no"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await ctl("/__test/release", {});
    const res = await ev("return await window.__p;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(res === false && calls.capture_posts.length === 1 && !(await cardOpen()) && await shownNothingSent(),
      "held-back /api/capture after No posts zero more, no card, shows Nothing was sent",
      JSON.stringify({ res, caps: calls.capture_posts.length, open: await cardOpen() }));
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back /api/capture after No (card opened)");
  }
}

// =========================================================================
// 5. Held-back answer arriving AFTER decision: /api/ask with attachments (Yes & No)
// =========================================================================
{
  // Yes before /api/ask 409 answers
  await resetCase({
    ask_mode: "hold_consent_409",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-ask-yes" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/x.png'}]; renderAtts(); window.__p = send('describe this'); return 1;");
  await waitCalls(c => c.ask_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-ask-yes" });
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await clickSel('#consentCard [data-consent="yes"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await ctl("/__test/release", {});
    await ev("await window.__p; return 1;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    const him = await ev("return document.querySelector('#him')?.textContent || '';");
    check(calls.ask_posts.length === 2 && him.includes("streamed reply ok") && !(await cardOpen()),
      "held-back /api/ask with attachments after Yes replays once with no second card",
      JSON.stringify({ asks: calls.ask_posts.length, him, open: await cardOpen() }));
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back /api/ask after Yes (card opened)");
  }

  // No before /api/ask 409 answers
  await resetCase({
    ask_mode: "hold_consent_409",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-ask-no" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/x.png'}]; renderAtts(); window.__p = send('describe this'); return 1;");
  await waitCalls(c => c.ask_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-late-ask-no" });
  const openedN = await waitFor(cardOpen, 2000);
  if (openedN) {
    await clickSel('#consentCard [data-consent="no"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await ctl("/__test/release", {});
    await ev("await window.__p; return 1;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(calls.ask_posts.length === 1 && !(await cardOpen()) && await shownNothingSent(),
      "held-back /api/ask with attachments after No posts zero more, no card, shows Nothing was sent",
      JSON.stringify({ asks: calls.ask_posts.length, open: await cardOpen() }));
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back /api/ask after No (card opened)");
  }
}

// =========================================================================
// 6. Held-back answer past TWO MINUTES on the page's clock (Yes & No), then forgotten once settled
// =========================================================================
{
  // Yes held back > 2 min
  await resetCase({
    capture_mode: "hold_consent",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-yes" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  await waitCalls(c => c.capture_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-yes" });
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await clickSel('#consentCard [data-consent="yes"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    // Advance clock > 2 minutes while request is still in flight
    await ev("window.__advanceClock(130000); return 1;");
    await ctl("/__test/release", {});
    const res = await ev("return await window.__p;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(res && res.kind === "window" && calls.capture_posts.length === 2 && !(await cardOpen()),
      "held-back answer past 2 minutes still replays once after Yes with no second card",
      JSON.stringify({ res, caps: calls.capture_posts.length }));
    // Once settled and > 2 minutes have passed, the nonce is forgotten: sending it again opens a new card
    await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-yes" });
    const reopened = await waitFor(cardOpen, 1500);
    check(reopened, "once settled and 2 minutes have passed, Yes nonce is forgotten");
    if (reopened) {
      await key("Escape");
      await waitFor(async () => !(await cardOpen()), 1500);
    }
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back > 2 min Yes (card opened)");
  }

  // No held back > 2 min
  await resetCase({
    capture_mode: "hold_consent",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-no" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  await waitCalls(c => c.capture_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-no" });
  const openedN = await waitFor(cardOpen, 2000);
  if (openedN) {
    await clickSel('#consentCard [data-consent="no"]');
    await waitFor(async () => !(await cardOpen()), 2000);
    await ev("window.__advanceClock(130000); return 1;");
    await ctl("/__test/release", {});
    const res = await ev("return await window.__p;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(res === false && calls.capture_posts.length === 1 && !(await cardOpen()) && await shownNothingSent(),
      "held-back answer past 2 minutes drops after No with no second card",
      JSON.stringify({ res, caps: calls.capture_posts.length }));
    // Once settled and > 2 minutes have passed, the nonce is forgotten
    await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-2min-no" });
    const reopened = await waitFor(cardOpen, 1500);
    check(reopened, "once settled and 2 minutes have passed, No nonce is forgotten");
    if (reopened) {
      await key("Escape");
      await waitFor(async () => !(await cardOpen()), 1500);
    }
  } else {
    await ctl("/__test/release", {});
    check(false, "held-back > 2 min No (card opened)");
  }

  // Same > 2 min held-back pair for /api/ask with attachments (Yes and No)
  for (const [ans, nonce] of [["yes", "n-2min-ask-yes"], ["no", "n-2min-ask-no"]]) {
    await resetCase({
      ask_mode: "hold_consent_409",
      consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce },
    });
    await ev("atts = [{kind:'window', label:'screen', path:'/tmp/late2m.png'}]; renderAtts(); window.__p = send('check late 2m'); return 1;");
    await waitCalls(c => c.ask_in_flight === 1);
    await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce });
    const openedA = await waitFor(cardOpen, 2000);
    if (openedA) {
      await clickSel(`#consentCard [data-consent="${ans}"]`);
      await waitFor(async () => !(await cardOpen()), 2000);
      await ev("window.__advanceClock(130000); return 1;");
      await ctl("/__test/release", {});
      await ev("await window.__p; return 1;");
      await sleep(80);
      const calls = await ctl("/__test/calls");
      if (ans === "yes") {
        check(calls.ask_posts.length === 2 && !(await cardOpen()),
          "held-back /api/ask past 2 minutes replays once after Yes with no second card",
          JSON.stringify({ asks: calls.ask_posts.length }));
      } else {
        check(calls.ask_posts.length === 1 && !(await cardOpen()) && await shownNothingSent(),
          "held-back /api/ask past 2 minutes drops after No with no second card",
          JSON.stringify({ asks: calls.ask_posts.length }));
      }
      await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce });
      const reopened = await waitFor(cardOpen, 1500);
      check(reopened, `once /api/ask settled and 2 minutes passed, ${ans} nonce is forgotten`);
      if (reopened) {
        await key("Escape");
        await waitFor(async () => !(await cardOpen()), 1500);
      }
    } else {
      await ctl("/__test/release", {});
      check(false, `held-back /api/ask > 2 min ${ans} (card opened)`);
    }
  }

  // Also verify HTTP 200 {consent: ...} from /api/capture works identically
  await resetCase({
    capture_mode: "consent_200_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-cap-200" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  const opened200 = await waitFor(cardOpen, 2000);
  if (opened200) {
    await clickSel('#consentCard [data-consent="yes"]');
    const res = await ev("return await window.__p;");
    const calls = await ctl("/__test/calls");
    check(res && res.kind === "window" && calls.capture_posts.length === 2 && calls.consent_posts.length === 1,
      "/api/capture HTTP 200 consent payload also shows card and replays once on Yes",
      JSON.stringify({ res, caps: calls.capture_posts.length, cp: calls.consent_posts }));
  } else {
    check(false, "/api/capture HTTP 200 consent (card opened)");
  }
}

// =========================================================================
// 7. No, Escape/close, and 60-second lapse post no nonce and show "Nothing was sent."
// =========================================================================
{
  // 60-second lapse
  await resetCase({
    capture_mode: "consent_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-lapse" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await ev("window.__advanceClock(60000); return 1;");
    const res = await ev("return await window.__p;");
    await sleep(80);
    const calls = await ctl("/__test/calls");
    check(res === false && !(await cardOpen()) && calls.consent_posts.length === 0 && calls.capture_posts.length === 1 && await shownNothingSent(),
      "60-second lapse closes card, posts no nonce, drops held request, shows Nothing was sent",
      JSON.stringify({ res, cp: calls.consent_posts, caps: calls.capture_posts.length }));
  } else {
    check(false, "60-second lapse (card opened)");
  }

  // Close via Escape
  await resetCase({
    capture_mode: "consent_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-esc" },
  });
  await ev("window.__p = shoot('window'); return 1;");
  const openedE = await waitFor(cardOpen, 2000);
  if (openedE) {
    await key("Escape");
    const res = await ev("return await window.__p;");
    const calls = await ctl("/__test/calls");
    const noNonce = !calls.consent_posts.some(p => "nonce" in p.body);
    check(res === false && !(await cardOpen()) && noNonce && calls.capture_posts.length === 1 && await shownNothingSent(),
      "Escape closes card, posts no nonce, shows Nothing was sent",
      JSON.stringify({ res, cp: calls.consent_posts }));
  } else {
    check(false, "Escape close (card opened)");
  }
}

// =========================================================================
// 8. Spoken "yes" posts nothing, never calls voiceAnswer, says OK on screen, card stays open
// =========================================================================
{
  await resetCase({});
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-voice" });
  const opened = await waitFor(cardOpen, 2000);
  if (opened) {
    await ctl("/__test/bus", { t: "wake", text: "yes", follow: true });
    await sleep(120);
    await ev("await send('yes', { voice: true }); return 1;");
    await sleep(120);
    const st = await ev(`
      const c = document.querySelector('#consentCard');
      const h = (document.querySelector('#him')?.textContent || '') + ' ' + (document.querySelector('#chip')?.textContent || '') + ' ' + (c?.textContent || '');
      return { open: !!(c && c.classList.contains('on')), va: window.__voiceAnswerCalls, text: h };
    `);
    const calls = await ctl("/__test/calls");
    check(st.open && st.va === 0 && calls.consent_posts.length === 0 && calls.ask_posts.length === 0 && /on screen/i.test(st.text),
      "spoken yes posts nothing, skips voiceAnswer, says OK on screen, keeps card open",
      JSON.stringify({ st, cp: calls.consent_posts, asks: calls.ask_posts.length }));
    await clickSel('#consentCard [data-consent="no"]');
    await waitFor(async () => !(await cardOpen()), 1500);
  } else {
    check(false, "spoken yes (card opened)");
  }
}

// =========================================================================
// 9. End-to-end /api/ask with attachments: 409 consent + bus event BEFORE answer; Yes, No, 60s lapse
// =========================================================================
{
  // Yes: bus event arrives BEFORE 409 answer -> one card -> Yes posts nonce and replays prompt + attachments once
  await resetCase({
    ask_mode: "hold_consent_409",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-ask-e2e-yes" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/a.png'}]; renderAtts(); window.__p = send('what is in this picture?'); return 1;");
  await waitCalls(c => c.ask_in_flight === 1);
  await ctl("/__test/bus", { t: "consent", receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-ask-e2e-yes" });
  const opened = await waitFor(cardOpen, 2000);
  // Release 409 answer while card is open (so bus arrived before 409 answer, decision happens after)
  await ctl("/__test/release", {});
  await sleep(100);
  if (opened) {
    const cardCount = await ev("return document.querySelectorAll('#consentCard.on').length;");
    await clickSel('#consentCard [data-consent="yes"]');
    await ev("await window.__p; return 1;");
    const calls = await ctl("/__test/calls");
    const him = await ev("return document.querySelector('#him')?.textContent || '';");
    const sameAsk = calls.ask_posts.length === 2
      && calls.ask_posts[0].prompt === "what is in this picture?"
      && calls.ask_posts[1].prompt === "what is in this picture?"
      && JSON.stringify(calls.ask_posts[0].attach) === JSON.stringify(calls.ask_posts[1].attach)
      && calls.ask_posts[1].attach.length === 1 && calls.ask_posts[1].attach[0].path === "/tmp/a.png";
    check(cardCount === 1 && calls.consent_posts.length === 1 && calls.consent_posts[0].body.nonce === "n-ask-e2e-yes"
      && sameAsk && him.includes("streamed reply ok"),
      "e2e /api/ask 409 (bus before answer): one card, Yes replays same prompt & attachments once, stream shown",
      JSON.stringify({ cardCount, cp: calls.consent_posts, asks: calls.ask_posts, him }));
  } else {
    check(false, "e2e /api/ask 409 Yes (card opened)");
  }

  // Stop while the card is open, then Yes: the stopped turn is not replayed (#213 Codex review)
  await resetCase({
    ask_mode: "consent_409_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-ask-e2e-stop" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/s.png'}]; renderAtts(); window.__p = send('look at this'); return 1;");
  const openedS = await waitFor(cardOpen, 2000);
  if (openedS) {
    await ev("stopTurn(); return 1;");
    await clickSel('#consentCard [data-consent="yes"]');
    await ev("await window.__p; return 1;");
    const calls = await ctl("/__test/calls");
    check(calls.ask_posts.length === 1, "e2e /api/ask 409: Stop, then Yes, does not replay the stopped turn",
      JSON.stringify({ asks: calls.ask_posts.length }));
  } else {
    check(false, "e2e /api/ask 409 Stop then Yes (card opened)");
  }

  // No on 409 /api/ask
  await resetCase({
    ask_mode: "consent_409_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-ask-e2e-no" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/b.png'}]; renderAtts(); window.__p = send('explain this'); return 1;");
  const openedN = await waitFor(cardOpen, 2000);
  if (openedN) {
    await clickSel('#consentCard [data-consent="no"]');
    await ev("await window.__p; return 1;");
    const calls = await ctl("/__test/calls");
    const noNonce = !calls.consent_posts.some(p => "nonce" in p.body);
    check(calls.ask_posts.length === 1 && noNonce && await shownNothingSent(),
      "e2e /api/ask 409 with No posts /api/ask once only and shows Nothing was sent",
      JSON.stringify({ asks: calls.ask_posts.length, cp: calls.consent_posts }));
  } else {
    check(false, "e2e /api/ask 409 No (card opened)");
  }

  // 60s lapse on 409 /api/ask
  await resetCase({
    ask_mode: "consent_409_once",
    consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce: "n-ask-e2e-lapse" },
  });
  await ev("atts = [{kind:'window', label:'screen', path:'/tmp/c.png'}]; renderAtts(); window.__p = send('explain this'); return 1;");
  const openedL = await waitFor(cardOpen, 2000);
  if (openedL) {
    await ev("window.__advanceClock(60000); return 1;");
    await ev("await window.__p; return 1;");
    const calls = await ctl("/__test/calls");
    check(calls.ask_posts.length === 1 && calls.consent_posts.length === 0 && await shownNothingSent(),
      "e2e /api/ask 409 with 60s lapse posts /api/ask once only and shows Nothing was sent",
      JSON.stringify({ asks: calls.ask_posts.length, cp: calls.consent_posts }));
  } else {
    check(false, "e2e /api/ask 409 lapse (card opened)");
  }
}

// =========================================================================
// 10. Capture-first flows (all 4 callers): No -> 0 /api/ask; lapse -> 0 /api/ask; Yes -> capture replay + 1 /api/ask with attachment
// =========================================================================
const captureFlows = [
  {
    name: "typed 'look at my screen'",
    trigger: () => ev("window.__flowP = send('look at my screen'); return 1;"),
    expectedKind: "window",
  },
  {
    name: "clipboard phrase",
    trigger: () => ev("window.__flowP = send('check what I copied to my clipboard'); return 1;"),
    expectedKind: "clipboard",
  },
  {
    name: "prompt with live view on",
    trigger: () => ev("setLive(true); window.__flowP = send('what do you think?'); return 1;"),
    expectedKind: "window",
  },
  {
    name: "quick action with attachment",
    trigger: async () => {
      await ev(`
        info.quick_actions = [{ label: 'Explain screen', prompt: 'Explain what is shown', attach: 'screen' }];
        await openPanel('actions');
        return 1;
      `);
      await waitEv("document.querySelector('#pBody [data-qa=\"0\"]')", 2000);
      await ev("document.querySelector('#pBody [data-qa=\"0\"]').click(); return 1;");
    },
    expectedKind: "screen",
  },
];

for (const flow of captureFlows) {
  // No
  {
    const nonce = `n-flow-no-${flow.name.replace(/\W+/g, "")}`;
    await resetCase({
      capture_mode: "consent_once",
      consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce },
    });
    await flow.trigger();
    const opened = await waitFor(cardOpen, 2000);
    if (opened) {
      await clickSel('#consentCard [data-consent="no"]');
      await waitFor(async () => !(await cardOpen()), 2000);
      await ev("if (window.__flowP) await window.__flowP; window.__flowP = null; return 1;");
      await sleep(100);
      const calls = await ctl("/__test/calls");
      check(calls.ask_posts.length === 0 && await shownNothingSent(),
        `${flow.name}: No -> /api/ask was not posted and Nothing was sent`,
        JSON.stringify({ asks: calls.ask_posts.length, caps: calls.capture_posts.length }));
    } else {
      await sleep(150);
      const calls = await ctl("/__test/calls");
      check(calls.ask_posts.length === 0 && false,
        `${flow.name}: No -> /api/ask was not posted`,
        `card did not open; asks=${calls.ask_posts.length}`);
    }
  }

  // 60s lapse
  {
    const nonce = `n-flow-lapse-${flow.name.replace(/\W+/g, "")}`;
    await resetCase({
      capture_mode: "consent_once",
      consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce },
    });
    await flow.trigger();
    const opened = await waitFor(cardOpen, 2000);
    if (opened) {
      await ev("window.__advanceClock(60000); return 1;");
      await waitFor(async () => !(await cardOpen()), 2000);
      await ev("if (window.__flowP) await window.__flowP; window.__flowP = null; return 1;");
      await sleep(100);
      const calls = await ctl("/__test/calls");
      check(calls.ask_posts.length === 0 && calls.consent_posts.length === 0 && await shownNothingSent(),
        `${flow.name}: 60s lapse -> /api/ask was not posted and Nothing was sent`,
        JSON.stringify({ asks: calls.ask_posts.length, cp: calls.consent_posts }));
    } else {
      check(false, `${flow.name}: 60s lapse (card opened)`);
    }
  }

  // Yes
  {
    const nonce = `n-flow-yes-${flow.name.replace(/\W+/g, "")}`;
    await resetCase({
      capture_mode: "consent_once",
      consent_payload: { receivers: ["Anthropic"], new: ["Anthropic"], nonce },
    });
    await flow.trigger();
    const opened = await waitFor(cardOpen, 2000);
    if (opened) {
      await clickSel('#consentCard [data-consent="yes"]');
      await waitCalls(c => c.ask_posts.length === 1, 3000);
      await ev("if (window.__flowP) await window.__flowP; window.__flowP = null; return 1;");
      await sleep(100);
      const calls = await ctl("/__test/calls");
      const hasAttach = calls.ask_posts.length === 1 && Array.isArray(calls.ask_posts[0].attach) && calls.ask_posts[0].attach.length >= 1;
      check(calls.consent_posts.length === 1 && calls.consent_posts[0].body.nonce === nonce
        && calls.capture_posts.length === 2 && calls.ask_posts.length === 1 && hasAttach,
        `${flow.name}: Yes -> replays capture once and posts /api/ask once with attachment`,
        JSON.stringify({ cp: calls.consent_posts, caps: calls.capture_posts.length, asks: calls.ask_posts }));
    } else {
      check(false, `${flow.name}: Yes (card opened)`);
    }
  }
}

// =========================================================================
// 11. Settings: "Who receives what" block + "Take it back"
// =========================================================================
{
  await resetCase({
    consent_get: { receivers: ["Anthropic", "OpenAI"], accepted: ["Anthropic", "OpenAI"], when: "2026-12-17T10:30:00Z" },
    state_patch: { eleven: { on: true, key: true, voices: [], used_today: 0, cap: 20000 }, phone_on: true, whatsapp_on: false },
  });
  await ev("await refresh(); settings(true, 'voice'); return 1;");
  const rowReady = await waitEv("document.querySelector('#consentRow') && document.querySelector('#consentPics')?.textContent?.includes('Anthropic')", 2500);
  check(rowReady, "Settings shows 'Who receives what' block from GET /api/consent");
  if (rowReady) {
    const block = await ev(`
      const r = document.querySelector('#consentRow');
      return {
        title: r.querySelector('.t')?.textContent?.trim() || '',
        pics: r.querySelector('#consentPics')?.textContent?.trim() || '',
        spoken: r.querySelector('#consentSpoken')?.textContent?.trim() || '',
        phone: r.querySelector('#consentPhone')?.textContent?.trim() || '',
        wa: r.querySelector('#consentWa')?.textContent?.trim() || '',
        switches: r.querySelectorAll('input[type="checkbox"]').length,
        btn: r.querySelector('#consentWithdraw')?.textContent?.trim() || '',
      };
    `);
    check(block.title === "Who receives what", "Settings heading is 'Who receives what'", JSON.stringify(block));
    check(block.pics.includes("Anthropic") && block.pics.includes("OpenAI") && block.pics.includes("2026-12-17"),
      "Settings pictures line shows receivers and date", JSON.stringify(block));
    check(/elevenlabs/i.test(block.spoken) && /\bon\b/i.test(block.spoken),
      "Settings spoken replies line shows ElevenLabs on", JSON.stringify(block));
    check(/phone/i.test(block.phone) && /\bon\b/i.test(block.phone),
      "Settings phone line shows on", JSON.stringify(block));
    check(/whatsapp/i.test(block.wa) && /\boff\b/i.test(block.wa),
      "Settings WhatsApp line shows off", JSON.stringify(block));
    check(block.switches === 0, "last three lines are text only (no switches in consent block)", JSON.stringify(block));
    check(block.btn === "Take it back", "Settings has 'Take it back' button", JSON.stringify(block));

    await ev("atts = [{kind:'clip', label:'clipboard', text:'old secret'}]; renderAtts(); return 1;");
    await clickSel('#consentWithdraw');
    const withdrew = await waitCalls(c => c.consent_posts.some(p => p.body.withdraw === true), 2000);
    const calls = await ctl("/__test/calls");
    check(withdrew && calls.consent_posts.some(p => p.body.withdraw === true && p.token === "stub"),
      "'Take it back' posts withdraw with page token", JSON.stringify(calls.consent_posts));

    const updated = await waitEv("document.querySelector('#consentPics')?.textContent?.toLowerCase()?.includes('not accepted')", 2000);
    check(await ev("return atts.length;") === 0, "'Take it back' drops attachments waiting to be sent (#213 Codex review)",
      String(await ev("return atts.length;")));
    check(updated, "Settings refreshes after withdraw", await ev("return document.querySelector('#consentPics')?.textContent || ''"));
    await ev("settings(false); return 1;");
  }
}

// Use the actual controls with a stubbed refusal, keeping requests and feedback observable.
await resetCase();
await ev(`
  await refresh();
  const orig=window.fetch.bind(window);
  window.__actions=[]; window.__ticks=[];
  const save=setSetting; setSetting=(...args)=>(window.__save=save(...args));
  const origTick=tick; tick=(msg,...args)=>{__ticks.push(msg); origTick(msg,...args);};
  window.fetch=async (u,o)=>{
    if(u==='/api/consent' && o?.method==='POST' && JSON.parse(o.body).nonce==='expires')
      return Response.json({ok:false,need_click:true},{status:403});
    if(u==='/api/consent' && o?.method==='POST' && JSON.parse(o.body).nonce?.startsWith('slow-'))
      return new Promise(resolve=>{window.__inTime=j=>resolve(Response.json(j,{status:j.ok?200:403}));});
    if(u==='/api/consent' && o?.method==='POST' && JSON.parse(o.body).nonce==='late'){
      return new Promise(resolve=>{window.__refuse=()=>resolve(Response.json({ok:false,need_click:true},{status:403}));});
    }
    if(o?.method==='POST' && ['/api/settings','/api/companion-plugins/consent','/api/notify/act','/api/history'].includes(u)){
      const b=JSON.parse(o.body);
      if(u==='/api/history'&&!b.op) return Response.json({items:[{you:'test',him:'test'}]});
      __actions.push({u,b,key:o.headers['X-Nixi-Click']});
      if(b.sha256==='late-plugin') return new Promise(resolve=>{
        window.__pluginRefuse=()=>resolve(Response.json({ok:false,need_click:true},{status:403}));
      });
      if(__actions.filter(a=>a.u===u).length===2 && u!=='/api/settings') return Response.json({ok:true});
      return Response.json({ok:false,need_click:true},{status:403});
    }
    return orig(u,o);
  };
  onEvent({t:'consent',nonce:'late',receivers:['One']}); return 1;`);
await clickSel('#consentCard [data-consent="yes"]');
check(await waitEv("typeof window.__refuse==='function'"), "the first question is in flight");
if(await ev("return !!window.__refuse")){
  await ev("onEvent({t:'consent',nonce:'replacement',receivers:['Two']}); __refuse(); return 1");
  await sleep(100);
  check(await ev("return pendingConsent?.nonce==='replacement' && !$('#consentCard .nw-b.p').disabled && !$('#consentHint').textContent.includes('your own click')"),
    "a late refusal leaves the replacement question alone");
}
await ev("consentLapse(pendingConsent); window.__expiry=consentWait({nonce:'expires',receivers:['One']}); __advanceClock(CONSENT_TTL_MS-1000); return 1");
await clickSel('#consentCard [data-consent="yes"]');
await waitEv("$('#consentHint').textContent.includes('your own click')");
check(await ev("return pendingConsent?.held.length===1"), "refusal keeps the original waiter");
await ev("__advanceClock(1000); return 1");
check(await ev("return !pendingConsent && await __expiry==='no'"), "refusal keeps the original expiry");
for (const [answer, outcome] of [["ok:true", "yes"], ["ok:false,need_click:true", "no"]]) {
  await ev(`window.__inTime=null; window.__expiry=consentWait({nonce:'slow-${outcome}',receivers:['One']}); return 1`);
  await clickSel('#consentCard [data-consent="yes"]');
  check(await waitEv("typeof window.__inTime==='function'"), "the slow yes is in flight");
  await ev("__advanceClock(CONSENT_TTL_MS); return 1");
  check(await ev("return !!pendingConsent"), "time running out doesn't overrule a yes that is on its way");
  check(await ev(`__inTime({${answer}}); return await Promise.race([__expiry,sleep(3000)])`) === outcome && await ev("return !pendingConsent"),
    "the server's answer decides: "+outcome);
}
await ev("settings(true,'brain'); return 1");
const tab = () => key("Tab", {code:"Tab",windowsVirtualKeyCode:9});
const enter = () => key("Enter", {code:"Enter",windowsVirtualKeyCode:13});
const space = () => key(" ", {code:"Space",windowsVirtualKeyCode:32});
const tabFrom = async (from, to) => {
  await ev(`document.querySelector(${JSON.stringify(from)}).focus(); return 1;`);
  await tab();
  return ev(`return document.activeElement.matches(${JSON.stringify(to)})`);
};
await ev("document.querySelector('#rootSw').click(); return 1");
await sleep(100);
check(await ev("return !__actions.length && !$('#rootSw').checked"), "synthetic root click leaves the saved setting");
if(await tabFrom("#projAdd","#rootSw")) await space();
await ev("return await window.__save");
check(await waitEv("__actions.some(a=>a.b.root && a.key==='stub-click') && !$('#rootSw').checked"), "Tab and Space on root, refusal restores saved value");
await clickSel('[data-trust="trust"]');
await ev("return await window.__save");
check(await waitEv("__actions.some(a=>a.b.trust==='trust' && a.key==='stub-click') && $('[data-trust=ask]').classList.contains('on')"), "refused trust stays at Ask");
check(await ev("return !__ticks.some(t=>t.includes('just do it') || t.includes('root mode ON'))"), "refused settings are never announced as saved");
await ev("showTab('voice'); return 1");
await ev("$('#elevenConfirm').focus(); return 1");
await space();
const confirmed=await ev("return $('#elevenConfirm').checked");
const focused=await tabFrom('#elevenConfirm','#elevenSw');
if(focused) await space();
check(await waitEv("__actions.some(a=>a.b.eleven_on && a.b.confirm==='cloud' && a.key==='stub-click')"), "Tab and Space enable cloud voice with the key",
  JSON.stringify({confirmed,focused,actions:await ev("return __actions")}));

await ev("showTab('plugins'); plugConsent({id:'demo',name:'Demo',sha256:'hash'}); return 1");
if(await tabFrom('#plugCons button','#plugCons .nw-b.p')) await enter();
await sleep(100);
check(await ev("return !!$('#plugCons .nw-b.p') && __actions.some(a=>a.u.endsWith('/consent') && a.key==='stub-click')"), "refused plugin Allow keeps the question");
if(await ev("return !!$('#plugCons .nw-b.p')")) await clickSel('#plugCons .nw-b.p');
check(await waitEv("__actions.filter(a=>a.b.sha256==='hash').length===2"), "retry uses the same plugin hash");

await ev("plugConsent({name:'Old plugin',id:'old',sha256:'late-plugin'}); return 1");
await clickSel('#plugCons .nw-b.p');
check(await waitEv("typeof window.__pluginRefuse==='function'"), "the old plugin request is in flight");
if(await ev("return !!window.__pluginRefuse")){
  await ev("plugConsent({name:'New plugin',id:'new',sha256:'new'}); __pluginRefuse(); return 1");
  await sleep(100);
  check(await ev("return $('#plugCons').textContent.includes('New plugin') && !$('#plugCons .nw-b.p').disabled && !$('#plugErr').textContent"),
    "a late plugin refusal leaves the replacement card alone");
}
await ev("settings(false); await openPanel('history'); return 1");
await ev("$('#panel [data-close]').focus(); return 1");
await key("Tab", {code:"Tab",windowsVirtualKeyCode:9,modifiers:8});
check(await ev("return document.activeElement.id==='hClear'"), "Clear is in the tab order");
await enter();
check(await waitEv("__actions.some(a=>a.b.op==='clear' && a.key==='stub-click')"), "Enter on Clear sends the key");
await ev(`closePanels(); const e={key:'n1',card:{runs:[],buttons:['Go'],rev:'rev1'}};
  notifyRow={key:e.key,card:true}; notifyShow(notifyRow,'',e); return 1;`);
await clickSel('.ncb button');
await sleep(100);
check(await ev("return document.querySelector('.ncb button')?.tabIndex===-1 && __actions.some(a=>a.b.rev==='rev1' && a.key==='stub-click')"), "refused notification keeps its mouse-only action");
if(await ev("return !!document.querySelector('.ncb button')")) await clickSel('.ncb button');
check(await waitEv("__actions.filter(a=>a.b.rev==='rev1').length===2 && !notifyRow"), "notification retries the same revision");

if (exc.length) fails.push("uncaught page exceptions: " + exc.join(" | "));
ws.close();
if (fails.length) {
  console.error("FAILED (" + fails.length + "):\n  - " + fails.join("\n  - "));
  process.exit(1);
}
console.log("ALL CONSENT PAGE CHECKS PASSED");
"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(url, secs=20):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def _start_stub():
    page_bytes = PAGE.read_bytes()
    lock = threading.Lock()
    stop_event = threading.Event()
    sse_queues = []

    base_state = {
        "cwd": "/tmp/test",
        "cwd_display": "~/test",
        "turn_wait": "normal",
        "idle_mode": "off",
        "update_check": False,
        "tts_choice": "off",
        "voices": [],
        "whisper_model": "auto",
        "language": "en",
        "lang_active": "en",
        "size": 0.75,
        "bridge": False,
        "trust": "ask",
        "look": {},
        "eleven": {"on": False, "key": False, "voices": [], "used_today": 0, "cap": 20000},
        "phone_on": False,
        "whatsapp_on": False,
        "quick_actions": [],
    }
    state = dict(base_state)
    cfg = {
        "capture_mode": "ok",
        "ask_mode": "ok",
        "consent_payload": {"receivers": ["Anthropic"], "new": ["Anthropic"], "nonce": "n0"},
        "consent_get": {"receivers": ["Anthropic"], "accepted": [], "when": None},
    }
    calls = {
        "consent_posts": [],
        "consent_gets": [],
        "capture_posts": [],
        "ask_posts": [],
        "capture_in_flight": 0,
        "ask_in_flight": 0,
    }
    release_ev = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/json", headers=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _json_body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode()) if n else {}

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                return self._send(200, page_bytes, "text/html; charset=utf-8")
            if path == "/style/nixi.css":
                return self._send(200, (REPO / "app/static/style/nixi.css").read_bytes(), "text/css; charset=utf-8")
            if path == "/api/state":
                with lock:
                    return self._send(200, dict(state))
            if path == "/api/consent":
                with lock:
                    calls["consent_gets"].append({"token": self.headers.get("X-Nixi-Token")})
                    return self._send(200, dict(cfg["consent_get"]))
            if path == "/__test/calls":
                with lock:
                    return self._send(200, {
                        "consent_posts": list(calls["consent_posts"]),
                        "consent_gets": list(calls["consent_gets"]),
                        "capture_posts": list(calls["capture_posts"]),
                        "ask_posts": list(calls["ask_posts"]),
                        "capture_in_flight": calls["capture_in_flight"],
                        "ask_in_flight": calls["ask_in_flight"],
                        "sse_clients": len(sse_queues),
                    })
            if path == "/api/heard":
                return self._send(200, {"totals": {}})
            if path == "/api/location":
                return self._send(200, {"ok": False})
            if path == "/api/companion-plugins":
                return self._send(200, {"items": []})
            self._send(200, {})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q = queue.Queue()
                with lock:
                    sse_queues.append(q)
                try:
                    self.wfile.write(b": ok\n\n")
                    self.wfile.flush()
                    while not stop_event.is_set():
                        try:
                            ev = q.get(timeout=0.2)
                        except queue.Empty:
                            continue
                        if ev is None:
                            break
                        self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    with lock:
                        if q in sse_queues:
                            sse_queues.remove(q)
                return

            body = self._json_body()
            if path == "/__test/reset":
                with lock:
                    release_ev.set()
                    release_ev.clear()
                    state.clear()
                    state.update(base_state)
                    if "state_patch" in body:
                        state.update(body["state_patch"])
                    cfg["capture_mode"] = body.get("capture_mode", "ok")
                    cfg["ask_mode"] = body.get("ask_mode", "ok")
                    cfg["consent_payload"] = body.get("consent_payload", {"receivers": ["Anthropic"], "new": ["Anthropic"], "nonce": "n0"})
                    cfg["consent_get"] = body.get("consent_get", {"receivers": ["Anthropic"], "accepted": [], "when": None})
                    for k in ("consent_posts", "consent_gets", "capture_posts", "ask_posts"):
                        calls[k].clear()
                    calls["capture_in_flight"] = 0
                    calls["ask_in_flight"] = 0
                return self._send(200, {"ok": True})

            if path == "/__test/bus":
                with lock:
                    qs = list(sse_queues)
                for q in qs:
                    q.put(body)
                return self._send(200, {"ok": True, "sent": len(qs)})

            if path == "/__test/release":
                release_ev.set()
                return self._send(200, {"ok": True})

            if path == "/api/click-key":
                return self._send(200, {"key": "stub-click"})

            if path == "/api/consent":
                with lock:
                    calls["consent_posts"].append({"body": body, "token": self.headers.get("X-Nixi-Token"),
                                                   "click": self.headers.get("X-Nixi-Click")})
                    if body.get("nonce") == "n-yes-1" and len(calls["consent_posts"]) == 1:
                        return self._send(403, {"ok": False, "need_click": True})
                    if body.get("withdraw"):
                        cfg["consent_get"] = {"receivers": list(cfg["consent_get"].get("receivers") or ["Anthropic"]), "accepted": [], "when": None}
                    return self._send(200, {"ok": True})

            if path == "/api/capture":
                with lock:
                    calls["capture_posts"].append(body)
                    n = len(calls["capture_posts"])
                    mode = cfg["capture_mode"]
                    payload = dict(cfg["consent_payload"])
                    if mode == "hold_consent" and n == 1:
                        calls["capture_in_flight"] += 1
                if mode == "hold_consent" and n == 1:
                    release_ev.wait(timeout=10)
                    with lock:
                        calls["capture_in_flight"] = max(0, calls["capture_in_flight"] - 1)
                    return self._send(409, {"consent": payload})
                if mode == "consent_once" and n == 1:
                    return self._send(409, {"consent": payload})
                if mode == "consent_200_once" and n == 1:
                    return self._send(200, {"consent": payload})
                if mode == "consent":
                    return self._send(409, {"consent": payload})
                kind = body.get("kind", "window")
                att_kind = "clip" if kind == "clipboard" else kind
                return self._send(200, {"kind": att_kind, "label": kind, "path": f"/tmp/stub-{kind}.png"})

            if path == "/api/ask":
                with lock:
                    calls["ask_posts"].append(body)
                    n = len(calls["ask_posts"])
                    mode = cfg["ask_mode"]
                    payload = dict(cfg["consent_payload"])
                    if mode == "hold_consent_409" and n == 1:
                        calls["ask_in_flight"] += 1
                if mode == "hold_consent_409" and n == 1:
                    release_ev.wait(timeout=10)
                    with lock:
                        calls["ask_in_flight"] = max(0, calls["ask_in_flight"] - 1)
                    return self._send(409, {"consent": payload})
                if mode == "consent_409_once" and n == 1:
                    return self._send(409, {"consent": payload})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("X-Nixi-Route", "claude")
                self.end_headers()
                for ev in ({"t": "delta", "text": "streamed reply ok"}, {"t": "result", "text": "streamed reply ok"}):
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                    self.wfile.flush()
                return

            if path == "/api/settings":
                with lock:
                    state.update(body)
                    return self._send(200, dict(state))
            if path == "/api/quick":
                return self._send(200, {"handled": False})
            if path == "/api/devices":
                return self._send(200, {"mics": []})
            if path == "/api/request-timing":
                return self._send(200, {"ok": True})
            self._send(200, {})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()

    def close():
        stop_event.set()
        release_ev.set()
        with lock:
            for q in list(sse_queues):
                q.put(None)
        srv.shutdown()
        srv.server_close()

    return srv, close


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class ConsentFitTest(unittest.TestCase):
    def test_consent_card_replay_voice_and_settings(self):
        home = Path(tempfile.mkdtemp(prefix="nixi-consentfit-"))
        srv, close_stub = _start_stub()
        port = srv.server_address[1]
        cdp = _free_port()
        browser = None
        try:
            browser = start_browser(BROWSER, cdp, home / "chromium")
            self.assertTrue(_wait(f"http://127.0.0.1:{cdp}/json/version"), "chromium did not start")
            base = f"http://127.0.0.1:{port}"
            r = subprocess.run(
                ["node", "--input-type=module", "-e", _CDP_JS, str(cdp), f"{base}/?native=1#t=stub", base],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            if browser is not None:
                browser.terminate()
                try:
                    browser.wait(5)
                except subprocess.TimeoutExpired:
                    browser.kill()
            close_stub()
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
