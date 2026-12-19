# Modrinth listing

What goes on the [Modrinth project page](https://modrinth.com/modpack/8FB4Zln1). Modrinth doesn't read this folder, so copy changes over by hand in the project settings.

| File | Where it goes |
| --- | --- |
| `description.md` | **Description** tab. Paste it as is |
| `banner.png` | Top of the description, and a good first gallery image |
| `section-*.png` | Section headers in the description |
| `../brand/icon-512.png` | Project **icon** |

The images are drawn by `uv run --group brand ./countershaft brand`, from `src/countershaft/brand.py`. The description links them from this repository on GitHub, which only works while the repository is public. If it goes private, upload each image with the description editor's image button and swap in the new links.

## Settings

| Field | Value |
| --- | --- |
| Name | Countershaft |
| Summary | Build an industry with Create, from the first water wheel to steel mills, railways, aircraft and a nuclear reactor. One Overworld, no magic, with seasons, growing forests and wildlife. |
| Categories | Technology (primary), Quests, Challenging |
| Client side | Required |
| Server side | Unsupported, until there's a server pack |
| License | Whatever `LICENSE` says. Currently all rights reserved |
| Issues | `https://github.com/countershaft-mc/countershaft/issues`, while the repository is public |
| Source | The GitHub repository, only if it's meant to be public |

## Gallery

Screenshots sell a modpack more than anything else. Take them in game with the pack's own settings and no shaders, at 1920×1080, with the HUD hidden (**F1**). Give each a title and a one-line description on Modrinth.

1. **Banner.** `banner.png`, featured, so it shows in search results.
2. **First power.** A water wheel in a river driving a press, early game.
3. **The factory.** A mid-game Create line with belts, mixers and a coal burner, ideally at dusk.
4. **Steel.** A TFMG blast furnace or a steel line running.
5. **Trains.** A Steam 'n' Rails train crossing Terralith terrain, with Distant Horizons showing the far landscape.
6. **Flight.** An aircraft over a valley.
7. **Forest.** Dynamic Trees woodland in autumn, or a mechanical saw felling a tree.
8. **Wildlife.** A bear or deer in a seasonal landscape.
9. **Village trade.** A bounty board and named villagers.
10. **Handbook.** The handbook open on the milestones page.
