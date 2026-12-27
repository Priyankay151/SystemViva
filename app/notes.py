"""Reads a photo of handwritten design notes with Sarvam Document AI.

It reads words, not arrows, so the learner checks the text before it is used. We never store the photo, but Document
AI keeps it for 8 days, and the page says so before anyone uploads one.
"""
import html
import os
import re
import time

from .interpreter import mode, sarvam_failure

MAX_PHOTO_BYTES = 4 * 1024 * 1024
MAX_TEXT = 1000  # what the design box holds
WAIT_SECONDS = 45
CHECK_EVERY = 1.0
FINISHED = {"completed", "partially_completed", "failed", "rejected"}


class NotesError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def check_photo(photo: bytes) -> None:
    """Refuse a bad photo before it costs anything. The browser always sends JPEG."""
    if mode() != "sarvam":
        raise NotesError("Reading photos needs a Sarvam key. You can type your design instead.", 503)
    if len(photo) > MAX_PHOTO_BYTES:
        raise NotesError("The photo is too large. Try a smaller one.", 413)
    if not photo.startswith(b"\xff\xd8\xff"):
        raise NotesError("This file isn't a photo I can read. Try a JPEG or PNG.", 415)


def read_notes(photo: bytes, language: str = "en-IN") -> str:
    check_photo(photo)
    from sarvamai import SarvamAI

    documents = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=30).doc_ai
    try:
        job = documents.parse(file=[("notes.jpg", photo, "image/jpeg")], language=language, content_type="mixed",
                              output_format="json")
        status, give_up = "pending", time.monotonic() + WAIT_SECONDS
        while status not in FINISHED:
            if time.monotonic() > give_up:
                raise NotesError("Reading the photo took too long. Try again, or type your design.", 504)
            time.sleep(CHECK_EVERY)
            status = documents.get_status(job.job_id).status
        if status in ("failed", "rejected"):
            raise NotesError("The photo couldn't be read. Try a clearer one, or type your design.", 422)
        result = documents.get_results(job.job_id)
        blocks = [block for document in result.documents for page in document.pages
                  for block in sorted(page.blocks, key=lambda b: b.reading_order or 0)]
        text = "\n".join(block.text or "" for block in blocks)
    except NotesError:
        raise
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Document AI call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise NotesError(sarvam_failure(error)) from error
    text = html.unescape(re.sub(r"<[^>\n]*>", " ", text.replace("->", "→"))).replace("→", "->")  # tables arrive as HTML
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())
    text = "\n".join(line for line in lines if line)[:MAX_TEXT]
    if not text:
        raise NotesError("I couldn't find any words in the photo. Try a clearer one, or type your design.", 422)
    return text
