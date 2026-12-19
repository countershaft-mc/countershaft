# Working in this repository

- `pack.toml` holds the pack's name, version, game versions and release settings. Keep version metadata there.
- Edit `pack/`, `assets/`, `docs/`, `src/` and `tests/`. Never edit `dist/` or `.cache/`, and regenerate `pack/generated/` with `./countershaft realism` instead of editing it.
- See `docs/DEVELOPMENT.md` for the layout and commands, and `docs/RELEASING.md` for versions and releases.
- Before committing, run `python3 -m unittest`, `./countershaft build`, `./countershaft check`, `uv run ruff check` and `uv run ruff format --check`.
- Keep mod downloads pinned in `mods.lock.json`. Never commit mod JARs, worlds, credentials, logs, caches, or paths from a particular machine. Pass a local Java with `--java` instead of writing it into a file.
- Keep the tested Distant Horizons, C2ME and NeoForge workarounds unless a game run shows a change works.
- Use `./countershaft server` to check data and world generation changes on a dedicated server. Test installer changes against temporary launcher folders before the real launcher.
- Use the standard library in the tools. Development-only tools go in a `pyproject.toml` dependency group.
- Use conventional commits, and add a player-facing line to `CHANGELOG.md` under `## [Unreleased]`.
- Commit as `Countershaft <dev@countershaft.invalid>` only. Never add `Co-Authored-By`, `Signed-off-by` or "Generated with" lines, or any other author or AI credit, to commits, pull requests, releases or files. Never write a contributor's name or email into the repository.
- Don't add a remote, push, tag, or publish without explicit instructions from the user.
