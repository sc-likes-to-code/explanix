"""CAIE scenarios through the real API and WebSocket (in-memory doubles, fake clock).

These complement the unit tests in tests/unit/test_caie_*.py by checking the
same rules through the orchestrator, persistence and transport.
"""

from tests.api.test_api import create
from tests.api.test_speaking_time_api import open_socket, sync

BASE = "/api/v1/learning/sessions"


def stall(client, clock, sid, interval=15):
    """Learner stalls, then one thinking interval passes: a consent request opens."""
    client.post(f"{BASE}/{sid}/speech", json={"text": "and then the chloroplast, um, I forgot"})
    clock.advance(interval)
    state = client.get(f"{BASE}/{sid}").json()
    assert state["state"] == "REQUESTING_CONSENT"
    return state


def timeline(client, sid):
    return [e["type"] for e in client.get(f"{BASE}/{sid}/timeline").json()["events"]]


def test_duplicate_yes_does_not_grant_twice(client, clock):
    """A double-clicked or retried 'Yes' answers one request; it must not escalate help."""
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    first = client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"}).json()
    assert first["granted"] is True
    second = client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"}).json()
    assert second["granted"] is False
    assert second["events"] == []
    kinds = timeline(client, sid)
    assert kinds.count("CONSENT_GRANTED") == 1 and kinds.count("INTERVENTION_STARTED") == 1


def test_duplicate_no_is_recorded_once(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    client.post(f"{BASE}/{sid}/consent", json={"decision": "no", "source": "button"})
    again = client.post(f"{BASE}/{sid}/consent", json={"decision": "no", "source": "button"}).json()
    assert again["events"] == [] and again["session"]["state"] == "WAITING_AGAIN"
    assert timeline(client, sid).count("CONSENT_DENIED") == 1


def test_explicit_help_after_assistance_is_honoured(client, clock):
    """The learner stays in control: they can ask for more direct help at any time."""
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"})
    more = client.post(f"{BASE}/{sid}/consent", json={"decision": "help_me", "source": "button"}).json()
    assert more["granted"] is True


def test_refresh_restores_pending_consent(client, clock):
    """A refreshed page (REST snapshot) still shows the open request."""
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    clock.advance(3)
    recall = client.get(f"{BASE}/{sid}").json()["recall"]
    assert recall["pending_consent"]["attempt"] == 1
    assert recall["pending_consent"]["attempt_limit"] == 2
    assert recall["pending_consent"]["prompt"]
    assert recall["pending_consent"]["elapsed_at_request"] == 15


def test_websocket_disconnect_during_request_neither_grants_nor_loses_it(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "ASSISTANT_SPEECH_STARTED"})  # the request is being read aloud…
        sync(ws)
    finally:
        ws.__exit__(None, None, None)  # …and the tab drops mid-sentence.

    # The hold is released on disconnect, so the timer does not freeze forever,
    # and the disconnect is not treated as an answer.
    clock.advance(5)
    state = client.get(f"{BASE}/{sid}").json()
    assert state["state"] == "REQUESTING_CONSENT"
    assert state["recall"]["timer_held"] is False
    assert "CONSENT_GRANTED" not in timeline(client, sid)

    # Reconnecting gets a snapshot that still carries the open request.
    ws = open_socket(client, sid)
    try:
        ws.send_json({"type": "PING"})
        msgs = []
        while (m := ws.receive_json()).get("type") != "PONG":
            msgs.append(m)
    finally:
        ws.__exit__(None, None, None)
    assert client.get(f"{BASE}/{sid}").json()["recall"]["pending_consent"]["attempt"] == 1


def test_unanswered_requests_and_timeout_never_assist(client, clock):
    sid = create(
        client,
        learning_pace="quick",
        thinking_interval_seconds=15,
        permission_request_limit=2,
        timeout_behavior="continue_waiting",
    )["id"]
    stall(client, clock, sid)
    for _ in range(60):  # far past T_max = 45 s
        clock.advance(5)
        client.get(f"{BASE}/{sid}")
    kinds = timeline(client, sid)
    assert kinds.count("CONSENT_REQUESTED") == 2  # never beyond the limit
    assert "INTERVENTION_STARTED" not in kinds and "CONSENT_GRANTED" not in kinds


