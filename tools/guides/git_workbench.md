# Git Workbench Guide

Git Workbench provides a unified Source Control and GitHub CLI workspace with a 3-mode file/change explorer, live split Diff with per-block revert, direct Stage/Commit/Push, visual branch tree, automatic backup protection, and a built-in interactive terminal.

## Key Features
- **Working Tree & 3-Mode Explorer**: Switch between **List**, **Change Tree**, and **File Explorer** views (preview any repository file), and stage/unstage files, write commit messages (with `feat:`/`fix:`/`refactor:`/`docs:` prefix chips and a `72`-char subject counter), Commit, and Push directly from the panel.
- **Live Diff & Per-Block Revert (AzuDiffUI)**: Inspect side-by-side or unified diffs, revert individual hunks/blocks in place, or discard an entire file with automatic backup to `.azu-backups/git_discard/`.
- **Ignore (.gitignore)**: Add a path to `.gitignore`; if the file is currently tracked, a confirmation prompt appears before removing it from the index (`git rm --cached`, keeping the local file intact).
- **Stash Manager**: Create stashes (including untracked files and custom notes), preview stash diffs, and Apply, Pop, or Drop entries.
- **Branches & Visual Branch Tree**: Create and switch branches, safely delete merged branches (`git branch -d`), and explore the Canvas branch tree with full commit diffs.
- **Tag Manager**: List local tags, create annotated tags (`git tag -a`), push a single tag to remote, and delete local tags (`git tag -d`).
- **Safe Undo & Revert**: Soft-reset (`git reset --soft HEAD~1`) is restricted to unpushed HEAD commits; pushed commits use safe `git revert --no-edit`.
- **GitHub CLI & Built-in Terminal**: Manage Issues, PRs, and Actions via `gh` with guided setup/login, plus a collapsible bottom terminal with `git`/`gh` IntelliSense, `help`, and `cls`/`clear`.

## CLI Usage
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
