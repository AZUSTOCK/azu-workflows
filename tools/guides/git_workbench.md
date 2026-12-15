# Git Workbench Guide

Git Workbench provides safe, day-to-day Git operations with visual previews and automatic backup protection for destructive actions.

## Key Features
- **Stash Manager**: Save working tree changes with an optional message (including untracked files), inspect diff previews (`stash show`), and apply, pop, or drop entries.
- **Branch Switcher & Cleanup**: Create new branches, switch between local branches, and safely delete already-merged branches (`git branch -d`, never force-deleting unmerged work).
- **Commit History & Diff Preview**: Browse recent commits with push status and inspect full commit diffs (`git show --stat --patch`).
- **Tag Management**: List local tags, create annotated tags (`git tag -a`), push individual tags to `origin`, and safely delete local tags (`git tag -d`).
- **Backup-Protected Discard**: Restore a modified or staged file to `HEAD` (`git checkout HEAD --`) while automatically copying the current file to `.azu-backups/git_discard/` first.
- **Safe Undo & Revert**: Soft-undo the latest commit (`git reset --soft HEAD~1`) **only when it has not been pushed to upstream**, or create a safe `git revert --no-edit` commit for pushed history.
- **Ignore & Untrack**: Append a path pattern to `.gitignore` and optionally remove already-tracked files from the Git index (`git rm --cached`) without deleting them from disk.

## CLI Usage
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
