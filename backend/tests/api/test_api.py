"""HTTP API tests against the real app with in-memory test doubles."""

import pytest

from app.core.config import Settings
from app.core.security import CurrentUser, authenticate_token


def create(client, topic="biology-photosynthesis", **settings):
    body = {"topic_id": topic}
    if settings:
        body["settings"] = settings
    r = client.post("/api/v1/learning/sessions", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_health_endpoints(client):
    assert client.get("/health").json()["status"] == "ok"
    detail = client.get("/api/v1/health").json()
    assert detail["database_backend"] == "memory"
    assert detail["ai_provider"] == "mock"
    assert detail["checks"]["database"] == "ok"


def test_auth_session_dev_mode(client):
    body = client.post("/api/v1/auth/session").json()
    assert body["is_development_user"] is True
    assert body["auth_mode"] == "development"


def test_preferences_roundtrip_and_validation(client):
    assert client.get("/api/v1/preferences").json()["thinking_interval_seconds"] == 45
    prefs = {
        "preferred_language": "en-GB",
        "learning_pace": "custom",
        "thinking_interval_seconds": 30,
        "permission_request_limit": 3,
        "timeout_behavior": "skip_concept",
        "voice": {"tts_enabled": False, "voice_name": None, "speech_rate": 1.2, "spoken_consent_enabled": True},
    }
    r = client.put("/api/v1/preferences", json=prefs)
    assert r.status_code == 200 and r.json()["max_wait_seconds"] == 120
    assert client.get("/api/v1/preferences").json()["learning_pace"] == "custom"

    bad = {**prefs, "learning_pace": "quick", "thinking_interval_seconds": 30}
    r = client.put("/api/v1/preferences", json=bad)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_topics(client):
    topics = client.get("/api/v1/topics").json()
    assert len(topics) == 3
    detail = client.get("/api/v1/topics/cs-binary-search").json()
    assert detail["concepts"][0]["expected_points"]
    r = client.get("/api/v1/topics/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_full_session_flow(client, clock):
    session = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=1)
    sid = session["id"]
    assert session["state"] == "LISTENING"
    assert session["messages"][0]["role"] == "assistant"

    r = client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "Plants get their food from the soil."})
    body = r.json()
    assert r.status_code == 200
    assert any(e["type"] == "MISCONCEPTION_DETECTED" for e in body["events"])

    r = client.post(
        f"/api/v1/learning/sessions/{sid}/speech",
        json={"text": "Actually, plants take in carbon dioxide and water and use light to make glucose and release oxygen."},
    )
    overview = next(c for c in r.json()["session"]["concepts"] if c["concept_id"] == "photo-overview")
    assert overview["completeness"] == 1.0

    # Learner stalls: "um..." -> THINKING -> consent request at 15 s
    r = client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "and then the chloroplast, um"})
    assert r.json()["session"]["state"] == "THINKING"
    clock.advance(15)
    state = client.get(f"/api/v1/learning/sessions/{sid}").json()
    assert state["state"] == "REQUESTING_CONSENT"
    assert state["recall"]["attempts_made"] == 1

    r = client.post(f"/api/v1/learning/sessions/{sid}/consent", json={"utterance": "yes please", "source": "voice"})
    body = r.json()
    assert body["interpreted"] == "yes" and body["granted"] is True
    assert body["session"]["state"] == "TEACH_BACK"
    assert any(e["type"] == "INTERVENTION_COMPLETED" for e in body["events"])

    assert client.post(f"/api/v1/learning/sessions/{sid}/pause").json()["session"]["status"] == "paused"
    r = client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "hello"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_state"
    assert client.post(f"/api/v1/learning/sessions/{sid}/resume").json()["session"]["state"] == "LISTENING"

    assert client.post(f"/api/v1/learning/sessions/{sid}/complete").json()["session"]["status"] == "completed"
    report = client.get(f"/api/v1/learning/sessions/{sid}/report").json()
    outcomes = {c["concept_id"]: c["outcome"] for c in report["concepts"]}
    assert outcomes["photo-overview"] in ("self_corrected", "independent")
    assert report["interventions"]["consent_requests"] == 1
    assert report["interventions"]["granted"] == 1
    assert report["misconceptions"][0]["resolved"] is True

    timeline = client.get(f"/api/v1/learning/sessions/{sid}/timeline").json()["events"]
    kinds = [e["type"] for e in timeline]
    for expected in (
        "TRANSCRIPT_UPDATED",
        "RECALL_DETECTED",
        "CONSENT_REQUESTED",
        "CONSENT_GRANTED",
        "INTERVENTION_STARTED",
        "SESSION_COMPLETED",
    ):
        assert expected in kinds

    dashboard = client.get("/api/v1/dashboard").json()
    assert dashboard["data_source"] == "live"
    assert dashboard["stats"]["sessions_completed"] == 1


