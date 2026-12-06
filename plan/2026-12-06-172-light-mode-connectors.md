---
status: draft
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
  - tests/settings_fit.mjs  # only if the new row needs a fit case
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
- **Fail closed:** with nothing picked, an empty or failed list, or Guide mode (`trust() == "readonly"`), the flags
  are exactly today's, `--strict-mcp-config` included. A picked name that isn't listed is ignored.
- **No read-only switch:** "Ask me first" already gates `mcp__.*` (`hooks_file`). "Just do it" runs connector tools
  without asking, and Settings says so.
- **Settings:** a "Connectors" row under Light mode, hidden while Light mode is off. One switch per server with its
  state, and a cost line: Spotify about 7k tokens, Calendar or Drive about 13k each, per chat.
- **No Nix option.** `docs/GUIDE.md` documents the setting.
- **Measured sizes** (spec): Light today 16.3k; every server denied 19.0k; Spotify only 23.5k; all three 44.5k;
  Light off 49.0k.

## Steps

1. **The setting.** `app/server.py`:
   - Add `"connectors": [],` to `DEFAULTS` next to `"lean": True` (line 187).
   - Add `"connectors": ("connector_list",),` to the settings schema next to `"look": ("look_dict",),` (line 341).
   - In `_shared_value` (line 355), add a `connector_list` kind: a list of at most 20 entries, each a `str` of 1 to 64
     characters with no control characters (use `stages._CTRL`, as `plugins._bad` does).
   - **Verify:** new `tests/test_connectors.py` validation cases pass: a non-list, 21 entries, a 65-character name and
     a name with `\n` are rejected, and `["claude.ai Spotify"]` is accepted. Also run
     `python3 -m pytest tests/test_shared_settings.py`.
   - Deps: none
   - Traps: import the server only through the `nixi_env` pattern in `tests/test_approvals.py` (lines 34-51). Tests
     must never import the server under the real HOME (#176).
2. **The server list and the command.** `app/server.py`, next to `LEAN_TOOLS` (line 6981) and in `build_cmd` (line
   6997):
   - `_mcp_tool_prefix(name)`: the mapping above.
   - `MCP` cache: names, statuses, the time of the last refresh and an ok flag, plus a lock.
   - `mcp_servers(refresh=False)`: runs `[claude_bin(), "mcp", "list"]` with a 30 s timeout, parses lines of the form
     `<name>: <rest> - <status>` (status text after the last ` - `), and stores names and statuses only. On any error
     it stores ok=False and keeps no list.
   - **In `build_cmd`:** replace the lean branch (line 7015) as follows. The command is today's, except when
     `CFG["connectors"]` is non-empty, `trust() != "readonly"` and the cache is ok and non-empty. In that case it
     omits `--strict-mcp-config` and adds `--disallowedTools` followed by the unpicked servers' prefixes.
   - If the cache is older than an hour, start a background refresh but build with what is there. A stale list is
     used; an empty list fails closed.
   - **Red check (before the edit):** the new `build_cmd` tests in `tests/test_connectors.py` fail. They cover four
     cases: Spotify picked with a fake server list (no strict flag, every other server denied), nothing picked
     (today's command), an empty or failed cache (strict), and Guide mode (strict). Mapping cases cover a claude.ai,
     a plugin and a plain name.
   - **Verify (after the edit):** they pass, and `python3 -m pytest tests/test_approvals.py` still passes.
   - Deps: 1
   - Traps:
     - Patch `subprocess` in tests: no real `claude` runs in tests.
     - Don't log the server list or `claude mcp list` output.
     - `send_hooks_file` (the "Just do it" trust level) matches only Bash, so connector tools there run without
       asking. That's by design; don't widen it.
3. **The endpoint and the refresh.** `app/server.py`:
   - In `do_GET` (line 11278), next to `/api/plugins` (line 12074), add `/api/connectors`. It returns
     `{"items": [{"name", "status"}], "ok": bool, "lean": bool}`, refreshing first when `?refresh=1`.
   - In `main` (line 12511), start one background `mcp_servers(refresh=True)` thread, the way the other start-up
     threads are started (line 12599).
   - The settings `POST` already validates through the schema from step 1, so no handler change is needed there.
   - **Verify:** a `tests/test_connectors.py` endpoint test with a patched `mcp_servers`. The full suite passes:
     `python3 -m pytest tests -q`.
   - Deps: 2
   - Traps: the endpoint is local only, like the others (127.0.0.1). Return names and statuses only, never URLs or
     commands.
4. **The Settings row.** `app/static/index.html`, after the Light mode switch (line 1215):
   - Add a `#connRow`, hidden unless Light mode is on (follow `leanSw` at lines 5551 and 5918).
   - It loads `/api/connectors?refresh=1` when Settings opens.
   - It shows one switch per server, named and with its status. The switches save `connectors` through
     `setSetting`.
   - It shows the cost line and the "Just do it runs them without asking" note.
   - Server names are inserted as text, never as HTML.
   - **Verify:** `python3 -m pytest tests/test_settings_fit.py` passes. If the row isn't covered yet, add a case to
     `tests/settings_fit.mjs`.
   - Deps: 3
   - Traps: browser tests run headless with `--disable-gpu`. Never preview in the user's GPU Chrome (it crashed
     Hyprland twice).
5. **Docs.** `docs/GUIDE.md`: add `connectors` to the settings reference table, and a short "Connectors in Light
   mode" note covering the cost line, Guide mode and the trust levels.
   - **Verify:** `python3 -m pytest tests/test_docs_names.py`.
   - Deps: 4
   - Traps: none.

## Post-merge

1. **Release and bump:** release a new version, then bump `nixi-companion` in nixos_config. Deploy p620 from a clean
   worktree and razer via p620.
2. **Live check on p620:** pick only Spotify. A Haiku "hi" run from Nixi lists only `mcp__claude_ai_Spotify__*`, and
   its first-turn size is within 1k of 23.5k.

## Tests

```bash
python3 -m pytest tests/test_connectors.py tests/test_approvals.py tests/test_shared_settings.py tests/test_settings_fit.py tests/test_docs_names.py -q
python3 -m pytest tests -q
```

Expected: all pass. `test_connectors.py` fails before steps 1 and 2.

## Rollback

Revert the PR and release. A `connectors` key left in a user's config is then unused (check the config loader keeps or drops unknown keys without error).
Light mode goes back to `--strict-mcp-config` for everyone.

## Deviations

None yet.

## Evidence

## Review triage