def test_complete_while_requesting_consent(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    done = client.post(f"{BASE}/{sid}/complete").json()
    assert done["session"]["status"] == "completed" and done["session"]["state"] == "COMPLETED"
    clock.advance(120)
    client.get(f"{BASE}/{sid}")
    after = client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"})
    assert after.status_code == 409  # a completed session cannot be granted help
    kinds = timeline(client, sid)
    assert kinds.count("CONSENT_REQUESTED") == 1 and "INTERVENTION_STARTED" not in kinds


def test_complete_while_teach_back(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"})
    assert client.get(f"{BASE}/{sid}").json()["state"] == "TEACH_BACK"
    done = client.post(f"{BASE}/{sid}/complete").json()
    assert done["session"]["state"] == "COMPLETED"
    report = client.get(f"{BASE}/{sid}/report").json()
    assert report["interventions"]["granted"] == 1


def test_pause_during_request_freezes_and_resume_restarts_cleanly(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    assert client.post(f"{BASE}/{sid}/pause").json()["session"]["state"] == "PAUSED"
    clock.advance(600)
    assert client.get(f"{BASE}/{sid}").json()["state"] == "PAUSED"
    resumed = client.post(f"{BASE}/{sid}/resume").json()["session"]
    assert resumed["state"] == "LISTENING"
    assert "CONSENT_GRANTED" not in timeline(client, sid)


def test_learner_resumes_speaking_before_authorization(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    r = client.post(
        f"{BASE}/{sid}/speech",
        json={"text": "Oh right, the chloroplast absorbs light energy to make glucose from carbon dioxide and water."},
    ).json()
    assert r["session"]["state"] == "LISTENING"
    assert "INTERVENTION_STARTED" not in timeline(client, sid)


def test_help_me_during_open_consent_counts_only_as_direct_request(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)  # opens REQUESTING_CONSENT
    r = client.post(f"{BASE}/{sid}/speech", json={"text": "help me"}).json()
    assert r["session"]["state"] == "TEACH_BACK"
    report = client.get(f"{BASE}/{sid}/report").json()
    assert report["interventions"]["consent_requests"] == 1
    assert report["interventions"]["granted"] == 0
    assert report["interventions"]["direct_requests"] == 1


def test_timeout_auto_explain_is_not_counted_as_a_learner_request(client, clock):
    """At T_max with "explain automatically", the explanation is recorded as automatic.

    The learner declined and then stayed silent, so the report must not claim
    they said yes or asked directly.
    """
    sid = create(
        client,
        learning_pace="quick",
        thinking_interval_seconds=15,
        permission_request_limit=2,
        timeout_behavior="auto_explain",
    )["id"]
    stall(client, clock, sid)
    client.post(f"{BASE}/{sid}/consent", json={"decision": "no", "source": "button"})
    for _ in range(12):  # past T_max = 45 s
        clock.advance(5)
        client.get(f"{BASE}/{sid}")
    assert "INTERVENTION_STARTED" in timeline(client, sid)
    iv = client.get(f"{BASE}/{sid}/report").json()["interventions"]
    assert iv["auto_explanations"] == 1
    assert iv["direct_requests"] == 0
    assert iv["granted"] == 0


def test_scaffold_message_names_the_level_given(client, clock):
    """The transcript label must match the assistance level recorded for the turn."""
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    stall(client, clock, sid)
    client.post(f"{BASE}/{sid}/consent", json={"decision": "yes", "source": "button"})
    report = client.get(f"{BASE}/{sid}/report").json()
    (level,) = [int(k) for k, n in report["interventions"]["assistance_levels"].items() if n]
    kinds = {1: "scaffold_socratic", 2: "scaffold_hint", 3: "scaffold_partial", 4: "scaffold_full"}
    messages = client.get(f"{BASE}/{sid}").json()["messages"]
    assert [m["kind"] for m in messages if m["kind"] and m["kind"].startswith("scaffold")] == [kinds[level]]
