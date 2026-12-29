# Git Workbench Guide

Git Workbench provides a unified Source Control and GitHub CLI workspace with a 3-mode file/change explorer, live split Diff with per-block revert, direct Stage/Commit/Push, visual branch tree, Tag remote sync, bidirectional Rule Manager, deep Git operations & repo insights, automatic backup protection, and a multi-terminal drawer.

## Key Features
- **Working Tree, Auto-Fetch & Smart Pull Recovery**: Switch between **List**, **Change Tree**, and **File Explorer** views (preview any repository file), filter changes instantly by filename or `M / A / D / U` status and staging scope, enable focus auto-refresh, run one-click **Stage All & Commit** (`git add -A && commit`), and compose commit messages with `feat:`/`fix:`/`refactor:`/`docs:` chips, **`+ Scope`** auto-inference from staged paths, a `72`-char subject counter, and auto-saved drafts. On load, reload, or repo switch, Git Workbench runs a throttled silent background `git fetch --prune` (with an explicit `↻` Fetch button) so `↓ Pull` / `↑ Push` badges stay fresh; if a fast-forward `↓ Pull` fails due to diverged history, it offers guided `--rebase` / Sync Wizard recovery.
- **Live Diff, Ignore Whitespace & Per-Block Revert (AzuDiffUI)**: Inspect side-by-side or unified diffs (with `-w` ignore-whitespace toggle and hunk partial staging), revert individual hunks/blocks in place, or discard an entire file with automatic backup to `.azu-backups/git_discard/`.
- **Rule Preview & Bidirectional Manager (`.gitignore` / `.gitattributes` / `.release_bundle.json`)**:
  - **Resizable split layout**: The left pane previews the live repository file tree (kept ratio, estimated size, `>5MB` large-file warnings, tracked-but-ignored alerts, and `git check-ignore -v` lookup on click).
  - The right pane offers **Blocks / Raw Text / Diff** views: blocks auto-group by `# === Group ===` headers with **draggable group reordering (before/after any group)**, **cross-group rule dragging (including into collapsed groups)**, double-click group rename & inline rule editing, `!` negation toggle, hit-count filtering (`All / Matched / 0 hits`), and a one-click `.release_bundle.json` default template.
  - Edits preview live on the left without touching disk until you review the **Diff** tab and click **Save** (`Ctrl+S`)—or click **Revert** anytime to restore the file on disk.
- **Stash Manager**: Create stashes (including untracked files and custom notes), preview stash diffs, and Apply, Pop, or Drop entries.
- **Local & Remote Branches & Visual Branch Tree**: Switch between Local and Remote branch tabs, create/switch branches, run bidirectional merges (auto-abort and restore on conflict), check out & track remote branches (`git checkout --track -b`), optionally delete remote branches during single/merged cleanup (`git push origin --delete`) or directly from the Remote tab with built-in protected-branch guards (`main`, `master`, `develop`, `gh-pages`, and remote default HEAD, plus per-repo Protect/Unprotect toggles saved in local `.git/config`), and explore the Canvas branch tree with full commit diffs.
- **Tag Manager & Remote Sync**: Split view showing local/remote tag status (`Synced` / `Local only` / `Remote only`), one-click **Sync Remote Tags**, tag detail inspector, annotated tag creation (`git tag -a`), push, and safe local/remote deletion.
- **Safe Undo & Revert**: Soft-reset (`git reset --soft HEAD~1`) is restricted to unpushed HEAD commits; pushed commits use safe `git revert --no-edit`.
- **GitHub CLI, Multi-Account Switching & Extended Management**:
  - Shows your GitHub login avatar badge and **multi-account `gh` switcher** in the header, plus a guided `gh` install/login/logout wizard and a 3-step **Wiki Check** modal. From the Hub top-bar `@account ▾` menu, click **+ Sign in to another GitHub account…** (or click the `gh auth login` quick chip in the terminal drawer) to add multiple accounts, and click **Bind Git HTTPS Credentials (`gh auth setup-git`)** once so HTTPS `git push`/`fetch` automatically follows the active account (per-repo commit authorship remains independent under **Advanced → Remotes & Local Config**).
  - Includes the 4-step **Quick PR & Merge Wizard** (`add . & Commit` → `Push & Create PR` → live CI polling & merge → optional base-branch `git pull --ff-only`), **PR Diff & Checks** inspector with **PR Review** (`comment` / `approve` / `request-changes`), **Issues**, **Actions Workflows & Variables** (with manual dispatch listing `workflow_dispatch`-enabled workflows, background auto-polling, live-updating Run detail modal, rerun/cancel, and 2-stage failed-log loading), **Releases**, **Secrets**, **Repo Meta / Rename / Topics / Pages / Token Scopes**, and **Branch Protection** rules inspection.
- **Multi-Terminal Sidebar & Saved Snippets**: Collapsible terminal drawer with multiple sessions (add/switch/close with unread-output indicator dots), `git`/`gh` autocomplete, **Saved Snippets** for one-click reusable commands, and automatic UI refresh after commands. For safety, only `git`, `gh`, and `winget install --id GitHub.cli` are permitted (inline `git -c` and `--config-env`/`--exec-path`/`--upload-pack`/`--receive-pack` flags are blocked); "Don't show again" confirmation preferences can be managed anytime under Hub **Menu → AzuWorkflows → Settings → Confirmations**.

