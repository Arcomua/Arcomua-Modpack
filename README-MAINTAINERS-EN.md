# Arcomua Modpack Maintainer Workflow


> Changelog behavior: if the current Minecraft/loader line has no previous workflow release tag, the automatic part is `Initial version`. When `--notes-file` or `--note` is supplied, the maintainer notes are still appended after `Initial version`.

## 1. Install `arpack`

Requirements: Git, Python 3.11+, and a launcher or management tool that can export a Modrinth `.mrpack`.

From the repository root:

```bash
python -m pip install --upgrade .
arpack --help
```

Install GitHub CLI and sign in to use `arpack list`, `arpack yank`, or `arpack restore`.

```bash
gh auth login
```

## 2. Build and export the pack

Update mods and configuration in your external tool, test the game, and export a Modrinth-format `.mrpack`.

Optional manual notes can be stored outside the repository in `notes.md`:

```markdown
- Fixed the default graphics preset.
- Improved resource-pack compatibility.
```

## 3. Import the release source

Normal release:

```bash
arpack import "/path/to/exported.mrpack" \
  --channel release \
  --notes-file "/path/to/notes.md"
```

For multiple releases on the same date:

```bash
arpack import "/path/to/exported.mrpack" \
  --channel beta \
  --release-id fix1 \
  --notes-file "/path/to/notes.md"
```

Available channels:

```text
release
beta
alpha
```

`arpack` automatically detects the loader and Minecraft version, switches to the compact version branch, generates the version number, imports the pack source, detects remote and embedded-JAR mod changes, normalizes `options.txt`, generates the changelog, and performs a reproducible local build check.

## 4. Inspect and clean-test

Run again when needed:

```bash
arpack check
```

Inspect:

```text
dist/*.mrpack
dist/*.mrpack.sha256
dist/CHANGELOG.md
dist/release-metadata.json
```

Import `dist/*.mrpack` into a new instance and verify download, startup, configuration, and world creation.

## 5. Commit and publish

```bash
git add -A
git commit -m "Release Arcomua Cloth 26.2"
git push -u origin cloth/26.2
```

Or let the import command commit and push:

```bash
arpack import pack.mrpack \
  --channel release \
  --notes-file notes.md \
  --commit \
  --push
```

The version-branch push triggers GitHub Actions, which builds the `.mrpack`, publishes it to Modrinth, and creates the GitHub Release.

## 6. List and withdraw published versions

Run `arpack list` on any branch. The first column (`#`) numbers releases from newest to oldest by publication time. The list includes releases and pre-releases with a matching `.mrpack` asset. It excludes drafts and older versions published only on Modrinth.

For example, if the version you want is number 5, preview it and then request the withdrawal.

```bash
arpack list
arpack yank 5 --dry-run
arpack yank 5
```

Check the product, Modrinth version number, and GitHub tag. Type `YANK` to confirm or press Enter to cancel. To record a reason, use `arpack yank 5 --reason "Crash on startup"`. Check Actions for completion. The workflow archives the version on Modrinth and changes the GitHub Release to a draft.

Use `arpack list --line cloth --minecraft 26.2` to narrow the list while keeping the original numbers. Each `list` refreshes the selection in this Git worktree. Only numbers shown in that latest list are valid. Git stores the selection locally outside the tracked files. A new publication between commands cannot shift your selection. If the target changes or is withdrawn, run `arpack list` again.

## 7. Manage versions by branch or date

Yank the version recorded by the current branch:

```bash
arpack yank --reason "Crash on startup"
```

Restore the current branch's version or specify the line, Minecraft version and date. For both `yank` and `restore`, setting `--date` clears the branch's default suffix. Include `--release-id` if the target has a suffix.

```bash
arpack restore
arpack restore --line cloth --minecraft 26.3 --date 261219 --release-id fix1
```

The same operation is available from:

```text
Actions → Manage published version → Run workflow
```
