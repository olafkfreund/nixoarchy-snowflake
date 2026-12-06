---
status: approved
issue: 172
spec: spec/2026-12-06-172-light-mode-connectors.md
tiers:
  1: "standard — a new validated setting kind at a trust boundary (the settings API); regression check: new validation tests"
  2: "heavy — decides which MCP tools Claude may load and must fail closed (security); red check: the build_cmd tests fail before the change"
  3: "standard — a read-only endpoint and a background refresh; checked by an endpoint test"
  4: "standard — a new Settings row with page logic; checked by the settings fit test"
  5: "light — docs only, one file, checked by the docs-names test"
reviewers:
  - codex (plan)  # step 2 is heavy, so the plan review runs (agent-team default)
  - codex (diff)  # a provider other than the implementer (Claude, the manager)
files:
  - plan/2026-12-06-172-light-mode-connectors.md
  - app/server.py
  - app/static/index.html
  - docs/GUIDE.md
  - tests/test_connectors.py  # new: setting, mapping, build_cmd, endpoint
  - tests/settings_fit.mjs  # the connectors row case
  - spec/2026-12-06-172-light-mode-connectors.md  # Guide with Light mode off, per folder (plan review r1)
dependencies: []
---

<!-- markdownlint-disable MD013 -->

# Plan: Light mode plus chosen connectors

The manager does every step, in order, in one session. Each builds on the one before, so nothing is handed off and
`coders:` is empty.

## Approved decisions (from the intent and spec)

- **What can be picked:** any server `claude mcp list` shows, claude.ai connectors and local or plugin servers alike.
  Each is stored by the name that command prints (for example `claude.ai Spotify`).
- **The setting:** `connectors`, an empty list by default. At most 20 strings of at most 64 characters, with no
  control characters.
- **The server list:** found with `claude mcp list` (`claude_bin()`, 30 s timeout, no shell). Only names and status
  are kept, in memory, never logged. It's refreshed in the background at start, when Settings asks, and at most once
  an hour when a chat needs it.
- **Light mode with something picked and a server list ready:**
  - Keep `--tools LEAN_TOOLS --disable-slash-commands --exclude-dynamic-system-prompt-sections`.
  - Drop `--strict-mcp-config`.
  - Add `--disallowedTools` with `mcp__<mapped>` for every listed server that isn't picked.
  - **Mapping:** `claude.ai X` → `claude_ai_X`, then `plugin:a:b` → `plugin_a_b`, then any character outside
    `[A-Za-z0-9_-]` → `_`.
- **Fail closed:** with nothing picked, an empty or failed list, a list found for a different project folder, or Guide
  mode (`trust() == "readonly"`), the Light mode flags are exactly today's, `--strict-mcp-config` included. A picked
  name that isn't listed is ignored.
- **Per folder:** the list is found with `cwd=ST.cwd` and kept with that folder. A folder change means strict mode
  until a list for the new folder is ready.
- **Light mode off:** unchanged. Everything loads, Guide included, as today.
- **No read-only switch:** "Ask me first" already gates `mcp__.*` (`hooks_file`). "Just do it" runs connector tools
  without asking, and Settings says so.
- **Settings:** a "Connectors" row under Light mode, hidden while Light mode is off. One switch per server with its
  state, and a cost line: Spotify about 7k tokens, Calendar or Drive about 13k each, per chat.
- **No Nix option.** `docs/GUIDE.md` documents the setting.
- **Measured sizes** (spec): Light today 16.3k; every server denied 19.0k; Spotify only 23.5k; all three 44.5k;
  Light off 49.0k.

## Steps

Tests run with the repo's dev shell (pytest isn't installed):
`nix develop -c python3 -B -m unittest tests.test_connectors -v`.

