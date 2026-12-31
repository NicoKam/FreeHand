# Scheduled upstream sync

The **Sync upstream** GitHub Actions workflow checks `microsoft/FreeHand:main` daily at **02:23 UTC**
(**10:23 China Standard Time**). GitHub may delay scheduled runs. It can also be run manually from Actions.
It is restricted to `NicoKam/FreeHand`, so copies of the workflow cannot run unintentionally in other forks.

It merges upstream into `automation/sync-upstream`, retaining the fork's commits, and runs syntax/lint checks
and the existing three-shard core test suite on the merged tree. Only successful merges and tests are published.
An existing pending merge is reused; newer upstream or main commits update the same open PR.

**It never pushes to main or automatically resolves conflicts.** Review the generated PR and merge it when ready.
A conflict or failed check stops the workflow before pushing, preserving both main and the previously published branch.
Conflict filenames appear in the failed run's job summary. The bot owns the sync branch, which is updated with a
force-with-lease to avoid overwriting an unexpected concurrent push. Do not put personal work on that branch.

The workflow uses the repository's built-in `GITHUB_TOKEN`, with contents and pull-request write permissions;
no personal access token or local credentials are stored. Repository Actions settings must allow GitHub Actions to
create pull requests. This permission is enabled when configuring the workflow in this fork.

The sync run executes core checks itself. GitHub-token PRs may require manual workflow approval, or may not trigger
ordinary PR CI. For complete cross-platform and browser CI, **approve a pending run** in Actions; if no run appears,
**close and reopen the PR as a person** after its latest update. Wait for CI before merging.
Merging as a person also triggers main CI.

GitHub can disable schedules in public repositories after 60 days without repository activity. If needed, re-enable
this workflow in Actions. Scheduled sync changes only the remote source: it does not update your local checkout or
rebuild the installed application. For local desktop rebuilds on this Mac, keep using
`~/.config/freehand-desktop/build-local.sh` to preserve the dedicated signing certificate.

Tests: `uv run --extra dev pytest -q tests/test_sync_upstream.py`.
