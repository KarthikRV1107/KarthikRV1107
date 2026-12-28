# Operations

## Workflows

### `.github/workflows/validate.yml`

Runs on every push and pull request. Sets up Python 3.11 and executes:

```bash
python scripts/validate.py
```

No token or network access is required.

### `.github/workflows/update-profile.yml`

Runs daily at 03:17 UTC and on manual `workflow_dispatch`, with `contents: write` and a short timeout. Steps:

1. Checkout with `persist-credentials: false`.
2. `python scripts/generate_static.py` — regenerate static cards and badges from configs.
3. `python scripts/generate_profile.py` — fetch GitHub data with `GITHUB_TOKEN`, regenerate dynamic cards and update the README block.
4. `python scripts/validate.py` — staged validation before publishing.
5. Commit and push **only if** `git status --porcelain` is non-empty, using `github-actions[bot]` as author and a fixed commit message.
6. Gated publish check: the diff must touch only `assets/generated/**` and the `RECENT_DEVELOPMENT` block of `README.md`; any other change fails the workflow rather than publishing.

## Local Development

```bash
python scripts/generate_static.py
python scripts/generate_profile.py --cache .profile-snapshot.json
python scripts/validate.py
git diff --stat
```

`--cache` avoids repeating REST calls during iteration; delete the cache file to force a fresh fetch. `--data <file>` renders entirely offline from a snapshot.

## Updating Curated Content

- Identity, links and About ownership: `config/profile.json` and `README.md`.
- Focus items: `config/focus.json` + `README.md` Current Focus section.
- Selected projects: `config/projects.json` + `README.md` Selected Projects section.
- Skills and badges: `config/skills.json`, `config/stack.json`, `config/badge_icons.json`, then run `python scripts/generate_static.py` and update the Technology Stack badges in `README.md`.
- Diagram copy: `config/diagrams.json`, then run `python scripts/generate_static.py`.
- Design tokens: `config/theme.json`, then regenerate both static and dynamic cards.

Never edit between `<!-- RECENT_DEVELOPMENT:START -->` and `<!-- RECENT_DEVELOPMENT:END -->` directly; the workflow replaces that block on every run.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `FAIL: missing image ...` | README references a deleted or renamed asset | Re-run `python scripts/generate_static.py` or fix the path |
| `GraphQL error` / `HTTP 401` | Expired or malformed `GITHUB_TOKEN` in Actions | The workflow uses the built-in `GITHUB_TOKEN`; leave secrets unset |
| `HTTP 403` locally | GitHub unauthenticated REST rate limit (60/hr) | Wait for the limit to reset, set `GITHUB_TOKEN`, or use `--data` / `--cache` |
| No commit after manual run | Generated assets already match HEAD (deterministic) | Expected behavior; no empty commits are produced |
| Badge shows label with no icon | Slug absent from `config/badge_icons.json` (e.g. `groq`) | Intentional text-only fallback; add an icon path under `icons` to enable it |