1. **The setting.** `app/server.py`:
   - Add `"connectors": [],` to `DEFAULTS` next to `"lean": True` (line 187).
   - Add `"connectors": ("connector_list",),` to the shared settings schema next to `"look": ("look_dict",),` (line
     341).
   - In `_shared_value` (line 355), add a `connector_list` kind: a list of at most 20 entries, each a `str` of 1 to 64
     characters with no control characters (use `stages._CTRL`, as `plugins._bad` does).
   - **The local loader (around line 429):** a `connectors` value that fails `_shared_value(..., ("connector_list",))`
     is dropped, which leaves the default.
   - **The settings POST (around line 11749):** when `connectors` is in the body and passes the same check,
     `upd["connectors"] = list(b["connectors"])`. An invalid value is ignored, so the previous choice stays.
   - **`state_info()` (around line 11206):** add `"connectors": list(CFG.get("connectors") or [])`, so a reopened
     Settings, and the POST response that `setSetting` puts in `info`, both carry the saved choice.
   - **Verify:** `tests/test_connectors.py` covers these cases:
     - Validation rejects a non-list, 21 entries, a 65-character name and a name with `\n`, and accepts
       `["claude.ai Spotify"]`.
     - A POST of `["claude.ai Spotify"]` saves it, and a later `state_info()` returns it.
     - An invalid POST leaves the earlier choice in place.
     - A bad value in the config file loads as `[]`.

     Also run `nix develop -c python3 -B -m unittest tests.test_shared_settings`.
   - Deps: none
   - Traps: import the server only through the `nixi_env` pattern in `tests/test_approvals.py` (lines 34-51). Tests
     must never import the server under the real HOME (#176).
2. **The server list and the command.** `app/server.py`, next to `LEAN_TOOLS` (line 6981) and in `build_cmd` (line
   6997):
   - `_mcp_tool_prefix(name)`: the mapping in the decisions.
   - **`MCP` cache:** the folder the list was found in, the names with their statuses, the time it was found, an ok
     flag and a lock.
   - **`mcp_servers(cwd, refresh=False)`:**
     - Runs `[claude_bin(), "mcp", "list"]` with `cwd=cwd`, a 30 s timeout and no shell.
     - **Parsing:** every non-empty line after the header (`Checking MCP server health…`) must have the form
       `<name>: <rest> - <status>`. The name is the text before the first `": "` that is followed by a URL or a
       command, and the status is the text after the last `" - "`.
     - **Statuses** map to `connected`, `needs_auth`, `failed` or `other`, matched by `✔`, "Needs authentication" or
       `✘`. Nothing else is kept: no URLs and no commands.
     - **All or nothing:** any line that doesn't parse, a non-zero exit, a timeout or an empty list sets ok=False and
       clears the list, including a list that succeeded before.
   - **In `build_cmd`:** the lean branch (line 7015) builds today's flags unless all of these hold:
     - `CFG["connectors"]` is non-empty;
     - `trust() != "readonly"`;
     - the cache is ok and non-empty;
     - the cache's folder equals `ST.cwd`.

     When they all hold, it omits `--strict-mcp-config` and adds `--disallowedTools` followed by the unpicked servers'
     prefixes. If the cache is for another folder or more than an hour old, start one background refresh for
     `ST.cwd` (it can't start twice, because of the lock).
   - **Red check (before the edit):** the new tests in `tests/test_connectors.py` fail. With `subprocess.run`
     patched, they cover:
     - **Parsing:** real-shaped output with `claude.ai Google Calendar: https://… - ✔ Connected`,
       `plugin:pdf-viewer:pdf: node /x/y.js - ✔ Connected`, `semble: semble serve - ✘ Failed to connect` and a
       `! Needs authentication` line. Only names and the four statuses come back.
     - **Failures:** a line that doesn't parse, a non-zero exit, and a timeout after an earlier success each leave
       ok=False, and `build_cmd` is strict.
     - **Commands:**
       - With Spotify picked and a good list for `ST.cwd`, there's no strict flag and every other server is denied,
         with the right prefixes.
       - With nothing picked, the command is today's.
       - With the list for another folder, it's strict.
       - Guide with Light mode on is strict.
       - Guide with Light mode off matches today's command.
     - **Mapping:** a claude.ai, a plugin and a plain name.
   - **Verify (after the edit):** they pass, and `nix develop -c python3 -B -m unittest tests.test_approvals` still
     passes.
   - Deps: 1
   - Traps:
     - No real `claude` runs in tests.
     - Don't log the list or the command's output.
     - `send_hooks_file` (the "Just do it" trust level) matches only Bash, by design.
3. **The endpoint and the refresh.** `app/server.py`:
   - In `do_GET` (line 11278), add `/api/connectors` with the private-route token check used by `/api/wa/thread`
     (line 11286: `X-Nixi-Token` against `TOKEN`, 403 otherwise).
   - It returns `{"items": [{"name", "status"}], "ok": bool, "lean": bool, "picked": [...]}` for `ST.cwd`, refreshing
     first when `?refresh=1`.
   - In `main` (line 12511), start one background `mcp_servers(ST.cwd, refresh=True)` thread, like the start-up
     threads at line 12599.
   - **Verify:** `tests/test_connectors.py` endpoint tests:
     - Without the token, the request gets 403 and `mcp_servers` isn't called.
     - With the token, the response has names, statuses and `picked`, and no URLs or commands.

     Then run the full suite with `nix develop -c python3 -B -m unittest discover -s tests`.
   - Deps: 2
   - Traps: send the window token from the page the way other private GETs do.
4. **The Settings row.** `app/static/index.html`, after the Light mode switch (line 1215):
   - Add a `#connRow`, hidden unless Light mode is on (follow `leanSw` at lines 5551 and 5918).
   - It loads `/api/connectors?refresh=1` with the token when Settings opens.
   - It shows one switch per server, named and with its status. Each switch is checked from `info.connectors` and
     saves the full list through `setSetting({connectors})`.
   - It shows the cost line, the "Just do it runs them without asking" note, and that "Ask me first" and "Mechanic"
     ask first.
   - Names are set with `textContent`, never `innerHTML`.
   - **Verify:** add a case to `tests/settings_fit.mjs` with a fake `/api/connectors` answer (three servers, one
     picked). The case checks four things:
     - the row shows when Light mode is on;
     - the picked switch is on after reopening Settings;
     - toggling one sends the new list;
     - the row hides when Light mode is off.

     Run it through `nix develop -c python3 -B -m unittest tests.test_settings_fit`.
   - Deps: 3
   - Traps: browser tests are headless with `--disable-gpu`. Never preview in the user's GPU Chrome.
5. **Docs.** `docs/GUIDE.md`:
   - Add `connectors` to the settings reference table.
   - Add a short "Connectors in Light mode" note:
     - the cost line;
     - per folder;
     - Guide gets none in Light mode;
     - "Ask me first" and "Mechanic" ask first;
     - "Just do it" doesn't.
   - **Verify:** `nix develop -c python3 -B -m unittest tests.test_docs_names` passes. Then read the new table row and
     note against these decisions.
   - Deps: 4
   - Traps: none.

## Post-merge

1. **Release and bump:** release a new version, then bump `nixi-companion` in nixos_config. Deploy p620 from a clean
   worktree and razer via p620.
2. **Live check on p620:** pick only Spotify. A Haiku "hi" run from Nixi lists only `mcp__claude_ai_Spotify__*`, and
   its first-turn size is within 1k of 23.5k.

## Tests

```bash
nix develop -c python3 -B -m unittest tests.test_connectors tests.test_approvals tests.test_shared_settings tests.test_settings_fit tests.test_docs_names -v
nix develop -c python3 -B -m unittest discover -s tests
```

Expected: all pass. `tests.test_connectors` fails before steps 1 and 2.

## Rollback

Revert the PR and release. A `connectors` key left in a user's config is then unused (check the config loader keeps or drops unknown keys without error).
Light mode goes back to `--strict-mcp-config` for everyone.

## Deviations

- **Step 2, `--disallowedTools` form:** the deny-list goes in one comma-joined argument instead of one argument per
  server, so the variadic flag can't swallow a later argument. Checked live on p620 (Claude Code 2.1.337), with
  every server but Spotify denied: only `mcp__claude_ai_Spotify__*` loaded (13 tools in all), and the first turn was
  23,761 tokens.
- **Step 3, start-up refresh:** `main` runs `claude mcp list` at start only when Light mode is on and something is
  picked. With nothing picked, nothing new runs at start (intent: no change until the user chooses).
- **Step 4, Settings text:** it names the page's trust levels ("Ask me first", "Just do it", "Look, don't touch").
  Mechanic and Guide are nixi bridge modes, and a bridged companion doesn't build this command, so Mechanic isn't
  named.
- **Steps 1 to 3, test runner:** the tests import `test_speakable`, so they run with `tests/` as the top level:
  `python3 -B -m unittest discover -s tests -p <file>`, as `.github/ci/run_tests.py` does.

## Evidence

- 1: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → before the change 5 tests: failures=3, errors=2 (KeyError 'connectors'); after: Ran 5 tests, OK (52adba5)
- 1: `nix develop -c python3 -B -m unittest discover -s tests -p test_shared_settings.py` → Ran 48 tests, OK
- 2 red: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → errors=9, AttributeError: module 'server' has no attribute 'MCP'
- 2: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → Ran 14 tests, OK (f3f0d5d)
- 2: `nix develop -c python3 -B -m unittest discover -s tests -p test_approvals.py` → Ran 17 tests, OK
- 2: `claude -p --tools <LEAN> --disable-slash-commands --exclude-dynamic-system-prompt-sections --disallowedTools <49 servers, comma-joined>` → MCP tools ['claude_ai_Spotify'], 13 tools, first turn 23,761 tokens
- 3: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → before the change 403 test failed (404 != 403); after: Ran 16 tests, OK (dd33a91)
- 4: `nix develop -c python3 -B -m unittest discover -s tests -p test_settings_fit.py` → Ran 1 test, OK (the four connectors checks included) (1491826)
- 5: `nix develop -c python3 -B -m unittest discover -s tests -p test_docs_names.py` → Ran 8 tests, OK (b4ee6e6)
- 2: `nix develop -c python3 -B -m unittest discover -s tests -p test_connectors.py` → after the diff review fixes, Ran 18 tests, OK (c72bc0f)
- 2: `_mcp_parse` on this machine's real `claude mcp list` output → 50 servers parsed (46 connected, 3 failed, 1 needs sign-in)
- 4: `nix develop -c python3 -B -m unittest discover -s tests -p test_settings_fit.py` → after the diff review fixes, Ran 1 test, OK (cap check included) (c72bc0f)
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 110/110 files passed (c72bc0f)

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] one cache for every project folder; a list from another folder could build the deny-list => fixed (plan/2026-12-06-172-light-mode-connectors.md)
- codex-plan r1 F2 [blocker] the settings POST, local loader and state_info were not wired, so a save would not survive reopening => fixed (plan/2026-12-06-172-light-mode-connectors.md)
- codex-plan r1 F3 [blocker] the endpoint was placed in do_POST and had no window-token check => fixed (plan/2026-12-06-172-light-mode-connectors.md)
- codex-plan r1 F4 [blocker] fail-closed tests skipped the real parser, partial output, a non-zero exit and a timeout after success => fixed (plan/2026-12-06-172-light-mode-connectors.md)
- codex-plan r1 F5 Guide mode with Light mode off was undefined => fixed (spec/2026-12-06-172-light-mode-connectors.md)
- codex-plan r1 F6 pytest is not installed and the fit and docs checks did not prove the new row => fixed (plan/2026-12-06-172-light-mode-connectors.md)
- codex-diff r1: 5 findings
- codex-diff r1 F1 [blocker] build_cmd checked the list against ST.cwd and Popen read ST.cwd again, so a folder change mid-launch could mix two folders => fixed (c72bc0f)
- codex-diff r1 F2 [blocker] the parser took the header by prefix anywhere and any text before ": " as a name, so a diagnostic line could become a name and a header-like row was skipped => fixed (c72bc0f)
- codex-diff r1 F3 Settings kept one list for a minute regardless of folder, and a late reply could fill the row after a switch => fixed (c72bc0f)
- codex-diff r1 F4 a 21st pick was silently refused while the box stayed ticked, and the focus guard skipped the redraw => fixed (c72bc0f)
- codex-diff r1 F5 two callers could both start a background refresh before either took the lock => fixed (c72bc0f)
- codex-diff r2: 1 finding (the GitHub @codex review on 6b03561)
- codex-diff r2 F1 Settings never fetched the list again on reopen: renderConn looked for an "open" class but settings() sets "on", and closing did not reset the state => fixed (tests/settings_fit.mjs: a reopen check, red on the old page with one fetch, green with two)
