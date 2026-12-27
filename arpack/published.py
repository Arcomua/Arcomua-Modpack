"""List workflow releases and resolve the numbers shown to this maintainer."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .core import (
    Product,
    RepositoryConfig,
    WorkflowError,
    artifact_filename,
    release_tag,
    run_git,
    version_number,
    write_json,
)

RELEASES = "repos/{owner}/{repo}/releases"
FIELDS = "{id, tag_name, draft, prerelease, published_at, assets: [.assets[].name]} | @json"
TAG = re.compile(r"(cloth|anvil)-([A-Za-z0-9][A-Za-z0-9._-]*?)-([0-9]{6})(?:-(.+))?")


@dataclass(frozen=True)
class PublishedRelease:
    github_id: int
    product: Product
    minecraft: str
    date: str
    release_id: str
    published: datetime
    prerelease: bool

    @property
    def tag(self) -> str:
        return release_tag(self.product.branch_line, self.minecraft, self.date, self.release_id)

    @property
    def version(self) -> str:
        return version_number(self.product, self.minecraft, self.date, self.release_id)


def _github(repo: Path, *args: str) -> list[dict]:
    try:
        result = subprocess.run(
            ["gh", "api", *args], cwd=repo, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
    except FileNotFoundError as exc:
        raise WorkflowError("Install GitHub CLI (gh) and run `gh auth login` first.") from exc
    if result.returncode:
        raise WorkflowError(f"Cannot read GitHub Releases: {result.stderr.strip()}")
    items = [json.loads(line) for line in result.stdout.splitlines() if line]
    for item in items:
        if (
            not isinstance(item, dict)
            or type(item.get("id")) is not int
            or not isinstance(item.get("tag_name"), str)
            or not isinstance(item.get("draft"), bool)
            or not isinstance(item.get("prerelease"), bool)
            or not isinstance(item.get("assets"), list)
            or "published_at" not in item
        ):
            raise WorkflowError("Unexpected GitHub Release data. Check your GitHub CLI version.")
    return items


def _parse(item: dict, config: RepositoryConfig) -> PublishedRelease | None:
    if item["draft"] or not item["published_at"]:
        return None
    match = TAG.fullmatch(item["tag_name"])
    if not match:
        return None
    line, minecraft, date, release_id = match.groups(default="")
    product = next((p for p in config.products.values() if p.branch_line == line), None)
    if product is None:
        return None
    try:
        tag = release_tag(line, minecraft, date, release_id)
    except WorkflowError:
        return None
    # A similarly named tag alone does not identify a pack published by this workflow.
    artifact = artifact_filename(product, minecraft, date, release_id)
    if tag != item["tag_name"] or artifact not in item["assets"]:
        return None
    return PublishedRelease(
        item["id"], product, minecraft, date, release_id,
        datetime.fromisoformat(item["published_at"]), item["prerelease"],
    )


def _index_path(repo: Path) -> Path:
    git_dir = run_git(repo, "rev-parse", "--absolute-git-dir").stdout.strip()
    return Path(git_dir) / "arpack-list.json"


def list_published(
    repo: Path, config: RepositoryConfig, *, line: str | None, minecraft: str | None,
) -> None:
    items = _github(repo, f"{RELEASES}?per_page=100", "--paginate", "--jq", f".[] | {FIELDS}")
    releases = [r for item in items if (r := _parse(item, config)) is not None]
    releases.sort(key=lambda r: (r.published, r.github_id), reverse=True)
    visible = {
        number: r for number, r in enumerate(releases, 1)
        if (not line or line == r.product.branch_line) and (not minecraft or minecraft == r.minecraft)
    }

    # Keep the exact displayed identities, even if a newer release appears before yank.
    # Each worktree has its own index. Never put it in the version branch or the pack.
    path = _index_path(repo)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        write_json(pending, {n: [r.github_id, r.tag] for n, r in visible.items()})
        pending.replace(path)

    if not visible:
        print("No published workflow versions match this selection.")
        return
    tz = timezone(timedelta(hours=config.release_timezone_offset_hours))
    rows = [("#", "Product", "Modrinth version", "GitHub", f"Published ({tz})")]
    for n, r in visible.items():
        rows.append((
            str(n), r.product.display_name, r.version, "Pre-release" if r.prerelease else "Release",
            r.published.astimezone(tz).strftime("%Y-%m-%d %H:%M"),
        ))
    widths = [max(map(len, column)) for column in zip(*rows)]
    for row in rows:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip())
    print("\nPreview: arpack yank <number> --dry-run    Withdraw: arpack yank <number>")


def select_published(repo: Path, config: RepositoryConfig, number: int) -> PublishedRelease:
    if number < 1:
        raise WorkflowError("Choose a positive number from `arpack list` (starting at 1).")
    try:
        index = json.loads(_index_path(repo).read_text(encoding="utf-8"))
        github_id, tag = index[str(number)]
        if type(github_id) is not int or github_id <= 0 or not isinstance(tag, str):
            raise ValueError
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        raise WorkflowError(
            f"#{number} is not in the last list here. Run `arpack list` and choose a shown number."
        ) from exc

    try:
        items = _github(repo, f"{RELEASES}/{github_id}", "--jq", FIELDS)
    except WorkflowError as exc:
        raise WorkflowError(f"Cannot verify #{number} ({tag}). Refresh with `arpack list`. {exc}") from exc
    selected = _parse(items[0], config) if len(items) == 1 else None
    if not selected or selected.github_id != github_id or selected.tag != tag:
        raise WorkflowError(f"#{number} ({tag}) changed or was withdrawn. Run `arpack list` again.")
    return selected
