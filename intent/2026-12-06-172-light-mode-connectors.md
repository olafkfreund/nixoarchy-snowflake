---
status: approved
issue: 172
author: olafkfreund
---

# Intent: Light mode plus chosen connectors

## Problem

Nixi's Claude can't use any of the user's Claude connectors or MCP servers. The user's claude.ai account has Google
Calendar, Gmail, Google Drive, Spotify and Hugging Face connected, and Claude Code has more MCP servers, but none of
them reach Nixi.

The cause is **Light mode** (config key `lean`, on by default). With it on, `build_cmd` in `app/server.py` (around line
6863) starts `claude -p` with `--tools` limited to `LEAN_TOOLS` (eight built-ins: Bash, Read, Edit, Write, Glob, Grep,
WebFetch, WebSearch), `--strict-mcp-config` and `--disable-slash-commands`. `--strict-mcp-config` with no
`--mcp-config` loads no MCP servers at all. Light mode exists for a good reason: Settings says every chat starts about
half the size, so it uses far less of the plan.

The only way to get connectors today is to turn Light mode off. That loads everything: every MCP server, connector,
skill and plugin, the full-size prompt in every chat. There is nothing in between.

Nixi already has its own links that don't go through Claude: mail and calendar via `gog`, music via `playerctl`,
WhatsApp and the Bluetooth phone. Those show things, but Claude can't act through them by voice. For example, it can't
move a meeting, search Drive or start a playlist.

## Proposed outcome

With Light mode still on, the user picks a few connectors in Settings, for example Calendar, Spotify and Drive.
Nixi's Claude can then use those, and only those:

- **By voice:** "move my 3 o'clock to tomorrow" or "play something for focus" works through the chosen connector.
- **Cost:** a chat stays close to Light mode's size, growing only by the chosen connectors' tools, not by everything
  the account has.
- **Clear state:** Settings shows which connectors are on, and that each one adds to every chat's size.
- **Default unchanged:** with nothing picked, Nixi behaves exactly as it does today.

## Affected users and systems

- **Users:** everyone with Light mode on (the default). Users with Light mode off see no change.
- **Code:** `app/server.py` (`build_cmd`, `DEFAULTS`, config validation, the settings API) and the Settings panel in
  `app/static/index.html`. Likely also the read-only settings and "Ask me first" hook paths, since connector tools pass
  through them. `docs/GUIDE.md` (settings reference).
- **Tests:** the command-building and settings tests, plus a fit test if the Settings panel grows.
- **Hosts:** razer and p620 after a release and a flake bump in nixos_config.

## Constraints

- **Off by default:** nothing is picked by default, so no one's usage or behaviour changes until they choose.
- **Trust levels still apply:**
  - Connector tools that change things (sending mail, trashing files, editing events) must follow the trust level
    the user picked.
  - "Ask me first" must ask before they run.
  - Guide (read-only) mode must not reach them in a way that writes.
- **No secrets in Nixi:** Nixi must not read, store or log connector tokens. It names which servers Claude may load,
  nothing more. Authentication stays with Claude.
- **Nothing reaches the page:** the list of available connectors and their names must not leak into logs or the page
  beyond what Settings shows.
- **Light mode's other limits stay:** slash commands off, lean prompt.
- **Workflow:** this repo's PR rules apply: the plugin sandbox tests if touched, and the README's "Working on it".

## Open questions

1. **Can it work at all?** Can `claude -p` with `--strict-mcp-config` load claude.ai account connectors through
   `--mcp-config`, or does Claude Code only add them when strict mode is off? The answer decides the design, and it
   needs checking against the docs and a real run before the spec.
2. **What can be picked?** claude.ai connectors only, local MCP servers from the user's Claude Code config only, or
   both?
3. **Read-only first?** Should a picked connector start limited to its read tools, with write tools as a separate
   choice? Or are the trust levels enough?
4. **Where it's set:** a Settings list only, or also a Nix option in the Home Manager module, so the choice can be
   declared per host?
