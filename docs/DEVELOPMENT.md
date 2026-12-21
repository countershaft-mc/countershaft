# Development

You need Python 3.11 or newer. Building and testing the pack use only the standard library. Running the dev server or regenerating the realism data also needs Java 21, either on your `PATH`, in `JAVA_HOME`, or passed with `--java`.

Run commands through `./countershaft` on macOS and Linux, or `countershaft.cmd` on Windows. If you use [uv](https://docs.astral.sh/uv/), `uv run countershaft` works too, and `uv run ruff check` runs the linter at the version CI uses.

## Set up a checkout

Commits in this repository are made under the project's name, not a personal one. After cloning, run:

```sh
git config user.name "Countershaft"
git config user.email "dev@countershaft.invalid"
git config core.hooksPath .githooks
```

The hooks in `.githooks/` enforce this. `commit-msg` refuses commits under any other name or email and removes `Co-Authored-By`, `Signed-off-by` and similar credit lines. `pre-push` refuses to push a commit that slipped past it. `.claude/settings.json` turns off Claude Code's commit and pull request attribution.

Merging a pull request on github.com writes a commit under your GitHub account. Merge locally and push instead, or use **Rebase and merge**, which keeps the original commits.

## Layout

| Path | What it holds |
| --- | --- |
| `pack.toml` | Pack name, version, game and loader versions, memory, Modrinth project, expected server log errors |
| `mods.lock.json` | Every mod, pinned to its Modrinth file and hashes. Written by `countershaft lock` |
| `pack/config/` | Mod settings, copied into the instance's `config/` |
| `pack/kubejs/` | KubeJS scripts and the spawn guard's entity list |
| `pack/datapack/` | Hand-written data: milestones, the handbook's recipe and welcome gift, ore outcrops, fixes for other mods |
| `pack/generated/` | Written by `countershaft realism`: `data/` joins the data pack, and `trees/` is a Dynamic Trees tree pack for the game folder. Don't edit it by hand |
| `pack/resourcepack/` | Textures, models, names and the handbook. See [edit the handbook](#edit-the-handbook) |
| `pack/realism.toml` | What the realism generator removes and replaces |
| `pack/options.txt` | Default game options |
| `assets/brand/` | Logo, icons, title screen and their sources |
| `assets/modrinth/` | The Modrinth page: description, gallery banner and listing settings |
| `docs/` | Player guide, pack notes, and these docs. The player guide ships in the pack |
| `licenses/` | Licenses for third-party data in `pack/` |
| `src/countershaft/` | The command-line tools |
| `tests/` | Unit tests for the tools |

Everything a build or test writes goes to `dist/` or `.cache/`, and Git ignores both.

## Commands

| Command | What it does |
| --- | --- |
| `countershaft build` | Builds `dist/countershaft-<version>.mrpack` and its `.sha512`. Local builds get a dev version, like `0.2.0+dev.1a2b3c4` |
| `countershaft check` | Rebuilds the payload in memory and compares it with the newest archive in `dist/` |
| `countershaft install` | Builds and installs into a Prism Launcher instance (macOS and Linux) |
| `countershaft server` | Starts the pack on a NeoForge dedicated server, runs commands, stops, and reports log errors |
| `countershaft realism` | Dumps the mods' data from a server and regenerates `pack/generated/`. `--check` checks the finished pack instead |
| `countershaft lock --mods DIR` | Pins the JARs in a mods folder to their Modrinth downloads |
| `countershaft release ...` | Prepares a version, prints release notes, or uploads to Modrinth. See [releasing](RELEASING.md) |
| `countershaft version [--dev]` | Prints the pack version, or the version a build would get |
| `countershaft brand [--panorama]` | Redraws the brand images. See [brand](BRAND.md) |

Add `--json` before the command for machine-readable output. Each command has `--help`.

## Tests

```sh
python3 -m unittest
```

The tests build small fixture packs in temporary folders, so they take about a second and never touch the network, Java or your launcher. One test builds the real pack in memory to check the handbook and options.

Before a commit, run the tests, `countershaft build`, `countershaft check`, `uv run ruff check` and `uv run ruff format --check`.

## Try the pack in game

Close Prism and Minecraft, then run:

```sh
./countershaft install --instance "Countershaft dev"
```

This builds the pack, downloads its mods into `.cache/mods/`, and creates or updates that instance. Use a separate instance name for testing so your own world stays on a released version. `--prism-dir` picks a Prism data folder outside the usual place, and `--reset-config` puts every setting back to the pack's preset.

On Windows, build the pack and import the `.mrpack` in Prism instead.

### What the installer keeps

The installer replaces the mod list and the pack's own data, resources and handbook. Extra JARs are moved to a backup. Saves, screenshots, other resource packs and controls stay as they are.

Each install records hashes of the config files and game options it shipped. On the next install, a config file whose preset hasn't changed keeps the player's edits. A changed preset replaces the file, and a preset removed from the pack is removed from the instance. The Countershaft resource pack is always enabled and loads after the mods' resources. Distant Horizons keeps its local ID.

Every replaced folder goes to Prism's `backups/countershaft/` first. The installer stages files on the same disk as Prism and journals each change. If it fails, it rolls back at once. If it's killed partway, the next run finishes the rollback before it starts.

## Dev server

```sh
./countershaft server --fresh --command "locate structure minecraft:village_plains"
```

The first run downloads the NeoForge installer, checks it against its published SHA-256, and installs the server into `.cache/server/`. Each run copies in the server-side mods and the current pack source, starts the server, runs the commands once it's ready, and stops it. `--fresh` makes a new world. `--console` leaves the server running with its console attached.

The command fails if the server doesn't start, crashes, or logs an error. Errors that are expected go in `[server].known_errors` in `pack.toml`, each with a comment saying why. The server's log is in `.cache/server/logs/`.

The dedicated server checks data, recipes and world generation. It can't check rendering, resource packs, the handbook's look or client mods, so look at those in game.

## Edit the handbook

The handbook is a [GuideME](https://guideme.appliedenergistics.org/) guide with the ID `countershaft:handbook`. `pack/resourcepack/assets/countershaft/guideme_guides/handbook.json` defines it, and its pages are the Markdown files in `pack/resourcepack/assets/countershaft/guides/countershaft/handbook/`. Each page starts with front matter that gives its sidebar title, its parent page and position, and the items whose tooltip hotkey opens it. GuideME's [authoring docs](https://guideme.appliedenergistics.org/authoring/) list the tags a page can use, such as `<ItemLink>`, `<Recipe>` and `<KeyBind>`.

Write what's different in this pack and what to build next. Leave recipes to JEI and how a Create machine works to Ponder. Check a fact against the pack's data or the mod's JAR before you write it.

To see edits as you save them, add this Java argument to a test instance in Prism, with the path to your checkout:

```text
-Dguideme.countershaft.handbook.sources=/path/to/countershaft/pack/resourcepack/assets/countershaft/guides/countershaft/handbook
```

Add `-Dguideme.showOnStartup=countershaft:handbook` to open the handbook when the game starts. Keep both arguments out of the repository.

The build rejects a page without front matter, a sidebar title or a heading, a link or parent to a missing page, an unknown tag, two pages that claim the same item, and a milestone missing from `roadmap.md`. `countershaft realism` also reports item IDs and recipe IDs in the pages that don't exist or were removed.

## Change the mods

Test the new mod list in a separate Prism instance first. Then lock it:

```sh
./countershaft lock --mods "/path/to/test-instance/minecraft/mods"
```

The lock command looks up each JAR's hash on Modrinth and records the download, license, sides and dependencies. It stops if a mod isn't on Modrinth, doesn't support this game and loader version, or needs a mod that's missing. It skips disabled JARs and never changes the folder.

After changing mods, run `countershaft realism` so the generated data covers them, and recheck the fixes in `pack/datapack/` that are listed in [third-party data](THIRD-PARTY.md).

## Regenerate the realism data

Edit `pack/realism.toml`, then run:

```sh
./countershaft realism
```

This starts a server without the generated data, Almost Unified or Item Obliterator's list, since each of those hides data the generator has to see. A KubeJS script dumps the loaded recipes, tags, registries and world generation, and the generator rewrites `pack/generated/`, `pack/config/item_obliterator.json5` and `pack/kubejs/config/countershaft-realism.json`. It takes a minute or two. `--dump FILE` reuses an earlier dump instead of starting a server.

The generator also cleans up world generation. It swaps removed blocks in world features, surface rules and structure processors for the replacements in `[worldgen.replace_blocks]`, and does the same in every structure template a kept structure can place. Templates also lose removed mobs, and removed items in chests, item frames and villager trades. Templates only used by removed structures are left alone. Dynamic Trees families, species and leaves that a world can still grow get the same swaps in `pack/generated/trees/`, which Dynamic Trees loads after the mods' own tree packs.

The report in `.cache/realism/report.json` lists items that lost every recipe, removed blocks that have no replacement yet, and data the generator couldn't fix. Some mods add recipes in code while the game loads, and a data file can't override those. Check the report and the diff before you commit.

To check the finished pack, run:

```sh
./countershaft realism --check
```

This starts the full pack and fails if the loaded world generation or a tree that can still grow uses a removed block, if a removed structure still generates or a kept one spawns a removed mob, or if the server logs an error. CI runs it on every push to `main`.

## Checks before a release

Install the build into a test instance and:

1. Create a new world and wait for Distant Horizons to load terrain.
2. Check Ponder, a few recipes in JEI, and the coal burner's model and name.
3. Build a small powered machine, and cut down a tree with a mechanical saw.
4. Save, quit, and reopen the world. You should have one handbook, and the milestones should show progress.
5. Open the handbook. Check that every page in the sidebar opens without errors, search finds a word, and holding the guide key over andesite alloy opens its page.
6. Look through `logs/latest.log` for new errors.

Then delete the test instance.
