"""Behaviour of reading each Source's copy, from real throwaway repositories and a fake host."""

from collections.abc import Callable
from enum import IntEnum
from pathlib import Path
from typing import final, override

import pytest

import repo_settings
from repo_settings import Invalid, Missing, RemoteFiles, Settings, Source, Unlocatable

FILE = ".config/ianf-thing.toml"


class Version(IntEnum):
    V1 = 1


def thing(colour: str) -> str:
    return f'version = 1\ncolour = "{colour}"\n'


def colour(read: object) -> object:
    assert isinstance(read, Settings), read
    return read.table["colour"]


@final
class FakeHost(RemoteFiles):
    def __init__(self, branch: str, files: dict[tuple[str, str], str]) -> None:
        self.name = "example.org/team/app"
        self.branch = branch
        self.files = files

    @override
    def default_branch(self) -> str:
        return self.branch

    @override
    def file(self, revision: str, path: str) -> str | None:
        return self.files.get((revision, path))


def test_this_worktree_is_read_as_it_is_on_disk(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    write_file(repo, FILE, thing("blue"))
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert colour(read) == "blue"
    assert read == Settings(Version.V1, {"colour": "blue"}, str(repo / FILE), None)


def test_a_file_is_read_wherever_its_tool_keeps_it(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, "settings/thing.toml", thing("red"))
    for source in (Source.LOCAL_THIS_WORKTREE, Source.LOCAL_DEFAULT_BRANCH):
        assert colour(repo_settings.read(source, repo, "settings/thing.toml", Version)) == "red"


def test_this_worktree_is_found_from_a_subdirectory(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    (repo / "app").mkdir()
    assert (
        colour(repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo / "app", FILE, Version)) == "red"
    )


def test_the_main_worktree_is_read_from_a_linked_one(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    linked = make_worktree(repo, "repo-wt1")
    write_file(repo, FILE, thing("blue"))
    read = repo_settings.read(Source.LOCAL_MAIN_WORKTREE, linked, FILE, Version)
    assert colour(read) == "blue"


def test_the_default_branch_is_read_as_committed_whatever_is_on_disk(
    git: Callable[..., str],
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    _ = git("-C", repo, "switch", "--quiet", "--create", "spike")
    commit_file(repo, FILE, thing("green"))
    write_file(repo, FILE, thing("blue"))
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, repo, FILE, Version)
    assert colour(read) == "red"
    assert isinstance(read, Settings)
    assert read.where == f"{FILE} on main"


def test_the_default_branch_is_the_one_git_default_branch_tells(
    git: Callable[..., str],
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    _ = git("-C", repo, "switch", "--quiet", "--create", "develop")
    commit_file(repo, FILE, thing("green"))
    _ = git("-C", repo, "config", "default-branch.name", "develop")
    assert colour(repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, repo, FILE, Version)) == "green"


def test_a_worktree_whose_own_copy_differs_from_the_default_branchs_is_told_it_isnt_used(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    linked = make_worktree(repo, "repo-wt1")
    write_file(linked, FILE, thing("blue"))
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, linked, FILE, Version)
    assert isinstance(read, Settings)
    assert read.ignored == linked / FILE
    assert repo_settings.notice(read) == (
        f"Your edits to {linked / FILE} aren't used: {FILE} on main is."
    )


def test_a_worktree_whose_copy_matches_the_one_read_is_told_nothing(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    linked = make_worktree(repo, "repo-wt1")
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, linked, FILE, Version)
    assert isinstance(read, Settings)
    assert read.ignored is None


def test_a_linked_worktree_whose_copy_differs_from_the_main_worktrees_is_told_it_isnt_used(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    linked = make_worktree(repo, "repo-wt1")
    write_file(linked, FILE, thing("blue"))
    read = repo_settings.read(Source.LOCAL_MAIN_WORKTREE, linked, FILE, Version)
    assert isinstance(read, Settings)
    assert read.ignored == linked / FILE


def test_a_file_missing_from_a_worktree_is_missing_there(make_repo: Callable[[str, str], Path]):
    repo = make_repo("repo", "main")
    assert repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version) == Missing(
        str(repo / FILE)
    )


def test_a_file_on_disk_but_not_committed_is_missing_from_the_default_branch(
    make_repo: Callable[[str, str], Path], write_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    write_file(repo, FILE, thing("red"))
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, repo, FILE, Version)
    assert read == Missing(f"{FILE} on main")


def test_a_default_branch_nothing_names_says_how_to_name_it(
    git: Callable[..., str], make_repo: Callable[[str, str], Path]
):
    repo = make_repo("repo", "main")
    _ = git("-C", repo, "branch", "master")
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, repo, FILE, Version)
    assert isinstance(read, Unlocatable)
    assert "git config default-branch.name <branch>" in read.message


def test_a_default_branch_with_no_local_branch_says_so(
    git: Callable[..., str], make_repo: Callable[[str, str], Path], tmp_path: Path
):
    origin = make_repo("origin", "main")
    clone = tmp_path / "clone"
    _ = git("clone", "--quiet", origin, clone)
    _ = git("-C", clone, "switch", "--quiet", "--create", "spike")
    _ = git("-C", clone, "branch", "--quiet", "--delete", "--force", "main")
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, clone, FILE, Version)
    assert isinstance(read, Unlocatable)
    assert read.message == f"There's no local main branch to read {FILE} from."


