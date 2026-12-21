# Countershaft

![Countershaft](assets/brand/lockup.png)

Countershaft is a Create pack for Minecraft 1.21.1 about building up an industry. You start with a water wheel and a few shafts, and work toward steel mills, railways, aircraft and a nuclear reactor. Villages buy the goods your factories make, crops follow the seasons, forests grow and spread, and the wilderness is full of animals, from deer and bears to alligators.

It all happens in one large Overworld with no magic, so the way forward is to build better machines and make better metals. The [player guide](docs/PLAYER-GUIDE.md) covers how to get started, and the handbook you get in game covers it in more detail, with a roadmap of milestones.

## Install

Download the `.mrpack` from the latest release on GitHub or Modrinth and import it in [Prism Launcher](https://prismlauncher.org/) (**Add Instance**, then **Import**), the Modrinth App, or any launcher that reads Modrinth packs. The launcher downloads the mods from Modrinth.

The pack needs Java 21 and at least 6 GB of memory for the game. In Prism, set this under **Edit**, **Settings**, **Java**.

New versions can change world generation, so back up your worlds before you update.

## Build from source

You need Python 3.11 or newer. On macOS or Linux, with Prism closed:

```sh
./countershaft install
```

This builds the pack, downloads its mods, and creates or updates a **Countershaft** instance in Prism. Your worlds, controls and changed settings are kept. To only build the `.mrpack`, run `./countershaft build`. On Windows, run `countershaft.cmd build` and import the file from `dist/`.

See [development](docs/DEVELOPMENT.md) to work on the pack, and [releasing](docs/RELEASING.md) to publish a version.

## Docs

- [Player guide](docs/PLAYER-GUIDE.md)
- [Pack notes](docs/PACK-NOTES.md): what the pack changes and why
- [Development](docs/DEVELOPMENT.md)
- [Releasing](docs/RELEASING.md)
- [Contributing](CONTRIBUTING.md)
- [Brand](docs/BRAND.md)
- [Third-party data](docs/THIRD-PARTY.md)
- [Changelog](CHANGELOG.md)

## How it's made

Countershaft is made by people. The mod selection, progression, recipes, world design and handbook are our own work. We used AI tools to help write parts of the build and release tooling, and to help track down and resolve conflicts between mods.

## License

See [LICENSE](LICENSE). Mods keep their own licenses, which the pack lists in `MODS.md`. The pack doesn't include any mod files.
