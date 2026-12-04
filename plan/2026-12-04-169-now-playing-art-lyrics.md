---
status: draft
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
   in `app/media.py` and an authenticated, companion-window-only route
   accepting fixed actions. Pick a playing music instance on open. Use the
   full Playerctl instance identity for follow-up reads and transport,
   including two instances of the same app. A card-owned pause retains the
   instance. On removal, invalidate it and refresh selection before accepting
   another transport action. Keep standalone media commands, spoken answers
   and system volume on their existing paths. Return track identity, title,
   artist, album, status and available asset flags independently of image or
   lyrics I/O. Keep URLs and paths server-side. Add `tests/test_media_card.py`
   coverage for instance selection, missing metadata, transport, pause,
   removal and authentication. Run it with the existing media and
   situation suites.
   - Deps: none.
   - Traps: Verify exact selection with the packaged Playerctl and two
     D-Bus instances of one app. Do not export track details into ambient
     events, agent context or logs.
2. Extend `app/media.py` and the window route with independent artwork and
   lyrics reads. Re-resolve media metadata on the server and verify the
   supplied player and track identity. Accept artwork only from regular
   local files inside resolved music or known player cache roots, or HTTPS
   on Spotify's image CDN. Follow the fixed-host, no-redirect pattern in
   `app/stages.py:425`. Reject remote file authorities, path escapes, unsafe
   file types and non-raster formats. Bound bytes, image dimensions and
   request time, and use packaged Pillow to produce a metadata-free
   thumbnail. Use the music icon when art is unavailable.
   Read lyrics from `xesam:asText`, then a same-name `.lrc` or `.txt`
   beside verified local audio inside the resolved music directory.
   Bound local reads and render timestamped lyrics as a plain transcript.
   Add a boolean **Online lyrics** preference using the existing settings
   path. Default it to false, including older profiles. A lyrics-view request
   with the preference on may query the fixed LRCLIB HTTPS endpoint after a
   local miss. Send title, artist and available album and duration. Disable
   redirects, limit time and payload size, and distinguish empty,
   instrumental and provider-error results. Put red tests for escapes,
   redirect rejection, oversized inputs, local precedence and default-off
   behavior in `tests/test_media_card.py` before the implementation, then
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
   settings, focus and input region changes.
   - Deps: 1, 2.
   - Traps: Render metadata and lyrics as text. Preserve the existing
     compact placement and idle timeout.
4. Build the package and run the tests below. In a disposable desktop
   microVM, use `tests/fixtures/mpris_fixture.py` with two controllable
   instances, distinctive tracks and cover data. Verify small-window fit,
   correct transport, art fallback, lyric opening and dismissal, external
   track changes and keyboard and click-through behavior. Check the deployed
   XWayland fallback where applicable. Save screenshots and check results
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
   - Traps: Apply through the NixOS configuration. Use read-only runtime
     checks on real desktops and follow the fleet's host coordination rules.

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

None yet.

## Evidence

Pending implementation.

## Review triage

Pending plan review and post-implementation diff review.
