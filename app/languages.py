"""The languages a learner can use, and translation of our own lines with Sarvam Translate."""
import os
from collections import OrderedDict
from typing import Literal

from .interpreter import mode, sarvam_failure

Language = Literal["en-IN", "hi-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"]
ENGLISH = "en-IN"
NAMES = {  # id: (English name, own name)
    "en-IN": ("English", "English"), "hi-IN": ("Hindi", "हिन्दी"), "bn-IN": ("Bengali", "বাংলা"),
    "gu-IN": ("Gujarati", "ગુજરાતી"), "kn-IN": ("Kannada", "ಕನ್ನಡ"), "ml-IN": ("Malayalam", "മലയാളം"),
    "mr-IN": ("Marathi", "मराठी"), "od-IN": ("Odia", "ଓଡ଼ିଆ"), "pa-IN": ("Punjabi", "ਪੰਜਾਬੀ"),
    "ta-IN": ("Tamil", "தமிழ்"), "te-IN": ("Telugu", "తెలుగు"),
}
MODEL = "mayura:v1"
MODE = "modern-colloquial"  # everyday speech, which keeps terms like "load balancer" in English

_done: OrderedDict[tuple[str, str], str] = OrderedDict()  # our own lines only, so repeats are free


class TranslationError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def is_translated(text: str, language: str) -> bool:
    return language == ENGLISH or (text, language) in _done


def translate(text: str, language: str) -> str:
    if language == ENGLISH:
        return text
    if mode() != "sarvam":
        raise TranslationError("Other languages need a Sarvam key.", 503)
    if (text, language) in _done:
        return _done[text, language]
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.text.translate(
            input=text, source_language_code=ENGLISH, target_language_code=language, model=MODEL, mode=MODE)
    except Exception as error:
        print(f"Translate call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise TranslationError(sarvam_failure(error)) from error
    translated = (response.translated_text or "").strip()
    if not translated:
        raise TranslationError("Sarvam sent no translation for this line.")
    _done[text, language] = translated
    if len(_done) > 2000:
        _done.popitem(last=False)
    return translated
