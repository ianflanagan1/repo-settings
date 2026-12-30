# repo-settings

Reads and writes the settings a repository's team shares, such as where its issues go, in the copy each tool says. Every tool that reads or writes them goes through here, so they all find the files the same way, and each one's choice of copy is named where it reads or writes.

Runs on macOS and Linux. Uses [git-default-branch](../git-default-branch) to tell the default branch.

## The files

Each purpose has one file, committed in the repository. The tool that owns a file decides where it is, and every tool names it by its path from the repository's root. Each tool so far keeps it in `.config/`, most as `ianf-<purpose>.toml`, such as `.config/ianf-tracker.toml`, where `ianf-` keeps it apart from other tools' files; stack-worktrees' is `.config/stack-worktrees.toml`. A file with one purpose is one file, whichever tools read it. Only credentials stay on each person's machine.

A file directly in `.config/` can instead be at the root under the same name, as `ianf-tracker.toml`, for a repository that keeps its tools' files there as most tools expect. Every read looks in both places in the copy it reads, and a copy with the file in both is `Invalid`, so no one edits the one that isn't used. A write edits the file where it is, and creates a missing one in `.config/`. A file deeper in `.config/`, or anywhere else, is looked for only where its tool names it.

Each file sets the version of its format, `version = 1`, beside its settings, and names its JSON Schema on its first line, `#:schema <url>`, so editors with a TOML language server check it as you type. The tool that owns the file keeps a schema for each version in its `schema/` folder, named after the file, as `ianf-<purpose>.v<version>.json`. A change that a file written for the old format still meets, such as a new optional setting, keeps the version; any other change makes a new version, with its own schema, and the tool reads both until every repository has moved.

## Which copy

A repository holds many copies of each file: one in each worktree, one on each branch, and the code host's. A tool names the one it reads as a `Source`, made of three choices:

| Choice | Options |
|---|---|
| Where | `LOCAL`, a clone on this machine, or `REMOTE`, the code host, with no clone |
| Which | `THIS`, the worktree or branch you're in, or `MAIN`, the main worktree, or `DEFAULT`, the default branch |
| What | `WORKTREE`, the files on disk, uncommitted edits included, or `BRANCH`, what's committed |

| Source | Reads | Read by |
|---|---|---|
| `LOCAL_THIS_WORKTREE` | the file on disk in the worktree you're in, so a branch can change it | jira-tools, product-map, repo-list and repo-fix; stack-worktrees, for the commands and environment that go with a worktree's code |
| `LOCAL_MAIN_WORKTREE` | the file on disk in the main worktree, whichever branch it has checked out | none yet |
| `LOCAL_DEFAULT_BRANCH` | the file committed on the local default branch, without asking the remote | stack-worktrees, for the settings every worktree must agree on; repo-list and repo-fix, for the trunk's own mode |
| `REMOTE_DEFAULT_BRANCH` | the file committed on the code host's default branch | dora-tools |

`LOCAL_THIS_BRANCH` and `REMOTE_THIS_BRANCH` aren't there, since no tool needs them yet; there's no `REMOTE_*_WORKTREE`, since a code host has no worktree.

A tool picks the copy by whose decision the settings are. Where a branch may change them and try them, it reads its own worktree. Where every worktree must agree, as on the names stack-worktrees hands out, it reads the default branch, which every new worktree starts from. Where they're the team's, read with no clone, as dora's are, it reads the code host.

| File | Owner | Read by, and from |
|---|---|---|
| `ianf-tracker.toml` | [jira-tools](../jira-tools) | jira-tools and product-map, this worktree; dora-tools, the code host |
| `ianf-product-map.toml` | [product-map](../product-map) | product-map, this worktree |
| `stack-worktrees.toml` | [stack-worktrees](../stack-worktrees) | stack-worktrees, the default branch for the project's name, limit and base branch, and each worktree for its `[worktree]` table |
| `ianf-repo-tools.toml` | [repo-tools](../repo-tools) | repo-list and repo-fix, each worktree, and the default branch for the trunk |
| `ianf-dora.toml` | [dora-tools](../dora-tools) | dora-tools, the code host |

When the copy read isn't the one in the worktree you're in, and yours differs from it, the result says so in `ignored`, and `notice(settings)` says it for a person: `Your edits to <file> aren't used: <copy> is.` A tool prints it on stderr, as stack-worktrees does, so an edit that hasn't reached the copy it reads isn't silently ignored.

## Writing

A tool writes only to files on disk, in the worktrees it names as a `Target`. Committing them is left to you, and so is reaching the code host.

| Target | Writes |
|---|---|
| `THIS_WORKTREE` | the worktree the directory given is in |
| `MAIN_WORKTREE` | the main worktree, whichever branch it has checked out |
| `EVERY_WORKTREE` | the main worktree and each linked one, skipping any whose directory is gone |