def test_spoken_no_keeps_waiting(client, clock):
    sid = create(client, learning_pace="quick", thinking_interval_seconds=15, permission_request_limit=2)["id"]
    client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "I forgot what it's called"})
    clock.advance(15)
    client.get(f"/api/v1/learning/sessions/{sid}")
    r = client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "no, I'll try"})
    body = r.json()
    assert body["session"]["state"] == "WAITING_AGAIN"
    assert any(e["type"] == "CONSENT_DENIED" for e in body["events"])


def test_report_separates_declined_from_unanswered(client, clock):
    sid = create(
        client,
        learning_pace="quick",
        thinking_interval_seconds=15,
        permission_request_limit=2,
        timeout_behavior="continue_waiting",
    )["id"]
    client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "I forgot what it's called"})
    clock.advance(15)
    client.get(f"/api/v1/learning/sessions/{sid}")
    client.post(f"/api/v1/learning/sessions/{sid}/consent", json={"decision": "no", "source": "button"})
    clock.advance(15)
    client.get(f"/api/v1/learning/sessions/{sid}")  # second request
    clock.advance(15)
    state = client.get(f"/api/v1/learning/sessions/{sid}").json()  # left unanswered -> T_max reached
    assert state["recall"]["timed_out"] is True
    client.post(f"/api/v1/learning/sessions/{sid}/complete")
    iv = client.get(f"/api/v1/learning/sessions/{sid}/report").json()["interventions"]
    assert iv == {**iv, "consent_requests": 2, "granted": 0, "declined": 1, "unanswered": 1}
    assert sum(iv["assistance_levels"].values()) == 0


def test_dashboard_sample_data_is_labelled(client):
    body = client.get("/api/v1/dashboard").json()
    assert body["data_source"] == "sample"
    assert all(s["is_sample"] for s in body["recent_sessions"])


def test_list_sessions_returns_only_real_sessions(client):
    assert client.get("/api/v1/learning/sessions").json() == []
    sid = create(client)["id"]
    listed = client.get("/api/v1/learning/sessions").json()
    assert [s["id"] for s in listed] == [sid]
    assert listed[0]["is_sample"] is False


def test_concept_does_not_advance_mid_recall(client):
    sid = create(client, "physics-newtons-laws")["id"]
    r = client.post(
        f"/api/v1/learning/sessions/{sid}/speech",
        json={
            "text": "An object stays at rest or keeps moving at a constant velocity unless a net force acts on it. That's called... um, I forgot the word."
        },
    )
    body = r.json()
    assert body["session"]["state"] == "THINKING"
    assert body["session"]["current_concept_id"] == "newton-first"
    assert not any(e["type"] == "CONCEPT_ADVANCED" for e in body["events"])

    r = client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "Oh right, it's called inertia."})
    assert r.json()["session"]["current_concept_id"] == "newton-second"


def test_invalid_consent_payload(client):
    sid = create(client)["id"]
    for payload in ({}, {"decision": "unanswered"}, {"utterance": "   "}, {"decision": "maybe"}):
        r = client.post(f"/api/v1/learning/sessions/{sid}/consent", json=payload)
        assert r.status_code == 422, payload


