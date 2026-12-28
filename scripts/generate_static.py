"""Deterministic generator for the static monochrome profile cards and icon badges.

Reads curated configuration from ``config/`` and offline JetBrains Mono WOFF
subsets from ``assets/fonts/`` (SIL OFL 1.1), and writes self-contained SVGs to
``assets/generated/static/``. No network access is required.

Generated assets:
  * assets/generated/static/portrait-animated.svg        (960x1200 portrait frame)
  * assets/generated/static/identity.svg                 (440x400 letter-by-letter reveal)
  * assets/generated/static/engineering-philosophy.svg   (760x380 flow diagram)
  * assets/generated/static/profile-architecture.svg     (760x176 pipeline diagram)
  * assets/generated/static/badges/<slug>.svg            (34px icon pills)
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
STATIC = ROOT / "assets" / "generated" / "static"

SERIF_FALLBACK = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
IDENTITY_ADVANCE = {40: 24.0, 22: 13.2, 18: 10.8}
CLIP_X = 24
TEXT_X = 28
CLIP_MAX_WIDTH = 408
CLIP_GEOMETRY = {40: (42, 58), 22: (23, 31), 18: (18, 26)}


def load_json(name: str) -> dict[str, Any]:
    with (CONFIG / name).open(encoding="utf-8") as handle:
        return json.load(handle)


def fmt(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return text or "0"


def font_face_css(theme: dict[str, Any]) -> str:
    subsets = theme.get("typography", {}).get("font_subsets", {})
    rules: list[str] = []
    for key, weight in (("regular", "400"), ("bold", "700")):
        rel = subsets.get(key)
        if not rel:
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        rules.append(
            f"@font-face{{font-family:'JetBrains Mono';font-style:normal;"
            f"font-weight:{weight};font-display:block;"
            f"src:url(data:font/woff;base64,{encoded}) format('woff');}}"
        )
    return "".join(rules)


def svg_open(width: int, height: int, title: str, desc: str, ids: str | None = None) -> str:
    if ids:
        title_id, desc_id = (part.strip() for part in ids.split())
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="{ids}">'
            f'<title id="{title_id}">{escape(title)}</title>'
            f'<desc id="{desc_id}">{escape(desc)}</desc>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label={quoteattr(title)}>'
        f"<title>{escape(title)}</title>"
        f"<desc>{escape(desc)}</desc>"
    )


def card_base(width: int, height: int, theme: dict[str, Any]) -> str:
    dark = theme["themes"]["dark"]
    return (
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{dark["canvas"]}"/>'
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
        f'fill="none" stroke="{dark["border"]}" stroke-width="1"/>'
    )


def reduced_motion_css(prefix: str) -> str:
    return (
        f".{prefix}-static{{display:none}}"
        f"@media (prefers-reduced-motion: reduce){{"
        f".{prefix}-animated{{display:none}}"
        f".{prefix}-static{{display:inline}}}}"
    )


def letter_reveal_clip(
    line_id: str,
    text: str,
    y: int,
    size: int,
    start: float,
    end: float,
    duration: float,
) -> str:
    """Build a smooth letter-by-letter clipPath paced to the portrait reveal.

    Starts at width 0 so no fully revealed frame can flash before SMIL begins;
    ``values`` and ``keyTimes`` have identical lengths and linear interpolation
    glides continuously from one character boundary to the next.
    """
    advance = IDENTITY_ADVANCE[size]
    y_offset, height = CLIP_GEOMETRY[size]
    count = len(text)
    values = [0, 0] + [round(min(CLIP_MAX_WIDTH, TEXT_X + step * advance + 2), 1) for step in range(1, count + 1)] + [CLIP_MAX_WIDTH]
    key_times = [0, start] + [round(start + (end - start) * step / count, 6) for step in range(1, count + 1)] + [1]
    vals = ";".join(fmt(v, 1) for v in values)
    times = ";".join(fmt(t, 6) for t in key_times)
    return (
        f'<clipPath id="clip-{line_id}" clipPathUnits="userSpaceOnUse">'
        f'<rect x="{CLIP_X}" y="{y - y_offset}" width="0" height="{height}">'
        f'<animate attributeName="width" begin="0s" dur="{fmt(duration, 0)}s" '
        f'values="{vals}" keyTimes="{times}" calcMode="linear" repeatCount="1" fill="freeze"/>'
        f"</rect></clipPath>"
    )


def generate_identity(profile: dict[str, Any], theme: dict[str, Any]) -> str:
    owner = profile["owner"]
    ident = theme["identity"]
    width, height = ident["width_px"], ident["height_px"]
    duration = float(ident["duration_seconds"])
    dark = theme["themes"]["dark"]
    focus_parts = [part.strip() for part in re.split(r"[|,]", owner["focus"]) if part.strip()]
    while len(focus_parts) < 2:
        focus_parts.append("")

    lines = [
        ("line-name", owner["primary_name"], 122, 40, 700, dark["text_primary"], 0.03, 0.23),
        ("line-alias", owner["secondary_name"], 158, 22, 400, dark["text_secondary"], 0.24, 0.37),
        ("line-focus-1", focus_parts[0], 212, 18, 400, dark["text_secondary"], 0.37, 0.56),
        ("line-focus-2", focus_parts[1], 240, 18, 400, dark["text_secondary"], 0.57, 0.77),
        ("line-tagline", owner["tagline"], 310, 18, 400, dark["text_primary"], 0.78, 0.97),
    ]

    defs: list[str] = []
    text_uses_animated: list[str] = []
    text_uses_static: list[str] = []
    for line_id, text, y, size, weight, fill, start, end in lines:
        defs.append(letter_reveal_clip(line_id, text, y, size, start, end, duration))
        defs.append(
            f'<text id="{line_id}" x="28" y="{y}" fill="{fill}" '
            f'font-family={quoteattr(SERIF_FALLBACK)} font-size="{size}" font-weight="{weight}">'
            f"{escape(text)}</text>"
        )
        text_uses_animated.append(f'<use href="#{line_id}" clip-path="url(#clip-{line_id})"/>')
        text_uses_static.append(f'<use href="#{line_id}"/>')

    style = font_face_css(theme) + reduced_motion_css("identity")
    return (
        svg_open(
            width,
            height,
            f"{owner['primary_name']} — {owner['secondary_name']}",
            f"Engineering identity panel for {owner['primary_name']} ({owner['secondary_name']}): "
            f"{owner['focus']}. {owner['tagline']}.",
        )
        + f"<style>{style}</style>"
        + f"<defs>{''.join(defs)}</defs>"
        + f'<rect x="0" y="0" width="{width}" height="{height}" fill="{ident["background"]}"/>'
        + f'<line x1="28" y1="274" x2="412" y2="274" stroke="{ident["divider"]}" stroke-width="1"/>'
        + f'<g class="identity-animated">{"".join(text_uses_animated)}</g>'
        + f'<g class="identity-static">{"".join(text_uses_static)}</g>'
        + "</svg>\n"
    )


def generate_philosophy(diagrams: dict[str, Any], theme: dict[str, Any]) -> str:
    data = diagrams["philosophy"]
    dark = theme["themes"]["dark"]
    surface = dark["surface"]
    border = dark["border"]
    step_defs: list[str] = []
    keys: list[str] = []
    for index, step in enumerate(data["steps"], start=1):
        y = 26 + (index - 1) * 64
        text_y = y + 27
        parts = [
            f'<rect x="28" y="{y}" width="610" height="46" rx="4" fill="{surface}" '
            f'stroke="{border}" stroke-width="1"/>',
            f'<text x="46" y="{text_y}" fill="#909090" font-size="11">{escape(step["number"])}</text>',
            f'<text x="80" y="{text_y}" fill="{dark["text_primary"]}" font-size="13" '
            f'font-weight="700">{escape(step["title"])}</text>',
            f'<text x="234" y="{text_y}" fill="#C4C4C4" font-size="12.5">'
            f'{escape(step["description"])}</text>',
        ]
        if index < len(data["steps"]):
            parts.append(
                f'<line x1="70" y1="{y + 46}" x2="70" y2="{y + 60}" stroke="#5A5A5A" stroke-width="1.3"/>'
                f'<polygon points="66,{y + 58} 74,{y + 58} 70,{y + 64}" fill="#C4C4C4"/>'
            )
        sid = f"phil-step-{index}"
        step_defs.append(f'<g id="{sid}">{"".join(parts)}</g>')
        keys.append(sid)

    feedback = (
        '<g id="phil-feedback">'
        '<path d="M638 305 H696 V49 H646" fill="none" stroke="#909090" stroke-width="1.3" stroke-dasharray="4 3"/>'
        '<polygon points="646,45 646,53 638,49" fill="#C4C4C4"/>'
        '<text x="714" y="177" fill="#C4C4C4" font-size="11" text-anchor="middle" '
        'transform="rotate(90 714 177)">'
        + escape(data["feedback_label"])
        + "</text></g>"
    )
    keys.append("phil-feedback")

    animated: list[str] = []
    static: list[str] = []
    for index, key in enumerate(keys):
        start = 0.0278 + index * 0.1389
        end = start + 0.1667
        animated.append(
            f'<use href="#{key}" opacity="1"><animate attributeName="opacity" begin="0s" '
            f'dur="1.8s" values="0;0;1;1" keyTimes="0;{fmt(start, 4)};{fmt(end, 4)};1" '
            f'repeatCount="1" fill="freeze"/></use>'
        )
        static.append(f'<use href="#{key}"/>')

    style = (
        font_face_css(theme)
        + "text{font-family:"
        + SERIF_FALLBACK
        + ";}"
        + reduced_motion_css("h1")
    )
    return (
        svg_open(760, 380, data["title"], data["description"], "phil-title phil-desc")
        + f"<style>{style}</style>"
        + f"<defs>{''.join(step_defs)}{feedback}</defs>"
        + card_base(760, 380, theme)
        + f'<g class="h1-animated">{"".join(animated)}</g>'
        + f'<g class="h1-static">{"".join(static)}</g>'
        + f'<text x="28" y="356" fill="#C4C4C4" font-size="11">{escape(data["footer"])}</text>'
        + "</svg>\n"
    )


def generate_architecture(diagrams: dict[str, Any], theme: dict[str, Any]) -> str:
    data = diagrams["architecture"]
    dark = theme["themes"]["dark"]
    body: list[str] = [card_base(760, 176, theme)]
    for index, stage in enumerate(data["stages"]):
        x = 28 + index * 144
        cx = x + 64
        body.append(
            f'<rect x="{x}" y="26" width="128" height="98" rx="4" fill="{dark["surface"]}" '
            f'stroke="{dark["border"]}" stroke-width="1"/>'
        )
        body.append(
            f'<text x="{cx}" y="46" fill="#909090" font-size="10.5" text-anchor="middle">'
            f'{escape(stage["number"])}</text>'
        )
        for offset, line in enumerate(stage["title"]):
            body.append(
                f'<text x="{cx}" y="{65 + offset * 15}" fill="{dark["text_primary"]}" '
                f'font-size="12" font-weight="700" text-anchor="middle">{escape(line)}</text>'
            )
        for offset, line in enumerate(stage["subtitle"]):
            body.append(
                f'<text x="{cx}" y="{100 + offset * 12}" fill="#C4C4C4" '
                f'font-size="10" text-anchor="middle">{escape(line)}</text>'
            )
        if index < len(data["stages"]) - 1:
            body.append(
                f'<line x1="{x + 128}" y1="75" x2="{x + 140}" y2="75" stroke="#5A5A5A" stroke-width="1.4"/>'
                f'<polygon points="{x + 139},71 {x + 139},79 {x + 144},75" fill="#C4C4C4"/>'
            )
    body.append(f'<line x1="28" y1="142" x2="732" y2="142" stroke="{dark["border"]}" stroke-width="1"/>')
    body.append(
        f'<text x="28" y="160" fill="#C4C4C4" font-size="10.5">{escape(data["footer"])}</text>'
    )
    style = f"text{{font-family:{SERIF_FALLBACK};}}"
    return (
        svg_open(760, 176, data["title"], data["description"], "arch-title arch-desc")
        + f"<style>{style}</style>"
        + "".join(body)
        + "</svg>\n"
    )


def generate_badges(stack: dict[str, Any], icons: dict[str, Any], theme: dict[str, Any]) -> list[str]:
    dark = theme["themes"]["dark"]
    badge_dir = STATIC / "badges"
    badge_dir.mkdir(parents=True, exist_ok=True)
    icon_map = icons.get("icons", {})
    written: list[str] = []
    for group in stack["groups"]:
        for tech in group["technologies"]:
            slug = tech["slug"]
            label = tech["name"]
            icon = icon_map.get(slug)
            if icon:
                text_x = 38
                width = math.ceil(49 + 7.5 * len(label))
                icon_markup = (
                    f'<g transform="translate(12 8) scale(0.7500)">'
                    f'<path fill="{dark["text_primary"]}" d="{escape(icon["d"])}"/>'
                    f"</g>"
                )
            else:
                text_x = 14
                width = math.ceil(25 + 7.5 * len(label))
                icon_markup = ""
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="34" '
                f'viewBox="0 0 {width} 34" role="img" aria-label={quoteattr(label)}>'
                f"<title>{escape(label)}</title>"
                f'<rect x="0.5" y="0.5" width="{width - 1}" height="33" rx="5" '
                f'fill="{dark["canvas"]}" stroke="{dark["border"]}" stroke-width="1"/>'
                f"{icon_markup}"
                f'<text x="{text_x}" y="21" fill="{dark["text_primary"]}" '
                f'font-family={quoteattr(SERIF_FALLBACK)} font-size="12" font-weight="600">'
                f"{escape(label)}</text></svg>\n"
            )
            path = badge_dir / f"{slug}.svg"
            path.write_text(svg, encoding="utf-8")
            written.append(f"assets/generated/static/badges/{slug}.svg")
    return written


def generate_portrait(profile: dict[str, Any], theme: dict[str, Any]) -> str:
    """Letterbox the 2:3 source portrait into the 960x1200 (4:5) header canvas.

    Keeps the full portrait uncropped and undistorted while matching the 400 px
    height of the adjacent 440x400 identity card at width 320 px (320 + 440 = 760).
    """
    portrait = theme["portrait"]
    canvas = theme["themes"]["dark"]["canvas"]
    source_path = ROOT / portrait["matched_source_path"]
    source = source_path.read_text(encoding="utf-8")

    data_uri = re.search(r'href="(data:image/[^"]+)"', source)
    animate = re.search(
        r'<clipPath id="r">.*?<animate attributeName="height" values="([^"]+)"'
        r' dur="([^"]+)" calcMode="([^"]+)" fill="([^"]+)"',
        source,
        re.DOTALL,
    )
    metadata = re.search(r"<metadata>.*?</metadata>", source, re.DOTALL)
    if not data_uri or not animate:
        raise ValueError("source portrait is missing embedded image data or reveal animation")

    canvas_w, canvas_h = portrait["expected_width"], portrait["expected_height"]
    source_w, source_h = portrait["source_width"], portrait["source_height"]
    scale = canvas_h / source_h
    img_w, img_h = round(source_w * scale, 2), float(canvas_h)
    img_x = round((canvas_w - img_w) / 2, 2)
    rx = round(18 * scale, 2)
    fill = animate.group(4)
    duration = f"{fmt(float(theme['identity']['duration_seconds']), 0)}s"
    title = f"{profile['owner']['primary_name']}, monochrome illustrated portrait"

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:c2pa="http://c2pa.org/manifest" '
        f'width="{canvas_w}" height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}" '
        f'role="img" aria-label={quoteattr(title)}>'
        f"<title>{escape(title)}</title>"
        f"<desc>Monochrome illustrated portrait of {escape(profile['owner']['primary_name'])} "
        f"with a {duration} top-to-bottom reveal animation, centered at its native aspect ratio.</desc>"
        f'<defs><clipPath id="c"><rect x="{fmt(img_x)}" y="0" width="{fmt(img_w)}" '
        f'height="{fmt(img_h)}" rx="{fmt(rx)}"/></clipPath>'
        f'<clipPath id="r"><rect x="{fmt(img_x)}" y="0" width="{fmt(img_w)}" height="0">'
        f'<animate attributeName="height" values="0;{fmt(img_h)}" dur="{duration}" '
        f'calcMode="linear" fill="{fill}"/></rect></clipPath></defs>'
        f'<rect x="0" y="0" width="{canvas_w}" height="{canvas_h}" fill="{canvas}"/>'
        f'<g clip-path="url(#c)"><rect x="{fmt(img_x)}" y="0" width="{fmt(img_w)}" height="{fmt(img_h)}" '
        f'fill="{canvas}"/><image x="{fmt(img_x)}" y="0" width="{fmt(img_w)}" height="{fmt(img_h)}" '
        f'clip-path="url(#r)" href="{data_uri.group(1)}"/></g>'
        + (metadata.group(0) if metadata else "")
        + "</svg>\n"
    )


def main() -> None:
    global ROOT, CONFIG, STATIC
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="Repository root")
    args = parser.parse_args()
    ROOT = (args.root or Path(__file__).resolve().parents[1]).resolve()
    CONFIG = ROOT / "config"
    STATIC = ROOT / "assets" / "generated" / "static"
    STATIC.mkdir(parents=True, exist_ok=True)

    profile = load_json("profile.json")
    theme = load_json("theme.json")
    diagrams = load_json("diagrams.json")
    stack = load_json("stack.json")
    icons = load_json("badge_icons.json")

    outputs = [
        (STATIC / "portrait-animated.svg", generate_portrait(profile, theme)),
        (STATIC / "identity.svg", generate_identity(profile, theme)),
        (STATIC / "engineering-philosophy.svg", generate_philosophy(diagrams, theme)),
        (STATIC / "profile-architecture.svg", generate_architecture(diagrams, theme)),
    ]
    for path, content in outputs:
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)} ({len(content)} bytes)")
    badges = generate_badges(stack, icons, theme)
    print(f"wrote {len(badges)} badge SVGs")


if __name__ == "__main__":
    main()
