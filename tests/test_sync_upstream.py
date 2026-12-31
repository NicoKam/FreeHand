"""Exercise automatic upstream merges in disposable, local-only Git repositories."""
from pathlib import Path
import runpy
import subprocess
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sync = SimpleNamespace(**runpy.run_path(str(ROOT / '.github/scripts/sync_upstream.py')))


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def commit(name, text):
    Path(name).write_text(text)
    git('add', name)
    git('commit', '-m', text)
    return git('rev-parse', 'HEAD')


@pytest.fixture
def repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git('init', '-b', 'main')
    git('config', 'user.name', 'Sync test')
    git('config', 'user.email', 'sync@example.invalid')
    base = commit('shared.txt', 'base')
    git('update-ref', 'refs/remotes/upstream/main', base)
    return base


def fork(repository):
    tip = commit('custom.txt', 'fork customization')
    git('update-ref', 'refs/remotes/origin/main', tip)
    return tip


def upstream(repository, file='upstream.txt', text='upstream feature'):
    git('switch', '-c', 'upstream-work', repository)
    tip = commit(file, text)
    git('update-ref', 'refs/remotes/upstream/main', tip)
    git('switch', 'main')
    return tip


def test_already_synced_is_noop(repository):
    tip = fork(repository)
    assert sync.prepare() is False
    assert git('rev-parse', 'HEAD') == tip
    assert git('branch', '--show-current') == 'main'


def test_merge_keeps_customizations_and_never_changes_main(repository):
    tip = fork(repository)
    upstream(repository)
    assert sync.prepare() is True
    assert Path('custom.txt').read_text() == 'fork customization'
    assert Path('upstream.txt').read_text() == 'upstream feature'
    assert git('rev-parse', 'main') == tip
    assert git('branch', '--show-current') == sync.BRANCH
    assert sync.ancestor('origin/main', 'HEAD') and sync.ancestor('upstream/main', 'HEAD')


def test_pending_merge_is_reused_without_daily_rewrites(repository):
    fork(repository)
    upstream(repository)
    assert sync.prepare() is True
    merged = git('rev-parse', 'HEAD')
    git('update-ref', f'refs/remotes/origin/{sync.BRANCH}', merged)
    git('switch', 'main')
    assert sync.prepare() is True
    assert git('rev-parse', 'HEAD') == merged


def test_conflict_aborts_and_preserves_main_and_published_branch(repository):
    tip = commit('shared.txt', 'fork edit')
    git('update-ref', 'refs/remotes/origin/main', tip)
    git('update-ref', f'refs/remotes/origin/{sync.BRANCH}', tip)
    upstream(repository, 'shared.txt', 'upstream edit')
    with pytest.raises(RuntimeError, match='Conflicting files:\nshared.txt'):
        sync.prepare()
    assert git('rev-parse', 'main') == tip
    assert git('rev-parse', f'origin/{sync.BRANCH}') == tip
    assert git('status', '--porcelain') == ''
    assert not Path('.git/MERGE_HEAD').exists()


def test_dirty_checkout_is_rejected(repository):
    fork(repository)
    Path('unsaved.txt').write_text('leave this alone')
    with pytest.raises(RuntimeError, match='dirty checkout'):
        sync.prepare()
    assert Path('unsaved.txt').read_text() == 'leave this alone'


def test_workflow_is_scoped_reviewable_and_tests_before_push():
    source = (ROOT / '.github/workflows/sync-upstream.yml').read_text()
    assert "cron: '23 2 * * *'" in source
    assert "github.repository == 'NicoKam/FreeHand'" in source
    assert 'workflow_dispatch:' in source
    assert 'pull-requests: write' in source
    assert source.index('pytest -q --suite=core') < source.index('git push')
    assert '--force-with-lease=' in source
    assert 'gh pr create' in source and 'gh pr merge' not in source
    assert 'HEAD:main' not in source and 'git push --force ' not in source
