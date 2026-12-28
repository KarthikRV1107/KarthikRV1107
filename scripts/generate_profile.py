"""Config-driven generator for the dynamic GitHub activity cards and README block.

Fetches public GitHub data (authenticated via ``GITHUB_TOKEN`` when available,
otherwise read-only REST + public contribution calendar HTML), computes the
metrics documented in ``docs/metrics.md``, and writes deterministic SVGs to
``assets/generated/dynamic/`` plus the auto-managed Recent Public Development
block in ``README.md``.

Usage::

    python scripts/generate_profile.py                   # live fetch
    python scripts/generate_profile.py --data data.json  # offline fixture
    python scripts/generate_profile.py --cache .cache.json
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
DYNAMIC = ROOT / "assets" / "generated" / "dynamic"
README = ROOT / "README.md"
START_MARKER = "<!-- RECENT_DEVELOPMENT:START -->"
END_MARKER = "<!-- RECENT_DEVELOPMENT:END -->"
FONT_STACK = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def http_get(url: str, token: str | None = None, accept: str = "application/vnd.github+json") -> str:
    headers = {"User-Agent": "KarthikRV1107-profile-generator/1.0", "Accept": accept}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def fetch_rest_user(username: str, token: str | None) -> dict[str, Any]:
    return json.loads(http_get(f"https://api.github.com/users/{username}", token))


def fetch_repos(username: str, token: str | None) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    for page in range(1, 6):
        batch = json.loads(
            http_get(
                f"https://api.github.com/users/{username}/repos"
                f"?per_page=100&page={page}&type=owner&sort=updated",
                token,
            )
        )
        if not isinstance(batch, list):
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
    return repos


def eligible_repos(repos: list[dict[str, Any]], profile_repo: str) -> list[dict[str, Any]]:
    """All owned public repositories, including the profile repo and forks."""
    del profile_repo  # retained in the signature for config compatibility
    return [repo for repo in repos if not repo.get("private")]


def graphql_contributions(username: str, token: str, days: int = 365) -> tuple[str, str, dict[str, int]]:
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount }
            }
          }
        }
      }
    }
    """
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=days - 1)
    end = today - dt.timedelta(days=1)
    payload = json.dumps(
        {
            "query": query,
            "variables": {
                "login": username,
                "from": start.isoformat() + "T00:00:00Z",
                "to": end.isoformat() + "T23:59:59Z",
            },
        }
    ).encode("utf-8")
    headers = {
        "User-Agent": "KarthikRV1107-profile-generator/1.0",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    request = urllib.request.Request("https://api.github.com/graphql", data=payload, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.loads(response.read().decode("utf-8"))
    if "errors" in body:
        raise RuntimeError(f"GraphQL error: {body['errors']}")
    calendar = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    counts = {
        day["date"]: int(day["contributionCount"])
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    }
    return start.isoformat(), end.isoformat(), counts


def public_contributions(username: str) -> dict[str, int]:
    """Parse exact daily counts from GitHub's public contribution calendar HTML."""
    html = http_get(
        f"https://github.com/users/{username}/contributions",
        accept="text/html,application/xhtml+xml",
    )
    dates = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"', html)
    tips = re.findall(r'class="sr-only position-absolute">(.*?)</tool-tip>', html)
    if len(dates) != len(tips):
        raise RuntimeError(f"Unexpected contribution HTML shape: {len(dates)} dates, {len(tips)} tooltips")
    counts: dict[str, int] = {}
    for date, tip in zip(dates, tips):
        if tip.startswith("No contributions"):
            counts[date] = 0
        else:
            match = re.search(r"(\d+)\s+contributions?", tip)
            counts[date] = int(match.group(1)) if match else 0
    return counts


def graphql_languages(username: str, token: str, repo_names: list[str]) -> dict[str, list[str]]:
    """Fetch language breakdowns for eligible repos in small GraphQL batches."""
    result: dict[str, list[str]] = {}
    for offset in range(0, len(repo_names), 25):
        batch = repo_names[offset : offset + 25]
        aliases = []
        for index, name in enumerate(batch):
            owner, repo = name.split("/", 1)
            aliases.append(
                f"r{index}: repository(owner: {json.dumps(owner)}, name: {json.dumps(repo)}) {{"
                " languages(first: 100) { nodes { name } } }"
            )
        query = "query {" + " ".join(aliases) + "}"
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query}).encode("utf-8"),
            headers={
                "User-Agent": "KarthikRV1107-profile-generator/1.0",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        if "errors" in body:
            raise RuntimeError(f"GraphQL language error: {body['errors']}")
        for index, name in enumerate(batch):
            node = body["data"].get(f"r{index}") or {}
            langs = ((node.get("languages") or {}).get("nodes") or [])
            result[name] = sorted({entry["name"] for entry in langs if entry.get("name")})
    return result


def rest_languages(repos: list[dict[str, Any]], token: str | None) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for repo in repos:
        full_name = repo["full_name"]
        try:
            raw = json.loads(http_get(f"https://api.github.com/repos/{full_name}/languages", token))
            result[full_name] = sorted(raw.keys())
        except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError):
            primary = repo.get("language")
            result[full_name] = [primary] if primary else []
    return result


