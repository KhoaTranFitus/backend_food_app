import json

import pytest
from tools.incident_assistant.evaluate import checksum, verify
from tools.incident_assistant.validation import SCHEMAS, load


@pytest.mark.parametrize("field", ["key", "labels"])
def test_lock_checks_labels_only_at_scoring(tmp_path, field):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    hashes = {}
    for i in range(12):
        case = f"M{i:03d}"
        f = inputs / (case + ".json")
        f.write_text(
            json.dumps(dict(load(SCHEMAS.parent / "examples/unclear.json"), case=case))
        )
        hashes[case] = checksum(f)
    lock = tmp_path / "lock.json"
    target = tmp_path / "truth/key.json"
    target.parent.mkdir()
    target.write_text("{}")
    hashes[field] = checksum(target)
    lock.write_text(json.dumps({"sha256": hashes}))
    assert len(verify(tmp_path, True)) == 12
    target.write_text('{"changed":true}')
    assert len(verify(tmp_path)) == 12
    with pytest.raises(ValueError, match="key changed"):
        verify(tmp_path, True)
    f.write_text(f.read_text() + "\n")
    with pytest.raises(ValueError, match="case changed"):
        verify(tmp_path)


def test_reject_ambiguous_locks(tmp_path):
    (tmp_path / "lock.json").write_text('{"sha256":{"key":"a","labels":"b"}}')
    with pytest.raises(ValueError, match="ambiguous"):
        verify(tmp_path)
