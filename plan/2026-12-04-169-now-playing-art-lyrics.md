---
status: approved
issue: 169
spec: spec/2026-12-04-169-now-playing-art-lyrics.md
coders: {}
tiers:
  1: "standard — exact player routing and a window API with regression checks"
  2: "heavy — bounded local file reads and outbound media requests"
  3: "standard — compact card and asynchronous UI with browser checks"
  4: "standard — native input verification in a disposable guest"
  5: "heavy — declarative fleet rollout and rollback"
reviewers:
  - claude (plan) — check player identity, input boundaries, and rollout
  - claude (diff) — independently check the implementation and its evidence
files:
  - app/quick.py
  - app/server.py
  - app/media.py
  - app/static/index.html
  - docs/GUIDE.md
  - tests/test_media_card.py
  - tests/test_media_phrases.py
  - tests/react_fit.mjs
  - tests/fixtures/mpris_fixture.py
  - plan/2026-12-04-169-now-playing-art-lyrics.md
dependencies: []
---

# Implement and deploy Now Playing artwork and lyrics

Enhance Nixi's existing music popup with structured track information, cover
art, controls tied to the displayed player, and lyrics on demand.

## Steps

1. At `app/quick.py:98` and `app/server.py:1983,11386,11865`, reuse
   the music/video classification and media commands. Add music-card reads
   in `app/media.py` and a POST route using the full companion UI token
   and fixed actions. Keep it outside `TOOL_PATHS`. Pick a playing music
   instance on open. Use Playerctl's `playerInstance` value for reads and
   transport,
   including two instances of the same app. A card-owned pause retains the
   instance. On removal, invalidate it and refresh selection before accepting
   another transport action. Keep standalone media commands, spoken answers
   and system volume on their existing paths. Return track identity, title,
   artist, album, status and available asset flags independently of image or
   lyrics I/O. Derive an opaque track identity from the instance and
   track ID, media URL, title and artist, ignoring an empty or NoTrack ID.
   Keep URLs and paths server-side. Add `tests/test_media_card.py`
   coverage for instance selection, missing metadata, transport, pause,
   removal and authentication. Run it with the existing media and
   situation suites.
   - Deps: none.
   - Traps: Isolate server tests through the existing `nixi_env` harness.
     Verify exact selection with the packaged Playerctl and two
     D-Bus instances of one app. Do not export track details into ambient
     events, agent context or logs.
2. Extend `app/media.py` and the window route with independent artwork and
   lyrics reads. Re-resolve media metadata on the server and verify the
   supplied player and track identity. Accept artwork only from regular
   local files inside the resolved XDG Music directory, with `~/Music` as
   the fallback, or `$XDG_CACHE_HOME/vlc/art` with `~/.cache` as the
   cache fallback. A music directory configured as the home directory
   falls back to `~/Music`. For remote cover art, accept HTTPS on the
   exact host `i.scdn.co` with the default port and no userinfo.
   Follow the fixed-host, no-redirect pattern in
   `app/stages.py:425`. Reject remote file authorities, path escapes, unsafe
   file types and non-raster formats. Bound bytes, image dimensions and
   request time, and use packaged Pillow to produce a metadata-free
   thumbnail. Return the small raster as a data URL in the authenticated
   JSON reply, with the matched track identity and `Cache-Control: no-store`.
   Use the music icon when art is unavailable.
   Read lyrics from `xesam:asText`, then a same-name `.lrc` or `.txt`
   beside verified local audio inside the resolved music directory.
   Bound metadata and local reads and render timestamped lyrics as a plain
   transcript.
   Add a boolean **Online lyrics** preference using the existing settings
   path. Default it to false, including older profiles. A lyrics-view request
   with the server-side preference on may query `https://lrclib.net/api/get`
   after a local miss when title, artist, album and duration are available.
   Otherwise use `/api/search` with title and artist plus available album.
   Accept one unambiguous result matching the supplied metadata, or report
   a miss. Send only lookup metadata and a generic user agent. Ignore any
   client-supplied preference. Disable redirects and disk caching, limit time
   and payload size, keep query data out of logs, and distinguish empty,
   instrumental and provider-error results. Put red tests for escapes,
   redirect rejection, oversized inputs, local precedence and default-off
   behavior in `tests/test_media_card.py` before the implementation. Test both
   allowed local roots and the exact HTTPS host against sibling paths,
   symlinks leaving the roots, other hosts and non-default ports, then
   record the passing run.
   - Deps: 1.
   - Traps: Do not add a generic file or URL endpoint. Read artwork and
     lyrics off the ambient path. Never deliver an old asset for a new
     player or track.
3. At `app/static/index.html:2303,5386,5987`, update the music card, native
   resizing and settings. Show a small square image or placeholder beside
   track text. Keep command feedback separate and keep the existing buttons.
   Refresh after Next and on playback changes while visible. Tie asynchronous
   results to the current card session, player and track. Clear old results
   on change, close or reopen. Add a **Lyrics** button and a bounded
   scrollable transcript with loading, empty and instrumental states. Request
   lyrics only for the open view. Suspend idle dismissal there, resume it
   on return, and make Escape return to the card before closing the popup.
   Retain outside-click dismissal and quiet suppression. Recompute native
   input regions and size on expansion, dismissal and resize. Document the
   preference in `docs/GUIDE.md`. Extend `tests/react_fit.mjs` for the
   340 × 460 window, long metadata, placeholder, feedback, stale replies,
   settings, focus and input region changes. Assert Escape returns from
   lyrics and then closes the card, outside clicks still dismiss, idle
   timeout pauses and resumes, quiet conditions hide the popup, and late
   responses after closing cannot reopen or update it.
   - Deps: 1, 2.
   - Traps: Render metadata and lyrics as text. Preserve the existing
     compact placement and idle timeout.