def fetch_snapshot(profile: dict[str, Any], token: str | None) -> dict[str, Any]:
    username = profile["owner"]["github_username"]
    profile_repo = profile["owner"]["repository"]
    user = fetch_rest_user(username, token)
    repos = eligible_repos(fetch_repos(username, token), profile_repo)

    if token:
        start, end, daily = graphql_contributions(username, token)
        languages_by_repo = graphql_languages(username, token, [r["full_name"] for r in repos])
    else:
        all_daily = public_contributions(username)
        today = dt.datetime.now(dt.timezone.utc).date()
        start = today - dt.timedelta(days=365)
        end = today - dt.timedelta(days=1)
        daily = {
            date: count
            for date, count in all_daily.items()
            if start.isoformat() <= date <= end.isoformat()
        }
        languages_by_repo = rest_languages(repos, None)

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "username": username,
        "profile_repo": profile_repo,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "daily": daily,
        "repos": repos,
        "languages_by_repo": languages_by_repo,
        "followers": user.get("followers", 0),
        "following": user.get("following", 0),
    }


def compute_metrics(snapshot: dict[str, Any]) -> dict[str, Any]:
    daily = snapshot["daily"]
    start = dt.date.fromisoformat(snapshot["start"])
    end = dt.date.fromisoformat(snapshot["end"])
    days: list[tuple[dt.date, int]] = []
    cursor = start
    while cursor <= end:
        days.append((cursor, int(daily.get(cursor.isoformat(), 0))))
        cursor += dt.timedelta(days=1)
    # Align to the Sunday on or before the window start, as GitHub's calendar does.
    pad = (days[0][0].weekday() + 1) % 7
    calendar = [(None, 0)] * pad + days
    total = sum(count for _, count in days)
    active = sum(1 for _, count in days if count > 0)

    repos = snapshot["repos"]
    by_repo = snapshot["languages_by_repo"]
    counts: Counter[str] = Counter()
    for repo in repos:
        langs = by_repo.get(repo["full_name"]) or ([repo["language"]] if repo.get("language") else [])
        for language in set(langs):
            counts[language] += 1
    languages = sorted(counts.items(), key=lambda item: (-item[1], item[0].lower()))
    recent = sorted(
        repos,
        key=lambda r: (r.get("pushed_at") or "", r["full_name"].lower()),
        reverse=True,
    )
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "contributions": total,
        "active_days": active,
        "public_repos": len(repos),
        "calendar": calendar,
        "languages": languages,
        "recent": recent,
    }


def font_css(theme: dict[str, Any]) -> str:
    subsets = theme.get("typography", {}).get("font_subsets", {})
    rules = ["text{font-family:" + FONT_STACK + ";}"]
    for key, weight in (("regular", "400"), ("bold", "700")):
        rel = subsets.get(key)
        if not rel:
            continue
        path = ROOT / rel
        if path.is_file():
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            rules.append(
                f"@font-face{{font-family:'JetBrains Mono';font-style:normal;"
                f"font-weight:{weight};font-display:block;"
                f"src:url(data:font/woff;base64,{encoded}) format('woff');}}"
            )
    return f"<style>{''.join(rules)}</style>"