## Advanced Tools Guide

### Compare Refs
Compare changes between any two branches, tags (releases), or commit SHAs (equivalent to `git diff base..head`).
1. Click the Base Ref and Head Ref inputs to pick from grouped **Common / Branches / Tags (Releases)** or paste a commit SHA.
2. Click **Compare** to inspect the commit list, line stats, and per-file diffs.

### File Blame
Inspect line-by-line authorship and last-modified commit for any tracked file, with one-click restore to a historical commit.
1. Type or pick a repository-relative file path from autocomplete (or jump directly from Working Tree).
2. Choose a revision Ref (default `HEAD`) and click **View Blame**.

### Reflog Time-Machine
Review local `HEAD` movement history to recover lost commits after an accidental reset or deleted branch.
- **Create Branch Here (Safest)**: Creates a new branch at the selected commit without altering your current working tree.
- **Soft Reset**: Moves `HEAD` only; keeps staged and working-tree changes intact.
- **Mixed Reset**: Moves `HEAD` and unstages changes while preserving working-tree files.
- **Hard Reset**: Resets both index and working tree to that commit—**uncommitted changes will be discarded**.

### Remotes & Local Config
Manage repository remotes (including one-click `HTTPS ↔ SSH` protocol toggle) and repository-local `.git/config` overrides.
- Leaving fields empty inherits your global `git config`; the summary banner shows your current global default author and `credential.helper` status.
- Switching `gh CLI` accounts does not overwrite your local commit author; set `user.name` and `user.email` here for per-repo authorship.

### Patch, Submodule & Worktree
- **Patch Export & Apply**: Export working-tree or staged changes as a `.patch` file, and run **Dry-run Check** before applying incoming patches.
- **Submodules**: Inspect `.gitmodules` entries and initialize/update all submodules in one click.
- **Worktrees**: Check out multiple branches simultaneously in separate directories without stashing.

### Git Bisect
Use binary search to pinpoint the exact commit that introduced a regression:
1. Enter a **Bad Ref** (default `HEAD`) and a known-working **Good Ref** (e.g., an older release tag or SHA), then click **Start Bisect**.
2. Test the checked-out midpoint commit and click **Mark Good**, **Mark Bad**, or **Skip**.
3. Repeat until Git identifies the first bad commit, then click **Finish & Reset** to return to your original branch.

### Conflicts, Rebase & Hooks
- **Block Conflict Resolver**: Inspect each `<<<<<<< / ======= / >>>>>>>` conflict block side-by-side and choose Current, Incoming, or Both per block before staging automatically.
- **Visual Interactive Rebase**: Reorder, `squash`, `reword`, or `drop` unpushed commits safely without a terminal editor; conflicts auto-abort cleanly.
- **Managed Pre-commit Hooks**: Toggle `Repo Guard`, `Text Inspector`, and `unittest` checks on commit without overwriting custom hooks unexpectedly.

### File History, Signing & Insights
- **Single-File History (`git log --follow`)**: Track a file's full commit history across renames and restore any historical revision directly into the working tree (`git checkout <sha> -- <file>`).
- **SSH / GPG Commit Signing**: View and configure repository-local `commit.gpgsign`, `gpg.format`, and `user.signingkey`, with automatic `~/.ssh/*.pub` key discovery.
- **`.git` Large Objects & Maintenance**: Stream-scan the Top 20 largest objects in Git history and run `git gc --prune=now` or `git fsck --no-dangling` in one click.
- **90-Day Repo Insights**: Single-pass streaming analytics showing daily commit cadence, author breakdown, and Top 15 file churn hotspots over the last 90 days.

## CLI Usage
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```

## 0→1 Repository Bootstrap & Clone

Click **New / Clone** in the top bar at any time to either:
- **Bootstrap from scratch (0→1)**: Create a missing folder automatically (`create_dir`), run `git init -b <branch>`, apply a starter `.gitignore`, make the initial commit, and optionally create a Private/Public GitHub repository (`gh repo create`) with origin binding and initial push.
- **Clone a remote repository**: Paste an HTTPS/SSH remote URL, choose a destination folder (plus optional branch or shallow `--depth 1` clone), and auto-load the cloned repo into Git Workbench.

## Actions Workflow Trigger Reference
The **Manual Dispatch** dropdown lists only workflows that declare `workflow_dispatch` (so auto-only `CI` is intentionally omitted):

| Workflow | Automatic Triggers | Manual Dispatch |
| --- | --- | --- |
| **CI** (`ci.yml`) | `push` / `pull_request` targeting `main` (or called by release workflow) | No |
| **Release & Discord Notify** (`release.yml`) | `push` to `main` touching `logs/**`, or GitHub Release published (`release: published`) | Yes |
| **Publish Python package** (`pypi-publish.yml`) | GitHub Release published (`release: published`) only | Yes (`build-only` / `testpypi` / `pypi`) |
| **Wiki Sync** (`wiki-sync.yml`) | `push` to `main` touching `tools/**/*.md` or `README.md` | Yes |

- Active runs auto-refresh both in the runs list (every 15s) and inside the Run detail modal (every 8s), stopping automatically when finished or upon reaching safety ceilings.