4. Build the package and run the tests below. In a disposable desktop
   microVM, use `tests/fixtures/mpris_fixture.py` with two controllable
   instances, distinctive tracks and cover data. Verify small-window fit,
   correct transport, art fallback, lyric opening and dismissal, external
   track changes and keyboard and click-through behavior. For deployments
   using the XWayland fallback, repeat the same fit and input-region checks
   in the fixture's X11 window. Save screenshots and check results
   outside the release tree and remove the test guest. Obtain and triage the
   independent diff review. Open the app PR with the three artifact links
   and `Closes #169`. Wait for green CI before merging.
   - Deps: 1, 2, 3.
   - Traps: Use the existing disposable-microVM choice for all native GUI
     acceptance. Use fixtures for failures and lyrics provider responses.
5. After the app PR merges, confirm the Nixi-enabled hosts and package
   source in the fleet configuration, starting with p620 and razer from the
   #161 rollout. Record each prior generation and running Nixi revision.
   Update only the Nixi source pin to the verified revision in a separate
   fleet change, following that repository's workflow. Run `just validate`
   and `just test-host <host>` before activation. Record the previous
   revision from the running service as the pre-deploy check. Switch p620,
   verify the live Nixi executable or service package and service health,
   then repeat on razer if the canary passes. Record any verified changes
   to the enabled host set before acting. Restore the saved generations
   and revert the declarative pin if verification fails.
   - Deps: 4, green merged app PR and validated fleet change.
   - Traps: Apply through the established Nixi fleet workflow. Confirm the
     worktree is build-ready, including the declared theme input. Use the
     existing p620-to-razer deployment route if razer still requires it.
     If the compositor session is needed for service activation, resolve its
     live session first. Coordinate before a host switch and use read-only
     runtime checks on real desktops.

## Tests

```bash
python3 -B .github/ci/run_tests.py \
  test_media_card.py test_media_phrases.py test_situation.py test_react_fit.py
nix build --no-link --print-out-paths .#default
git diff --check
```

Require the focused suites and browser fit check without unexpected skips.
Run the two-instance native fixture in the disposable guest. Verify that
the selected player receives transport, the popup fits, and its input
region is released on close. Capture the fleet validation results, prior
and new generations, and running Nixi revision per host.

## Rollback

Revert the app PR if needed. Restore the previous declarative pin and
saved generations on switched hosts and verify the previous Nixi revision.

## Deviations

- Step 1 takes the full instance names from `playerctl --list-all` and
  uses the exact D-Bus owner for reads and transport. The existing spoken
  commands in `app/quick.py` stay on their current path.

## Evidence

- 1: `run_tests.py test_media_card.py test_media_phrases.py test_situation.py`
  → media route, existing media commands, and ambient situation suites passed.
- 1: `dbus-run-session` with `tests/fixtures/mpris_fixture.py` and packaged
  Python → two same-name instances reported distinct full identities.
  Pause and Next reached only the selected owner.
- 2 red: `python3 -B .github/ci/run_tests.py test_media_card.py` →
  two asset and lyrics tests failed because the media module was missing.
- 2: `python3 -B .github/ci/run_tests.py test_media_card.py` →
  six tests passed for token scope, paths, bounds, exact transport, local
  lyric precedence, online lookup fields and stale artwork.
- 3: `python3 -B .github/ci/run_tests.py test_react_fit.py` →
  browser suite passed, including lyrics idle behavior, keyboard dismissal,
  stale replies and the compact window.
- 4: `nix build --no-link --print-out-paths .#default` → packaged build
  succeeded.
- 4: `mirror-vm nixi-now-playing-169` → the Wayland guest opened the art
  card and scrollable lyrics. An external track change refreshed the
  lyrics title, Escape returned to the compact card, the missing image
  showed the music icon, and Next reached only fixture instance 1.
  A click through the transparent layer reached Foot.
- 4: `mirror-vm nixi-now-playing-169` → the XWayland window showed the
  album art and the lyrics pane within its input region.

## Review triage

- claude-plan r1: 10 findings
- claude-plan r1 F1 Full UI token is also used by browser fallback
  => fixed (step 1 scopes the route to the full token and excludes tools).
- claude-plan r1 F2 Image response delivery was unspecified
  => fixed (step 2 uses a bounded data URL in a no-store JSON reply).
- claude-plan r1 F3 Allowed artwork sources were underspecified
  => fixed (step 2 defines and tests the local roots and HTTPS host).
- claude-plan r1 F4 Browser dismissal and stale-load checks were incomplete
  => fixed (step 3 lists these checks individually).
- claude-plan r1 F5 Track and player identities were underspecified
  => fixed (step 1 defines both and checks exact instance selection).
- claude-plan r1 F6 Lyrics network privacy and match steps needed detail
  => fixed (step 2 names the server flag, endpoints and data boundaries).
- claude-plan r1 F7 Server tests need isolation from the live environment
  => fixed (step 1 requires the existing isolated test harness).
- claude-plan r1 F8 XWayland pass conditions were unclear
  => fixed (step 4 repeats fit and input-region checks under X11).
- claude-plan r1 F9 Fleet prerequisites were implicit
  => fixed (step 5 calls them out and verifies the declared targets).
- claude-plan r1 F10 Manager provider was unrecorded
  => fixed (Codex manages and implements, with Claude reviewing).
- claude-diff r1: not obtained (timed_out)