def card_open(width: int, height: int, title: str, desc: str, ids: str) -> str:
    title_id, desc_id = (part.strip() for part in ids.split())
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="{ids}">'
        f'<title id="{title_id}">{escape(title)}</title>'
        f'<desc id="{desc_id}">{escape(desc)}</desc>'
    )


def card_base(width: int, height: int, theme: dict[str, Any]) -> str:
    dark = theme["themes"]["dark"]
    return (
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{dark["canvas"]}"/>'
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
        f'fill="none" stroke="{dark["border"]}" stroke-width="1"/>'
    )


def generate_stats(metrics: dict[str, Any], theme: dict[str, Any]) -> str:
    dark = theme["themes"]["dark"]
    desc = (
        f"{metrics['contributions']} GitHub-reported contributions and {metrics['active_days']} active days "
        f"over the last 365 completed UTC days ({metrics['start']} to {metrics['end']}); "
        f"{metrics['public_repos']} owned public repositories (profile, forks and archived included)."
    )
    columns = [
        (28, metrics["contributions"], "Contributions", "Last 365 completed UTC days"),
        (281, metrics["public_repos"], "Public repos", "Owned public repositories"),
        (535, metrics["active_days"], "Active days", "Last 365 completed UTC days"),
    ]
    body = [card_base(760, 128, theme)]
    for x in (253, 507):
        body.append(f'<line x1="{x}" y1="22" x2="{x}" y2="106" stroke="{dark["border"]}" stroke-width="1"/>')
    for x, value, label, sublabel in columns:
        body.append(
            f'<text x="{x}" y="58" fill="{dark["text_primary"]}" font-size="36" font-weight="700">'
            f"{value}</text>"
            f'<text x="{x}" y="82" fill="{dark["text_secondary"]}" font-size="13" font-weight="400">'
            f'{escape(label)}</text>'
            f'<text x="{x}" y="102" fill="{dark["text_muted"]}" font-size="11" font-weight="400">'
            f"{escape(sublabel)}</text>"
        )
    return (
        card_open(760, 128, "GitHub stats summary for KarthikRV1107", desc, "stats-title stats-desc")
        + font_css(theme)
        + "".join(body)
        + "</svg>\n"
    )


def as_date(value: Any) -> dt.date:
    return dt.date.fromisoformat(value) if isinstance(value, str) else value


def glyph_for(count: int) -> tuple[str, str]:
    if count == 0:
        return "·", "#707070"
    if count <= 2:
        return ":", "#8C8C8C"
    if count <= 5:
        return "+", "#A8A8A8"
    if count <= 9:
        return "*", "#C8C8C8"
    return "#", "#E8E8E8"


