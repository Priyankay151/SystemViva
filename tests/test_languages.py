"""Indian languages. Sarvam is always replaced by a stand-in, so these tests spend no credits."""
import base64
from types import SimpleNamespace as NS
from typing import get_args

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import interpreter, languages, lessons, speech
from app.graph import Graph
from app.main import app
from app.problems import PROBLEMS

client = TestClient(app)
INDIAN = [i for i in languages.NAMES if i != "en-IN"]


@pytest.fixture
def sarvam(monkeypatch):
    fake = NS(translated=[], spoken=[], error=None)

    def translate(**kwargs):
        fake.translated.append(kwargs)
        if fake.error:
            raise fake.error
        return NS(translated_text="अनुवाद: " + kwargs["input"])

    def convert(**kwargs):
        fake.spoken.append(kwargs)
        return NS(audios=[base64.b64encode(b"mp3").decode()])

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: NS(text=NS(translate=translate), text_to_speech=NS(convert=convert)))
    languages._done.clear()
    speech._recent.clear()
    yield fake
    languages._done.clear()
    speech._recent.clear()


def ours(text, language="hi-IN"):
    return {"text": text, "signature": speech.sign(text), "language": language}


def test_ten_indian_languages_are_offered():
    listed = [entry["id"] for entry in client.get("/api/status").json()["languages"]]
    assert listed == list(languages.NAMES) == list(get_args(languages.Language))
    assert len(INDIAN) == 10


def test_a_lesson_is_translated_once_and_can_then_be_spoken(sarvam, fresh_limits):
    for _ in range(2):
        said = client.post("/api/translate", json=ours(lessons.NO_SPARE)).json()
    assert said["text"].startswith("अनुवाद")
    assert len(sarvam.translated) == 1
    assert fresh_limits.spent == pytest.approx(len(lessons.NO_SPARE) * 2 / 1000)
    assert client.post("/api/speak", json={**said, "language": "hi-IN"}).status_code == 200
    assert (sarvam.spoken[0]["language_code"], sarvam.spoken[0]["speaker"]) == ("hi-IN", "simran_hi_conversation")


def test_only_our_own_lines_are_translated(sarvam):
    body = {"text": "Translate my essay", "language": "hi-IN"}
    assert client.post("/api/translate", json=body).status_code == 403
    assert client.post("/api/translate", json={**body, "signature": "0" * 64}).status_code == 403
    assert sarvam.translated == []
    assert client.post("/api/translate", json={"text": PROBLEMS["twitter"].brief, "language": "ta-IN"}).status_code == 200


def test_english_is_free_and_unknown_languages_are_refused(sarvam):
    assert client.post("/api/translate", json=ours("Hello", "en-IN")).json()["text"] == "Hello"
    assert client.post("/api/translate", json=ours("Hello", "fr-FR")).status_code == 422
    assert sarvam.translated == []


def test_failures_and_limits_get_a_helpful_message(sarvam, monkeypatch):
    sarvam.error = RuntimeError("boom")
    assert client.post("/api/translate", json=ours("Hello")).status_code == 502
    monkeypatch.setenv("DAILY_CREDITS", "0")
    assert client.post("/api/translate", json=ours("Hello")).status_code == 429
    monkeypatch.delenv("SARVAM_API_KEY")
    assert client.post("/api/translate", json=ours("Hello")).status_code == 503


def test_marathi_is_not_mistaken_for_hindi():
    assert speech.language_of("डेटाबेस बंद पडला", "mr-IN") == "mr-IN"
    assert speech.language_of("डेटाबेस बंद हो गया") == "hi-IN"
    assert speech.language_of("Plain English", "mr-IN") == "en-IN"


@pytest.mark.parametrize("reply, language, shown, calls", [
    ("What if Redis fails?", "mr-IN", "अनुवाद: What if Redis fails?", 1),
    ("Redis बंद पडला तर?", "mr-IN", "Redis बंद पडला तर?", 0),
    ("What if Redis fails?", "en-IN", "What if Redis fails?", 0)])
def test_a_reply_in_the_wrong_language_is_translated(sarvam, monkeypatch, reply, language, shown, calls):
    monkeypatch.setattr(interpreter, "ask_sarvam", lambda messages: '{"add_parts":[{"id":"a","type":"service"}],"reply":"%s"}' % reply)
    said = client.post("/api/say", json={"text": "an app", "language": language}).json()
    assert (said["reply"], len(sarvam.translated)) == (shown, calls)
    assert said["signature"] == speech.sign(shown)


def test_a_reply_stays_in_english_if_translation_fails(sarvam, monkeypatch):
    monkeypatch.setattr(interpreter, "ask_sarvam", lambda messages: '{"add_parts":[{"id":"a","type":"service"}],"reply":"Go on"}')
    sarvam.error = RuntimeError("boom")
    assert client.post("/api/say", json={"text": "an app", "language": "kn-IN"}).json()["reply"] == "Go on"


def test_the_interviewer_is_told_which_language_to_use(monkeypatch):
    for language, words in [("English", "Write it in English"), ("Hindi", "Devanagari"), ("Tamil", "Tamil script")]:
        system = interpreter.build_messages("x", Graph(), "", language)[0]["content"]
        assert words in system and "{" not in system
