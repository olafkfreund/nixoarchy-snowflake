---
status: draft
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

  `NIXI_LEAN_DENY` is not set when nothing is picked, at Guide, or when the list is missing, failed, or for another
  folder. Both lean variables are always removed from the inherited environment first.
- **The discovery folder** follows the bridge's own rule: `NIXI_CWD` if set, else `~/.config/nixi` if it exists, else
  HOME. Discovery goes through #172's `mcp_servers()` and `mcp_deny()`. `ai-mirror` is never offered and never denied.
- **The bridge:** for Claude only, when `NIXI_LEAN === "1"`, it adds four session options:
  - `tools`: the eight lean tools (no Skill; the tutor brief reads `~/.config/nixi/SKILL.md` directly);
  - with a valid deny-list, `disallowedTools` set to it; otherwise `strictMcpConfig: true`;
  - `extraArgs`: `exclude-dynamic-system-prompt-sections` and `disable-slash-commands`.

  Codex and OpenCode, and an unset `NIXI_LEAN`, give exactly today's options. Trust and permissions are untouched.
  nixi's own `mcpServers` (ai-mirror at Mechanic) are merged by the adapter after the client options, so they still
  load.
- **Scope:** only the companion's Settings gets the switch, not nixi's own card. A change applies from the next new
  chat.

## Steps

1. **Bridge** (nixi-nixarchy):
   - **`bridge/lean.js` (new):** exports `leanOptions(env, agentName)`. It returns `{}` unless
     `agentName === "claude"` and `env.NIXI_LEAN === "1"`. Otherwise it returns `tools`, `extraArgs` and either:
     - `disallowedTools`, when `NIXI_LEAN_DENY` parses as a non-empty JSON array of strings, each matching
       `^mcp__[A-Za-z0-9_-]{1,128}$`;
     - `strictMcpConfig: true` for anything else (unset, empty, bad JSON, a bad entry).
   - **`bridge/bridge.js`:** in the Claude branch of `newSession`'s `_meta.claudeCode.options` (about line 647),
     spread `...leanOptions(process.env, agentName)` beside `settingSources`.
   - **Tests:**
     - `bridge/lean.test.js`: unit cases for every branch above.
     - `bridge/lean-bridge.test.js`: uses `testing/run-bridge.js` and the fake agent's logged `newSession` meta to
       check the real bridge sends:
       - the options when `NIXI_LEAN=1`;
       - nothing new when it's unset, or for Codex;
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
     - Validate it as a bool wherever `lean` is: `load_config`, the settings POST and `SHARED_RULES` (line 313; copy
       `lean`'s rule).
     - `state_info()` (line 11274): add `"nixi_lean"`.
   - **The folder:** a `bridge_folder()` helper with the bridge's rule (`NIXI_CWD`, else `~/.config/nixi` if it is a
     directory, else HOME).
   - **The deny-list:** `mcp_deny(tr, folder)` (line 7057) leaves out `ai-mirror` (never denied). Return values are
     otherwise unchanged.
   - **The environment, in `Bridge.env()` (line 7312):**
     - pop `NIXI_LEAN` and `NIXI_LEAN_DENY`;
     - if `CFG.get("nixi_lean")`, set `NIXI_LEAN=1` and `NIXI_CWD=bridge_folder()`;
     - with `deny = mcp_deny("readonly" if trust_nixi() == "guide" else "ask", folder)` not `None`, set
       `NIXI_LEAN_DENY=json.dumps(deny)`.
   - **`/api/connectors`** (line 11387): when `BRIDGED`, list `bridge_folder()` instead of `ST.cwd`, and report `lean`
     from `nixi_lean`. `ok` compares against the same folder.
   - **Connector names:** filter `ai-mirror` out of the listed items.
   - **`main`:** when `BRIDGED`, `nixi_lean` is on and connectors are picked, call
     `mcp_refresh_bg(bridge_folder())`.
   - **Tests, in `tests/test_connectors.py`** (`_ServerEnv`, temp HOME, `BRIDGED` patched):
     - env unchanged when off;
     - stale `NIXI_LEAN*` removed;
     - strict (no `NIXI_LEAN_DENY`) when nothing is picked, at Guide, or with a missing list or one for another
       folder;
     - the Spotify-only deny-list;
     - `ai-mirror` never denied or listed;
     - `NIXI_CWD` matches the folder;
     - `nixi_lean` default, validation and save;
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
     - swap its trust sentence for nixi's levels: "At Guide he gets none. At Mechanic he asks before each one runs."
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
4. **Baseline before the deploy:** on p620, record the first-turn input tokens of a Nixi-mode chat as it is today.
   Use `claude -p --output-format stream-json --verbose` from `~/.config/nixi` with `--setting-sources user`, as #172
   measured, and record it under Evidence.
5. **Deploy:**
   - Announce on the agent bus.
   - Check `git -C ~/.config/nixos diff nixarchy-theme.nix`, and copy the file in if it differs.
   - p620: `AGENT_BUS_ANNOUNCED=1 nh os switch .` from the worktree.
   - razer: `just deploy-via-p620 razer`.
   - Restart Nixi on both, with the Hypr signature taken from the folder that holds `.socket.sock`.
6. **Live check:** the user ticks Light mode and Spotify in Settings → Brain, then starts a new chat. Then:
   - the first-turn tokens drop against the baseline, and Spotify adds about 7k over nothing picked;
   - "what's playing" uses a Spotify tool;
   - a Gmail request finds no Gmail tool.

## Tests

- Bridge: `(cd bridge && npm ci && node --test ./*.test.js)` and `python3 tools/test_nixi.py` in nixi-nixarchy → all
  pass.
- Companion: `test_connectors.py`, `test_settings_fit.py`, then the CI runner above → all pass.

## Rollback

- Turn Light mode off in Settings, which gives today's sessions. Or revert either PR: an old bridge ignores the
  variables, and an old companion never sets them.
- In nixos_config, revert the bump PR and redeploy.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

None yet.
