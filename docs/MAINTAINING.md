# Maintain Countershaft

## Change the pack

Keep identity and version numbers in `pack.toml`. The builder reads that file for the archive name, manifest, guide title, resource-pack descriptions, launcher metadata, and publishing plan.

Edit the presets in `pack/config/`, the handbook in `pack/patchouli_books/` and `pack/resourcepack/assets/patchouli/`, and the player documentation in `docs/`. Handbook milestones are advancements in `pack/datapack/data/countershaft/advancement/milestones/`; the build rejects broken links, missing categories, missing milestones, and milestone rewards. Build output belongs in `dist/`; do not edit it. `pack/datapack/` holds adapted upstream compatibility data. `pack/compatibility-patches.json` records the patches to recheck when their mods change.

To change mods, test a separate Prism instance first. Then resolve its enabled JARs into a new lock:

```sh
./countershaft lock --mods "/path/to/test-instance/minecraft/mods"
```

The resolver matches file hashes against Modrinth, records the exact official files and licenses, and checks required dependencies before replacing `mods.lock.json`. It refuses unresolved mods and incompatible game/loader metadata. Disabled JARs are excluded. It never updates or installs the source instance.

Recheck compatibility data whenever Create Deco, Copycats+, Create: Connected, Steam 'n' Rails, or their optional integrations change. Remove obsolete patches instead of carrying stale overrides forward.

## Regenerate the realism data

Edit `pack/realism.toml`, not `pack/generated/`. The generator needs a dump of the loaded game data, taken from a dedicated server with every locked mod and a KubeJS dump script. Take the dump **without** `pack/generated/`, Almost Unified, and the Item Obliterator config: each hides recipes the generator must see. Then run:

```sh
./countershaft realism --dump baseline-dump.json --mods /path/to/locked/mods \
  --minecraft-data /path/to/server-1.21.1-extra.jar
```

The command rewrites `pack/generated/`, the Item Obliterator config, and the KubeJS spawn list, and writes a review report to `.audit/realism-report.json`. Check its orphaned items and hand-written data problems. Recipes that mods generate at runtime cannot be overridden by file; the report lists them. Rerun the generator after any mod change, then boot a server with the built pack and confirm no loaded recipe or tag still names a removed item.

## Verify a release

```sh
python3 -m unittest discover -s tests -v
./countershaft build
./countershaft check
./countershaft install --instance "Countershaft QA"
```

Close Prism and Minecraft before installing. Open the QA instance, create a fresh world, check Ponder and recipes, build a small powered machine, and wait for DH terrain. Save, restart, and confirm the handbook was delivered once and its milestones appear. Inspect `logs/latest.log` and `logs/debug.log` for new failures. Keep evidence in `verification/`, which is ignored by Git. Delete only the disposable QA instance after testing.

The local installer replaces the entire mod list and the pack's named data/resource directories. Additional JARs are backed up and removed from the active mod list. Saves and other personal folders remain.

The installation marker records hashes of the shipped config files and the original game-option defaults. On later installs, unchanged presets keep the current local settings, including mod-generated files. A changed preset replaces that file, and a removed preset file is removed from active config. A newly introduced preset applies once. Changed game-option defaults also apply once. The Countershaft resource pack stays enabled, and DH's generated local identity is retained. Use `--reset-config` to restore all mod settings and listed game options to the source preset. The transaction backs up every replaced directory before either operation.

Prism's component caches are retained when their game and loader versions match. The installer prefers the stable entry path for a bundled Java runtime. If Prism removes that runtime, rerun the installer or let Prism select Java 21 in the instance settings.

Installations are staged on the Prism filesystem. Each changed path has a backup and a write-ahead journal. Normal failures roll back immediately. After an interrupted process, the next install restores the pending transaction before trying again. Do not open Prism while installation is running. Backups are retained until you remove them.

## Future GitHub workflows

`build.yml` tests on Linux and macOS, builds the pack, and retains a downloadable artifact. It runs on pushes, pull requests, or manual requests. No account secrets are needed.

`release.yml` runs manually. Its default destination is **artifact-only**. Other choices are a draft GitHub release or an unlisted version on an existing Modrinth project. A tag or push never publishes anything.

Before enabling a destination:

1. Resolve distribution permissions for adapted third-party data, especially the reserved Copycats+ data. Preserve applicable source and license obligations. Hosting the repository or uploading CI artifacts also distributes that data; keep both private until this is settled.
2. Host the repository yourself. Configure a protected GitHub environment named `publishing`, preferably with a required reviewer.
3. Set the repository variable `COUNTERSHAFT_ENABLE_PUBLISHING` to `true` and set `publishing.enabled = true` in `pack.toml`.
4. For Modrinth, enter its project ID in `pack.toml` and add an environment secret named `MODRINTH_TOKEN` with version-creation permission. No secret is needed for GitHub's built-in token.
5. Run the release workflow manually, choose a destination, and enter the exact current `slug-version` as confirmation.

Preview release metadata locally without sending a request:

```sh
python3 tools/publish.py --target modrinth
```

The default is a dry run. The script also checks the source publication switch and exact version confirmation before accepting `--publish`. Publication has not been tested against a hosted project; no remote, credential, or hosted project is created by local setup.

CurseForge needs a separate export format and project mapping. The Modrinth-format archive is not claimed to be a CurseForge distribution.
