"""Offline unit tests for the profile generator and validator."""

from __future__ import annotations

import html
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import generate_profile, generate_static, validate  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_configs_load(self) -> None:
        for name in (
            "profile.json",
            "theme.json",
            "focus.json",
            "projects.json",
            "skills.json",
            "stack.json",
            "diagrams.json",
            "badge_icons.json",
        ):
            data = json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], 1, name)

    def test_badge_icons_cover_stack(self) -> None:
        stack = generate_static.load_json("stack.json")
        icons = generate_static.load_json("badge_icons.json")["icons"]
        slugs = {t["slug"] for group in stack["groups"] for t in group["technologies"]}
        self.assertTrue(slugs.issubset(set(icons) | {"groq"}))

    def test_portrait_matches_theme(self) -> None:
        theme = generate_static.load_json("theme.json")
        portrait = theme["portrait"]
        matched = (ROOT / portrait["matched_source_path"]).read_text(encoding="utf-8")
        generated = (ROOT / "assets/generated/static/portrait-animated.svg").read_text(encoding="utf-8")
        root = ET.fromstring(generated)
        self.assertEqual(root.get("width"), str(portrait["expected_width"]))
        self.assertEqual(root.get("height"), str(portrait["expected_height"]))
        self.assertIn('width="' + str(portrait["source_width"]) + '"', matched)
        self.assertIn('height="' + str(portrait["source_height"]) + '"', matched)
        self.assertIn(re.search(r'href="(data:image/[^"]+)"', matched).group(1), generated)
        self.assertEqual(theme["themes"]["dark"]["canvas"], theme["identity"]["background"])
        self.assertNotIn("#0d1117", generated)
        self.assertIn("<animate", generated)


class IdentityTests(unittest.TestCase):
    def test_identity_clips_cover_text_and_focus_lines_split(self) -> None:
        svg = (ROOT / "assets/generated/static/identity.svg").read_text(encoding="utf-8")
        texts = {
            m.group(1): (int(m.group(2)), m.group(3))
            for m in re.finditer(r'<text id="([^"]+)"[^>]*font-size="(\d+)"[^>]*>([^<]*)</text>', svg)
        }
        clips = {
            m.group(1): float(m.group(2))
            for m in re.finditer(
                r'<clipPath id="clip-([^"]+)"[^>]*><rect x="[^"]+" y="[^"]+" '
                r'width="[^"]+" height="([^"]+)"',
                svg,
            )
        }
        self.assertEqual(len(texts), 5)
        self.assertEqual(len(clips), 5)
        for line_id, (size, content) in texts.items():
            self.assertTrue(content.strip(), line_id)
            self.assertGreaterEqual(clips[line_id], size + 8, line_id)
        self.assertEqual(texts["line-focus-1"][1], "Full Stack Developer")
        self.assertEqual(html.unescape(texts["line-focus-2"][1]), "Cloud & DevOps Enthusiast")

    def test_identity_reveals_letter_by_letter_in_sync_with_portrait(self) -> None:
        theme = generate_static.load_json("theme.json")
        profile = generate_static.load_json("profile.json")
        identity = (ROOT / "assets/generated/static/identity.svg").read_text(encoding="utf-8")
        portrait = (ROOT / "assets/generated/static/portrait-animated.svg").read_text(encoding="utf-8")
        duration = f'{theme["identity"]["duration_seconds"]:g}s'
        self.assertIn('height="0"><animate attributeName="height"', portrait)
        anim = re.search(r'<animate attributeName="height"[^>]+>', portrait).group(0)
        self.assertIn(f'dur="{duration}"', anim)
        self.assertIn('calcMode="linear"', anim)

        lines = {
            "line-name": profile["owner"]["primary_name"],
            "line-alias": profile["owner"]["secondary_name"],
            "line-focus-1": profile["owner"]["focus"].split(",")[0].strip(),
            "line-focus-2": profile["owner"]["focus"].split(",")[1].strip(),
            "line-tagline": profile["owner"]["tagline"],
        }
        clips = dict(
            re.findall(
                r'<clipPath id="clip-([^"]+)"[^>]*>.*?'
                r'(<animate attributeName="width"[^>]+/>)',
                identity,
                re.DOTALL,
            )
        )
        self.assertEqual(set(clips), set(lines))
        rects = dict(re.findall(r'<clipPath id="clip-([^"]+)"[^>]*>(<rect[^>]+>)', identity))
        for line_id, text in lines.items():
            self.assertIn('width="0"', rects[line_id])
            tag = clips[line_id]
            self.assertIn(f'dur="{duration}"', tag)
            self.assertIn('calcMode="linear"', tag)
            values = [float(v) for v in re.search(r'values="([^"]+)"', tag).group(1).split(";")]
            key_times = [float(t) for t in re.search(r'keyTimes="([^"]+)"', tag).group(1).split(";")]
            self.assertEqual(len(values), len(key_times))
            self.assertEqual(len(values), len(text) + 3, line_id)
            self.assertEqual(values[:2], [0, 0])
            self.assertEqual(key_times[0], 0)
            self.assertGreater(key_times[1], 0)
            self.assertEqual(key_times[-1], 1)
            self.assertEqual(key_times, sorted(key_times))
            self.assertEqual(values, sorted(values))


