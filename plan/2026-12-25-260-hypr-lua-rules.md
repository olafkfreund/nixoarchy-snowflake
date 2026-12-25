---
status: draft
issue: 260
tiers:
  1: "standard — about 10 changed lines in one launcher function plus a new test file; no existing check covers hypr_rules"
reviewers:
  - codex (plan)    # agent-team default: not obtained if the codex quota is still exhausted; see Review triage
  - claude (plan)   # stand-in plan review: a fresh Opus reviewer, read-only
  - claude (diff)   # fresh Opus read of the finished diff (the manager implemented step 1)
files:
  - plan/2026-12-25-260-hypr-lua-rules.md
  - bin/nixi-companion
  - tests/test_hypr_rules_launcher.py
dependencies: []
---

# Plan: Nixi's Hyprland window rules on Lua-config Hyprland (#260)

## Why

`bin/nixi-companion`'s `hypr_rules()` (lines 350-363) sets seven window rules for the `Nixi` class:
float, pin, no border, no shadow, no blur, no rounding and no animation. It tries three spellings per rule:
`keyword windowrule <old>`, `keyword windowrulev2 <old>` and `keyword windowrule match:class … <new>`.

Hyprland 0.57 with a Lua config answers every `hyprctl keyword` with "unknown request". So all seven rules
are refused on every start, and `server.log` on p620 gets seven "hyprland rule '…' for Nixi not accepted"
lines each time.

The overlay normally runs as a layer-shell surface (`[nixi] overlay: layer-shell …`), so the rules matter
only when Nixi falls back to a normal window. That fallback then tiles, keeps its border and animates.

On 0.57, `hyprctl eval 'hl.window_rule({ name = …, match = { class = "^(Nixi)$" }, float = true, … })'`
answers `ok`, and an unknown field is refused with "hl.window_rule: unknown field". This was checked on p620
against a class that does not exist.

## Proposed outcome

- **O1.** On Lua-config Hyprland, each of the seven Nixi window rules is accepted through `hyprctl eval`, and
  `server.log` gets no "not accepted" line for them.
- **O2.** On older Hyprland, where a `keyword` spelling is accepted, nothing changes: the same calls in the
  same order, and no `eval` call.
- **O3.** When no spelling is accepted, the launcher still logs one "not accepted" line per rule and carries
  on starting.

## Design

Add a fourth spelling, tried last, for each rule: `eval|hl.window_rule({ name = "nixi-<old>", match = { class = "^(<cls>)$" }, <lua> })`.
The Lua field for each rule goes into the existing `r` list as a third `|` part:

| rule | Lua field |
|---|---|
| float | `float = true` |
| pin | `pin = true` |
| noborder | `border_size = 0` |
| noshadow | `no_shadow = true` |
| noblur | `no_blur = true` |
| norounding | `rounding = 0` |
| noanim | `no_anim = true` |

The existing `${try%%|*}` / `${try#*|}` split passes `eval` as the hyprctl command and the Lua as its one
argument. The Lua argument contains `|` nowhere, so the split stays correct. Each rule gets a fixed `name`
(`nixi-<old>`). A second `eval` with the same name answered `ok` on p620. Whether Hyprland replaces the named
rule or keeps both was not checked. Both give the same window, since the fields are identical, and a
Hyprland restart clears runtime rules.

Order: the `eval` spelling goes last, so O2 holds. Older Hyprland accepts a `keyword` spelling first and
never reaches `eval`. On 0.57 each rule costs three quick refused calls before `eval`. That is 21 extra socket
round trips once per start: accepted, not worth a version probe.

Rejected:

- One combined `eval` with all seven fields: one bad field would refuse the whole rule, and the per-rule log
  would no longer name which one failed.
- A Hyprland version probe (`hyprctl version`) to pick the spelling: more code, and the Lua config is a choice
  of config format, not a version.
- Writing a `.lua` file into `~/.config/hypr`: it changes the owner's config, and a runtime rule is enough.

Risks: an Omarchy or Hyprland build that renames a Lua field would refuse that one rule and log it. That is
the same as today, and O3 covers it.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Lua-config Hyprland accepts all seven rules through eval, no "not accepted" lines | `tests/test_hypr_rules_launcher.py` Lua case; on p620 after deploy, `server.log` has no "not accepted" line from the next start | pre-merge |
| O2 older Hyprland makes the same keyword calls and no eval call | `tests/test_hypr_rules_launcher.py` keyword case | pre-merge |
| O3 nothing accepted still logs one line per rule and carries on | `tests/test_hypr_rules_launcher.py` refuse-all case | pre-merge |

## Steps

1. `bin/nixi-companion:354-358`, the `for r in …` list and the `for try in …` loop: add the Lua field as a
   third `|` part of each `r` entry. Split it out (`old="${r%%|*}"; rest="${r#*|}"; new="${rest%%|*}"; lua="${rest#*|}"`)
   and append `"eval|hl.window_rule({ name = \"nixi-$old\", match = { class = \"^($cls)\$\" }, $lua })"`
   to the `try` list. New `tests/test_hypr_rules_launcher.py`:
   - It pulls the `hypr_rules(){ … }` function out of the launcher text and runs it in `bash` with
     `HYPRLAND_INSTANCE_SIGNATURE=test`, a temp `LOG`, a temp `HOME`, and a fake `hyprctl` first on `PATH`.
     The fake records each call's arguments (one per line, NUL-free) and answers according to a mode variable.
   - Lua case: `ok` only for `eval` with an argument starting `hl.window_rule(`. Assert seven `eval` calls, one
     per rule name with its field, and an empty LOG.
   - Keyword case: `ok` for `keyword windowrulev2`. Assert no `eval` call, and the calls equal the old sequence
     (`windowrule` then `windowrulev2` per rule).
   - Refuse-all case: assert seven "not accepted" lines in LOG and exit status 0.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_hypr_rules_launcher.py`, and
   `bash -n bin/nixi-companion`.
   Red run: the same test against `bin/nixi-companion` from origin/main fails the Lua case.
   Deps: none
   Traps: tests never touch the live Hyprland or the real HOME: the fake `hyprctl` goes first on `PATH`, and
   the function runs alone, not the whole launcher. Never `pkill -f` a pattern from your own command.
   Skills: none

## Post-merge

1. After the next deploy that carries this, restart Nixi with the live Hypr signature. Check that
   `server.log`'s new start has no "hyprland rule … not accepted" line.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py test_hypr_rules_launcher.py test_cancel_launcher.py test_action_launcher.py`: all pass.

## Rollback

Revert the commit: the launcher goes back to the three `keyword` spellings, and nothing else depends on it.

## Deviations

None yet.

## Evidence

## Review triage
