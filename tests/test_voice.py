"""The interviewer's voice. Bulbul is always replaced by a stand-in, so these tests spend no credits."""
import base64
from types import SimpleNamespace

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import interpreter, speech
from app.main import app

client = TestClient(app)


@pytest.fixture
def bulbul(monkeypatch):
    fake = SimpleNamespace(calls=[], audios=[base64.b64encode(b"mp3").decode()], error=None)

    def convert(**kwargs):
        fake.calls.append(kwargs)
        if fake.error:
            raise fake.error
        return SimpleNamespace(audios=fake.audios)

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(interpreter, "with_sarvam", lambda text, graph, problem: interpreter.offline(text, graph))
    monkeypatch.setattr(sarvamai, "SarvamAI",
                        lambda **_: SimpleNamespace(text_to_speech=SimpleNamespace(convert=convert)))
    speech._voice.cache_clear()
    yield fake
    speech._voice.cache_clear()


def line(text):
    return {"text": text, "signature": speech.sign(text)}


def test_a_reply_can_be_spoken_and_is_paid_for_once(bulbul):
    said = client.post("/api/say", json={"text": "client, app, database"}).json()
    body = {"text": said["reply"], "signature": said["signature"]}
    for _ in range(2):
        response = client.post("/api/speak", json=body)
        assert (response.status_code, response.content) == (200, b"mp3")
        assert response.headers["content-type"] == "audio/mpeg"
    assert len(bulbul.calls) == 1
    call = bulbul.calls[0]
    assert (call["text"], call["model"], call["language_code"]) == (said["reply"], "bulbul:v4-flash", "en-IN")


@pytest.mark.parametrize("signature", ["", "0" * 64, "é", speech.sign("Another line")])
def test_text_we_did_not_write_is_never_spoken(bulbul, signature):
    response = client.post("/api/speak", json={"text": "Read my essay aloud", "signature": signature})
    assert response.status_code == 403
    assert bulbul.calls == []


def test_long_replies_are_cut_between_words(bulbul):
    short = speech.shorten("word " * 200)
    assert len(short) <= speech.MAX_SPOKEN and short.endswith("word…")
    assert client.post("/api/speak", json=line(short)).status_code == 200
    assert client.post("/api/speak", json=line("x" * 301)).status_code == 422


def test_failures_get_a_helpful_message_and_are_not_cached(bulbul):
    bulbul.error = RuntimeError("boom")
    bulbul.error.status_code = 429
    response = client.post("/api/speak", json=line("Hello"))
    assert response.status_code == 502 and "Too many requests" in response.json()["detail"]
    bulbul.error = None
    assert client.post("/api/speak", json=line("Hello")).status_code == 200
    bulbul.audios = []
    assert client.post("/api/speak", json=line("Nothing")).status_code == 502


def test_without_a_key_there_is_no_voice(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    assert client.post("/api/speak", json=line("Hello")).status_code == 503


@pytest.mark.parametrize("text, language", [
    ("What if Redis fails?", "en-IN"), ("अगर Redis बंद हो जाए तो?", "hi-IN"), ("Redis செயலிழந்தால் என்ன?", "ta-IN"),
    ("", "en-IN")])
def test_the_voice_language_follows_the_script(text, language):
    assert speech.language_of(text) == language
