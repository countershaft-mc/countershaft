# Releasing

## Versions

Countershaft uses [semantic versioning](https://semver.org/). `version` in `pack.toml` is the version being worked on or last released.

- Raise the major version when existing worlds can't be upgraded, for example after big world generation changes.
- Raise the minor version for new mods, content or progression changes.
- Raise the patch version for fixes and setting changes.
- Use a pre-release label for test builds. Number them from 1 and start again for each version.

| Build | Example version | Where it goes |
| --- | --- | --- |
| Dev | `0.2.0+dev.1a2b3c4` | Local builds, and a CI artifact for each push, kept 14 days. Never uploaded |
| Alpha | `0.2.0-alpha.1` | GitHub pre-release and Modrinth **alpha**. Early and possibly broken |
| Beta | `0.2.0-beta.1` | GitHub pre-release and Modrinth **beta**. Feature complete, being tested |
| Release candidate | `0.2.0-rc.1` | GitHub pre-release and Modrinth **beta**. Becomes the release if nothing turns up |
| Release | `0.2.0` | GitHub release and Modrinth **release**, featured on the project page |

Only full releases are featured on Modrinth, so the project page never sends players to a test build.

Local and CI builds add build metadata, like `0.2.0+dev.1a2b3c4`, with `.dirty` when there are uncommitted changes. Only a clean checkout of the `v0.2.0` tag, or `build --release`, gets the plain version. Dev builds can't be uploaded to Modrinth.

A pre-release is prepared and tagged like a release. Give it its own changelog section, for example `./countershaft release prepare 0.2.0-beta.1`. Before the full release, write its `## [Unreleased]` entries as a summary of everything since the last full release, so players skipping the test builds see all of it.

## Changelog

Add a line to the `## [Unreleased]` section of `CHANGELOG.md` with each change players would notice. Write it for players, not for developers.

## Make a release

1. Make sure `main` is green in CI and run the [checks before a release](DEVELOPMENT.md#checks-before-a-release).
2. Prepare the version. This moves the unreleased changelog entries under the new version and sets `version` in `pack.toml`:

   ```sh
   ./countershaft release prepare 0.2.0
   ```

3. Commit and tag:

   ```sh
   git commit -am "chore: release 0.2.0"
   git tag -a v0.2.0 -m "Countershaft 0.2.0"
   git push origin main v0.2.0
   ```

The release workflow checks that the tag is on `main` and matches `pack.toml`, runs the tests, builds with `--release`, and then:

- creates a GitHub release with the `.mrpack`, its `.sha512`, and the changelog section as notes;
- uploads the same file to Modrinth if Modrinth is set up.

To see what would go to Modrinth without sending it:

```sh
./countershaft build --release
./countershaft release modrinth --dry-run
```

## Set up Modrinth

1. Create the modpack project on Modrinth and put its ID or slug in `[release].modrinth_project` in `pack.toml`.
2. Create a Modrinth personal access token with the "Create versions" scope.
3. In the GitHub repository, create an environment named `modrinth`. Add the token to it as a secret named `MODRINTH_TOKEN`. Add yourself as a required reviewer if you want to approve each upload.

Without the secret, releases still go to GitHub and skip Modrinth.

## Privacy

The `.mrpack` holds only the pack's files and its version. It carries no Git history, author names or emails, and the build fails if a file contains a path from someone's computer or account data. Release builds have no commit hash. GitHub releases are created by the `github-actions` bot, and Modrinth versions are credited to the Modrinth account that owns the token.

Git commits still record their author's name and email, and anyone who can read the repository can see them. To keep your email private, turn on **Keep my email addresses private** in GitHub's email settings and commit with the `noreply` address it gives you:

```sh
git config user.email "ID+USERNAME@users.noreply.github.com"
```

## Before the first public release

- Confirm the third-party data in `pack/` may be redistributed. See [third-party data](THIRD-PARTY.md). Copycats+ is all rights reserved.
- Choose a license for the pack's own files and replace `LICENSE`.
