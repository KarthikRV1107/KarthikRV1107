# Design Direction

## Visual Principles

- **Monochromatic and restrained:** Strict grayscale palette derived from the charcoal portrait. No colorful dashboards, gradients or animated confetti.
- **760 px system:** Every content card is exactly 760 px wide and centered; the header pairs the 4:5 portrait frame at 320 x 400 with the 440 x 400 identity panel (320 + 440 = 760, both 400 px tall) on the same `#181818` canvas. The 2:3 source portrait is centered inside the frame without cropping or distortion, and its flat backdrop is matched to `#181818` so the two cards read as one continuous surface.
- **Identity hierarchy:** `Karthik R V` is primary and visibly dominant; `@KarthikRV1107` sits directly beneath as secondary identification.
- **Fixed dark surface:** `#181818` canvas, `#1E1E1E` raised surfaces, `#30363D` hairline borders, `#E8E8E8` primary text, `#A0A0A0` secondary text, `#737373` muted text. This charcoal base is preserved in GitHub dark and light themes.
- **Typography:** JetBrains Mono (SIL OFL 1.1) embedded as offline WOFF data URIs inside data cards and the identity panel so typography is identical in GitHub's image sandbox; monospace fallback stack for badges and diagrams.

## Layout Wireframe

```
+------------------------------------------------------------------------+
|  portrait-animated.svg (320x400) | identity.svg (440x400)               |
+------------------------------------------------------------------------+
|  Activity: stats.svg (760x128)                                          |
|  Activity: contributions.svg (760x408)                                   |
|  Activity: languages.svg (760x376)                                       |
+------------------------------------------------------------------------+
|  About / Engineering Philosophy (760x380) / Current Focus               |
+------------------------------------------------------------------------+
|  Selected Projects / Technology Stack (34 px icon badges)                |
+------------------------------------------------------------------------+
|  Recent Public Development (auto-managed)                                |
+------------------------------------------------------------------------+
|  How This Profile Works (profile-architecture.svg, 760x176) / Links     |
+------------------------------------------------------------------------+
```

## Theme Tokens (`config/theme.json`)

| Token | Value | Usage |
| --- | --- | --- |
| `canvas` | `#181818` | Card and identity panel background |
| `surface` | `#1E1E1E` | Diagram step boxes |
| `border` | `#30363D` | Card borders and dividers |
| `text_primary` | `#E8E8E8` | Metrics, titles, high-intensity glyphs |
| `text_secondary` | `#A0A0A0` | Labels, month markers, bar tracks |
| `text_muted` | `#737373` | Footnotes, weekday labels, legend captions |
| `intensity` | `#707070`, `#8C8C8C`, `#A8A8A8`, `#C8C8C8`, `#E8E8E8` | Five ASCII contribution levels (`·`, `:`, `+`, `*`, `#`) |

## Implemented Cards

- **`portrait-animated.svg` (960 x 1200, displayed 320 x 400):** Owner's 2:3 monochrome portrait centered uncropped on the `#181818` header canvas with a smooth 5-second **top-to-bottom wipe**, generated from the background-matched, downscaled (640 x 960, ~76 KB JPEG) `assets/source/portrait-matched.svg`. The wipe uses a canvas-coloured cover rect whose CSS `transform: scaleY(1 -> 0)` shrinks toward the bottom (`transform-box: fill-box; transform-origin: center bottom`) while the JPEG itself stays static — no SMIL or animated clip geometry over the image, so playback stays lag-free on GitHub. Includes a `prefers-reduced-motion: reduce` fallback.
- **`identity.svg` (440 x 400):** 5-second **letter-by-letter** typing reveal over five lines (`Karthik R V`, `@KarthikRV1107`, two focus lines and `Ship fast. Build with purpose.`), synchronized with the portrait wipe. Every character is a `<tspan>` with a staggered `animation-delay` and a smooth 0.16-second CSS `opacity` fade, starting blank at `t=0` and finishing at `t=5s` so no line can flash mid-way. Includes a `prefers-reduced-motion: reduce` static fallback.
- **`stats.svg` (760 x 128):** Three-column summary strip — Contributions, Public repos, Active days — separated by vertical hairlines.
- **`contributions.svg` (760 x 408):** Two-band ASCII calendar (27 week columns per band, 7 rows per band) with month markers and a five-level grayscale legend. Zero-contribution days render as `·` rather than blank cells so the calendar reads as a text art piece.
- **`languages.svg` (760 x 376):** Ranked table of detected languages with proportional grayscale presence bars (`count / owned public repos`, currently 9) and an overlap footnote.
- **`engineering-philosophy.svg` (760 x 380):** Five numbered stages (Problem, System, Architecture, Implementation, Evaluation) connected by downward arrows, plus a dashed feedback loop labeled `continuous evaluation`; staggered fade-in with reduced-motion fallback.
- **`profile-architecture.svg` (760 x 176):** Five horizontal pipeline stages with directional connectors and a footer describing the gated bot commit policy.
- **`badges/*.svg` (34 px tall):** Monochrome pills with vendored Simple Icons (CC0-1.0) geometry and JetBrains Mono labels; text-only fallback when an icon is absent.

## Content Ownership Split

- **Human-editable Markdown (`README.md`):** Section headings, About copy, Current Focus, Selected Projects, Technology Stack grouping and Links.
- **Configuration (`config/*.json`):** Identity, focus, projects, skills, stack, theme tokens, diagram copy, and vendored icon geometry.
- **Generated assets (`assets/generated/**`):** Static cards, icon badges and daily data cards.
