# Pack notes

Countershaft keeps Create at the center. Storage Drawers handles bulk materials, JEI and Ponder explain recipes and machines, and railways connect distant production sites. Food automation, ComputerCraft, and aircraft give a workshop somewhere to grow without a compulsory progression tree.

Terralith, Tectonic, and Streams Reflowing shape the setting. Skylands are disabled and vanilla stone generation remains available for construction materials. This pack does not add a new magic progression system. Create: Enchantment Industry remains an optional way to automate vanilla enchanting.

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

The data pack uses Moonlight's global-data-pack loader, already present in the mod set. It supplies the field guide, repairs the Create Deco placard ingredient, conditions optional expansion loot tables on their required items, and supplies catwalk physics through a block tag. Mod JARs remain unchanged. See [third-party notices](THIRD-PARTY.md).

Aeronautics, Sable, and the Steam 'n' Rails beta are the most compatibility-sensitive parts of the pack. Shader combinations and dedicated servers need separate testing. This is a client pack verified in singleplayer; no server distribution is included.

## Verification scope

The build checks archive contents against source, safe paths, mod dependencies, hashes, portable configuration, and generated guide data. Installer tests cover repeat installation, personal files, replaced-file backups, interrupted transactions, rejected symlinks, and corrupt downloads.

Live Minecraft verification is recorded separately under the ignored `verification/` directory. A generated disposable world lets the check enter an actual game without UI automation. It does not test the Create New World screen or Prism's graphical Import dialog. Test-world settings are never included in the pack.