def test_a_copy_that_cant_be_read_says_why(make_repo: Callable[[str, str], Path]):
    repo = make_repo("repo", "main")
    (repo / FILE).mkdir(parents=True)
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert isinstance(read, Unlocatable)
    assert read.message.startswith(f"Can't read {repo / FILE}: ")


def test_outside_a_repository_no_local_copy_can_be_found(tmp_path: Path):
    for source in (
        Source.LOCAL_THIS_WORKTREE,
        Source.LOCAL_MAIN_WORKTREE,
        Source.LOCAL_DEFAULT_BRANCH,
    ):
        read = repo_settings.read(source, tmp_path, FILE, Version)
        assert isinstance(read, Unlocatable), source


def test_the_code_hosts_default_branch_is_read_without_a_clone():
    host = FakeHost("trunk", {("trunk", FILE): thing("red"), ("main", FILE): thing("blue")})
    read = repo_settings.read(Source.REMOTE_DEFAULT_BRANCH, host, FILE, Version)
    assert read == Settings(
        Version.V1, {"colour": "red"}, f"{FILE} on trunk at example.org/team/app", None
    )


def test_a_file_the_code_host_doesnt_have_is_missing_there():
    read = repo_settings.read(Source.REMOTE_DEFAULT_BRANCH, FakeHost("main", {}), FILE, Version)
    assert read == Missing(f"{FILE} on main at example.org/team/app")


def test_the_text_of_a_copy_can_be_fetched_unparsed():
    host = FakeHost("main", {("main", FILE): "not toml ="})
    found = repo_settings.fetch(Source.REMOTE_DEFAULT_BRANCH, host, FILE)
    assert isinstance(found, repo_settings.Text)
    assert found.text == "not toml ="


def test_a_local_source_needs_a_directory_and_a_remote_one_its_host(tmp_path: Path):
    with pytest.raises(TypeError):
        _ = repo_settings.read(Source.LOCAL_THIS_WORKTREE, FakeHost("main", {}), FILE, Version)
    with pytest.raises(TypeError):
        _ = repo_settings.read(Source.REMOTE_DEFAULT_BRANCH, tmp_path, FILE, Version)


# --- A file in .config, or at the root

AT_ROOT = "ianf-thing.toml"
LOCAL = (Source.LOCAL_THIS_WORKTREE, Source.LOCAL_MAIN_WORKTREE, Source.LOCAL_DEFAULT_BRANCH)


