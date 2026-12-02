---
status: approved
issue: 157
spec: spec/2026-12-02-157-ci-watch-night-shift.md
coders:
  1: codex # Implement the on-demand card and deterministic response checks.
  2: codex # Draw the lantern and fit it against the actual companion renderer.
tiers:
  1: "standard — bounded remote-data handling with deterministic fixtures"
  2: "standard — new SVG and per-face fit checks with an existing browser harness"
  3: "standard — package and integration verification with a public endpoint"
reviewers:
  plan: claude # Check the approved outcomes against the rendering and stage entry points.
  diff: claude # Check the implementation and evidence against this plan.
files:
  - plugins/examples/ci-watch/**
  - plugins/examples/night-shift/**
  - app/static/index.html
  - tests/test_ci_watch_plugin.py
  - tests/test_accessories_fit.py
  - tests/test_character_fit.py
  - tests/accessories_fit.mjs
  - tests/character_fit.mjs
  - plan/2026-12-02-157-ci-watch-night-shift.md
dependencies: []
---

# CI Watch and Night Shift implementation plan

Ship two opt-in example packages through the existing discovery in `flake.nix:37`. Both start off in Settings → Plugins. CI Watch answers “check CI” with the latest listed push run for the public Nixi repository’s main branch. Night Shift is a static amber lantern selected in Settings → Look → Skin.

## Steps

1. In `plugins/examples/ci-watch/`, add a manifest and an executable standard-library Python `run`, following RSS Headlines. Route “check CI” through the existing stage dispatcher. The network-enabled stage uses a 30-second cache and an anonymous HTTPS request with a timeout of at most two seconds for the three-second stage budget. Ask the hard-coded GitHub Actions repository endpoint for one push run on `main`. Validate the run ID, SHA, status, and conclusion used by the card. Construct its URL from the fixed repository and validated numeric ID. Return a validated headlines card with a title and one item with a source, a timestamp (or null), and a short commit ID and label for queued, running, passed, failed, or another completed outcome such as cancelled. Empty results, invalid fields, and request failures yield an unavailable card without a link. Use a small fixture test in `tests/test_ci_watch_plugin.py`, following the loader in `tests/test_news_plugin.py:16`. Check request filters, the bounded timeout, the exact run link, and results for passed, failed, queued, running, cancelled, empty, invalid, request timeout, and other fetch failure. Validate the resulting card using `stages.validate` and check the parsed manifest accepts the phrase. The stage runner still owns hard deadlines and its cached fallback. Preserve the existing sandbox and read permissions.
2. In `plugins/examples/night-shift/`, add a prop manifest and original SVG, following Party Hat Plus. Draw a small dark-outlined lantern with warm amber glass and a simple handle. Use flat fills. Start with the base anchor (`app/static/index.html:1415`), placing the lantern toward one side of its box. Side anchors sit at eye height, so use a side anchor only if the rendered comparison shows a low placement with clear eyes and cues. If existing anchors cannot meet all seven fit checks, return to the spec for approval before widening renderer scope or dropping a face. In `app/static/index.html` near the six face records at lines 1518–1640, add the specific `plug:night-shift` fit to each of those six faces after checking geometry. Skull already allows plugin props through its existing fit list. The existing fit lookup is by ID, so this specific fit also applies to a user-installed prop with the same ID. Preserve the fit rules for other props and keep the selection and persistence path. Extend the existing accessory fixture at `tests/test_accessories_fit.py:41` and browser check in `tests/accessories_fit.mjs` to load and enable the example, select it through Look, verify it stays selected after reloading, and verify disabling removes it from Look. Use the harness to capture and inspect all six faces at normal companion size on light and dark backgrounds, plus Skull with rain and its calendar cue active. Check visible lantern, eye and cue clearance, and viewport bounds. Capture files outside the worktree. In `tests/test_character_fit.py:55`, copy and enable the actual Night Shift example alongside the existing fixture in `CharacterBrowserFixture`. Add it to the per-fit case table at `tests/character_fit.mjs:538` and require the real prop to be visible during the fit sample.
3. Build both examples and run the deterministic and browser checks below with Chromium using software rendering. In an isolated bridged companion session with stages enabled and sandbox tools from the existing `nix develop` shell, enable CI Watch, submit “check CI” through the existing typed phrase path, and verify the real sandboxed request, rendered result and run link. Trace recorded voice from `send(text, {heard: r.heard})` at `app/static/index.html:3358` through `/api/ask` to `Plug.match` at `app/server.py:11984`. Verify both examples start disabled before enabling them in the isolated session. Report the live result, checked faces and any verification gaps in the PR. Run `graphify update .` after code changes where the repo graph exists.

## Tests

- `nix build --no-link .#examples.ci-watch .#examples.night-shift` builds both example packages and passes manifest and SVG validation.
- `python3 -B .github/ci/run_tests.py test_ci_watch_plugin.py test_plugins.py test_plugin_stage.py test_plugin_routes.py` passes.
- `python3 -B .github/ci/run_tests.py --deadline 1800 test_accessories_fit.py test_new_character_fit.py` passes with browser checks exercised. Inspect the captured lantern renders and perform the live typed CI check.
- `git diff --check origin/main...HEAD` passes.

## Rollback

Disable either plugin in Settings → Plugins. Revert the implementation commits to remove the two example packages and the additional fit entries.

## Deviations

None yet.
