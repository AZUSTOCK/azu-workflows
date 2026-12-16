# Git Workbench Guide

Git Workbench provides a unified Source Control and GitHub CLI workspace with a 3-mode file/change explorer, live split Diff with per-block revert, direct Stage/Commit/Push, visual branch tree, Tag remote sync, bidirectional Rule Manager, automatic backup protection, and a built-in interactive terminal.

## Key Features
- **Working Tree & 3-Mode Explorer**: Switch between **List**, **Change Tree**, and **File Explorer** views (preview any repository file), stage/unstage files, run one-click **Stage All & Commit** (`git add -A && commit`), write commit messages (with `feat:`/`fix:`/`refactor:`/`docs:` prefix chips and a `72`-char subject counter), Commit, and Push directly from the panel.
- **Live Diff & Per-Block Revert (AzuDiffUI)**: Inspect side-by-side or unified diffs, revert individual hunks/blocks in place, or discard an entire file with automatic backup to `.azu-backups/git_discard/`.
- **Rule Preview & Bidirectional Manager (`.gitignore` / `.gitattributes` / `.release_bundle.json`)**:
  - **Resizable split layout**: The left pane previews the live repository file tree (kept ratio, estimated size, `>5MB` large-file warnings, tracked-but-ignored alerts, and `git check-ignore -v` lookup on click).
  - The right pane offers **Blocks / Raw Text / Diff** views: blocks auto-group by `# === Group ===` headers with **draggable group reordering (before/after any group)**, **cross-group rule dragging (including into collapsed groups)**, double-click group rename & inline rule editing, `!` negation toggle, hit-count filtering (`All / Matched / 0 hits`), and a one-click `.release_bundle.json` default template.
  - Edits preview live on the left without touching disk until you review the **Diff** tab and click **Save** (`Ctrl+S`)—or click **Revert** anytime to restore the file on disk.
- **Stash Manager**: Create stashes (including untracked files and custom notes), preview stash diffs, and Apply, Pop, or Drop entries.
- **Branches & Visual Branch Tree**: Create and switch branches, safely delete merged branches (`git branch -d`), and explore the Canvas branch tree with full commit diffs.
- **Tag Manager & Remote Sync**: Split view showing local/remote tag status (`Synced` / `Local only` / `Remote only`), one-click **Sync Remote Tags**, tag detail inspector, annotated tag creation (`git tag -a`), push, and safe local/remote deletion.
- **Safe Undo & Revert**: Soft-reset (`git reset --soft HEAD~1`) is restricted to unpushed HEAD commits; pushed commits use safe `git revert --no-edit`.
- **GitHub CLI, Quick PR Wizard & Detail Modal**: Guided `gh` install/login/logout wizard, **Quick PR & Merge Wizard** (4-step flow combining `add . & Commit` → `Push & Create PR` → live CI check polling & merge → optional base-branch `git pull --ff-only` with live terminal output), live CI check badges on PR rows, single-panel focus toggle, and clickable PR / Actions / Release / Secrets detail modals (instant **Open on GitHub** link, Markdown preview + copy for Releases/PRs, and non-blocking 2-stage failed-log loading for Actions runs).
- **Built-in Terminal & Confirmation Settings**: Collapsible terminal with `git`/`gh` autocomplete and automatic live UI refresh after commands; "Don't show again" confirmation preferences can be managed anytime under Hub **Menu → AzuWorkflows → Settings → Confirmations**.

## CLI Usage
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
