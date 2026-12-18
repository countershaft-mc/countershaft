# Countershaft

![Countershaft](assets/brand/lockup.png)

**Make it run.** A focused Create automation pack for Minecraft 1.21.1 and NeoForge. Turn a useful machine into a workshop, then connect workshops with belts, storage, trains, and optional computer control.

The world gives you room to build: grounded terrain, wildlife, improved structures, and distant views. There is no compulsory quest order or added progression gate. The [player guide](docs/PLAYER-GUIDE.md) suggests a few good starting projects.

## Build and install locally

Requires Python 3.11 or newer and an existing [Prism Launcher](https://prismlauncher.org/) installation. The local installer supports macOS and Linux. Java 21 runs the game; Prism can manage Java for you.

Close Minecraft and Prism, then run these commands from this repository:

```sh
./countershaft install
```

This builds the pack, verifies or downloads its exact mods, and creates or updates **Countershaft** in Prism. Open Prism and launch that instance. The installer sets a 6 GiB memory limit and uses a bundled Java 21 runtime when available.

The installer applies the exact mod list and Countershaft resources. It keeps your mod preferences and game options when the corresponding pack preset has not changed. A changed preset replaces that configuration file; replaced files go to Prism's `backups/countershaft/` folder. Saves, screenshots, maps, other resource packs, and personal controls remain in place. Pack versions can change world generation and mod content; world compatibility is not a release requirement.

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

The archive includes the preset, handbook, realism and compatibility data, and branding. It references official mod downloads rather than embedding JARs. Worlds, accounts, logs, caches, and local Java paths are excluded.

## Work on the pack

```sh
python3 -m unittest discover -s tests -v
```

`pack.toml` defines the pack identity, game versions, and release settings. `mods.lock.json` pins each mod. `pack/` contains the game configuration and data. See [maintenance](docs/MAINTAINING.md), [pack notes](docs/PACK-NOTES.md), and the [brand sources](docs/BRAND.md).

The [verification record](docs/verification.json) records the tested source commit, archive checksum, installation checks, and live fresh-world/restart results. Detailed game logs and screenshots stay local in the ignored `verification/` folder.

GitHub Actions can test and build the archive after the repository is hosted. The release workflow defaults to an artifact build. Publication requires explicit configuration and a manual run; it is disabled in this repository. Nothing needs to be published to use the local installer.