def generate_contributions(metrics: dict[str, Any], theme: dict[str, Any]) -> str:
    dark = theme["themes"]["dark"]
    desc = (
        f"ASCII-style contribution calendar covering {metrics['start']} to {metrics['end']} UTC: "
        f"{metrics['contributions']} total contributions across {metrics['active_days']} active days."
    )
    body = [
        card_base(760, 408, theme),
        f'<text x="28" y="34" fill="{dark["text_primary"]}" font-size="12" font-weight="700">'
        "CONTRIBUTIONS</text>",
        f'<text x="732" y="34" fill="{dark["text_secondary"]}" font-size="11" text-anchor="end">'
        f'{metrics["start"]} to {metrics["end"]} · UTC</text>',
        f'<line x1="28" y1="46" x2="732" y2="46" stroke="{dark["border"]}" stroke-width="1"/>',
    ]
    for index, day in enumerate(("Sun", "Tue", "Thu", "Sat")):
        body.append(
            f'<text x="28" y="{84 + index * 36}" fill="{dark["text_muted"]}" font-size="10">{day}</text>'
        )

    calendar = metrics["calendar"]
    first_band = calendar[:189]
    second_band = calendar[189:378]
    for band_index, (cells, label_y, grid_y) in enumerate(
        ((first_band, 66, 84), (second_band, 222, 240))
    ):
        # Label a month at the first week column containing its 1st day;
        # for the second band's opening column, label the month already in progress.
        previous_month = None
        for week in range(27):
            week_cells = cells[week * 7 : (week + 1) * 7]
            dates = [as_date(date) for date, _ in week_cells if date is not None]
            if not dates:
                continue
            month_start = next((date.month for date in dates if date.day == 1), None)
            if month_start is None and week == 0 and band_index == 1:
                month_start = dates[0].month
            if month_start is not None and month_start != previous_month:
                label = dt.date(2026, month_start, 1).strftime("%b")
                body.append(
                    f'<text x="{70 + week * 24}" y="{label_y}" fill="{dark["text_secondary"]}" '
                    f'font-size="10" text-anchor="middle">{label}</text>'
                )
                previous_month = month_start
            for dow, (date, count) in enumerate(week_cells):
                if date is None:
                    continue
                char, fill = glyph_for(count)
                body.append(
                    f'<text x="{70 + week * 24}" y="{grid_y + dow * 18}" fill="{fill}" '
                    f'font-size="13" font-weight="700" text-anchor="middle">{char}</text>'
                )

    body.append(f'<line x1="28" y1="364" x2="732" y2="364" stroke="{dark["border"]}" stroke-width="1"/>')
    body.append(
        f'<text x="28" y="388" fill="{dark["text_muted"]}" font-size="10">Intensity</text>'
    )
    for x, char, fill, label in (
        (104, "·", "#707070", "0"),
        (162, ":", "#8C8C8C", "1-2"),
        (220, "+", "#A8A8A8", "3-5"),
        (278, "*", "#C8C8C8", "6-9"),
        (336, "#", "#E8E8E8", "10+"),
    ):
        body.append(
            f'<text x="{x}" y="388" fill="{fill}" font-size="13" font-weight="700">{char}</text>'
            f'<text x="{x + 14}" y="388" fill="{dark["text_secondary"]}" font-size="10">{label}</text>'
        )
    body.append(
        f'<text x="732" y="388" fill="{dark["text_muted"]}" font-size="10" text-anchor="end">'
        "Blank = outside window</text>"
    )
    return (
        card_open(
            760, 408, "ASCII contribution calendar for KarthikRV1107", desc, "contrib-title contrib-desc"
        )
        + font_css(theme)
        + "".join(body)
        + "</svg>\n"
    )


ROW_FILLS = ("#E8E8E8", "#D0D0D0", "#B8B8B8", "#A0A0A0", "#8C8C8C", "#787878", "#666666", "#585858")


def generate_languages(metrics: dict[str, Any], theme: dict[str, Any]) -> str:
    dark = theme["themes"]["dark"]
    total_repos = metrics["public_repos"] or 1
    languages = metrics["languages"]
    shown = languages[:8]
    extra = len(languages) - len(shown)
    desc = (
        f"Detected language and file-type presence across {total_repos} owned public "
        f"repositories (profile, forks and archived included); counts overlap."
    )
    body = [
        card_base(760, 376, theme),
        f'<text x="28" y="34" fill="{dark["text_primary"]}" font-size="12" font-weight="700">'
        "LANGUAGES ACROSS PROJECTS</text>",
        f'<text x="732" y="34" fill="{dark["text_secondary"]}" font-size="11" text-anchor="end">'
        f"{total_repos} owned public repos</text>",
        f'<line x1="28" y1="46" x2="732" y2="46" stroke="{dark["border"]}" stroke-width="1"/>',
        f'<text x="28" y="70" fill="{dark["text_muted"]}" font-size="10">Detected language</text>',
        f'<text x="218" y="70" fill="{dark["text_muted"]}" font-size="10">Repository presence</text>',
        f'<text x="732" y="70" fill="{dark["text_muted"]}" font-size="10" text-anchor="end">Repos</text>',
    ]
    for row, (language, count) in enumerate(shown):
        text_y = 98 + row * 28
        bar_y = 88 + row * 28
        width = 420.0 * count / total_repos
        fill = ROW_FILLS[min(row, len(ROW_FILLS) - 1)]
        body.append(
            f'<text x="28" y="{text_y}" fill="{dark["text_primary"]}" font-size="12">'
            f"{escape(language)}</text>"
            f'<rect x="218" y="{bar_y}" width="420" height="10" fill="#262626"/>'
            f'<rect x="218" y="{bar_y}" width="{width:.2f}" height="10" fill="{fill}"/>'
            f'<text x="732" y="{text_y}" fill="{dark["text_primary"]}" font-size="11" '
            f'text-anchor="end">{count} / {total_repos}</text>'
        )
    if extra > 0:
        body.append(
            f'<text x="28" y="326" fill="{dark["text_secondary"]}" font-size="11">'
            f"{extra} more languages detected</text>"
        )
    body.append(f'<line x1="28" y1="338" x2="732" y2="338" stroke="{dark["border"]}" stroke-width="1"/>')
    body.append(
        f'<text x="28" y="356" fill="{dark["text_muted"]}" font-size="10">'
        "Counts overlap · All owned public repos (profile, forks and archived included).</text>"
    )
    return (
        card_open(760, 376, "Languages across projects for KarthikRV1107", desc, "lang-title lang-desc")
        + font_css(theme)
        + "".join(body)
        + "</svg>\n"
    )