def test_a_file_in_config_is_read_from_the_root_when_config_has_none(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, AT_ROOT, thing("red"))
    for source in LOCAL:
        assert colour(repo_settings.read(source, repo, FILE, Version)) == "red"


def test_the_code_host_s_copy_is_read_from_the_root_when_config_has_none():
    host = FakeHost("main", {("main", AT_ROOT): thing("red")})
    assert colour(repo_settings.read(Source.REMOTE_DEFAULT_BRANCH, host, FILE, Version)) == "red"


def test_a_file_at_the_root_says_where_it_was_read_from(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, AT_ROOT, thing("red"))
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert read == Settings(Version.V1, {"colour": "red"}, str(repo / AT_ROOT), None)


def test_settings_in_both_config_and_the_root_are_invalid(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    commit_file(repo, AT_ROOT, thing("red"))
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert read == Invalid(
        f"There are settings in both {repo / FILE} and {repo / AT_ROOT}: keep one of them.", ()
    )
    for source in LOCAL:
        assert isinstance(repo_settings.read(source, repo, FILE, Version), Invalid)


def test_settings_in_both_places_on_the_code_host_are_invalid():
    host = FakeHost("main", {("main", FILE): thing("red"), ("main", AT_ROOT): "not toml ="})
    read = repo_settings.fetch(Source.REMOTE_DEFAULT_BRANCH, host, FILE)
    assert read == Invalid(
        f"There are settings in both {FILE} on main at {host.name} and"
        + f" {AT_ROOT} on main at {host.name}: keep one of them.",
        (),
    )


def test_a_file_missing_from_both_places_is_missing_from_config(
    make_repo: Callable[[str, str], Path],
):
    repo = make_repo("repo", "main")
    read = repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, FILE, Version)
    assert read == Missing(str(repo / FILE))


def test_only_a_file_directly_in_config_is_also_looked_for_at_the_root(
    make_repo: Callable[[str, str], Path], commit_file: Callable[[Path, str, str], None]
):
    repo = make_repo("repo", "main")
    commit_file(repo, "thing.toml", thing("red"))
    commit_file(repo, "team/thing.toml", thing("red"))
    for file in ("settings/thing.toml", ".config/team/thing.toml"):
        assert isinstance(
            repo_settings.read(Source.LOCAL_THIS_WORKTREE, repo, file, Version), Missing
        )


def test_a_worktree_whose_own_copy_at_the_root_differs_is_told_it_isnt_used(
    make_repo: Callable[[str, str], Path],
    commit_file: Callable[[Path, str, str], None],
    write_file: Callable[[Path, str, str], None],
    make_worktree: Callable[[Path, str], Path],
):
    repo = make_repo("repo", "main")
    commit_file(repo, FILE, thing("red"))
    linked = make_worktree(repo, "repo-wt1")
    (linked / FILE).unlink()
    write_file(linked, AT_ROOT, thing("blue"))
    read = repo_settings.read(Source.LOCAL_DEFAULT_BRANCH, linked, FILE, Version)
    assert isinstance(read, Settings)
    assert read.ignored == linked / AT_ROOT


def test_a_directory_s_own_copy_is_read_from_config_or_the_root(tmp_path: Path):
    directory = tmp_path / "plain"
    (directory / ".config").mkdir(parents=True)
    _ = (directory / AT_ROOT).write_text(thing("red"))
    assert colour(repo_settings.read_directory(directory, FILE, Version)) == "red"
    _ = (directory / FILE).write_text(thing("blue"))
    assert isinstance(repo_settings.read_directory(directory, FILE, Version), Invalid)
    (directory / AT_ROOT).unlink()
    assert colour(repo_settings.read_directory(directory, FILE, Version)) == "blue"
    (directory / FILE).unlink()
    assert repo_settings.read_directory(directory, FILE, Version) == Missing(str(directory / FILE))