A write sets keys, each named by its table and its key, such as `space` in `[jira]`, or `integration` at the top of the file. Each copy is edited on its own, so the rest of it stays as it was, its comments and uncommitted edits included:

- a missing file is created, starting with its `#:schema` line and `version`
- a missing table is created
- a key's value is set, whether or not the key was there

A copy that isn't valid TOML, isn't in a version the tool reads, has no `version`, or holds a value where a table is named is left as it is and reported as `Invalid`, for a person to fix. One such copy doesn't stop the others from being written.

## From Python

```python
from pathlib import Path

import repo_settings
from repo_settings import Invalid, Missing, Settings, Source, Unlocatable

read = repo_settings.read(
    Source.LOCAL_DEFAULT_BRANCH, Path.cwd(), ".config/stack-worktrees.toml", Version
)
match read:
    case Settings():
        ...  # read.version, read.table, read.where
    case Missing():
        ...  # no such file in that copy: read.where says which
    case Unlocatable():
        ...  # that copy can't be found or read, such as outside a repository
    case Invalid():
        ...  # the file is there but wrong
    case _:
        assert_never(read)
```

`Version` is the tool's `IntEnum` of the versions it reads; match on `read.version` to read each one. A `LOCAL` source takes a directory in a clone; `REMOTE_DEFAULT_BRANCH` takes the repository's `RemoteFiles`, a port with `default_branch()` and `file(revision, path)` that the tool implements over its git host's API, as dora-tools does over repo-tools' `GitHostApi`. `fetch` gives the copy's text unparsed, for a tool that keeps its own messages or the text itself; it's `Invalid` only when the copy has the file in both places. `read_directory` reads a directory's own copy, in `.config/` or at its root, for a tool that reads the directory it's given, whether or not it's a worktree's root. `read_file` reads a file named outright, such as one given on the command line, at that path alone, and `parse` a table copied into another file, such as a product map's front matter.

To write:

```python
from repo_settings import Assignment, NewFile, Target, Unchanged, Written

SCHEMA = (
    "https://raw.githubusercontent.com/ianflanagan1/repo-tools/main/schema/ianf-repo-tools.v1.json"
)

for copy in repo_settings.write(
    Target.EVERY_WORKTREE,
    Path.cwd(),
    ".config/ianf-repo-tools.toml",
    NewFile(Version.V1, SCHEMA),
    [Assignment((), "integration", "direct")],
):
    match copy:
        case Written():
            ...  # copy.path, and copy.created when it was missing
        case Unchanged():
            ...  # it already had every value
        case Unlocatable():
            ...  # no such worktree, such as outside a repository, or the copy can't be read
        case Invalid():
            ...  # the copy is there but wrong, so it was left alone
        case _:
            assert_never(copy)
```

`NewFile` is what a missing copy starts as: the version a new file is written in, and its schema's URL. A write checks each result against that version's `IntEnum`, the same one `read` takes. An `Assignment`'s table is a tuple of names from the top of the file: `("jira",)` for `[jira]`, `("jira", "fields")` for `[jira.fields]`, and `()` for the top of the file. `edit` makes the same change to a file's text without touching disk.

`repo_settings.checkouts` has the lookups the sources and targets are built on: `this_worktree(directory)` and `main_worktree(directory)`, each the worktree's root, or `None` outside a repository or, for the main one, in a bare repository; and `every_worktree(directory)`, each worktree's root, the main one first.

Depend on it from another tool with:

```toml
[tool.uv.sources]
repo-settings = { git = "https://github.com/ianflanagan1/repo-settings", branch = "main" }
```

uv takes git-default-branch's source from repo-settings' own `pyproject.toml`, so a tool that doesn't import git-default-branch itself needn't name it. The package ships `py.typed`, so a tool's type checker checks its calls into it.

## Setup

```sh
cd ~/projects/cli/repo-settings
devbox run -- task setup   # turns on the git pre-commit hook, builds .venv, then direnv allow
```

## Development

The tools, tasks and their settings come from python-preset-ianf-strict-2, which `pyproject.toml` takes as a dev dependency and `devbox.json` includes, both pinned to its release tag on GitHub.

Before each commit the hook runs `task pre-commit`: it applies ruff's fixes and formatting, then runs ruff, basedpyright, vulture, `uv audit` and the unit tests, and adds the fixers' changes to the commit. Stage everything first (`git add -A`): the hook refuses a commit that leaves changes unstaged or files untracked. `devbox run -- task check` is CI's version: it changes nothing, fails where a fixer would change a file, and runs the integration tests too. `devbox run -- task --list` lists the rest.

Tests are imported by path, so share test helpers through fixtures in `conftest.py`, not by importing it.

To run parallel Claude Code sessions, each in its own worktree, start each with `task pool:start` from the repository root. That needs the pool-worktrees repository cloned at `~/projects/go/pool-worktrees`; the other tasks work without it.
