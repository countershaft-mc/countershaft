# Pack notes

Create is the center of the pack. Storage Drawers holds bulk materials, JEI and Ponder explain recipes and machines, and trains link distant sites. Farmer's Delight, ComputerCraft and the aircraft mods give players other things to automate. Terrain comes from Terralith, Tectonic and Streams Reflowing, with the Skylands turned off.

## Removed content

Countershaft has only the Overworld and no magic. It removes Nether and End content, hostile fantasy mobs, illagers, raids, enchanting, potions, elytra, sniffers and the structures tied to them. Naturalist predators replace the monsters, and Serene Seasons makes farming plan around the year. Real rocks like basalt, blackstone, obsidian, magma and quartz stay available for building.

`pack/realism.toml` lists what to remove and what replaces it. `tools/realism.py` applies those rules to the recipes, tags, loot tables, advancements, bounty pools and world features of every locked mod, and writes the results to `pack/generated/`. When a mod feature places a Nether block in the Overworld, the generator swaps it for an Overworld block from the same file. A KubeJS script blocks removed mobs from spawning and players from changing dimension, and Item Obliterator hides removed items.

## Industry

TFMG, Create Ironworks, Create New Age and Create Big Cannons add to Create. Almost Unified merges the metals they share, so each metal is one item. It prefers Create's version, then TFMG's, then Ironworks'.

TFMG's grid is the only electrical system. New Age stays for its reactor and its heat pipes, which can heat Create boilers. Its own electrical items are removed. ComputerCraft needs no power.

Coal, iron and copper are the only ores that generate normally. Tin, zinc, gold, lead, nickel, lithium, thorium and sulfur come from rare surface outcrops and from Create Ore Excavation deposits.

The tool tiers after stone are copper, bronze, iron, steel and diamond-tipped steel. Diamond tools and armor come from steel ones on a sequenced assembly line. Recipes that used removed items use a real material instead, or are turned off. The blaze burner is a coal burner, with new models and names in the Countershaft resource pack.

Villagers keep their emerald trades and get names. Bountiful boards ask for goods, including factory goods, and pay the rest of each reward in Numismatics coins.

## Tested preset

| Setting | Value | Reason |
| --- | --- | --- |
| Java / maximum memory | Java 21 / 6144 MiB | The local Prism preset |
| Vanilla render / simulation distance | 12 / 8 chunks | Leaves resources for machines and distant terrain |
| Distant Horizons distance / workers | 256 chunks / 6 threads | The working preset tested on the development Mac |
| DH generic objects | Disabled | Avoids the observed macOS null-shader failure that disabled the whole renderer |
| DH self-updater | Disabled | Mod versions belong to the lock file |
| C2ME density function compiler | Disabled | The installed compiler cannot handle DH's rough-surface sampler |
| NeoForge parallel loading workers | 1 | Avoids the observed Create/Registrate constructor race; normal game workers are unaffected |
| Supplementaries generated road signs | Disabled | Avoids a background-generation block-entity failure; crafted way signs remain enabled |
| Shader pack | None | The tested Aeronautics, Iris, and DH combination |

The data pack loads through Moonlight's global data packs, so it applies to every world. Besides the realism data, the milestones, and the outcrops and deposits, it fixes three things in other mods. It corrects the Create Deco placard recipe, only enables optional loot tables when their items exist, and gives catwalks their collision through a block tag. No mod JARs are changed. See the [third-party notices](THIRD-PARTY.md).

Aeronautics, Sable and the Steam 'n' Rails beta are the mods most likely to break. Shaders and dedicated servers haven't been tested. The pack is tested in singleplayer only, and there's no server download.

## What gets tested

The build compares the archive with the source and checks paths, mod dependencies, hashes, settings, the handbook's links and milestones, and the generated data against its rules. The installer tests cover reinstalling, personal files, backups of replaced files, interrupted installs, symlinks and corrupt downloads.

Results from running the actual game go in the `verification/` folder, which Git ignores. The check generates a throwaway world so it can load into the game without clicking through menus. That means it doesn't test the Create New World screen or Prism's Import dialog. The test world's settings never ship in the pack.