def test_session_ownership_enforced(client, container):
    sid = create(client)["id"]
    other = CurrentUser(id="00000000-0000-4000-8000-0000000000ff", email=None, display_name=None)
    import asyncio

    from app.core.errors import NotFoundError

    with pytest.raises(NotFoundError):
        asyncio.run(container.orchestrator.get_session(other, sid))
    with pytest.raises(NotFoundError):
        asyncio.run(container.reports.build(other, sid))


def test_unknown_session_404(client):
    r = client.get("/api/v1/learning/sessions/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_speech_validation(client):
    sid = create(client)["id"]
    assert client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": ""}).status_code == 422
    assert client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "x" * 4001}).status_code == 422


def test_supabase_mode_requires_token():
    settings = Settings(
        _env_file=None, auth_mode="supabase", supabase_url="https://example.supabase.co", supabase_jwt_secret="s" * 32
    )
    from app.core.errors import AuthenticationError

    with pytest.raises(AuthenticationError):
        authenticate_token(None, settings)
    with pytest.raises(AuthenticationError):
        authenticate_token("not-a-jwt", settings)


def test_supabase_hs256_token_verified():
    import time

    import jwt

    secret = "s" * 32
    settings = Settings(
        _env_file=None, auth_mode="supabase", supabase_url="https://example.supabase.co", supabase_jwt_secret=secret
    )
    token = jwt.encode(
        {
            "sub": "user-1",
            "aud": "authenticated",
            "exp": int(time.time()) + 60,
            "email": "a@b.c",
            "user_metadata": {"full_name": "Ada"},
        },
        secret,
        algorithm="HS256",
    )
    user = authenticate_token(token, settings)
    assert user.id == "user-1" and user.display_name == "Ada" and not user.is_development_user
    expired = jwt.encode({"sub": "u", "aud": "authenticated", "exp": int(time.time()) - 10}, secret, algorithm="HS256")
    from app.core.errors import AuthenticationError

    with pytest.raises(AuthenticationError, match="expired"):
        authenticate_token(expired, settings)


def test_rate_limit(client, container):
    container.speech_limiter.limit = 2
    sid = create(client)["id"]
    codes = [client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": "water"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_completing_a_concept_is_acknowledged(client):
    """Moving on is announced: the learner hears which idea was covered and what is next."""
    sid = create(client, "physics-newtons-laws")["id"]
    client.post(
        f"/api/v1/learning/sessions/{sid}/speech",
        json={
            "text": "An object stays at rest or keeps moving at a constant velocity unless a net force acts on it. That's inertia."
        },
    )
    session = client.get(f"/api/v1/learning/sessions/{sid}").json()
    assert session["current_concept_id"] == "newton-second"
    feedback = [m["text"] for m in session["messages"] if m["kind"] == "feedback"]
    assert len(feedback) == 1
    names = {c["concept_id"]: c["name"] for c in session["concepts"]}
    assert names["newton-first"] in feedback[0] and names["newton-second"] in feedback[0]


def test_concept_done_message_wording():
    from app.orchestrator.session_orchestrator import concept_done_message

    assert concept_done_message(["A"], "B") == "Got it — that covers A. Next, explain B."
    assert concept_done_message(["A", "B", "C"], None).startswith("Got it — that covers A, B and C. That's every idea")


def test_one_answer_can_complete_several_concepts(client):
    """An explanation that covers later ideas too completes all of them at once."""
    sid = create(client, "cs-binary-search")["id"]
    text = (
        "Binary search needs the list to be sorted so we can discard half. Look at the middle element, "
        "compare it with the target and go to the left half or right half, repeat on the remaining half, "
        "and stop when it is found or the range is empty. It is O(log n) because it halves each step, "
        "compared to linear search which is O(n)."
    )
    client.post(f"/api/v1/learning/sessions/{sid}/speech", json={"text": text})
    session = client.get(f"/api/v1/learning/sessions/{sid}").json()
    assert all(c["completeness"] >= 0.7 for c in session["concepts"]), session["concepts"]
    assert session["current_concept_id"] is None
    feedback = [m["text"] for m in session["messages"] if m["kind"] == "feedback"]
    assert len(feedback) == 1 and "every idea" in feedback[0]
    for c in session["concepts"]:
        assert c["name"] in feedback[0]
