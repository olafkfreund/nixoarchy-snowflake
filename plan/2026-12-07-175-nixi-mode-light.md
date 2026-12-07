---
status: approved
issue: 175
spec: spec/2026-12-07-175-nixi-mode-light.md
tiers:
  1: "heavy — security: the bridge's tool limits must fail closed and never touch trust or nixi's own servers"
  2: "heavy — security: the deny-list and env handed to the bridge must fail closed, and stale values must never leak"
  3: "standard — new Settings logic in the page, with a fit test"
  4: "light — documentation only, with the existing docs check"
reviewers:
  - codex (plan)  # steps 1 and 2 are heavy, so the plan review runs (agent-team default)
  - codex (diff)  # a provider other than the implementer (Claude, the manager)
files:
  - plan/2026-12-07-175-nixi-mode-light.md
  - app/server.py
  - app/static/index.html
  - tests/test_connectors.py
  - tests/settings_fit.mjs
  - docs/GUIDE.md
  - "olafkfreund/nixi-nixarchy: bridge/lean.js (new)"
  - "olafkfreund/nixi-nixarchy: bridge/lean.test.js (new)"
  - "olafkfreund/nixi-nixarchy: bridge/lean-bridge.test.js (new)"
  - "olafkfreund/nixi-nixarchy: bridge/bridge.js"
dependencies: []
---

# Plan: Light mode and chosen connectors in Nixi mode

