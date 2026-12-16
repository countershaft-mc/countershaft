# Working in this repository

- Read `pack.toml` for pack identity and game versions. Keep version metadata there.
- Edit source in `pack/`, `assets/`, `docs/`, and `tools/`; never edit generated `dist/` files.
- Run `python3 -m unittest discover -s tests -v`, `./countershaft build`, and `./countershaft check` before committing.
- Keep official mod downloads pinned in `mods.lock.json`. Never commit mod JARs, worlds, credentials, logs, caches, or machine-specific Java paths.
- Preserve the tested DH, C2ME, and NeoForge workarounds unless an actual game run supports changing them.
- Prefer small standard-library tools. Test installer behavior against temporary launcher folders before touching the real launcher.
- Use conventional commits. This repository is local and private; do not add a remote, push, or publish without explicit user instructions.
