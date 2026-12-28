#!/usr/bin/env python3
"""Generate the monochrome SVG assets for @KarthikRV1107's GitHub profile.

Runs on Python 3 stdlib only. With GITHUB_TOKEN set (as in GitHub Actions), it
uses the GraphQL contributions calendar; without a token it falls back to
recent public REST events and clearly labels the smaller data window.

Usage:
    python scripts/generate_profile.py
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

USERNAME = "KarthikRV1107"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DYNAMIC = ASSETS / "generated" / "dynamic"
BADGES = ASSETS / "badges"
README = ROOT / "README.md"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"
GRAPHQL = "https://api.github.com/graphql"
MONO = "ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, Consolas, monospace"

BADGE_LABELS = [
    "TypeScript", "Python", "JavaScript", "PHP", "HTML5",
    "React", "Vite", "Tailwind", "Framer Motion",
    "FastAPI", "Node.js", "Express", "Socket.IO",
    "Groq", "Gemini", "Hugging Face",
    "Docker", "WebRTC", "PostgreSQL", "MySQL",
    "Vercel", "Redis", "MinIO",
]


def get_json(url: str, method: str = "GET", body: dict | None = None) -> dict | list | None:
    headers = {
        "User-Agent": "karthik-profile-generator",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        print(f"  ! request failed ({url}): {exc}")
        return None


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def svg(width: int, height: int, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">'
        f"<title>{esc(title)}</title>{body}</svg>\n"
    )


def text(x: float, y: float, content: str, size: int = 12, fill: str = "#A0A0A0",
         weight: str = "400", anchor: str = "start", spacing: str = "0") -> str:
    return (
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{fill}" '
        f'font-family="{MONO}" font-size="{size}" font-weight="{weight}" '
        f'letter-spacing="{spacing}">{esc(content)}</text>'
    )


def write_badges() -> None:
    BADGES.mkdir(parents=True, exist_ok=True)
    for label in BADGE_LABELS:
        width = max(108, int(len(label) * 8.4) + 40)
        body = (
            f'<rect x="0.5" y="0.5" width="{width - 1}" height="31" fill="#181818" stroke="#505050"/>'
            + text(width / 2, 21, label, size=13, fill="#E8E8E8", anchor="middle")
        )
        (BADGES / f"{label.lower().replace(' ', '-').replace('.', '')}.svg").write_text(
            svg(width, 32, label, body), encoding="utf-8"
        )


def fetch_contributions(repos: list[dict]) -> tuple[dict[str, int], str, int]:
    """Return {YYYY-MM-DD: count}, source label, total contributions."""
    if TOKEN:
        query = {
            "query": """
            query($login: String!) {
              user(login: $login) {
                contributionsCollection {
                  contributionCalendar {
                    totalContributions
                    weeks { contributionDays { date contributionCount } }
                  }
                }
              }
            }
            """,
            "variables": {"login": USERNAME},
        }
        result = get_json(GRAPHQL, method="POST", body=query)
        cal = (result or {}).get("data", {}).get("user", {}).get(
            "contributionsCollection", {}
        ).get("contributionCalendar", {})
        if cal.get("weeks"):
            counts = {
                day["date"][:10]: int(day["contributionCount"])
                for week in cal["weeks"]
                for day in week["contributionDays"]
            }
            return counts, "GraphQL contributionsCollection · last 365 days", int(
                cal.get("totalContributions", sum(counts.values()))
            )

    # Tokenless fallback: GitHub's public events API is often empty for quiet
    # accounts, so use repository push timestamps as an honest minimal signal.
    counts: Counter[str] = Counter()
    for repo in repos:
        day = str(repo.get("pushed_at", ""))[:10]
        if day:
            counts[day] += 1
    return (
        dict(counts),
        "Repository push timestamps · full calendar with GITHUB_TOKEN",
        sum(counts.values()),
    )


def level_fill(count: int) -> str:
    if count <= 0:
        return "#1F1F1F"
    if count <= 2:
        return "#4A4A4A"
    if count <= 5:
        return "#787878"
    if count <= 9:
        return "#B0B0B0"
    return "#E8E8E8"


def generate_dynamic(user: dict, repos: list[dict], counts: dict[str, int], source: str, total: int) -> None:
    DYNAMIC.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).date()
    eligible = [
        r for r in repos
        if not r.get("fork") and r["name"] != USERNAME
    ]
    stars = sum(int(r.get("stargazers_count", 0)) for r in eligible)
    active_days = sum(1 for c in counts.values() if c > 0)
    stamp = today.isoformat()
    created = str(user.get("created_at", ""))[:10]

    # stats.svg
    metrics = [
        ("PUBLIC REPOS", str(user.get("public_repos", len(repos)))),
        ("PROJECT STARS", str(stars)),
        ("FOLLOWERS", str(user.get("followers", 0))),
        ("FOLLOWING", str(user.get("following", 0))),
        ("ACTIVE DAYS", str(active_days)),
    ]
    tiles = []
    for i, (label, value) in enumerate(metrics):
        x = 28 + i * 194
        tiles.append(
            f'<rect x="{x}" y="62" width="176" height="84" fill="#1F1F1F" stroke="#505050"/>'
            + text(x + 16, 90, label, size=11, fill="#A0A0A0", spacing="1")
            + text(x + 16, 130, value, size=34, fill="#E8E8E8", weight="700")
        )
    body = (
        '<rect width="1000" height="200" fill="#181818"/>'
        + text(28, 38, "01 / ACTIVITY SUMMARY", size=11, fill="#606060", spacing="2")
        + "".join(tiles)
        + text(28, 176, f"Generated {stamp} · account created {created} · {source}", size=11, fill="#606060")
    )
    (DYNAMIC / "stats.svg").write_text(svg(1000, 200, "GitHub activity summary", body), encoding="utf-8")

    # contributions.svg — 52 weeks x 7 days, ending on the Saturday of this week
    end = today + dt.timedelta(days=5 - today.weekday())
    start = end - dt.timedelta(days=52 * 7 - 1)
    cells = []
    month_labels = []
    last_month = ""
    for week in range(52):
        for weekday in range(7):
            day = start + dt.timedelta(days=week * 7 + weekday)
            if day > today:
                continue
            c = counts.get(day.isoformat(), 0)
            x = 44 + week * 12
            y = 74 + weekday * 12
            cells.append(
                f'<rect x="{x}" y="{y}" width="9" height="9" fill="{level_fill(c)}">'
                f"<title>{day.isoformat()}: {c} contributions</title></rect>"
            )
            if weekday == 0 and day.strftime("%b") != last_month:
                last_month = day.strftime("%b")
                month_labels.append(text(x, 62, last_month, size=10, fill="#606060"))
    legend = (
        '<rect x="760" y="74" width="9" height="9" fill="#1F1F1F"/>'
        '<rect x="773" y="74" width="9" height="9" fill="#4A4A4A"/>'
        '<rect x="786" y="74" width="9" height="9" fill="#787878"/>'
        '<rect x="799" y="74" width="9" height="9" fill="#B0B0B0"/>'
        '<rect x="812" y="74" width="9" height="9" fill="#E8E8E8"/>'
        + text(760, 102, "Less", size=10, fill="#606060")
        + text(812, 102, "More", size=10, fill="#606060")
        + text(760, 134, f"TOTAL: {total}", size=13, fill="#E8E8E8", weight="700")
        + text(760, 156, f"ACTIVE: {active_days} days", size=11, fill="#A0A0A0")
    )
    body = (
        '<rect width="1000" height="230" fill="#181818"/>'
        + text(28, 34, "02 / CONTRIBUTION LEDGER", size=11, fill="#606060", spacing="2")
        + "".join(month_labels)
        + text(12, 83, "M", size=9, fill="#606060")
        + text(12, 131, "W", size=9, fill="#606060")
        + text(12, 179, "F", size=9, fill="#606060")
        + "".join(cells)
        + legend
        + text(28, 210, f"Source: {source} · generated {stamp}", size=10, fill="#606060")
    )
    (DYNAMIC / "contributions.svg").write_text(svg(1000, 230, "Contribution calendar", body), encoding="utf-8")

    # languages.svg
    langs = Counter(r.get("language") or "Other" for r in eligible)
    max_count = max(langs.values(), default=1)
    rows = []
    for i, (lang, count) in enumerate(langs.most_common(8)):
        y = 66 + i * 30
        bar_w = int(180 + (count / max_count) * 480)
        shade = ["#E8E8E8", "#C0C0C0", "#989898", "#707070", "#555555", "#444444", "#3A3A3A", "#333333"][i]
        rows.append(
            text(28, y + 14, lang, size=13, fill="#E8E8E8")
            + f'<rect x="190" y="{y}" width="{bar_w}" height="18" fill="{shade}"/>'
            + text(190 + bar_w + 12, y + 14, str(count), size=12, fill="#A0A0A0")
        )
    body = (
        '<rect width="1000" height="290" fill="#181818"/>'
        + text(28, 38, "03 / LANGUAGE PRESENCE", size=11, fill="#606060", spacing="2")
        + "".join(rows)
        + text(28, 270, f"Primary language across {len(eligible)} eligible public non-fork repositories · {stamp}", size=10, fill="#606060")
    )
    (DYNAMIC / "languages.svg").write_text(svg(1000, 290, "Language presence", body), encoding="utf-8")

    # README recent development section
    recent = sorted(eligible, key=lambda r: str(r.get("pushed_at", "")), reverse=True)[:5]
    lines = []
    for r in recent:
        name = esc(r["name"])
        url = esc(r["html_url"])
        lang = esc(r.get("language") or "—")
        pushed = str(r.get("pushed_at", ""))[:10]
        lines.append(f"- [{name}]({url}) · `{lang}` · {pushed}")
    snippet = "<!-- RECENT:START -->\n" + "\n\n".join(lines) + "\n<!-- RECENT:END -->"
    content = README.read_text(encoding="utf-8")
    start_marker, end_marker = "<!-- RECENT:START -->", "<!-- RECENT:END -->"
    if start_marker in content and end_marker in content:
        before, rest = content.split(start_marker, 1)
        _, after = rest.split(end_marker, 1)
        README.write_text(before + snippet + after, encoding="utf-8")


def main() -> None:
    print(f"Generating profile assets for @{USERNAME} ...")
    write_badges()
    user = get_json(f"{API}/users/{USERNAME}") or {}
    repos = get_json(f"{API}/users/{USERNAME}/repos?per_page=100&sort=pushed&type=owner")
    if not isinstance(repos, list):
        repos = []
    counts, source, total = fetch_contributions(repos)
    generate_dynamic(user, repos, counts, source, total)
    print(f"  badges: {len(BADGE_LABELS)} · repos: {len(repos)} · contribution days: {len(counts)} ({source})")


if __name__ == "__main__":
    main()
