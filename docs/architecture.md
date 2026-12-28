# Architecture

This profile repository is a small, self-generating static site rendered inside a GitHub profile README. There is no web server, database, Node toolchain or third-party Python dependency: the entire pipeline is Python 3.11+ standard library plus GitHub Actions.

## Pipelines

### 1. Static asset pipeline (deterministic, offline)

```
config/profile.json + config/theme.json + config/diagrams.json + config/stack.json
        |
        v
scripts/generate_static.py  (+ assets/fonts/JetBrainsMono-*.woff, config/badge_icons.json)
        |
        +--> assets/generated/static/identity.svg                 (440 x 400)
        +--> assets/generated/static/engineering-philosophy.svg   (760 x 380)
        +--> assets/generated/static/profile-architecture.svg     (760 x 176)
        +--> assets/generated/static/badges/<slug>.svg            (34 px tall, 24 badges)
```

`assets/source/portrait.svg` is the immutable source portrait provided by the profile owner (960 x 1440, 2:3 aspect). `scripts/match_portrait_background.py` (developer utility, Pillow) flood-fills only the contiguous JPEG backdrop from `#0d1117` to the `#181818` card canvas, downscales the JPEG to 640 x 960 (quality 85, ~76 KB) and writes `assets/source/portrait-matched.svg` without touching the subject. `scripts/generate_static.py` letterboxes that matched artwork into `assets/generated/static/portrait-animated.svg` (960 x 1200, 4:5) on `#181818` with a smooth 5-second top-to-bottom wipe driven by a CSS `scaleY` transform on a canvas-coloured cover rect (no SMIL or animated clip geometry over the JPEG, so playback stays smooth and lag-free), preserving the full uncropped artwork. At `width="320"` in the README it renders 320 x 400 alongside the 440 x 400 `#181818` identity panel — exactly 760 px wide and 400 px tall, sharing one background and one 5-second reveal timeline (the portrait wipes down from the top as the intro types letter by letter from the first character).

### 2. Dynamic activity pipeline (daily + on demand)

```
GitHub Actions (schedule / workflow_dispatch)
        |
        +--> GitHub REST API  : user + owned public repos
        +--> GitHub GraphQL   : 365-day contribution calendar + per-repo languages (when GITHUB_TOKEN is present)
        |     (tokenless fallback: public contributions HTML + per-repo REST /languages)
        v
scripts/generate_profile.py
        |
        +--> metrics normalization (docs/metrics.md)
        +--> assets/generated/dynamic/stats.svg          (760 x 128)
        +--> assets/generated/dynamic/contributions.svg  (760 x 408)
        +--> assets/generated/dynamic/languages.svg      (760 x 376)
        +--> README.md Recent Public Development block (between markers)
```

### 3. Validation pipeline

`scripts/validate.py` runs on every push and pull request (`.github/workflows/validate.yml`). It parses every config JSON and generated SVG, checks expected dimensions and accessibility attributes, verifies embedded fonts, checks README image paths and local links, and verifies balanced `<details>` and HTML comments. It performs no network calls.

## Asset Ownership

| Path | Generated? | Owner |
| --- | --- | --- |
| `README.md` prose, headings, About, Focus, Selected Projects, Links | No | Human |
| `README.md` `RECENT_DEVELOPMENT` block | Yes | `scripts/generate_profile.py` |
| `assets/source/portrait.svg` | No | Human (locked source) |
| `assets/source/portrait-matched.svg` | No | `scripts/match_portrait_background.py` (Pillow, offline) |
| `assets/generated/static/*.svg`, `badges/*.svg` | Yes | `scripts/generate_static.py` |
| `assets/generated/dynamic/*.svg` | Yes | `scripts/generate_profile.py` |
| `config/*.json` | No | Human (source of truth) |
| `assets/fonts/*` | No | Vendored SIL OFL 1.1 (see `CREDITS.md`) |

## Tech Stack and Conventions

- **Runtime:** Python 3.11+ standard library only (`json`, `urllib.request`, `xml.etree.ElementTree`, `datetime`, `re`, `base64`, `pathlib`, `argparse`, `unittest`) for all generators, validation and CI.
- **No external dependencies in CI:** No Node/JS runtime, build framework, database, or AI inference. `scripts/match_portrait_background.py` is an optional offline developer utility requiring Pillow; its output is checked in so CI never installs it.
- **Self-contained SVGs:** Every SVG is standalone valid XML with `role="img"`, `<title>`, `<desc>`, embedded JetBrains Mono WOFF data URIs on data cards, no `<script>`, no event handlers, and no remote `<image>` or `<use>` references.
- **Determinism:** Identical config and snapshot inputs yield identical bytes; no volatile timestamps inside generated SVGs.
- **Security:** No tokens or secrets in the repository; the workflow uses the ephemeral `GITHUB_TOKEN` with read-only data scopes and commits as `github-actions[bot]`.

## Commands

```bash
python scripts/match_portrait_background.py             # optional; recolour portrait backdrop to #181818 (Pillow)
python scripts/generate_static.py                       # regenerate static cards + badges
python scripts/generate_profile.py                      # live fetch + dynamic cards + README block
python scripts/generate_profile.py --data snapshot.json # offline fixture
python scripts/validate.py                              # read-only validation
```
