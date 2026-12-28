"""Offline unit tests for the profile generator and validator."""

from __future__ import annotations

import json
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
        root = ET.parse(ROOT / "assets/generated/static/portrait-animated.svg").getroot()
        self.assertEqual(root.get("width"), str(portrait["expected_width"]))
        self.assertEqual(root.get("height"), str(portrait["expected_height"]))
        self.assertEqual(
            (ROOT / "assets/source/portrait.svg").read_bytes(),
            (ROOT / "assets/generated/static/portrait-animated.svg").read_bytes(),
        )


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
    def test_repository_passes_validation(self) -> None:
        validate.ROOT = ROOT
        configs = validate.check_configs()
        count = validate.check_svgs(configs[5])
        validate.check_readme()
        self.assertGreaterEqual(count, 30)


if __name__ == "__main__":
    unittest.main()
