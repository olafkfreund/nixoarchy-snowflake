---
status: approved
issue: 167
spec: spec/2026-12-04-167-ci-watch-guide.md
coders: {}
tiers:
  1: "light — two guide edits checked against existing CI Watch tests"
  2: "light — one README entry and an existing guest capture with a visual check"
reviewers:
  - claude (diff) — check setup, result wording, and showcase against the approved design
files:
  - docs/GUIDE.md
  - docs/GETTING-STARTED.md
  - README.md
  - docs/media/ci-watch.png
  - plan/2026-12-04-167-ci-watch-guide.md
dependencies: []
---

# Publish the CI Watch documentation and showcase

Document how to enable the bundled example, open it from the action picker,
and read its GitHub Actions result. Show the redesigned card in the README.

## Steps

1. In `docs/GUIDE.md:352`, add **CI Watch** under **Workflow controls**.
   Reference the existing plugin setup and trust guidance. Use
   `examples.ci-watch` in the companion's Nix plugin list, turn it on in
   **Settings → Plugins**, and approve the permission for the plugin with
   network access. Choose **CI Watch** in the action picker or type
   `check CI`. Explain that the bundled example reads the latest listed
   push run on this repository's `main` branch. Describe the status, short
   commit, and age from run creation time, including **Time unknown** and
   **CI status unavailable**. **View run** opens the GitHub workflow run
   when there is one. **Copy** copies the status summary as text. In
   `docs/GETTING-STARTED.md:127`, add a short hands-on check under
   **Plugins** and link to `GUIDE.md#ci-watch`. Check the instructions
   against the manifest, endpoint, stage renderer and copy handler, and
   run the focused existing tests below.
   - Deps: none.
   - Traps: The bundled example targets this repository, and the copy text
     is the result summary and source. Keep existing setup and trust
     instructions.
2. In `README.md:21`, add the CI Watch card to **See him** using the
   existing image and caption pattern. Use descriptive alt text and a
   caption identifying the failed run as an example, with a link to
   `docs/GUIDE.md#ci-watch`. For `docs/media/ci-watch.png`, crop the actual
   guest capture from issue #165. Use the copy in the Nexus Snowflake
   project's `Captures/ci-watch-card.png` or the same file under
   `/tmp/nixi-ci-card-165-evidence.GDyscp/`. Keep the card and nearby Nixi
   character, trimming off the terminal, bar, and control prompt. Check
   the PNG at its README display size, both guide links, and Markdown
   whitespace. Have the diff reviewed and open a PR with `Closes #167`
   and links to the intent, spec, and plan.
   - Deps: step 1 for the guide anchor.
   - Traps: Caption the captured run as an example. Keep host rollout
     claims in deployment records.

## Tests

- Run the focused repository checks.

  ```bash
  python3 -B .github/ci/run_tests.py test_ci_watch_plugin.py test_stage_actions.py
  markdownlint plan/2026-12-04-167-ci-watch-guide.md
  git diff --check
  ```

- Confirm both links target the new heading and the README image has alt
  text. Inspect the cropped PNG at the README display size for legible
  labels, intact card edges, and no unrelated desktop content.
- Compare Markdown lint output for the edited guides and README against
  their base versions. Resolve newly introduced formatting errors.
- Check the README's **Working on it** conditions when reviewing the diff.
  The listed plugin sandbox and wrapper checks apply if their named
  implementation paths change.

## Rollback

Revert the documentation PR, including the showcase PNG. No companion
configuration or running process requires a rollback.

## Deviations

- Step 1 distinguishes the Nix-installed plugin, which is trusted when
  enabled, from the manually copied plugin, which prompts for **Allow**.
- Step 2 uses a Markdown image and caption to avoid new inline HTML lint
  findings.

## Evidence

- 1: `python3 -B .github/ci/run_tests.py test_ci_watch_plugin.py test_stage_actions.py`
  → 68 tests passed across both files with zero skips.
- 2: `magick identify docs/media/ci-watch.png` → 824 × 336 PNG.
  Inspected the crop at native size. The card and controls are legible,
  and the terminal, desktop bar, and guest-control prompt are outside the crop.
- 2: `markdownlint plan/2026-12-04-167-ci-watch-guide.md` → passed.
  Both new guide links and image alt text resolve in a local check.
  Markdown lint comparison against the base found no new findings in the
  edited documents. `git diff --check` passed.

## Review triage

- claude-diff r1: 3 findings
- claude-diff r1 F1 Caption differs from other showcase entries
  => rejected: the recorded deviation avoids adding inline HTML lint findings.
- claude-diff r1 F2 Guest cursor visible over the character
  => rejected: the pointer is outside the card, and the crop preserves
  the pixels from the verified guest capture.
- claude-diff r1 F3 Repository reference is ambiguous in copied guides
  => fixed (docs/GUIDE.md and docs/GETTING-STARTED.md).
