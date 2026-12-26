"""Voice input. Sarvam is always replaced by a stand-in, so these tests spend no credits."""
from types import SimpleNamespace

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import speech
from app.main import app

client = TestClient(app)
WEBM = {"Content-Type": "audio/webm;codecs=opus"}


@pytest.fixture
def saaras(monkeypatch):
    """Records each call and returns `transcript`, or raises `error` if it is set."""
    fake = SimpleNamespace(calls=[], transcript="Add a Redis cache", error=None, segments=None)

    def transcribe(**kwargs):
        fake.calls.append(kwargs)
        if fake.error:
            raise fake.error
        return SimpleNamespace(transcript=fake.transcript, segments=fake.segments)

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvamai, "SarvamAI",
                        lambda **_: SimpleNamespace(speech_to_text=SimpleNamespace(transcribe=transcribe)))
    return fake


def test_recording_becomes_text(saaras):
    response = client.post("/api/transcribe?language=hi-IN", content=b"audio", headers=WEBM)
    assert response.json() == {"text": "Add a Redis cache"}
    call = saaras.calls[0]
    assert call["file"] == ("speech.webm", b"audio", "audio/webm")
    assert (call["model"], call["mode"], call["language_code"]) == ("saaras:v4", "transcribe", "hi-IN")


@pytest.mark.parametrize("header, sent", [
    ("audio/ogg; codecs=opus", ("speech.ogg", b"audio", "audio/ogg")),  # Firefox
    ("audio/mp4", ("speech.mp4", b"audio", "audio/mp4")),  # Safari
])
def test_other_browsers_formats_are_accepted(saaras, header, sent):
    assert client.post("/api/transcribe", content=b"audio", headers={"Content-Type": header}).status_code == 200
    assert saaras.calls[0]["file"] == sent


def test_keyterms_fit_the_saaras_limits():
    assert len(speech.KEYTERMS) == len(set(speech.KEYTERMS)) <= 50
    assert all(len(term) <= 64 for term in speech.KEYTERMS)


@pytest.mark.parametrize("url, body, headers, status", [
    ("/api/transcribe", b"", WEBM, 422),
    ("/api/transcribe", b"x" * (speech.MAX_AUDIO_BYTES + 1), WEBM, 413),
    ("/api/transcribe", b"hello", {"Content-Type": "text/plain"}, 415),
    ("/api/transcribe?language=xx-XX", b"audio", WEBM, 422),
])
def test_bad_recordings_never_reach_sarvam(saaras, url, body, headers, status):
    assert client.post(url, content=body, headers=headers).status_code == status
    assert saaras.calls == []


def test_silence_gets_a_helpful_message(saaras):
    saaras.transcript = "  "
    response = client.post("/api/transcribe", content=b"audio", headers=WEBM)
    assert response.status_code == 422
    assert "didn't hear" in response.json()["detail"]


def test_sarvam_failure_gets_a_helpful_message(saaras):
    saaras.error = RuntimeError("boom")
    saaras.error.status_code = 402
    response = client.post("/api/transcribe", content=b"audio", headers=WEBM)
    assert response.status_code == 502
    assert "credits have run out" in response.json()["detail"]


def test_without_a_key_voice_points_to_typing(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    response = client.post("/api/transcribe", content=b"audio", headers=WEBM)
    assert response.status_code == 503
    assert "type" in response.json()["detail"]
