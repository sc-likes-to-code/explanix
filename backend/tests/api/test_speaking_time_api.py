"""Minutes explaining = learner speaking time, end to end (WebSocket → dashboard)."""


def open_socket(client, sid):
    ws = client.websocket_connect(f"/ws/learning/{sid}")
    ws.__enter__()
    ws.send_json({"type": "AUTH", "token": None})
    assert ws.receive_json()["type"] == "READY"
    return ws


def sync(ws):
    """Messages are handled in order: a PONG means everything before it was processed."""
    ws.send_json({"type": "PING"})
    while ws.receive_json().get("type") != "PONG":
        pass


def test_minutes_explaining_counts_only_speech(client, clock):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "SPEECH_STARTED"})
        sync(ws)
        clock.advance(45)
        ws.send_json({"type": "SPEECH_ENDED"})
        sync(ws)
        # Explanix talks for a while and the learner thinks: none of this is speaking time.
        ws.send_json({"type": "ASSISTANT_SPEECH_STARTED"})
        sync(ws)
        clock.advance(20)
        ws.send_json({"type": "ASSISTANT_SPEECH_ENDED"})
        sync(ws)
        clock.advance(30)
        # Duplicate / overlapping starts never double-count.
        ws.send_json({"type": "SPEECH_STARTED"})
        ws.send_json({"type": "SPEECH_STARTED"})
        sync(ws)
        clock.advance(15)
        ws.send_json({"type": "SPEECH_ENDED"})
        sync(ws)
    finally:
        ws.__exit__(None, None, None)

    # The learner abandons the tab for hours.
    clock.advance(3 * 3600)
    dashboard = client.get("/api/v1/dashboard").json()
    assert dashboard["stats"]["minutes_explaining"] == 1.0  # 45 s + 15 s
    summary = next(s for s in client.get("/api/v1/learning/sessions").json() if s["id"] == sid)
    assert summary["speaking_seconds"] == 60
    # Duration is measured to the last activity, so it does not keep growing.
    assert summary["duration_seconds"] < 3600


def test_disconnect_mid_speech_closes_segment(client, clock):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "SPEECH_STARTED"})
        sync(ws)
        clock.advance(10)
    finally:
        ws.__exit__(None, None, None)  # tab closed while speaking, no SPEECH_ENDED
    clock.advance(600)
    summary = next(s for s in client.get("/api/v1/learning/sessions").json() if s["id"] == sid)
    assert summary["speaking_seconds"] == 10


def test_speech_while_paused_is_not_counted(client, clock):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    client.post(f"/api/v1/learning/sessions/{sid}/pause")
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "SPEECH_STARTED"})
        sync(ws)
        clock.advance(30)
        ws.send_json({"type": "SPEECH_ENDED"})
        sync(ws)
    finally:
        ws.__exit__(None, None, None)
    summary = next(s for s in client.get("/api/v1/learning/sessions").json() if s["id"] == sid)
    assert summary["speaking_seconds"] == 0


def test_report_exposes_speaking_time(client, clock):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "SPEECH_STARTED"})
        sync(ws)
        clock.advance(12)
        ws.send_json({"type": "SPEECH_ENDED"})
        sync(ws)
    finally:
        ws.__exit__(None, None, None)
    client.post(f"/api/v1/learning/sessions/{sid}/complete")
    report = client.get(f"/api/v1/learning/sessions/{sid}/report").json()
    assert report["speaking_seconds"] == 12
