# Countershaft

![Countershaft](assets/brand/lockup.png)

Countershaft is a Create automation pack for Minecraft 1.21.1 and NeoForge. It removes the Nether, the End, monsters and magic. Metals come from drilled deposits, tools improve as you make better alloys, and TFMG provides the only electrical grid.

The [player guide](docs/PLAYER-GUIDE.md) explains what's different and how to get started. The same information is in the handbook you get in game.

## Build and install locally

Requires Python 3.11 or newer and an existing [Prism Launcher](https://prismlauncher.org/) installation. The local installer supports macOS and Linux. Java 21 runs the game; Prism can manage Java for you.

Close Minecraft and Prism, then run these commands from this repository:

```sh
./countershaft install
```

This builds the pack, checks or downloads its exact mods, and creates or updates the **Countershaft** instance in Prism. The installer sets a 6 GiB memory limit and uses a bundled Java 21 runtime when available.

The installer sets the exact mod list and Countershaft resources. If a pack preset hasn't changed since the last install, your own settings for it stay. If it has changed, the new preset replaces your file, and the old one goes to Prism's `backups/countershaft/` folder. Saves, screenshots, maps, other resource packs and your controls are left alone. New pack versions can change world generation, so old worlds may not carry over.

To restore the complete settings preset, use `./countershaft install --reset-config`.

For a different launcher location or reusable mod downloads:

```sh
./countershaft install --prism-dir "/path/to/PrismLauncher"
./countershaft install --reuse-mods "/path/to/existing/minecraft/mods"
```

The installer detects standard and Flatpak Prism locations on Linux. If both exist, select one with `--prism-dir`.

## Build an importable pack

```sh
./countershaft build
./countershaft check
```

The build runs offline with Python's standard library. Find the `.mrpack`, SHA512 checksum, mod credits, and build report in `dist/`. Import the `.mrpack` through **Add Instance → Import** in Prism. This is also the installation method for Windows. Set the imported instance's memory limit to 6144 MiB.

The archive contains the settings, handbook, data changes and branding. It links to the official mod downloads instead of including the JARs. Worlds, accounts, logs, caches and local Java paths are left out.

## Work on the pack

```sh
python3 -m unittest discover -s tests -v
```

`pack.toml` defines the pack identity, game versions, and release settings. `mods.lock.json` pins each mod. `pack/` contains the game configuration and data. See [maintenance](docs/MAINTAINING.md), [pack notes](docs/PACK-NOTES.md), and the [brand sources](docs/BRAND.md).

The [verification record](docs/verification.json) records the tested source commit, archive checksum, installation checks, and live fresh-world/restart results. Detailed game logs and screenshots stay local in the ignored `verification/` folder.

GitHub Actions can test and build the archive after the repository is hosted. The release workflow defaults to an artifact build. Publication requires explicit configuration and a manual run; it is disabled in this repository. Nothing needs to be published to use the local installer.
