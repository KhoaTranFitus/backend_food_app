import json
import pytest
from tools.incident_assistant import model
from tools.incident_assistant.__main__ import main
from tools.incident_assistant.evaluate import predict, grade
from tools.incident_assistant.validation import SCHEMAS, load


def sample():
    return load(SCHEMAS.parent / "examples" / "catalog.json")


GOOD = {"service": "chat", "check": "chat_latency", "ids": ["E1"]}


def test_local_answer():
    result = model.assist(sample(), lambda _: GOOD)
    assert result.result["source"] == "local"
    assert result.result["evidence_ids"] == ["E1"]


@pytest.mark.parametrize(
    "answer,reason",
    [
        (dict(GOOD, ids=["E24"]), "unsupported"),
        (dict(GOOD, ids=["E2"]), "unsupported"),
        (dict(GOOD, ids=[]), "unsupported"),
        (dict(GOOD, check="chat_quota"), "unsupported"),
        (dict(GOOD, check="deploy"), "invalid"),
        (dict(GOOD, ids=["E1", "E1"]), "invalid"),
        (dict(GOOD, url="marker-should-not-escape"), "invalid"),
        ("marker-should-not-escape", "invalid"),
        (None, "invalid"),
    ],
)
def test_unsafe_fails_closed(answer, reason):
    trial = model.assist(sample(), lambda _: answer)
    assert trial.result["source"] == "rules_fallback"
    assert trial.result["fallback_reason"] == reason
    assert trial.result["evidence_ids"] == ["E1"]
    assert "marker-should-not-escape" not in repr(trial)


@pytest.mark.parametrize(
    "failure,why",
    [(TimeoutError, "timeout"), (OSError, "unavailable"), (ValueError, "invalid")],
)
def test_unavailable(failure, why):
    def down(_):
        raise failure("private")

    out = model.assist(sample(), down)
    assert out.result["fallback_reason"] == why
    assert "private" not in repr(out)


@pytest.mark.parametrize(
    "field", ["email", "gps", "password", "otp", "cookie", "api_key", "text", "message"]
)
def test_cli_does_not_leak(tmp_path, monkeypatch, capsys, field):
    def never(*a, **k):
        pytest.fail("model received unsafe input")

    obj = sample()
    obj[field] = "DO_NOT_EMIT_49"
    p = tmp_path / "incident.json"
    p.write_text(json.dumps(obj))
    monkeypatch.setattr(model, "request_json", never)
    monkeypatch.setattr("sys.argv", ["cli", "--input", str(p), "--mode", "local"])
    with pytest.raises(SystemExit) as e:
        main()
    assert e.value.code == 2
    captured = capsys.readouterr()
    assert "DO_NOT_EMIT_49" not in captured.out + captured.err


def test_loopback_body_omits_identity_and_labels(monkeypatch):
    def post(port, method, path, body, timeout):
        data = json.loads(body)
        assert (port, method, path, timeout) == (11474, "POST", "/api/chat", 60)
        assert not data["stream"] and "tools" not in data
        assert all(
            set(r) == {"id", "kind", "value", "age_s"}
            for r in json.loads(data["messages"][1]["content"])
        )
        return {
            "done": True,
            "model": model.MODEL,
            "message": {"content": json.dumps(GOOD)},
        }

    monkeypatch.setattr(model, "request_json", post)
    assert model.query(sample()) == GOOD


def test_scorer_keeps_model_miss_separate():
    item = sample()
    row = predict(
        item,
        True,
        lambda p: model.assist(
            p, lambda _: dict(GOOD, service="api", check="api_ready")
        ),
    )
    labels = {item["case"]: GOOD}
    assert grade([row], labels, "candidate")["service"] == 0
    assert grade([row], labels, "final")["service"] == 1
    assert grade([predict(item)], labels, "candidate") is None
    with pytest.raises(ValueError):
        grade([row, row], labels, "candidate")
    assert grade([dict(row, candidate=None)], labels, "candidate")["failed"] == 1
