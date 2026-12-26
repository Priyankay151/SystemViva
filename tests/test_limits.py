"""Usage limits. Sarvam is always replaced by a stand-in, so these tests spend no credits."""
import base64
from datetime import date
from types import SimpleNamespace as NS

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import interpreter, limits as rules, speech
from app.limits import LimitReached, Limits
from app.main import app

WEBM = {"Content-Type": "audio/webm"}
DESIGN = {"text": "client, app, database"}


@pytest.fixture
def sarvam(monkeypatch):
    fake = NS(calls=[], seconds=10.0)

    def used(name, answer):
        return lambda **kwargs: fake.calls.append(name) or answer()

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(interpreter, "ask_sarvam", lambda messages: fake.calls.append("design") or
                        '{"add_parts":[{"id":"app","type":"service"}],"reply":"Go on"}')
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: NS(
        speech_to_text=NS(transcribe=used("listen", lambda: NS(transcript="hi", segments=[NS(end=fake.seconds)]))),
        text_to_speech=NS(convert=used("speak", lambda: NS(audios=[base64.b64encode(b"mp3").decode()]))),
        decisions=NS(create=used("judge", lambda: NS(answers={"effect": NS(noul=1), "cause": NS(noul=1)})))))
    speech._recent.clear()
    yield fake
    speech._recent.clear()


@pytest.fixture
def client():
    return TestClient(app)


def test_after_the_last_turn_the_design_still_works_offline(sarvam, client, monkeypatch):
    monkeypatch.setattr(rules, "MAX_TURNS", 2)
    assert [client.post("/api/say", json=DESIGN).json()["notice"] for _ in range(2)] == ["", ""]
    said = client.post("/api/say", json=DESIGN).json()
    assert "basic mode" in said["notice"] and len(said["graph"]["nodes"]) == 3
    judged = client.post("/api/judge", json={"graph": said["graph"], "answer": "x"})
    assert judged.status_code == 429
    assert sarvam.calls == ["design"] * 2
    assert TestClient(app).post("/api/say", json=DESIGN).json()["notice"] == ""  # someone else is unaffected


def test_voice_counts_the_real_length_not_what_the_browser_says(sarvam, client, fresh_limits):
    sarvam.seconds = 100.0  # never trusted past the 30 seconds Saaras allows
    assert client.post("/api/transcribe", content=b"a", headers=WEBM).status_code == 200
    assert next(iter(fresh_limits.sessions.values())).audio == 30
    sarvam.seconds = 10.0
    for _ in range(25):
        client.post("/api/transcribe", content=b"a", headers=WEBM)
    refused = client.post("/api/transcribe", content=b"a", headers=WEBM)
    assert refused.status_code == 429 and "keep typing" in refused.json()["detail"]
    assert next(iter(fresh_limits.sessions.values())).audio <= rules.MAX_AUDIO_SECONDS


def test_bad_recordings_and_repeated_lines_cost_nothing(sarvam, client, fresh_limits):
    client.post("/api/transcribe", content=b"", headers=WEBM)
    client.post("/api/speak", json={"text": "Hi", "signature": "wrong"})
    assert fresh_limits.spent == 0
    line = {"text": "Hello", "signature": speech.sign("Hello")}
    for _ in range(3):
        assert client.post("/api/speak", json=line).status_code == 200
    assert fresh_limits.spent == pytest.approx(5 * rules.PER_SPOKEN_CHAR)


def test_the_daily_cap_stops_every_product_for_everyone(sarvam, client, monkeypatch):
    monkeypatch.setenv("DAILY_CREDITS", "0")
    said = client.post("/api/say", json=DESIGN).json()
    assert "used up" in said["notice"] and len(said["graph"]["nodes"]) == 3
    assert client.post("/api/transcribe", content=b"a", headers=WEBM).status_code == 429
    assert client.post("/api/speak", json={"text": "Hi", "signature": speech.sign("Hi")}).status_code == 429
    assert client.post("/api/judge", json={"graph": said["graph"], "answer": "x"}).status_code == 429
    assert sarvam.calls == []
    assert client.post("/api/attack", json={"graph": said["graph"]}).status_code == 200  # free parts keep working


def test_new_sessions_cannot_get_around_the_daily_cap(monkeypatch):
    monkeypatch.setenv("DAILY_CREDITS", "1")
    limits = Limits()
    with pytest.raises(LimitReached):
        for i in range(100):
            limits.spend(f"session-{i}", turns=1, credits=0.1)
    assert limits.spent <= 1


def test_a_new_day_starts_from_zero(monkeypatch):
    limits = Limits()
    monkeypatch.setattr(rules, "today", lambda: date(2026, 12, 27))
    limits.spend("a", turns=25, credits=99)
    with pytest.raises(LimitReached):
        limits.spend("a", turns=1)
    monkeypatch.setattr(rules, "today", lambda: date(2026, 12, 28))
    limits.spend("a", turns=1, credits=50)
    assert limits.spent == 50


@pytest.mark.parametrize("value, cap", [("40", 40), ("", 100), ("lots", 100), ("-5", 0)])
def test_a_typo_never_removes_the_cap(monkeypatch, value, cap):
    monkeypatch.setenv("DAILY_CREDITS", value)
    assert rules.daily_cap() == cap


def test_old_sessions_are_forgotten_so_memory_stays_small(monkeypatch):
    monkeypatch.setattr(rules, "MAX_SESSIONS", 3)
    limits = Limits()
    for i in range(10):
        limits.spend(str(i), turns=1)
    assert list(limits.sessions) == ["7", "8", "9"]


def test_the_cookie_is_random_and_private(client):
    cookie = client.get("/").headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    assert "Secure" in TestClient(app).get("/", headers={"x-forwarded-proto": "https"}).headers["set-cookie"]
    assert "set-cookie" not in client.get("/").headers
