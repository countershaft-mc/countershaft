# Maintaining Countershaft

## Change the pack

Keep the pack name and version numbers in `pack.toml`. The build uses it for the archive name, the manifest, pack descriptions, launcher details and publishing.

Settings live in `pack/config/` and player docs in `docs/`. The handbook's `book.json` is in `pack/patchouli_books/`, and its pages are in `pack/resourcepack/assets/patchouli/`. Milestones are advancements in `pack/datapack/data/countershaft/advancement/milestones/`. The build fails on broken handbook links, missing categories or milestones, and milestones with rewards.

The build writes to `dist/`, so don't edit anything there. `pack/datapack/` holds hand-written data and fixes for other mods. `pack/compatibility-patches.json` lists the fixes to recheck when those mods update.

To change mods, test a separate Prism instance first. Then resolve its enabled JARs into a new lock:

```sh
./countershaft lock --mods "/path/to/test-instance/minecraft/mods"
```

The resolver looks up each file's hash on Modrinth, records the official download and license, and checks dependencies before it replaces `mods.lock.json`. It stops if a mod isn't on Modrinth or doesn't support this game and loader version. It skips disabled JARs and never changes the test instance.

Recheck the compatibility data when Create Deco, Copycats+, Create: Connected or Steam 'n' Rails update. Delete fixes that are no longer needed.

## Regenerate the realism data

Edit `pack/realism.toml`, not `pack/generated/`. The generator reads a dump of a running server's data:

1. Set up a NeoForge dedicated server with the locked mods and the built pack's `overrides/` folder.
2. Delete the files from `pack/generated/`, the Almost Unified JAR and `config/item_obliterator.json5` from that server. Each of them hides recipes the generator needs to see.
3. Copy `tools/realism-dump.js` into the server's `kubejs/server_scripts/`, start the server once, and stop it. The dump is `kubejs/dump.json`.
4. Run the generator:

```sh
./countershaft realism --dump kubejs/dump.json --mods /path/to/locked/mods \
  --minecraft-data /path/to/server-1.21.1-extra.jar
```

The generator rewrites `pack/generated/`, the Item Obliterator config and the KubeJS spawn list. It also writes `.audit/realism-report.json`. Look at the orphaned items and hand-written data problems in that report. Some mods create recipes while the game loads, and those can't be overridden by a file. The report lists them.

Run the generator again after any mod change. Then start a server with the full built pack and check that no loaded recipe or tag still uses a removed item.

## Verify a release

```sh
python3 -m unittest discover -s tests -v
./countershaft build
./countershaft check
./countershaft install --instance "Countershaft QA"
```

Close Prism and Minecraft before installing. In the QA instance, create a new world, check Ponder and some recipes, build a small powered machine, and wait for Distant Horizons to load terrain. Save and restart, then check that you got one handbook and that the milestones show up. Look through `logs/latest.log` and `logs/debug.log` for new errors. Keep screenshots and notes in `verification/`, which Git ignores. When you're done, delete the QA instance and nothing else.

The installer replaces the whole mod list and the pack's own data and resource folders. It backs up any extra JARs and takes them out of the mods folder. Saves and other personal folders aren't touched.

Each install records hashes of the config files it shipped and of the default game options. On the next install, a config file whose preset hasn't changed keeps the player's version. A changed preset replaces the file, and a preset deleted from the pack is deleted from the instance. New presets and changed game-option defaults apply once. The Countershaft resource pack is always enabled and loads after the mods' resources. Distant Horizons keeps its local ID. `--reset-config` puts every mod setting and listed game option back to the preset. Either way, the installer backs up each folder it replaces first.

Prism's cached game and loader files are kept when their versions match. The installer points the instance at Prism's bundled Java 21 when it exists. If Prism removes that Java, run the installer again or pick Java 21 in the instance settings.

The installer stages files on the same disk as Prism and keeps a backup and a journal entry for each change. If something fails, it rolls back right away. If the process is killed partway through, the next install finishes the rollback before it starts again. Don't open Prism during an install. Backups stay until you delete them.

## GitHub workflows

`build.yml` runs the tests on Linux and macOS, builds the pack, and saves it as a downloadable artifact. It runs on pushes, pull requests and manual runs, and needs no secrets.

`release.yml` only runs manually. By default it just builds an artifact. It can also make a draft GitHub release or an unlisted version on an existing Modrinth project. Tags and pushes never publish anything.

Before turning on publishing:

1. Get permission to redistribute the third-party data, especially the Copycats+ data, which is all rights reserved, and meet each license's terms. Hosting the repository or uploading CI artifacts also counts as distributing it, so keep both private until this is sorted out.
2. Host the repository yourself and create a protected GitHub environment named `publishing`, ideally with a required reviewer.
3. Set the repository variable `COUNTERSHAFT_ENABLE_PUBLISHING` to `true` and set `publishing.enabled = true` in `pack.toml`.
4. For Modrinth, put the project ID in `pack.toml` and add an environment secret named `MODRINTH_TOKEN` that can create versions. GitHub releases use the built-in token.
5. Run the release workflow, choose where to publish, and type the current `slug-version` to confirm.

To preview the release details without sending anything:

```sh
python3 tools/publish.py --target modrinth
```

This is a dry run by default. With `--publish`, the script still requires the publishing switch in `pack.toml` and the exact version confirmation. Publishing hasn't been tested against a real project yet.

CurseForge needs its own export format and project setup. The Modrinth archive won't work there.
