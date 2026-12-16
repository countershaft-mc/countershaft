# Countershaft identity

Automation leads the identity. A countershaft transfers drive between machines: the name fits a pack about turning one useful machine into a connected production system.

Three directions were drawn and compared at launcher sizes in `design/explorations.html`: a belt drive, an angular transfer mark, and a shaft coupling. The belt drive was selected because it communicates connected motion and stays distinct without decorative teeth, scenery, or a detailed illustration.

The mark uses two pulleys inside a continuous diagonal belt. Graphite gives it a stable industrial base, machine amber carries the moving element, and warm white separates the hubs. The wordmark uses Barlow Semi Condensed Bold, converted to vector paths so it renders consistently without installed fonts.

| Color | Hex |
| --- | --- |
| Graphite | `#191c20` |
| Machine amber | `#ed9b45` |
| Warm white | `#f0e9df` |

Use `icon.svg` for the launcher tile, `mark.svg` for a single-color mark on a light background, and the light/dark lockups for horizontal layouts. PNG exports from 32 to 1024 pixels are in `assets/brand/`. Keep clear space around the mark at least as wide as a pulley hub. Avoid adding gradients, bevels, scenery, or extra gear ornaments.

The SVGs and PNGs are checked in; normal pack builds need no graphics tools. To redraw/export them, install `fonttools` in a Python virtual environment and install `rsvg-convert`, then run `python tools/brand.py`. The Barlow source font and its SIL Open Font License are included in `assets/brand/font/`.

The native title texture contains both text lines. Minecraft 1.21.1 displays only the top 44 of its 64 logical texture rows, so all artwork fits in the top 176 rows of the 1024×256 export. A transparent edition texture suppresses the game's separately positioned subtitle. Check the result in a running game after changing this layout.

Font source: [Google Fonts / Barlow Semi Condensed](https://github.com/google/fonts/tree/main/ofl/barlowsemicondensed). The mark and layouts are original work for this private pack.
