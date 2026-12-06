---
status: approved
issue: 172
intent: intent/2026-12-06-172-light-mode-connectors.md
---

# Spec: Light mode plus chosen connectors

## Findings that shape the design (measured 2026-12-06, Claude Code 2.1.337)

**1. Can it work at all? Yes, but not through `--strict-mcp-config`.**

- With `--strict-mcp-config`, `claude -p` loads no MCP tools at all, and that includes the claude.ai connectors.
- Without it, `claude -p` loads every server, connectors included (Gmail 31 tools, Drive 15, Hugging Face 14,
  Calendar 9, Spotify 5, plus the local servers).
- With Light mode's `--tools` list and **no** strict flag, `--disallowedTools mcp__<server>` removes a whole server.
  Denying every server except Calendar, Drive and Spotify left exactly those three, apart from two servers missing
  from the hand-written deny-list. So the deny-list must be built from the full server list.
- `claude mcp list` names all 50 servers, including plugin ones (`plugin:pdf-viewer:pdf`), and takes about 8 s.

**2. What it costs: connectors are not small.** First-turn size for "hi" on Haiku, in tokens:

| Setup | Tokens | vs today |
|---|---|---|
| Light mode today (strict) | 16,280 | — |
| Light, every server denied (no strict) | 18,982 | +2.7k |
| + Spotify only | 23,491 | +7.2k |
| + Google Drive only | 29,381 | +13.1k |
| + Google Calendar only | 29,579 | +13.3k |
| + Calendar, Drive and Spotify | 44,487 | +28.2k |
| Light mode off | 48,985 | +32.7k |

So "close to Light mode's size" holds for one small connector, not for several. Settings must say what each one
costs.

## Design

**What you can pick (intent question 2): any server `claude mcp list` shows**, both claude.ai connectors and local or
plugin MCP servers. There's one list, as Claude Code itself shows it.

**New setting.** `connectors` in `DEFAULTS` (`app/server.py`, next to `"lean": True` around line 184):

- An empty list by default.
- Validated in the config schema (around line 363): a list of at most 20 strings, each at most 64 characters, with no
  control characters.
- Stored as the names `claude mcp list` prints (for example `claude.ai Spotify`).

**Finding the servers.** A new `mcp_servers()` in `app/server.py`:

- Runs `claude mcp list` with `claude_bin()`, a 30 s timeout and no shell.
- Keeps each server's name and whether it's connected, ok or needs authentication. It drops URLs and commands.
- The result is cached in memory and refreshed in three cases: when Settings opens the list, when the companion
  starts (in the background), and at most once an hour, the first time a chat needs it after the hour is up.
- It never writes the list to the log.

**Building the command.** Changes to `build_cmd` (`app/server.py:6863`), which applies only while Light mode is on:

- **Nothing picked, or Guide mode:** exactly today's flags, `--strict-mcp-config` included.
- **Something picked, and the cache has the server list:** keep `--tools LEAN_TOOLS --disable-slash-commands
  --exclude-dynamic-system-prompt-sections`. Drop `--strict-mcp-config`. Add `--disallowedTools` with one
  `mcp__<server>` entry for every listed server that isn't picked.
  - **Name mapping (as tested):** `claude.ai X` → `claude_ai_X`, then `plugin:a:b` → `plugin_a_b`, then any character
    outside `[A-Za-z0-9_-]` → `_`.
- **Fail closed:** if the cache is empty or the last refresh failed, use `--strict-mcp-config` (no connectors). A
  picked name that is no longer listed is ignored.

**Guide mode (intent question 3).** In Light mode, Guide (read-only, `--permission-mode plan`) never gets connectors:
it always keeps `--strict-mcp-config`, so it can't reach a connector that writes. With Light mode off, Guide is
unchanged from today: everything loads, as it already does, and plan mode governs writes. This change touches only
the Light mode command. (Clarified after the plan review, r1 F5.)

