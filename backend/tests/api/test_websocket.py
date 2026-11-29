import pytest
from fastapi.websockets import WebSocketDisconnect


def test_websocket_streams_events(client):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    with client.websocket_connect(f"/ws/learning/{sid}") as ws:
        ws.send_json({"type": "AUTH", "token": None})
        assert ws.receive_json() == {"type": "READY", "session_id": sid}
        ws.send_json({"type": "PING"})
        assert ws.receive_json() == {"type": "PONG"}
        ws.send_json({"type": "TRANSCRIPT", "text": "The list has to be sorted", "is_final": True})
        types = []
        while not types or types[-1] != "EVALUATION_UPDATED":
            types.append(ws.receive_json()["type"])
        assert types[0] == "TRANSCRIPT_UPDATED"
        ws.send_json({"type": "TRANSCRIPT", "text": "", "is_final": True})
        # empty text -> validation error event, connection stays open
        while (msg := ws.receive_json())["type"] != "ERROR":
            pass
        assert msg["payload"]["code"] == "validation_error"


def test_websocket_requires_auth_message(client):
    sid = client.post("/api/v1/learning/sessions", json={"topic_id": "cs-binary-search"}).json()["id"]
    with client.websocket_connect(f"/ws/learning/{sid}") as ws:
        ws.send_json({"type": "PING"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_websocket_unknown_session(client):
    with client.websocket_connect("/ws/learning/does-not-exist") as ws:
        ws.send_json({"type": "AUTH"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4404
