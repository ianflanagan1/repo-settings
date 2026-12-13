"""Behaviour of writing to each Target's worktrees, in real throwaway repositories."""

import shutil
from collections.abc import Callable
from enum import IntEnum
from pathlib import Path

import repo_settings
from repo_settings import (
    Assignment,
    Invalid,
    NewFile,
    Settings,
    Source,
    Target,
    Unchanged,
    Unlocatable,
    Written,
)

FILE = ".config/ianf-thing.toml"
SCHEMA = "https://example.org/schema/ianf-thing.v1.json"
RED = (Assignment((), "colour", "red"),)


class Version(IntEnum):
    V1 = 1


NEW = NewFile(Version.V1, SCHEMA)


def write(target: Target, directory: Path):
    return repo_settings.write(target, directory, FILE, NEW, RED)


def test_this_worktree_is_the_one_a_subdirectory_is_in(make_repo: Callable[[str, str], Path]):
    repo = make_repo("repo", "main")
    (repo / "app").mkdir()
    assert write(Target.THIS_WORKTREE, repo / "app") == (Written(repo / FILE, created=True),)
    assert (repo / FILE).read_text() == f'#:schema {SCHEMA}\nversion = 1\ncolour = "red"\n'


def test_a_missing_copy_is_created_wherever_its_tool_keeps_it(
    make_repo: Callable[[str, str], Path],
):
    repo = make_repo("repo", "main")
    file = "settings/team/thing.toml"
    written = repo_settings.write(Target.THIS_WORKTREE, repo, file, NEW, RED)
    assert written == (Written(repo / file, created=True),)
    assert (repo / file).read_text() == f'#:schema {SCHEMA}\nversion = 1\ncolour = "red"\n'


def test_what_is_written_reads_back(make_repo: Callable[[str, str], Path]):
    repo = make_repo("repo", "main")
    _ = write(Target.THIS_WORKTREE, repo)
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert read == Settings(Version.V1, {"colour": "red"}, str(repo / FILE), None)


def test_the_main_worktree_is_written_from_a_linked_one(
    make_repo: Callable[[str, str], Path], make_worktree: Callable[[Path, str], Path]
):
    repo = make_repo("repo", "main")
    linked = make_worktree(repo, "repo-wt1")
    assert write(Target.MAIN_WORKTREE, linked) == (Written(repo / FILE, created=True),)
    assert not (linked / FILE).exists()


def test_every_worktree_has_its_own_copy_edited_keeping_its_other_edits(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, 'version = 1\ncolour = "blue"\n')
    linked = make_worktree(repo, "repo-wt1")
    write_file(linked, FILE, 'version = 1\ncolour = "blue"\nsize = 2\n')
    assert write(Target.EVERY_WORKTREE, linked) == (
        Written(repo / FILE, created=False),
        Written(linked / FILE, created=False),
    )
    assert (repo / FILE).read_text() == 'version = 1\ncolour = "red"\n'
    assert (linked / FILE).read_text() == 'version = 1\ncolour = "red"\nsize = 2\n'


def test_a_copy_that_already_has_the_value_is_unchanged(
    make_repo: Callable[[str, str], Path], write_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    write_file(repo, FILE, 'version = 1\ncolour   =  "red"\n')
    assert write(Target.THIS_WORKTREE, repo) == (Unchanged(repo / FILE),)
    assert (repo / FILE).read_text() == 'version = 1\ncolour   =  "red"\n'


def test_an_invalid_copy_is_left_as_it_is_and_the_others_still_written(
    make_repo: Callable[[str, str], Path],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    write_file(repo, FILE, "version = 9\n")
    linked = make_worktree(repo, "repo-wt1")
    written = write(Target.EVERY_WORKTREE, repo)
    assert isinstance(written[0], Invalid)
    assert written[1] == Written(linked / FILE, created=True)
    assert (repo / FILE).read_text() == "version = 9\n"


def test_a_worktree_whose_directory_is_gone_is_skipped(
    make_repo: Callable[[str, str], Path], make_worktree: Callable[[Path, str], Path]
):
    repo = make_repo("repo", "main")
    shutil.rmtree(make_worktree(repo, "repo-wt1"))
    assert write(Target.EVERY_WORKTREE, repo) == (Written(repo / FILE, created=True),)


def test_outside_a_repository_nothing_is_written(tmp_path: Path):
    for target in Target:
        assert write(target, tmp_path) == (
            Unlocatable(f"{tmp_path} isn't in a worktree of a git repository.", ()),
        )
    assert not (tmp_path / FILE).exists()


# --- A file in .config, or at the root

AT_ROOT = "ianf-thing.toml"


def test_a_copy_at_the_root_is_edited_where_it_is(
    make_repo: Callable[[str, str], Path], write_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    write_file(repo, AT_ROOT, "version = 1\n")
    assert write(Target.THIS_WORKTREE, repo) == (Written(repo / AT_ROOT, created=False),)
    assert (repo / AT_ROOT).read_text() == 'version = 1\ncolour = "red"\n'
    assert not (repo / FILE).exists()


def test_a_copy_in_neither_place_is_created_in_config(make_repo: Callable[[str, str], Path]):
    repo = make_repo("repo", "main")
    assert write(Target.THIS_WORKTREE, repo) == (Written(repo / FILE, created=True),)
    assert not (repo / AT_ROOT).exists()


def test_a_worktree_with_copies_in_both_places_is_left_as_it_is(
    make_repo: Callable[[str, str], Path], write_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    write_file(repo, FILE, "version = 1\n")
    write_file(repo, AT_ROOT, "version = 1\n")
    assert write(Target.THIS_WORKTREE, repo) == (
        Invalid(
            f"There are settings in both {repo / FILE} and {repo / AT_ROOT}: keep one of them.", ()
        ),
    )
    assert (repo / FILE).read_text() == "version = 1\n"
    assert (repo / AT_ROOT).read_text() == "version = 1\n"