Every step stays with the manager: the steps are sequential (the companion relies on the bridge's variables), and no
step meets a hand-off condition. Two repos: the bridge in olafkfreund/nixi-nixarchy (local checkout
`/mnt/code/Source-home/GitHub/nixi-nixarchy`, branch from `origin/master`), the companion here (worktree
`/tmp/claude-1000/snowflake-175`, branch `feat/175-nixi-mode-light`).

## Approved decisions (from the spec)

- **The setting:**
  - It lives in the companion's `config.json` as `nixi_lean` (bool, default `false`). `lean` is not reused: it
    defaults to on.
  - The connectors list is the existing `connectors` key from #172.
- **The variables the companion passes to the bridge:** when `BRIDGED` and `nixi_lean` is on, `Bridge.env()` sets:
  - `NIXI_LEAN=1`;
  - `NIXI_LEAN_DENY`, a JSON list of `mcp__<server>` prefixes for the servers that were not picked;
  - `NIXI_CWD`, the folder the deny-list was made for.

  `NIXI_LEAN_DENY` is not set when nothing is picked, at Guide, or when the list is missing, failed, for another
  folder or more than an hour old. When every listed server is picked, it is set to `[]`: an empty list means deny
  none, not "no connectors". Both lean variables are always removed from the inherited environment first.

  The variables are set only when nixi's `agent` setting is `"claude"` or empty. An empty setting may still resolve
  to Codex or OpenCode inside the bridge, which then ignores them.
- **The discovery folder** follows the bridge's own rule exactly:
  - `NIXI_CWD` if set, made absolute against `ST.cwd`, the bridge process's working folder;
  - else `~/.config/nixi` if the path exists (`os.path.exists`, like the bridge's `existsSync`);
  - else HOME.

  The companion passes the absolute result as `NIXI_CWD`. Discovery goes through #172's `mcp_servers()` and
  `mcp_deny()`.
- **Freshness, for both modes:** `mcp_deny()` returns `None` (strict) when the list is more than an hour old, and
  starts a refresh in the background. This also tightens standalone #172, which used a stale list. There's one known
  limit: a server added after the last discovery, at most an hour earlier, isn't on the list, so it isn't denied. The
  Guide says so.
- **ai-mirror:** only in Nixi mode, `ai-mirror` is never offered and never denied, because nixi attaches its own
  server under that name. `Bridge.env()` drops `mcp__ai-mirror` from the list, the endpoint omits it, and a saved
  `ai-mirror` pick is ignored there. The shared `mcp_deny()` and the standalone command are unchanged.
- **The bridge:** for Claude only, when `NIXI_LEAN === "1"`, it adds four session options:
  - `tools`: the eight lean tools (no Skill; the tutor brief reads `~/.config/nixi/SKILL.md` directly);
  - with a valid deny-list, `disallowedTools` set to it (an empty list is valid); otherwise `strictMcpConfig: true`;
  - **The bridge's own trust check:** it forces strict whenever its own effective trust is Guide when the session
    starts, whatever the companion passed. The companion's reading of trust may be older.
  - `extraArgs`: `exclude-dynamic-system-prompt-sections` and `disable-slash-commands`.
- **`nixi_lean` must be a JSON boolean:** in the config file and in the settings POST. Anything else is dropped. The
  POST does not coerce it with `bool()` the way it does `lean`.
- **The Settings wording for Mechanic** follows the existing permission setting: asked, or approved automatically in
  YOLO mode. It does not promise that he always asks.

  Codex and OpenCode, and an unset `NIXI_LEAN`, give exactly today's options. Trust and permissions are untouched.
  nixi's own `mcpServers` (ai-mirror at Mechanic) are merged by the adapter after the client options, so they still
  load.
- **Scope:** only the companion's Settings gets the switch, not nixi's own card. A change applies from the next new
  chat.

## Steps

1. **Bridge** (nixi-nixarchy):
   - **`bridge/lean.js` (new):** exports `leanOptions(env, agentName, trust)`. It returns `{}` unless
     `agentName === "claude"` and `env.NIXI_LEAN === "1"`. Otherwise it returns `tools`, `extraArgs` and either:
     - `disallowedTools`, when `trust` is not `"guide"` and `NIXI_LEAN_DENY` parses as a JSON array (possibly empty)
       of strings, each matching `^mcp__[A-Za-z0-9_-]{1,128}$`;
     - `strictMcpConfig: true` for anything else: Guide, unset, bad JSON, not an array, or a bad entry.
   - **`bridge/bridge.js`:** in the Claude branch of `newSession`'s `_meta.claudeCode.options` (about line 647; the
     call starts at line 646, `settingSources` is at 661), spread
     `...leanOptions(process.env, agentName, effectiveTrust())` beside `settingSources`.
   - **Tests:**
     - `bridge/lean.test.js`: unit cases for every branch above. These include an empty list (deny none, not strict),
       and Guide with a valid non-empty list (strict).
     - `bridge/lean-bridge.test.js`: uses `testing/run-bridge.js` and the fake agent's logged `newSession` meta to
       check the real bridge sends:
       - the options when `NIXI_LEAN=1`;
       - nothing new when it's unset, or for Codex;
       - strict at Guide even with a deny-list inherited;
       - ai-mirror still in `mcpServers` at Mechanic with lean on.

   Verify by `(cd bridge && npm ci && node --test ./*.test.js)` → all pass. Check `python3 tools/test_nixi.py` passes
   as well. Commit, push, and open a PR in nixi-nixarchy that links this plan.
   Deps: none
   Traps:
   - nixi's CONTRIBUTING requires a `node --test` case for bridge logic.
   - Check whether nixi-nixarchy's CI wants its own `plan/` file for a PR. If so, record a pointer to this plan there
     (a deviation here).
   - Never test against the user's live `~/.config/omarchy`: `run-bridge.js` uses a temp HOME.

2. **Companion server** (`app/server.py`):
   - **The setting:**
     - `DEFAULTS` (about line 187): add `"nixi_lean": False`.
     - Accept it only as a JSON boolean: `load_config` drops a non-bool value (about line 437, beside the
       `connectors` check). The settings POST (about line 11855) sets it only when `isinstance(b["nixi_lean"],
       bool)`. Don't add it to the `bool()` coercion loop.
     - `state_info()` (line 11274): add `"nixi_lean"`.
   - **The folder:** a `bridge_folder()` helper with the bridge's exact rule:
     - `NIXI_CWD` made absolute against `ST.cwd`;
     - else `~/.config/nixi` if `os.path.exists`;
     - else HOME.
   - **Freshness:** `mcp_deny(tr, folder)` (line 7057) returns `None` when the snapshot is more than 3600 s old,
     after starting the refresh. Update `test_old_list_still_used_but_refreshed` (`tests/test_connectors.py:172`) to
     expect `None` and the refresh, and rename it. Nothing else changes in `mcp_deny`: standalone keeps denying
     ai-mirror when it isn't picked.
   - **The environment, in `Bridge.env()` (line 7312):**
     - pop `NIXI_LEAN` and `NIXI_LEAN_DENY`;
     - if `CFG.get("nixi_lean") is True` and nixi's `agent` setting is `"claude"` or empty, set `NIXI_LEAN=1` and
       `NIXI_CWD=bridge_folder()`;
     - with `deny = mcp_deny("readonly" if trust_nixi() == "guide" else "ask", folder)` not `None`, set
       `NIXI_LEAN_DENY=json.dumps([d for d in deny if d != "mcp__ai-mirror"])`. `[]` is kept: it means deny none.
   - **`/api/connectors`** (line 11387): when `BRIDGED`:
     - list `bridge_folder()` instead of `ST.cwd`, with `ai-mirror` filtered out;
     - report `lean` from `nixi_lean`;
     - compare `ok` against the same folder.
   - **`main`:** when `BRIDGED`, `nixi_lean` is on and connectors are picked, call
     `mcp_refresh_bg(bridge_folder())`.
   - **Tests, in `tests/test_connectors.py`** (`_ServerEnv`, temp HOME, `BRIDGED` patched):
     - env unchanged when off;
     - stale `NIXI_LEAN*` removed;
     - nothing set for an explicit Codex or OpenCode agent; set for `"claude"` and for empty;
     - strict (no `NIXI_LEAN_DENY`) when nothing is picked, at Guide, or with a missing list, one for another folder,
       or one over an hour old;
     - all picked gives `NIXI_LEAN_DENY=[]`;
     - the Spotify-only deny-list;
     - ai-mirror:
       - in Nixi mode, never in `NIXI_LEAN_DENY` and never listed;
       - in standalone, the same picks still deny it;
       - a saved `ai-mirror` pick is ignored in Nixi mode;
     - `NIXI_CWD` is absolute and matches the folder, including a relative inherited `NIXI_CWD` and a
       `~/.config/nixi` that is a file;
     - `nixi_lean` default; a string `"false"` or a number is dropped from both the file and the POST;
     - the endpoint folder when bridged.

   Verify by `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → OK. Write the failing
   cases first: the env cases fail before the change, which gives the `2 red` evidence.
   Deps: 1 (the variable names)
   Traps:
   - Tests never import the server under the real HOME (#176).
   - Use `_ServerEnv` and mock `claude_bin`, `mcp_refresh_bg` and the hook files as `_ConnectorBase` does.
   - `nixi_conf()` reads the real `~/.config/omarchy`: patch `trust_nixi`.

3. **Settings** (`app/static/index.html`):
   - **The row:** a `<div class="row nxo" id="nixiLeanRow">` in the Brain tab after `#trustOpts`'s row. It holds a
     `nixiLeanSw` switch, "Light mode", with the same small text as `leanSw`.
   - **CSS:** add `body:not(.nixi) .nxo{display:none!important}` next to line 107.
   - **`renderConn()`** (line 5415): when `info.bridge`:
     - move `#connRow` into `#nixiLeanRow`, and back under `leanSw` otherwise;
     - hide it on `info.nixi_lean===false`;
     - swap its trust sentence for nixi's levels: "At Guide he gets none. At Mechanic they follow your Mechanic
       setting: he asks first, unless you allowed everything.";
     - leave out a saved `ai-mirror` pick.
   - **Settings binding:** `renderSettings` sets `nixiLeanSw` from `info.nixi_lean`. The change handler calls
     `setSetting({nixi_lean:on})` and shows a tick naming "from your next new chat".
   - **`tests/settings_fit.mjs`, a new #175 case with `info.bridge=true`:**
     - the switch and connectors row show;
     - model, effort and cost stay hidden;
     - a toggle saves `nixi_lean`;
     - the row hides when it's off;
     - with `info.bridge=false` the row is back under `leanSw`.

   Verify by `nix develop -c python3 -B -m unittest discover -s tests -p test_settings_fit.py` → OK.
   Deps: 2
   Traps:
   - Build the rows with `hx` (textContent only), as `connDraw` does.
   - Keep #172's refresh on reopen (`setOpens`).
   - Headless `--disable-gpu` browsers only.

4. **Guide** (`docs/GUIDE.md`):
   - The Nixi mode note: Light mode and connectors now work in Nixi mode.
   - A `nixi_lean` row in the settings reference.
   - In "Connectors in Light mode", a Nixi-mode paragraph (Guide gets none, from the next new chat, only the
     companion's Settings).

   Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude
   test_accessories_fit.py --exclude test_new_character_fit.py` → all pass (also the full suite for steps 1–3).
   Deps: 3
   Traps: none

## Post-merge

1. **Merge order:** merge the nixi-nixarchy PR first, then this repo's PR. Merging needs the user's go-ahead.
2. **Release:** a version PR to 1.11.0, merged after CI, then `gh release create v1.11.0`.
3. **nixos_config:** in a clean worktree at `origin/main`, run `nix flake update nixi nixi-companion` and open a PR.
   After CI passes, merge it.
4. **Baseline before the deploy:** on p620, start a new Nixi chat and send one fixed prompt, "what time is it?", at
   Mechanic, with the same model. Record its first-turn input tokens (input plus cache read plus cache creation) from
   the Claude Code transcript the adapter writes under `~/.claude/projects/` for the bridge's folder
   (`~/.config/nixi`). This is the "off" figure; record it under Evidence.
5. **Deploy:**
   - Announce on the agent bus.
   - Check `git -C ~/.config/nixos diff nixarchy-theme.nix`, and copy the file in if it differs.
   - p620: `AGENT_BUS_ANNOUNCED=1 nh os switch .` from the worktree.
   - razer: `just deploy-via-p620 razer`.
   - Restart Nixi on both, with the Hypr signature taken from the folder that holds `.socket.sock`.
6. **Live check:** the user turns on Light mode in Settings → Brain. Measure the same way as the baseline (same
   prompt, trust, model and transcript count), in a new chat each time:
   - **On, nothing picked:** record the tokens.
   - **On, Spotify only:** record the tokens. Expect off > Spotify > nothing picked, with the Spotify delta about 7k;
     record the delta.
   - **Tool availability, from the Spotify session's transcript** (the tools sent to the model):
     - Spotify tools present, no Gmail tools;
     - ai-mirror present at Mechanic, also in the nothing-picked (strict) session.

## Tests

- Bridge: `(cd bridge && npm ci && node --test ./*.test.js)` and `python3 tools/test_nixi.py` in nixi-nixarchy → all
  pass.
- Companion: `test_connectors.py`, `test_settings_fit.py`, then the CI runner above → all pass.

## Rollback

- Turn Light mode off in Settings, which gives today's sessions. Or revert either PR: an old bridge ignores the
  variables, and an old companion never sets them.
- In nixos_config, revert the bump PR and redeploy.

## Deviations

- Step 2, the parser: in the bridge's folder (`~/.config/nixi`, which Claude was never trusted in) `claude mcp list` prints every local server as `<name>: <cmd> - - Not checked (folder not trusted; run `claude` here)`. #172's parser rejected that row, so the whole list failed and Nixi-mode Light mode would always be strict. Found by running the real command there after review r1. `_mcp_parse` now accepts exactly that status as `unchecked` (still listed, so still denied unless picked); any other unknown status still fails the list. The page notes it as "not checked yet".

## Evidence

- 1: olafkfreund/nixi-nixarchy 8bdfcbf (PR #243): bridge/lean.js, bridge/lean.test.js, bridge/lean-bridge.test.js, bridge/bridge.js
- 1 red: `node --test lean.test.js lean-bridge.test.js` (helper written, bridge not wired) → 4 fail: deny-list, strict, Guide strict, ai-mirror under strict
- 1: `node --test lean.test.js lean-bridge.test.js` → 13 pass, 0 fail
- 1: `(cd bridge && node --test ./*.test.js)` → 304 pass, 0 fail; `python3 tools/test_nixi.py` → all checks passed
- 2: app/server.py, tests/test_connectors.py (this commit)
- 2 red: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` (tests first) → FAILED (failures=1, errors=7): the stale list still used, and no bridge_folder/nixi_lean
- 2: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → Ran 26 tests, OK
- 3: app/static/index.html, tests/settings_fit.mjs
- 3 red: `nix develop -c python3 -B -m unittest discover -s tests -p test_settings_fit.py` on the page before step 3 → FAILED: TypeError reading 'closest' of null (no #nixiLeanSw)
- 3: `nix develop -c python3 -B -m unittest discover -s tests -p test_settings_fit.py` → OK
- 2: real `claude mcp list` in ~/.config/nixi parsed by `_mcp_parse` → 50 servers (35 unchecked, 13 connected, 1 needs auth, 1 failed); before 77a4f0e → None
- 4: docs/GUIDE.md
- 2 red: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` (review r1 tests first) → FAILED (failures=2, errors=1)
- 2: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → Ran 29 tests, OK (072aac9)
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 110/110 files passed (steps 1–4)
- 4: same runner after review r1 and the parser fix → 110/110 files passed
- post-merge 4 (baseline, Light mode off): first-turn input tokens (input + cache read + cache creation) of the five latest Nixi-mode chats in ~/.claude/projects/-home-olafkfreund--config-nixi → 48252 (2026-12-07), 64126, 44823, 42722, 41763; model claude-opus-5-5

## Review triage

- codex-plan r1: 7 findings
- codex-plan r1 F1 [blocker] mcp_deny used a list over an hour old, so a server added since could load unpicked => fixed (plan/2026-12-07-175-nixi-mode-light.md: a stale list is strict, in both modes; the residual window is documented)
- codex-plan r1 F2 [blocker] exempting ai-mirror in the shared mcp_deny would stop standalone denying it, and a saved pick would reappear in the page => fixed (plan/2026-12-07-175-nixi-mode-light.md: Nixi mode only, in Bridge.env, the endpoint and the page)
- codex-plan r1 F3 [blocker] the companion's trust reading could differ from the bridge's at session start, so Guide could get connectors => fixed (plan/2026-12-07-175-nixi-mode-light.md: the bridge forces strict at its own effective Guide)
- codex-plan r1 F4 [blocker] all picked gave an empty deny-list, which the bridge treated as invalid, so strict => fixed (plan/2026-12-07-175-nixi-mode-light.md: [] means deny none)
- codex-plan r1 F5 the companion lacked the spec's Claude-only gate => fixed (plan/2026-12-07-175-nixi-mode-light.md: set only for agent "claude" or empty, with tests)
- codex-plan r1 F6 the live check could not give the spec's three-way comparison => fixed (plan/2026-12-07-175-nixi-mode-light.md: off, nothing picked, Spotify, all through the bridge and counted from its transcripts)
- codex-plan r1 F7 nixi_lean validation copied lean's bool() coercion, and the Mechanic wording promised asking under YOLO => fixed (plan/2026-12-07-175-nixi-mode-light.md: JSON booleans only; wording follows the permission setting)
- codex-diff r1: 3 findings
- codex-diff r1 F1 [blocker] discovery called claude_bin(), which is None in Nixi mode, so the connector list always failed and every chat stayed strict => fixed (072aac9)
- codex-diff r1 F2 a saved ai-mirror-only pick passed the empty-picks check and gave NIXI_LEAN_DENY=[] (deny none) => fixed (072aac9)
- codex-diff r1 F3 Bridge.env() read nixi's config twice, so an agent change mid-launch could give NIXI_AGENT=claude without Light mode => fixed (072aac9)
