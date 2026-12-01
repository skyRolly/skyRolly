# AGENTS.md

Guidance for AI assistants working in this repository.

## What this repository is

This is the **GitHub special profile repository** for the user `skyRolly`
(repo `skyRolly/skyRolly`). Because the repo name matches the username, the
root `README.md` is rendered on the user's public GitHub profile page.

There is **no application code, build system, package manager, or test suite**
here. A Python script and GitHub Actions workflow generate profile statistics
SVGs. The "deliverable" is the profile `README.md` and an optional GitHub Pages
site built from the repository's Markdown.

## Layout

```
README.md                          # Profile README — shown on the GitHub profile page
AGENTS.md                          # Repository maintenance guidance
CLAUDE.md                          # Imports AGENTS.md
assets/                            # Banner, project cards, and section headings
assets/generated/                  # Current and previous statistics SVG batches
scripts/render_contributions.py     # Fetches GitHub data and renders statistics SVGs
.github/workflows/update-contributions.yml # Automated statistics updates
```

## How content is published

- **Profile page**: GitHub renders `README.md` directly on
  `https://github.com/skyRolly`. Any push to `main` updates it.
- **GitHub Pages**: GitHub's built-in `pages build and deployment` workflow
  builds and deploys the `main` branch using Jekyll. The repository's Pages
  publishing source is managed by GitHub; no custom Pages workflow is needed.
  - There is no `_config.yml` or other Jekyll source, so the build uses defaults.
- **Profile statistics**: `update-contributions.yml` runs daily at 07:23 UTC,
  on manual dispatch, and on changes to the workflow or rendering script on
  `main`. It uses the GitHub GraphQL API and the built-in workflow token to
  regenerate twelve static/animated dark/light statistics SVGs and update the README image references.


## Conventions

- **Default branch is `main`.** Pages publishes from `main` through GitHub's built-in workflow.
- Keep `README.md` profile-appropriate — it is public and the first thing
  visitors see.
- The HTML comment block at the top of `README.md` is GitHub's profile-repo
  hint and is not rendered; leave it unless intentionally cleaning up.
- This is a Markdown/content repo. Use the Markdown tooling and prose
  conventions appropriate to a profile README rather than software engineering
  patterns. Keep dark/light assets in sync and retain the current and previous
  statistics batches for cache compatibility. Keep SVG animation declarative,
  use SMIL for image-mode animation, and select animated variants in README
  picture sources only under `prefers-reduced-motion: no-preference`. Static
  variants are the fallback; do not rely on media queries inside SVG images.

## Working here

- No dependency installation is needed; the statistics script uses the Python
  standard library. Run `python3 scripts/render_contributions.py` with a valid
  `GH_TOKEN` to regenerate statistics locally, if needed.
- To preview Pages output you would render the repo with Jekyll locally, but for
  simple README edits the GitHub-rendered preview is sufficient.
- After a push to `main`, check that GitHub's `pages build and deployment` workflow succeeds.
- After changes to the statistics script or workflow, check the `Update profile
  statistics` workflow and verify that the README image references exist.
- Do not add a second Pages deployment workflow unless the publishing source and deployment approach are intentionally changed.
