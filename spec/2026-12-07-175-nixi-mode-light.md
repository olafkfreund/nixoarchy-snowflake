---
status: approved
issue: 175
intent: intent/2026-12-07-175-nixi-mode-light.md
---

# Spec: Light mode and chosen connectors in Nixi mode

## Design

The companion keeps the setting and works out the deny-list, reusing #172's code. It hands both to the bridge as
environment, the way it already hands over the model. The bridge turns them into Claude session options. Each new chat
starts a new bridge process, so a change applies from the next new chat.

### The open questions, decided

1. **Where the setting lives:** the companion's `config.json`. Before reading the code I leaned towards nixi's config,
   but the companion already has everything else:
   - the settings API and its validation;
   - the Settings row;
   - the `claude mcp list` discovery with its per-folder cache and fail-closed rules (#172).

   Putting the setting in `nixi-shared.json` would mean running discovery inside the bridge, at every session start
   (5–30 s before the first answer). Reading the setting in two places would break "one source of truth". The bridge
   stays stateless: it only reads its environment.
2. **Only the companion's Settings** gets the switch. nixi's own card is out of scope. Its bridge sessions see no new
   environment, so they behave as today.
3. **A change applies from the next new chat.** This matches #172. A running chat keeps its tools: ACP fixes them at
   `newSession`. The Settings text says so.

### Companion (this repo)

- **The setting:**
  - **A new key, `nixi_lean`,** default `false`. The existing `lean` key is not reused: it defaults to `true`, and
    reusing it would switch every Nixi-mode user to Light mode on upgrade.
  - **The connectors list:** `connectors` is shared with standalone Light mode. It is one list of names, validated as
    in #172.
- **Settings (`app/static/index.html`):**
  - In Nixi mode, Brain shows a "Light mode" switch bound to `nixi_lean`, with the existing `#connRow` under it.
  - The rest of the `.nx` block (model, effort, cost limit) stays hidden, because nixi owns those.
  - The trust text names nixi's levels: Guide gets no connectors; Mechanic gets the picked ones, each asked about
    as today.
- **`Bridge.env()` (`app/server.py`):** when `BRIDGED`, the agent is Claude and `nixi_lean` is on, it sets:
  - `NIXI_LEAN=1`;
  - `NIXI_LEAN_DENY`, a JSON list of `mcp__<server>` prefixes for the servers that were not picked;
  - `NIXI_LEAN_DENY` is left unset (no connectors) when nothing is picked, the list is missing or failed, or the
    trust is Guide.

  `NIXI_LEAN` and `NIXI_LEAN_DENY` are always removed from the inherited environment first, so a stale value never
  leaks in.
- **Discovery folder:** `claude mcp list` runs in the folder the bridge's agent runs in, not in `ST.cwd`. The rule is
  the bridge's own: `NIXI_CWD` if set, else `~/.config/nixi` if it exists, else HOME. It goes through the existing
  `mcp_servers()` and `mcp_deny()` (cache, refresh in the background when stale, fail closed). `/api/connectors` lists
  that folder in Nixi mode.

  When Light mode is on, the companion also passes that folder as `NIXI_CWD`. It is the folder the bridge would pick
  anyway, so behaviour doesn't change, and the list and the session can't use different folders.

### Bridge (olafkfreund/nixi-nixarchy, `bridge/bridge.js`)

In the Claude branch of `newSession`'s `_meta.claudeCode.options`, when `NIXI_LEAN === "1"`:

- `tools: [Bash, Read, Edit, Write, Glob, Grep, WebFetch, WebSearch]`: the same eight as the companion's `LEAN_TOOLS`.
  No `Skill` tool and no skill listing. The tutor brief (`~/.config/nixi/CLAUDE.md`) already says to read
  `~/.config/nixi/SKILL.md` directly when there is no skill mechanism.
- **Connectors, when `NIXI_LEAN_DENY` is a valid JSON list of strings starting `mcp__`:** `disallowedTools` set to
  that list. The adapter appends it to its own.
- **Otherwise:** `strictMcpConfig: true`, which loads no user servers and no connectors. nixi's own servers
  (ai-mirror at Mechanic) are passed by the bridge, and the adapter merges them after the client options
  (`acp-agent.js`, `mcpServers: {...userProvidedOptions.mcpServers, ...mcpServers}`), so they still load.
- **The lean prompt:** through `extraArgs` (`exclude-dynamic-system-prompt-sections`, `disable-slash-commands`), which
  the adapter merges, so its own system prompt is kept.
- **Codex and OpenCode** ignore both variables.
- **An unset `NIXI_LEAN`** leaves the session exactly as today.
- **Trust is untouched:** `claudePermissions` and `trustPolicy` run as before. Light mode only removes tools, and Guide
  cancels every connector call anyway.

## Alternatives rejected

- **The setting in `nixi-shared.json`, read by the bridge:** the bridge would need its own `claude mcp list` at every
  session start, which is slow and duplicates #172's cache and fail-closed rules.
- **Reusing `lean`:** it defaults to on, so it would change every Nixi-mode user's chats on upgrade (a constraint).
- **Passing only the picked servers with `strictMcpConfig`:** claude.ai connectors aren't config entries that can be
  passed; they come with the account. So denying the unpicked servers is the only way, as in #172.
- **Restarting the bridge on change:** it would end the current chat. The next new chat is enough, and matches #172.
- **The switch in nixi's own card too:** out of scope (open question 2). It can come later through the same variables.

## Risks

- **Old bridge, new companion:** the switch would do nothing. The release order is the bridge first, then the
  companion; one nixos_config bump moves both. An old bridge ignores the variables, so nothing fails.
- **A server named like nixi's own (`ai-mirror`) in the user's list:** if it isn't picked, its deny prefix would also
  block nixi's desktop control. The companion leaves `ai-mirror` out of the deny-list and does not offer it as a
  connector.
- **A different folder:** if the companion's copy of the bridge's folder rule drifts from the bridge, the list may
  belong to the wrong folder. Mostly user-scope servers are the same everywhere, and a project server missing from the
  list would load unblocked. To guard against this, the companion sets `NIXI_CWD` to the folder it computed when Light
  mode is on, so both sides agree by construction.
- **The adapter's option names may change:** `tools`, `strictMcpConfig`, `disallowedTools` and `extraArgs` were read
  from claude-agent-acp 0.112.0 (SDK 0.3.331). A bridge test pins the shape it sends; the live check proves it works.
- **Hosts:** p620 and razer, both in Nixi mode.

## Verification

- **Bridge unit tests (node, as the repo's `*.test.js`):**
  - `NIXI_LEAN` unset gives today's options;
  - lean with no deny-list gives `strictMcpConfig` and the eight tools;
  - a valid deny-list gives `disallowedTools` without strict;
  - an invalid deny-list fails closed to strict;
  - Codex and OpenCode are unchanged;
  - ai-mirror is still attached at Mechanic.
- **Companion unit tests:**
  - `Bridge.env()` sets nothing when `nixi_lean` is off or the agent isn't Claude;
  - stale values are removed;
  - the deny-list matches the picks;
  - nothing is set for Guide or a missing list;
  - `ai-mirror` is never denied;
  - `NIXI_CWD` is set to the discovery folder;
  - `nixi_lean` saves and validates, and defaults to off.
- **Settings fit test:** in Nixi mode the Light mode switch and connectors row show, while model, effort and cost stay
  hidden; a toggle saves `nixi_lean`.
- **Before and after on p620:** first-turn tokens of a Nixi-mode chat with Light mode off (today's baseline), on with
  nothing picked, and on with only Spotify. Expected order: off > Spotify > nothing picked, with Spotify adding about
  7k over nothing picked. The Spotify chat can use a Spotify tool, and not a Gmail one.
- **Deployed:** after the bumps, Settings → Brain on p620 shows the switch, and the same Spotify-only check passes on
  the installed build.
