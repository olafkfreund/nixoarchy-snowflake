---
status: approved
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

The call at line 357 always runs `hyprctl keyword`, so it gets one branch: a `try` whose first part is `eval`
runs `hyprctl eval "<lua>"`; any other runs `hyprctl keyword` as today. This follows `quitwin`'s keyword-then-eval
fallback at line 306. The Lua argument contains `|` nowhere, so the existing `${try%%|*}` / `${try#*|}` split stays
correct. Each rule gets a fixed `name`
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

The "not accepted" log line keeps the first refused answer, not the last. Otherwise, on older Hyprland, an
`eval` refusal would hide the more useful `keyword` error.

Risks: an Omarchy or Hyprland build that renames a Lua field would refuse that one rule and log it. That is
the same as today, and O3 covers it.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Lua-config Hyprland accepts all seven rules through eval, no "not accepted" lines | `tests/test_hypr_rules_launcher.py` Lua case; on p620 after deploy, `server.log` has no "not accepted" line from the next start | pre-merge |
| O2 older Hyprland makes the same keyword calls and no eval call | `tests/test_hypr_rules_launcher.py` keyword case | pre-merge |
| O3 nothing accepted still logs one line per rule and carries on | `tests/test_hypr_rules_launcher.py` refuse-all case | pre-merge |

## Steps

1. `bin/nixi-companion:352-360`, `hypr_rules`:
   - Add `rest lua first` to the `local` line (352).
   - Add the Lua field as a third `|` part of each `r` entry (354), and split it out:
     `old="${r%%|*}"; rest="${r#*|}"; new="${rest%%|*}"; lua="${rest#*|}"`.
   - Append `"eval|hl.window_rule({ name = \"nixi-$old\", match = { class = \"^($cls)\$\" }, $lua })"` to the
     `try` list (356).
   - Branch the call (357): when `${try%%|*}` is `eval`, run `hyprctl eval "${try#*|}"`; otherwise run
     `hyprctl keyword` as today.
   - Keep the first refused output in `first` and log that (360). New `tests/test_hypr_rules_launcher.py`:
   - It pulls the `hypr_rules(){ … }` function out of the launcher text and runs it in `bash` with
     `HYPRLAND_INSTANCE_SIGNATURE=test`, a temp `LOG`, a temp `HOME`, and a fake `hyprctl` first on `PATH`.
     The test also sets `XDG_RUNTIME_DIR` to a temp folder. The fake records each call's arguments (one per
     line, NUL-free) and answers according to a mode variable. Every case asserts the fake was called, so a run
     that reached a real `hyprctl` cannot pass.
   - The launcher path comes from one variable (default `bin/nixi-companion`), so the red run can point it at
     origin/main's copy.
   - Lua case: `ok` only for `eval` with an argument starting `hl.window_rule(`. Assert the seven exact `eval`
     arguments, for example `hl.window_rule({ name = "nixi-float", match = { class = "^(Nixi)$" }, float = true })`,
     in rule order, and an empty LOG.
   - Keyword case: `ok` for `keyword windowrulev2`. Assert no `eval` call, and the calls equal the old sequence
     (`windowrule` then `windowrulev2` per rule).
   - Refuse-all case: assert seven "not accepted" lines in LOG, each with the first refusal's text, and exit
     status 0.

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

- 1: bin/nixi-companion
- 1: tests/test_hypr_rules_launcher.py
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_hypr_rules_launcher.py test_cancel_launcher.py test_action_launcher.py` → 3/3 files passed
- 1: `bash -n bin/nixi-companion` → syntax ok
- 1 red: `NIXI_TEST_LAUNCHER=<origin/main bin/nixi-companion> python3 -B -m unittest tests.test_hypr_rules_launcher` → FAILED (failures=1): test_lua_config_hyprland_takes_every_rule_through_eval
- O1: `python3 -B -m unittest tests.test_hypr_rules_launcher` → the Lua case passes: seven exact eval arguments, empty log
- O2: `python3 -B -m unittest tests.test_hypr_rules_launcher` → the keyword case passes: the old call sequence, no eval
- O3: `python3 -B -m unittest tests.test_hypr_rules_launcher` → the refuse-all case passes: seven lines with the first refusal, exit 0

## Review triage
- codex-plan r1: not obtained (agent-mcp run ab17173f: quota_exhausted)
- claude-plan r1: 7 findings
- claude-plan r1 F1 [blocker] line 357 always runs `hyprctl keyword`, so an `eval` entry in the try list is never called => fixed (Design and Step 1 branch the call on `eval`)
- claude-plan r1 F2 the Lua test accepted any `hl.window_rule(` argument and would miss a lost `$` in the class regex => fixed (Step 1 asserts the seven exact arguments)
- claude-plan r1 F3 new variables would leak as globals => fixed (Step 1 extends the `local` line)
- claude-plan r1 F4 the test should also isolate `XDG_RUNTIME_DIR` and prove the fake was called => fixed (Step 1)
- claude-plan r1 F5 the log line would record the eval refusal instead of the more useful keyword one => fixed (Design and Step 1 keep the first refusal)
- claude-plan r1 F6 replace-or-duplicate of a same-named rule is unchecked => rejected: already a stated, harmless risk (identical fields; runtime rules clear on a Hyprland restart; one eval per window start)
- claude-plan r1 F7 the red run needs the launcher path in one variable => fixed (Step 1)
- claude-diff r1: 3 findings
- claude-diff r1 F1 the test ran the function without the launcher's `set -euo pipefail` => fixed (the test runs `bash -euo pipefail`)
- claude-diff r1 F2 the refuse-all case did not prove the eval spelling was tried, and the Lua case did not pin keyword-first order => fixed (both asserted)
- claude-diff r1 F3 `try` leaked as a global (pre-existing) => fixed (added to the `local` line)