class GlyphTests(unittest.TestCase):
    def test_intensity_levels(self) -> None:
        self.assertEqual(generate_profile.glyph_for(0)[0], "·")
        self.assertEqual(generate_profile.glyph_for(2)[0], ":")
        self.assertEqual(generate_profile.glyph_for(5)[0], "+")
        self.assertEqual(generate_profile.glyph_for(9)[0], "*")
        self.assertEqual(generate_profile.glyph_for(10)[0], "#")


class StaticGenerationTests(unittest.TestCase):
    def test_static_generators_emit_valid_xml(self) -> None:
        profile = generate_static.load_json("profile.json")
        theme = generate_static.load_json("theme.json")
        diagrams = generate_static.load_json("diagrams.json")
        docs = [
            generate_static.generate_identity(profile, theme),
            generate_static.generate_philosophy(diagrams, theme),
            generate_static.generate_architecture(diagrams, theme),
        ]
        for svg in docs:
            root = ET.fromstring(svg)
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertEqual(root.get("role"), "img")

    def test_badges_are_deterministic(self) -> None:
        stack = generate_static.load_json("stack.json")
        icons = generate_static.load_json("badge_icons.json")
        theme = generate_static.load_json("theme.json")
        with tempfile.TemporaryDirectory() as tmp:
            original = generate_static.STATIC
            try:
                generate_static.STATIC = Path(tmp)
                first = generate_static.generate_badges(stack, icons, theme)
                second = generate_static.generate_badges(stack, icons, theme)
                self.assertEqual(first, second)
                self.assertEqual(len(first), 24)
            finally:
                generate_static.STATIC = original


class ValidationTests(unittest.TestCase):
    def test_profile_repo_description_is_omitted(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        projects = (ROOT / "config/projects.json").read_text(encoding="utf-8")
        sentence = "Self-generating monochrome profile with live GitHub activity cards"
        self.assertNotIn(sentence, readme)
        self.assertNotIn(sentence, projects)
        start, end = readme.index("<!-- RECENT_DEVELOPMENT:START -->"), readme.index("<!-- RECENT_DEVELOPMENT:END -->")
        block = readme[start:end]
        self.assertEqual(len(re.findall(r"^- \[", block, re.MULTILINE)), 9)
        self.assertIn("- [KarthikRV1107](https://github.com/KarthikRV1107/KarthikRV1107) (`", block)
        exclusions = set(
            generate_profile.load_json(generate_profile.CONFIG / "profile.json")
            .get("recent_block", {})
            .get("description_exclusions", [])
        )
        metrics = {
            "recent": [
                {
                    "name": "KarthikRV1107",
                    "full_name": "KarthikRV1107/KarthikRV1107",
                    "html_url": "https://github.com/KarthikRV1107/KarthikRV1107",
                    "description": sentence,
                    "language": "Python",
                    "pushed_at": "2026-12-28T00:00:00Z",
                }
            ]
        }
        rendered = generate_profile.recent_markdown(metrics, {}, exclusions)
        self.assertNotIn(sentence, rendered)
        self.assertIn("- [KarthikRV1107](https://github.com/KarthikRV1107/KarthikRV1107) (`Python`", rendered)

    def test_repository_passes_validation(self) -> None:
        validate.ROOT = ROOT
        configs = validate.check_configs()
        count = validate.check_svgs(configs[5])
        validate.check_readme()
        self.assertGreaterEqual(count, 30)


if __name__ == "__main__":
    unittest.main()
