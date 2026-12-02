---
status: approved
issue: 157
intent: intent/2026-12-02-157-ci-watch-night-shift.md
---

# CI Watch and Night Shift design

## Design

Add two opt-in examples under `plugins/examples/`. The discovery in `flake.nix` will package each one. Users enable either plugin in Settings → Plugins.

**CI Watch.** Use the existing `stage` manifest and a standard-library Python entry point, following the RSS Headlines example. When the user says or types “check CI,” fetch one run from the public `olafkfreund/nixoarchy-snowflake` GitHub Actions listing, filtered to pushes to `main`. Use a short request timeout and a 30-second stage cache. The result describes the latest listed run and includes its short commit ID. Return a one-item `headlines` card with a link to the run on the Nixi repository. Distinguish queued or running work, passed and failed runs, and other terminal outcomes such as cancellation. Empty, invalid, or unavailable API responses produce an unavailable card with no run link. The request uses no credentials and runs only when invoked.

**Night Shift.** Use a `prop` manifest and one original SVG, following the Party Hat Plus example. Draw a compact lantern with a dark outline, warm amber glass, and a simple handle. Place it low beside the body using an existing anchor. Use flat colors and static art. Once enabled, Night Shift appears in Settings → Look → Skin and uses the existing selection and persistence behavior.

## Alternatives rejected

- A scheduled CI check adds background requests and unsolicited interruptions. An on-demand card answers the release question.
- A generic status card would omit the direct run link. The existing headlines card already supports public HTTPS links.
- A full Night Shift character would replace the user's selected face. The prop lets them keep it.

## Risks

- GitHub can rate-limit unauthenticated requests or return incomplete data. Show the result as unavailable in those cases. Validate response fields and keep the run link on the expected GitHub repository.
- A lantern can blend into Ember, clip at smaller sizes, or sit over a badge. Choose its anchor and silhouette based on rendered comparisons.

## Verification

- Build both Nix example packages so their manifests and SVG pass the package checks.
- Exercise CI Watch with fixture responses for a passed run, failed run, unfinished run, cancellation, empty list, and an API failure. Check the tested commit and repository-scoped run link. Invoke the actual phrase through the existing stage path and confirm a live public request opens a usable card.
- Render Night Shift on all six new faces at normal companion size against light and dark backgrounds, and on Skull with rain and calendar cues active. Check the lantern is visible and clear of eyes, status cues, and the window edge. Confirm selection survives reload and disabling Night Shift removes it from Look.
