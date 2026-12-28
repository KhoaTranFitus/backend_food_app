"""Guards on irreversible steps. No Docker or real network required."""
import json
from pathlib import Path
import pytest


@pytest.fixture
def release(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import deploy
    monkeypatch.setattr(deploy,'REHEARSAL',False)
    monkeypatch.setattr(deploy, 'WORK', tmp_path)
    monkeypatch.setattr(deploy, 'PENDING', tmp_path / 'pending.json')
    monkeypatch.setattr(deploy, 'STATE', tmp_path / 'stable.json')
    return deploy


def test_lock_survives_competing_switch(release):
    with release.exclusive():
        with pytest.raises(FileExistsError):
            with release.exclusive():
                pytest.fail('Concurrent switch accepted')
        assert (release.WORK / 'switch.lock').is_file()
    assert not (release.WORK / 'switch.lock').exists()


def test_tag_must_still_resolve_to_expected_image(monkeypatch,release):
    monkeypatch.setattr(release, 'image_id', lambda tag:'other')
    with pytest.raises(RuntimeError,match='tag changed'):
        release.validate({'tag':'foodapp-phase2:ok','image':'expected'})


def test_old_manifest_not_accepted_after_failed_check(release):
    manifest = release.WORK / 'manifest.json'
    manifest.write_text(json.dumps({'verified':True}),encoding='utf-8')
    (release.WORK/'verified.json').write_text(json.dumps({'verified':False}),encoding='utf-8')
    with pytest.raises(RuntimeError,match='latest passed'):
        release.verified(manifest)


def test_missing_previous_version_cannot_switch(release):
    release.STATE.write_text('{"previous":null}',encoding='utf-8')
    with pytest.raises(RuntimeError,match='No matching previous release'):
        release.execute('Rollback',None)


def test_protected_project_name_is_not_sufficient(monkeypatch,release):
    record = {'Config': {'Labels':{'com.docker.compose.service':'api'},'Image':'unrelated'},
              'HostConfig':{'PortBindings':{}}}
    monkeypatch.setattr(release,'out',lambda *args:'abc' if 'ps' in args else json.dumps([record]))
    with pytest.raises(RuntimeError,match='unrelated'):
        release.current(release.STABLE)
