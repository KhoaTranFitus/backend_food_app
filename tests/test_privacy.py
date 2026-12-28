from App import create_app


def test_access_log_omits_untrusted_values(capsys, caplog):
    client = create_app("demo").test_client()
    marker = "MARKER_TEST_ONLY"
    result = client.post("/api/demo/login", json={"account":"an"})
    token = result.json["token"]
    client.post("/api/chat?q=" + marker, json={"message":marker},
                headers={"Authorization":"Bearer " + token})
    client.get("/" + marker)
    client.get("/api/profile", headers={"Authorization":marker})
    output = caplog.text + "".join(capsys.readouterr())
    import json
    events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    assert any(row["endpoint"]=="demo.chat" and row["status"]==200 for row in events)
    assert len({row["request_id"] for row in events})==4
    assert marker not in output and token not in output
