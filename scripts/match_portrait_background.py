"""Recolour the portrait's flat backdrop to the #181818 card canvas and downscale.

Developer utility (requires Pillow). Reads the immutable owner artwork
``assets/source/portrait.svg`` and writes ``assets/source/portrait-matched.svg``
with only the contiguous JPEG background (flood-filled from the image border)
and the backing rectangle changed to the theme canvas colour. The embedded JPEG
is then resized to 640x960 (still >2x its 267x400 rendered size) so the SVG
decodes quickly and its CSS reveal stays smooth on GitHub.

``scripts/generate_static.py`` consumes ``portrait-matched.svg`` directly, so
CI needs no image libraries and regeneration stays byte-for-byte deterministic.
"""

from __future__ import annotations

import base64
import io
import json
import re
from collections import deque
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 16
JPEG_SIZE = (640, 960)


def match_background(data: bytes, target: tuple[int, int, int]) -> bytes:
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    pixels = image.load()
    source = pixels[0, 0]
    seen = bytearray(width * height)
    queue: deque[tuple[int, int]] = deque()

    for x in range(width):
        for y in (0, height - 1):
            if not seen[y * width + x]:
                seen[y * width + x] = 1
                queue.append((x, y))
    for y in range(height):
        for x in (0, width - 1):
            if not seen[y * width + x]:
                seen[y * width + x] = 1
                queue.append((x, y))

    while queue:
        x, y = queue.popleft()
        r, g, b = pixels[x, y]
        if max(abs(r - source[0]), abs(g - source[1]), abs(b - source[2])) > TOLERANCE:
            continue
        pixels[x, y] = target
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx]:
                seen[ny * width + nx] = 1
                queue.append((nx, ny))

    image = image.resize(JPEG_SIZE, Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=85, subsampling=0, optimize=True)
    return output.getvalue()


def main() -> None:
    theme = json.loads((ROOT / "config/theme.json").read_text(encoding="utf-8"))
    portrait = theme["portrait"]
    canvas = theme["themes"]["dark"]["canvas"]
    target = tuple(int(canvas[i : i + 2], 16) for i in (1, 3, 5))

    source_path = ROOT / portrait["source_path"]
    matched_path = ROOT / portrait["matched_source_path"]
    source = source_path.read_text(encoding="utf-8")
    match = re.search(r'href="(data:image/jpeg;base64,([^"]+))"', source)
    if not match:
        raise ValueError("source portrait is missing its embedded JPEG")

    recoloured = match_background(base64.b64decode(match.group(2)), target)
    uri = "data:image/jpeg;base64," + base64.b64encode(recoloured).decode("ascii")
    matched = source.replace(match.group(1), uri).replace('fill="#0d1117"', f'fill="{canvas}"')
    matched_path.write_text(matched, encoding="utf-8")
    print(f"wrote {matched_path.relative_to(ROOT)} ({len(matched)} bytes)")


if __name__ == "__main__":
    main()
