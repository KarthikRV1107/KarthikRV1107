"""Read-only validation of profile configuration, SVG assets and README.md.

Run with ``python scripts/validate.py`` (no network, no third-party packages).
Exits non-zero on the first failed invariant with a readable diagnostic.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SVG_NS = "{http://www.w3.org/2000/svg}"
EXPECTED_DIMENSIONS = {
    "assets/generated/static/portrait-animated.svg": ("960", "1200"),
    "assets/generated/static/identity.svg": ("440", "400"),
    "assets/generated/static/engineering-philosophy.svg": ("760", "380"),
    "assets/generated/static/profile-architecture.svg": ("760", "176"),
    "assets/generated/dynamic/stats.svg": ("760", "128"),
    "assets/generated/dynamic/contributions.svg": ("760", "408"),
    "assets/generated/dynamic/languages.svg": ("760", "376"),
}


class ValidationError(Exception):
    pass


def load_json(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{path.relative_to(ROOT)}: invalid JSON ({exc})") from exc
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValidationError(f"{path.relative_to(ROOT)}: expected schema_version 1 object")
    return data


def check_configs() -> tuple[dict[str, Any], ...]:
    names = (
        "profile.json",
        "theme.json",
        "focus.json",
        "projects.json",
        "skills.json",
        "stack.json",
        "diagrams.json",
        "badge_icons.json",
    )
    loaded = [load_json(ROOT / "config" / name) for name in names]
    theme = loaded[1]
    for key, rel in theme["typography"]["font_subsets"].items():
        if not (ROOT / rel).is_file():
            raise ValidationError(f"missing embedded font for {key}: {rel}")
    for licence in ("OFL.txt", "AUTHORS.txt"):
        if not (ROOT / "assets" / "fonts" / licence).is_file():
            raise ValidationError(f"missing font licence file: assets/fonts/{licence}")
    return tuple(loaded)


def check_svgs(stack: dict[str, Any]) -> int:
    svg_paths = sorted((ROOT / "assets" / "generated").rglob("*.svg"))
    if not svg_paths:
        raise ValidationError("no generated SVG assets found")
    for path in svg_paths:
        rel = path.relative_to(ROOT).as_posix()
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            raise ValidationError(f"{rel}: malformed XML ({exc})") from exc
        if root.tag != f"{SVG_NS}svg":
            raise ValidationError(f"{rel}: root element is not <svg>")
        expected = EXPECTED_DIMENSIONS.get(rel)
        if expected and (root.get("width"), root.get("height")) != expected:
            raise ValidationError(f"{rel}: expected {expected[0]}x{expected[1]}")
        if not root.get("role") == "img":
            raise ValidationError(f"{rel}: missing role=\"img\"")
        raw = path.read_text(encoding="utf-8")
        if re.search(r'<(?:image|use)[^>]+(?:href|xlink:href)="https?://', raw):
            raise ValidationError(f"{rel}: references a remote asset")

    identity = (ROOT / "assets/generated/static/identity.svg").read_text(encoding="utf-8")
    if "identity-animated" not in identity or "identity-static" not in identity:
        raise ValidationError("identity.svg: missing animation or reduced-motion group")
    if "data:font/woff;base64," not in identity:
        raise ValidationError("identity.svg: missing embedded JetBrains Mono font")

    for rel in (
        "assets/generated/dynamic/stats.svg",
        "assets/generated/dynamic/contributions.svg",
        "assets/generated/dynamic/languages.svg",
    ):
        if "data:font/woff;base64," not in (ROOT / rel).read_text(encoding="utf-8"):
            raise ValidationError(f"{rel}: missing embedded JetBrains Mono font")

    expected_badges = {
        f"{tech['slug']}.svg": tech["name"]
        for group in stack["groups"]
        for tech in group["technologies"]
    }
    badge_dir = ROOT / "assets/generated/static/badges"
    for filename, label in expected_badges.items():
        path = badge_dir / filename
        if not path.is_file():
            raise ValidationError(f"missing badge: assets/generated/static/badges/{filename}")
        root = ET.parse(path).getroot()
        if root.get("aria-label") != label or root.get("height") != "34":
            raise ValidationError(f"badge {filename}: unexpected aria-label or height")
    return len(svg_paths)


def check_header(theme: dict[str, Any]) -> None:
    """The header pair must share one canvas colour and one smooth reveal timeline."""
    portrait = (ROOT / "assets/generated/static/portrait-animated.svg").read_text(encoding="utf-8")
    identity = (ROOT / "assets/generated/static/identity.svg").read_text(encoding="utf-8")
    canvas = theme["themes"]["dark"]["canvas"]
    duration = f'{fmt_duration(theme["identity"]["duration_seconds"])}s'

    if f'fill="{canvas}"' not in portrait or f'fill="{canvas}"' not in identity:
        raise ValidationError(f"header cards must share canvas colour {canvas}")
    if '#0d1117' in portrait:
        raise ValidationError("portrait-animated.svg: stale dark backdrop (#0d1117)")

    seconds = float(theme["identity"]["duration_seconds"])
    if "<animate" in portrait or "<animate" in identity:
        raise ValidationError("header cards must use CSS animations, not SMIL geometry animation")
    wipe_css = (
        ".portrait-wipe{transform-box:fill-box;transform-origin:center bottom;"
        f"transform:scaleY(1);animation:portrait-wipe {duration} linear forwards}}"
    )
    if wipe_css not in portrait:
        raise ValidationError(f"portrait-animated.svg: expected CSS top-to-bottom wipe over {duration}")
    if "@keyframes portrait-wipe{from{transform:scaleY(1)}to{transform:scaleY(0)}}" not in portrait:
        raise ValidationError("portrait-animated.svg: missing portrait-wipe keyframes")
    if '<rect class="portrait-wipe"' not in portrait:
        raise ValidationError("portrait-animated.svg: missing canvas-coloured wipe cover")
    embedded = re.search(r'href="data:image/[^;]+;base64,([^"]+)"', portrait)
    if not embedded or len(embedded.group(1)) > 120_000:
        raise ValidationError("portrait-animated.svg: embedded portrait is missing or too large (>90 KB)")

    if ".identity-char{opacity:0;animation:identity-char 0.16s ease-out forwards}" not in identity:
        raise ValidationError("identity.svg: expected per-character CSS opacity animation")
    if "@keyframes identity-char{to{opacity:1}}" not in identity:
        raise ValidationError("identity.svg: missing identity-char keyframes")
    if len(re.findall(r'<text x="28"', identity)) != 5:
        raise ValidationError("identity.svg: expected 5 animated text lines")
    delays = [float(d) for d in re.findall(r'style="animation-delay:([0-9.]+)s"', identity)]
    if len(delays) < 50 or delays[0] <= 0 or delays != sorted(delays) or delays[-1] > seconds:
        raise ValidationError(f"identity.svg: character delays must start blank and finish within {duration}")
    if '<g class="identity-static">' not in identity or '<g class="identity-animated">' not in identity:
        raise ValidationError("identity.svg: missing reduced-motion groups")


def fmt_duration(value: float | int) -> str:
    return f"{value:g}"


def check_readme() -> None:
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    opens = text.count("<details>")
    closes = text.count("</details>")
    if opens != closes:
        raise ValidationError(f"README.md: unbalanced <details> ({opens} vs {closes})")
    if text.count("<!--") != text.count("-->"):
        raise ValidationError("README.md: unbalanced HTML comments")
    start = "<!-- RECENT_DEVELOPMENT:START -->"
    end = "<!-- RECENT_DEVELOPMENT:END -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValidationError("README.md: RECENT_DEVELOPMENT markers missing or misordered")

    for src in re.findall(r'<img[^>]+src="([^"]+)"', text):
        if src.startswith(("http://", "https://", "data:")):
            continue
        if not (ROOT / src).is_file():
            raise ValidationError(f"README.md: missing image {src}")
    for href in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
        if href.startswith(("http://", "https://", "#", "mailto:")):
            continue
        if not (ROOT / href.split("#", 1)[0]).is_file():
            raise ValidationError(f"README.md: broken local link {href}")

    for heading in (
        "## Activity",
        "## About",
        "## Engineering Philosophy",
        "## Current Focus",
        "## Selected Projects",
        "## Technology Stack",
        "## Recent Public Development",
        "## How This Profile Works",
        "## Links",
    ):
        if heading not in text:
            raise ValidationError(f"README.md: missing section {heading}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="Repository root")
    args = parser.parse_args()
    global ROOT
    ROOT = (args.root or Path(__file__).resolve().parents[1]).resolve()

    configs = check_configs()
    svg_count = check_svgs(configs[5])
    check_header(configs[1])
    check_readme()
    print(f"OK: {len(configs)} configs, {svg_count} SVG assets, README.md")


if __name__ == "__main__":
    try:
        main()
    except ValidationError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
