"""Reading photos. Document AI is always replaced by a stand-in, so these tests spend no credits."""
from types import SimpleNamespace as NS

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import notes
from app.limits import MAX_PHOTOS
from app.main import app

client = TestClient(app)
PHOTO = b"\xff\xd8\xff" + b"0" * 100


@pytest.fixture
def documents(monkeypatch):
    fake = NS(jobs=[], statuses=["running", "completed"], blocks=["users -> load balancer"], error=None)

    def parse(**kwargs):
        fake.jobs.append(kwargs)
        if fake.error:
            raise fake.error
        return NS(job_id="job")

    def results(job_id):
        blocks = [NS(text=t, reading_order=i) for i, t in enumerate(fake.blocks)]
        return NS(documents=[NS(pages=[NS(blocks=blocks[::-1])])])

    api = NS(parse=parse, get_results=results,
             get_status=lambda job_id: NS(status=fake.statuses.pop(0) if len(fake.statuses) > 1 else fake.statuses[0]))
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(notes, "CHECK_EVERY", 0)
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: NS(doc_ai=api))
    return fake


def send(photo=PHOTO, language="en-IN"):
    return client.post(f"/api/read-notes?language={language}", content=photo, headers={"Content-Type": "image/jpeg"})


def test_reads_blocks_in_order(documents):
    documents.blocks = ["users -> load balancer\n\nload  balancer -> 2 app servers", "app servers -> Redis"]
    assert send(language="hi-IN").json()["text"] == (
        "users -> load balancer\nload balancer -> 2 app servers\napp servers -> Redis")
    assert documents.jobs[0]["language"] == "hi-IN"
    assert documents.jobs[0]["file"][0] == ("notes.jpg", PHOTO, "image/jpeg")


def test_tables_become_plain_text_and_long_notes_are_cut(documents):
    documents.blocks = ["<table><tr><td>Redis</td><td>cache &amp; more</td></tr></table>"]
    assert send().json()["text"] == "Redis cache & more"
    documents.blocks = ["x" * 5000]
    assert len(send().json()["text"]) == notes.MAX_TEXT


@pytest.mark.parametrize("photo, status", [(b"", 415), (b"%PDF-1.7", 415), (PHOTO + b"0" * notes.MAX_PHOTO_BYTES, 413)])
def test_bad_files_never_reach_sarvam(documents, photo, status):
    assert send(photo).status_code == status
    assert documents.jobs == []


@pytest.mark.parametrize("statuses, blocks, status", [
    (["failed"], ["x"], 422), (["rejected"], ["x"], 422), (["completed"], [" "], 422), (["partially_completed"], ["x"], 200)])
def test_unreadable_photos(documents, statuses, blocks, status):
    documents.statuses, documents.blocks = statuses, blocks
    assert send().status_code == status


def test_gives_up_waiting(documents, monkeypatch):
    documents.statuses = ["running"]
    monkeypatch.setattr(notes, "WAIT_SECONDS", -1)
    assert send().status_code == 504


def test_limits_failures_and_offline(documents, monkeypatch):
    documents.error = RuntimeError("boom")
    for _ in range(MAX_PHOTOS):
        assert send().status_code == 502
    assert send().status_code == 429
    assert len(documents.jobs) == MAX_PHOTOS
    monkeypatch.delenv("SARVAM_API_KEY")
    assert send().status_code == 503
