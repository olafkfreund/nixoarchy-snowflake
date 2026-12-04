---
status: approved
issue: 167
intent: intent/2026-12-04-167-ci-watch-guide.md
---

# CI Watch documentation and showcase

## Design

- Add a **CI Watch** subsection under **Workflow controls** in
  `docs/GUIDE.md`. Explain that CI Watch must be included in the companion's
  plugin list, enabled in **Settings → Plugins**, and granted network access
  for its GitHub request. Reuse the existing plugin setup and trust guidance.
  Show how to find the action in the picker or type `check CI`.
- Explain that the bundled example reads the latest listed GitHub Actions
  run for a push to this repository's `main` branch. Describe the status,
  short commit SHA, and age based on run creation time. Cover **Time unknown**
  for a missing timestamp and **CI status unavailable** when the plugin
  cannot return a valid run. **View run** opens GitHub when a run is
  available. **Copy** copies the status summary as text.
- Add a short hands-on check under **Plugins** in `docs/GETTING-STARTED.md`
  and link it to `GUIDE.md#ci-watch`.
- Add the redesigned card to **See him** in `README.md` with descriptive
  alt text and a link to the guide. Use the verified disposable guest capture
  as `docs/media/ci-watch.png`. Crop to the card and nearby character when
  useful for legibility, and caption the failed run as an example.

## Alternatives considered

- A standalone CI Watch page would duplicate plugin setup and add another
  document for readers to track.
- Reusing the old screenshot would show outdated controls and typography.

## Risks

- The failed run in the screenshot could be mistaken for the current status.
  The caption will identify it as an example from the redesign verification.
- The guide describes the bundled example and application behavior. Host
  rollout status belongs in deployment records.

## Verification

- Check the setup and trigger against the plugin manifest and the scope
  against the GitHub endpoint in `plugins/examples/ci-watch/run`.
- Check the result states, labels, and copied text against `app/stages.py`
  and `app/static/index.html`.
- Verify both guide links resolve and the PNG is legible at the README display
  size, with the card intact and unrelated desktop content excluded.
- Run Markdown lint on the new artifact and check the documentation diff for
  introduced formatting errors.
