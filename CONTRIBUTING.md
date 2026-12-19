# Contributing

Bug reports and ideas are welcome. Please open an issue before starting on a large change, so we can agree on it first.

## Reporting a bug

Include the pack version (from the launcher or the `.mrpack` file name), your launcher, your operating system, and what happened. Attach `logs/latest.log`, and the crash report if there is one. Upload long logs to [mclo.gs](https://mclo.gs/) and link them.

## Making a change

See [development](docs/DEVELOPMENT.md) for how the repository is laid out and how to build, test and run the pack.

- Keep pull requests to one change.
- Run `python3 -m unittest`, `./countershaft build`, `./countershaft check`, `uv run ruff check` and `uv run ruff format --check` before you push.
- Use [conventional commits](https://www.conventionalcommits.org/), like `fix: keep coal burner fuel in sync`.
- Add a line for players to `## [Unreleased]` in `CHANGELOG.md`.
- Never commit mod JARs, worlds, logs, credentials, or paths from your own computer.
- Change mods through `countershaft lock`, and regenerate `pack/generated/` with `countershaft realism` instead of editing it.
- The Distant Horizons, C2ME and NeoForge loading settings in `pack/config/` work around crashes we've seen. Only change them with a game run that shows the change works.