**Per project folder (plan review r1 F1).** Chats run in the current project folder (`ST.cwd`), and `claude mcp list`
can differ per folder (project `.mcp.json`). The server list is therefore found in that folder and kept with it. A
list found for another folder never builds a deny-list: until a list for the current folder is ready, the command
fails closed (`--strict-mcp-config`).

**Read-only first? No separate read-only switch (intent question 3).** The trust levels already cover it:

- **"Ask me first":** its PreToolUse hook already matches `mcp__.*` (`hooks_file`), so every connector tool asks
  first.
- **"Mechanic":** asks like "Ask me first", through the same hook file.
- **"Just do it":** runs them without asking, which is what that level means. Settings says so next to the list.

**Settings.** Under the Light mode switch in `app/static/index.html` (around line 1115), a "Connectors" row:

- One switch per server, with its state (for example "needs sign-in").
- A line saying that each connector makes every chat bigger: Spotify about 7k tokens, Calendar or Drive about 13k.
- The row is hidden while Light mode is off, because then everything loads anyway.
- The settings API (`set` handler) accepts `connectors`. A new read-only endpoint returns the cached server list.

**Where it's set (intent question 4): Settings only.** There's no Nix option in this change. One can follow if a host
ever needs the choice declared.

**Docs.** `docs/GUIDE.md`: add `connectors` to the settings reference table and a short section under Light mode
covering the costs and the trust levels.

## Alternatives rejected

- **`--mcp-config` naming the picked servers, with strict kept:** claude.ai connectors aren't defined in a local JSON
  file, so they can't be named this way. It would only work for local servers.
- **Light mode off:** loads everything, at about 49k tokens per chat, three times today's size. That's what the
  intent set out to avoid.
- **A hand-written deny-list in the code:** it misses servers the user adds later. The test showed two servers
  slipping through it.
- **Picking single tools instead of whole connectors** (for example only Calendar's "list events" and "create
  event"): this would be cheaper per chat, but it needs a probe run to enumerate each server's tools, and a much
  bigger Settings list. Left for later if the size proves too much.
- **A read-only switch per connector:** connector tools have no reliable read or write label to filter on, and the
  trust levels already gate writes.

## Risks

- **A new server between refreshes:** a server added after the last `claude mcp list` isn't on the deny-list, so it
  loads until the next refresh (at most an hour, or when Settings opens). This only happens when something is picked.
  Fail-closed covers an empty cache, not a stale one.
- **Naming changes upstream:** if Claude Code changes how it names MCP tools, the deny entries stop matching and
  every server loads. The tests pin the mapping. A size check in the verification catches a mismatch.
- **Size:** picking several connectors costs real usage. The Settings text states the measured numbers.
- **"Just do it" with write-capable connectors:** for example sending mail or trashing a Drive file without asking.
  That's the user's chosen trust level, and it's stated next to the list.
- **A slower first chat:** an 8 s `claude mcp list` on a cold cache. It runs in the background at start, so a chat
  only waits if the cache is still empty, and then it fails closed instead of waiting.

## Verification

- **Unit tests** (new, in the style of the existing command-building tests, using `nixi_env`):
  - `build_cmd` with Light mode on and nothing picked is identical to today's.
  - With Spotify picked and a fake server list: no `--strict-mcp-config`, and every other server appears as
    `mcp__…` in `--disallowedTools`.
  - An empty or failed cache gives `--strict-mcp-config`.
  - Guide mode always gives `--strict-mcp-config`.
  - The name mapping, for a claude.ai, plugin and plain server name.
  - Config validation rejects a non-list, more than 20 entries, and over-long names.
- **Live check** (read-only, on p620, a Haiku "hi" run):
  - With only Spotify picked, the tool list shows only `mcp__claude_ai_Spotify__*`.
  - The first-turn size is within 1k of the 23.5k measured above.
- **Fit test:** for the new Settings row, if the existing settings fit tests need one.
- **The full test suite passes.** The plugin sandbox tests aren't affected (no plugin code changes).
