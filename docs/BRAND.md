# Brand

A countershaft is a shaft that passes power from an engine to other machines. The name fits a pack about connecting machines.

`assets/brand/explorations/index.html` compares three logo ideas at launcher sizes: a belt drive, an angular transfer mark and a shaft coupling. We picked the belt drive. It reads as two connected machines and stays recognizable at small sizes without gear teeth or other detail.

The logo is two pulleys joined by a diagonal belt. The background is graphite, the belt is amber, and the hubs are warm white. The wordmark is Barlow Semi Condensed Bold, converted to vector paths so it looks the same without the font installed.

| Color | Hex |
| --- | --- |
| Graphite | `#191c20` |
| Machine amber | `#ed9b45` |
| Warm white | `#f0e9df` |

Use `icon.svg` for the launcher tile, `mark.svg` for a single-color mark on a light background, and the light/dark lockups for horizontal layouts. PNG exports from 32 to 1024 pixels are in `assets/brand/`. Leave at least a pulley hub's width of space around the logo. Don't add gradients, bevels, scenery or gears.

The SVGs and PNGs are checked in, so building the pack doesn't need any graphics tools. To redraw them, install `rsvg-convert` (from librsvg) and run `uv run --group brand countershaft brand`. The `brand` group adds `fonttools`. The Barlow source font and its SIL Open Font License are included in `assets/brand/font/`.

The title texture holds both lines of text. Minecraft 1.21.1 only shows the top 44 of its 64 texture rows, so everything fits in the top 176 pixels of the 1024×256 image. A blank edition texture hides the game's own subtitle. Check the title in game after changing it.

The same command draws the Modrinth banner and section headers in `assets/modrinth/`. See its [README](../assets/modrinth/README.md) for where each one goes.

The title screen background is six images of dark stone tiles. Each tile has a slightly different shade so the wall looks like stone instead of a flat grid. To redraw them, run `./countershaft brand --panorama`, which only needs `rsvg-convert`.

Font source: [Google Fonts / Barlow Semi Condensed](https://github.com/google/fonts/tree/main/ofl/barlowsemicondensed). The logo and layouts are original work for this pack.
