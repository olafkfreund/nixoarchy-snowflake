---
status: approved
issue: 175
author: olafkfreund
---

# Intent: Light mode and chosen connectors in Nixi mode

## Problem

Light mode with chosen connectors (#172, v1.10.0) cannot be used on the user's own machines. p620 and razer run Nixi
in **Nixi mode**: the companion is built with `NIXI_BRIDGE` set (`services.nixi.companion`), and every request goes
through nixi's bridge (`bridge/bridge.js` in olafkfreund/nixi-nixarchy).

In Nixi mode:

- **Settings hides it:** Settings → Brain hides the whole Claude block (model, effort, Light mode and the new
  connectors row) with `body.nixi .nx{display:none}` in `app/static/index.html`. The user saw only the trust line and
  Chat size.
- **The bridge has no Light mode:** it opens the Claude session through the Agent SDK adapter with
  `settingSources: ["user"]` and permissions from the trust level, but no tool limits. As far as the code shows, every
  Nixi-mode chat loads all the user's MCP servers, claude.ai connectors and skills, and the full prompt. That is the
  cost Light mode exists to avoid. This is read from the code, not yet measured.
- **Settings live in nixi:** model and effort reach the bridge from nixi's own config (`nixi_conf()` →
  `NIXI_MODEL`, `NIXI_REASONING_EFFORT` in `Bridge.env()`), not from the companion's `config.json`.

#172 built and tested the feature for the standalone build only. The spec knew Nixi mode skipped it, but did not check
that the user's hosts run Nixi mode.

## Proposed outcome

On a Nixi-mode host, the user can:

- **Turn on Light mode:** each chat starts with only the tools Nixi needs, close in size to standalone Light mode.
- **Pick connectors:** tick a few connectors, for example Spotify or Calendar. Claude can use those, and only those.
- **Use one Settings page:** the same "Light mode" switch and "Connectors in Light mode" row as the standalone build,
  in Settings → Brain.
- **Keep today's behaviour by default:** until the user turns Light mode on, Nixi mode behaves as it does today.

## Affected users and systems

- **nixi-nixarchy (`bridge/bridge.js`):** session options for Light mode and the chosen connectors, read from nixi's
  config or the bridge's environment. Its tests.
- **nixoarchy-snowflake:** `Bridge.env()` and the settings path in `app/server.py`, the Settings panel in
  `app/static/index.html` (show the Light mode row in Nixi mode), `docs/GUIDE.md`, and the tests for each.
- **nixos_config:** flake bumps for both repos, then deploys to p620 and razer.
- **Users:** Nixi-mode users. Standalone users see no change.

## Constraints

- **Nixi's rules come first:**
  - Light mode only removes tools; it must never add one that nixi's trust level would refuse.
  - Guide stays read-only.
  - Nixi's own MCP servers (desktop control at Mechanic) must keep working when trust allows them.
- **Default unchanged:** nothing changes for a Nixi-mode user until they turn Light mode on.
- **Fail closed:** if the connector list can't be read, no connectors load. This matches #172.
- **No secrets:** neither repo reads, stores or logs connector tokens. Authentication stays with Claude.
- **One source of truth:** one place holds the setting, not two that can disagree. Which place is open question 1.
- **Other harnesses:** the bridge also runs Codex and OpenCode. Light mode must leave them alone, or the spec must say
  what it means for them.
- **Release order:** the bridge change must be released before a companion that relies on it. An older bridge must
  ignore the new setting, not fail.

## Open questions

1. **Where the setting lives:**
   - nixi's config, next to model and effort, which the bridge already reads; or
   - the companion's `config.json`, passed to the bridge as environment, the way `Bridge.env()` passes the model.
2. **Whether nixi's own card should get the switch:** nixi's own Quickshell card (`Conversation.qml`), or only the
   companion's Settings.
3. **When a change takes effect:** a session's tools are fixed when it starts (ACP sets them at `newSession`). Does a
   change apply at the next new chat, which is #172's behaviour, or restart the bridge at once?
