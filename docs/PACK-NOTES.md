# Pack notes

Countershaft keeps Create at the center and removes fantasy. Storage Drawers handles bulk materials, JEI and Ponder explain recipes and machines, and railways connect distant production sites. Food automation, ComputerCraft, and aircraft give a workshop somewhere to grow without a compulsory progression tree.

Terralith, Tectonic, and Streams Reflowing shape the setting. Skylands are disabled and vanilla stone generation remains available for construction materials.

## Realism

The pack is Overworld-only and has no magic. Nether and End content, hostile fantasy mobs, illagers and raids, enchanting, potions, elytra, sniffers, and their structures are removed. Naturalist predators and Serene Seasons replace the threat and pacing they gave.

- **Industry.** TFMG, Create Ironworks, Create New Age, and Create Big Cannons extend Create. Almost Unified merges their shared metals into one item each, preferring Create, then TFMG, then Ironworks.
- **Power.** TFMG's grid is the only electrical system. Create New Age remains for its reactor and heat network into Create boilers; its own electricity items are removed. ComputerCraft needs no power.
- **Ores.** Only coal, iron, and copper generate as ordinary ore. Tin, zinc, gold, lead, nickel, lithium, thorium, and sulfur come from rare surface outcrops and from Create Ore Excavation deposits.
- **Tools.** Copper, bronze, steel, and diamond-tipped steel tiers follow stone. Diamond tools and armor are made from steel ones on a sequenced assembly line.
- **Replacements.** Every recipe that used a removed item uses an industrial substitute or is disabled. The Blaze Burner is a coal burner, renamed and remodeled through the Countershaft resource pack.
- **Villages.** Villagers keep emerald trades and gain names. Bountiful boards ask for goods and pay the remainder of each reward in Numismatics coins.

`pack/realism.toml` declares the removals and substitutions. `tools/realism.py` applies them to every recipe, tag, loot table, advancement, bounty pool, and world feature in the locked mods, and writes the result to `pack/generated/`. A KubeJS script cancels banned spawns and dimension travel as a last guard, and Item Obliterator hides removed items.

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

The data pack uses Moonlight's global-data-pack loader, already present in the mod set. It supplies the handbook milestones, the realism data, the outcrops and deposits, repairs the Create Deco placard ingredient, conditions optional expansion loot tables on their required items, and supplies catwalk physics through a block tag. Mod JARs remain unchanged. See [third-party notices](THIRD-PARTY.md).

Aeronautics, Sable, and the Steam 'n' Rails beta are the most compatibility-sensitive parts of the pack. Shader combinations and dedicated servers need separate testing. This is a client pack verified in singleplayer; no server distribution is included.

## Verification scope

The build checks archive contents against source, safe paths, mod dependencies, hashes, portable configuration, handbook links and milestones, and the generated realism data against its rules. Installer tests cover repeat installation, personal files, replaced-file backups, interrupted transactions, rejected symlinks, and corrupt downloads.

Live Minecraft verification is recorded separately under the ignored `verification/` directory. A generated disposable world lets the check enter an actual game without UI automation. It does not test the Create New World screen or Prism's graphical Import dialog. Test-world settings are never included in the pack.
