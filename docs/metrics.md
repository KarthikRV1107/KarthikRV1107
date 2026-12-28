# Metrics and Data Scope

All numbers shown in `assets/generated/dynamic/` are derived from public GitHub data at generation time. The generator never invents counts or estimates activity.

## Time Window

- **365 completed UTC days** ending yesterday UTC. With today = `2026-12-28`, the window is `2025-12-28` through `2026-12-27` inclusive.
- The contribution calendar is aligned to the Sunday on or before the window start, exactly as GitHub's own contribution graph is aligned, and displays 365 glyph cells across two 27-week bands plus blank cells for the alignment padding.

## Metrics

| Card | Metric | Definition | Source |
| --- | --- | --- | --- |
| `stats.svg` | Contributions | Sum of daily contribution counts in the 365-day UTC window, including anonymized private contributions where publicly visible | GraphQL `contributionsCollection`, or public contribution calendar HTML fallback |
| `stats.svg` | Public repos | Owned public repositories excluding the profile README repo (currently 8), including forks and archived projects | REST `/users/{login}/repos` |
| `stats.svg` | Active days | Days in the window with `contributionCount > 0` | Same as Contributions |
| `contributions.svg` | Intensity glyph | `·` = 0, `:` = 1-2, `+` = 3-5, `*` = 6-9, `#` = 10+ contributions | Daily counts above |
| `languages.svg` | Repository presence | Number of public repos in which a language or file type was detected; counts overlap | GraphQL `repository.languages` or REST `/repos/{owner}/{repo}/languages` |
| README | Recent Public Development | All owned public repositories sorted by `pushed_at` descending | REST `/users/{login}/repos` |

## Data Authentication

- **In GitHub Actions:** `GITHUB_TOKEN` is available, so the generator uses GraphQL for the contribution calendar and per-repository language lists, and REST for user/repository metadata.
- **Locally without a token:** The generator reads `https://github.com/users/KarthikRV1107/contributions` (public HTML, exact counts parsed from day tooltips) and REST endpoints. No credentials are stored in the repository.
- **Offline:** `python scripts/generate_profile.py --data snapshot.json` renders cards from a saved JSON snapshot for deterministic testing.

## Exclusions and Caveats

- Private repositories (as *repository* entries) and the profile README repository are excluded. Forks and archived projects are included in repository, language and Recent Public Development counts so all 8 remaining public repositories are represented.
- Private *contribution activity* may still be included in the contribution total because GitHub reports anonymized private counts in the calendar where publicly visible.
- Language presence counts overlap because most repositories contain multiple languages/file types; bars are scaled by `count / eligible_repos`, not by percentage of bytes.
- Repository descriptions and push dates in Recent Public Development reflect GitHub's public metadata at generation time.