def short_date(value: str | None) -> str:
    if not value:
        return "unknown"
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d")


def recent_markdown(
    metrics: dict[str, Any],
    curated: dict[str, str] | None = None,
    description_exclusions: set[str] | None = None,
) -> str:
    curated = curated or {}
    excluded = {name.lower() for name in (description_exclusions or set())}
    lines: list[str] = []
    for repo in metrics["recent"]:
        name = escape(repo["name"])
        url = repo["html_url"]
        description = (repo.get("description") or "").strip()
        if repo.get("full_name", "").lower() in excluded or repo.get("name", "").lower() in excluded:
            description = ""
        if not description:
            description = curated.get(repo["full_name"].lower()) or curated.get(repo["name"].lower())
        lang = repo.get("language") or ("fork" if repo.get("fork") else "—")
        pushed = short_date(repo.get("pushed_at"))
        line = f"- [{name}]({url})"
        if description:
            line += f" — {escape(description)}"
        line += f" (`{escape(str(lang))}`, last push `{pushed}`)"
        lines.append(line)
    return "\n".join(lines)


def update_readme(
    metrics: dict[str, Any],
    curated: dict[str, str] | None = None,
    description_exclusions: set[str] | None = None,
) -> None:
    text = README.read_text(encoding="utf-8")
    if START_MARKER not in text or END_MARKER not in text:
        raise RuntimeError("README.md is missing RECENT_DEVELOPMENT markers")
    replacement = (
        f"{START_MARKER}\n"
        "<!-- Managed by scripts/generate_profile.py; do not edit between markers. -->\n"
        f"{recent_markdown(metrics, curated, description_exclusions)}\n"
        f"{END_MARKER}"
    )
    updated = re.sub(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        lambda _: replacement,
        text,
        count=1,
        flags=re.DOTALL,
    )
    if updated != text:
        README.write_text(updated, encoding="utf-8")
        print(f"updated {README.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Offline snapshot JSON (skips network)")
    parser.add_argument("--cache", type=Path, help="Reuse and refresh a local snapshot cache")
    args = parser.parse_args()

    profile = load_json(CONFIG / "profile.json")
    theme = load_json(CONFIG / "theme.json")
    projects = load_json(CONFIG / "projects.json")
    DYNAMIC.mkdir(parents=True, exist_ok=True)

    if args.data:
        snapshot = load_json(args.data)
    elif args.cache and args.cache.is_file():
        print(f"using cached snapshot {args.cache}")
        snapshot = load_json(args.cache)
    else:
        token = os.environ.get("GITHUB_TOKEN") or None
        snapshot = fetch_snapshot(profile, token)
        if args.cache:
            args.cache.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

    metrics = compute_metrics(snapshot)
    outputs = [
        (DYNAMIC / "stats.svg", generate_stats(metrics, theme)),
        (DYNAMIC / "contributions.svg", generate_contributions(metrics, theme)),
        (DYNAMIC / "languages.svg", generate_languages(metrics, theme)),
    ]
    for path, content in outputs:
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)} ({len(content)} bytes)")
    curated = {}
    for project in projects["projects"]:
        slug = project["url"].rstrip("/").split("/")[-1].lower()
        curated[slug] = project["summary"]
    exclusions = set(profile.get("recent_block", {}).get("description_exclusions", []))
    update_readme(metrics, curated, exclusions)
    print(
        f"metrics: {metrics['contributions']} contributions, {metrics['active_days']} active days, "
        f"{metrics['public_repos']} repos, {len(metrics['languages'])} languages"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
