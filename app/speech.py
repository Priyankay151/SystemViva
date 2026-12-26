"""Speech to text with Saaras, and the interviewer's voice with Bulbul.

The learner's audio is passed straight through and never stored or logged. The interviewer's recent
lines are kept in memory, so hearing the same line again costs nothing.
"""
import base64
import hashlib
import hmac
import os
import secrets
from collections import OrderedDict

from .interpreter import mode, sarvam_failure

MODEL = "saaras:v4"
MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 30  # Saaras refuses anything longer
# What browsers record: Chrome and Firefox use WebM or Ogg, Safari uses MP4.
AUDIO_TYPES = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg"}
# Saaras allows up to 50 terms of up to 64 characters. They help but guarantee nothing.
KEYTERMS = [
    "Redis", "Kafka", "RabbitMQ", "Memcached", "PostgreSQL", "MySQL", "MongoDB", "Cassandra", "DynamoDB", "S3",
    "CDN", "Nginx", "WebSocket", "API", "load balancer", "app server", "cache", "database", "queue", "worker",
    "storage", "client", "replica", "read replica", "sharding", "shard", "partition", "consistent hashing",
    "rate limiter", "failover", "throughput", "latency", "message broker", "microservice", "URL shortener",
]


class SpeechError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def check_recording(audio: bytes, content_type: str) -> str:
    """Refuse a bad recording before it costs anything. Returns the audio type."""
    if mode() != "sarvam":
        raise SpeechError("Voice needs a Sarvam key. You can type your design instead.", 503)
    kind = content_type.split(";")[0].strip().lower()
    if kind not in AUDIO_TYPES:
        raise SpeechError("This audio format is not supported. You can type your design instead.", 415)
    if not audio:
        raise SpeechError("The recording was empty. Try again.", 422)
    if len(audio) > MAX_AUDIO_BYTES:
        raise SpeechError("The recording is too large. Keep it under 28 seconds.", 413)
    return kind


def transcribe(audio: bytes, content_type: str, language: str = "en-IN") -> tuple[str, float]:
    """Returns the text and the length of the recording in seconds."""
    kind = check_recording(audio, content_type)
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.speech_to_text.transcribe(
            file=(f"speech.{AUDIO_TYPES[kind]}", audio, kind),
            # codemix keeps English terms in English letters, as people write them.
            model=MODEL, mode="transcribe" if language == "en-IN" else "codemix", language_code=language,
            keyterms=KEYTERMS,
            timestamp_granularity="segment",  # tells us the length, which the browser could lie about
        )
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Saaras call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise SpeechError(sarvam_failure(error)) from error
    ends = [segment.end for segment in getattr(response, "segments", None) or [] if segment.end]
    seconds = min(max(ends), MAX_SECONDS) if ends else MAX_SECONDS
    text = (response.transcript or "").strip()
    if not text:
        raise SpeechError("I didn't hear any words. Try again, closer to the microphone.", 422)
    return text, seconds


VOICE_MODEL = "bulbul:v4-flash"
SPEAKER = "simran_en_therapist"  # a softer voice than simran_en_edtech
# Voices made for each language. Malayalam and Odia have none in v4 Flash, so they use SPEAKER.
SPEAKERS = {"hi-IN": "simran_hi_conversation", "bn-IN": "roopa_bn_conversational", "gu-IN": "pooja_gu_conversational",
            "kn-IN": "chaitra_kn_conversation", "mr-IN": "ishita_mr_conversational", "pa-IN": "anand_pa_conversation",
            "ta-IN": "gokul_ta_narration", "te-IN": "kavitha_te_conversation"}
MAX_SPOKEN = 300  # characters
_SECRET = secrets.token_bytes(32)  # new on every start, so old signatures stop working
# First letter of each Indian script. Every block is 128 letters long. Marathi shares Devanagari with Hindi.
_SCRIPTS = {0x0900: "hi-IN", 0x0980: "bn-IN", 0x0A00: "pa-IN", 0x0A80: "gu-IN", 0x0B00: "od-IN",
            0x0B80: "ta-IN", 0x0C00: "te-IN", 0x0C80: "kn-IN", 0x0D00: "ml-IN"}


def shorten(text: str) -> str:
    """Keep a reply short enough to speak, cutting between words."""
    text = " ".join(text.split())
    return text if len(text) <= MAX_SPOKEN else text[:MAX_SPOKEN - 1].rsplit(" ", 1)[0] + "…"


def sign(text: str) -> str:
    """Marks a line as written by this server. Without this, anyone could spend our credits on their own text."""
    return hmac.new(_SECRET, text.encode(), hashlib.sha256).hexdigest()


def language_of(text: str, chosen: str = "en-IN") -> str:
    """The Indian script used most, or English if there is none. The chosen language separates Marathi from Hindi."""
    blocks = [ord(c) // 128 * 128 for c in text]
    found = [b for b in blocks if b in _SCRIPTS]
    language = _SCRIPTS[max(set(found), key=found.count)] if found else "en-IN"
    return "mr-IN" if (language, chosen) == ("hi-IN", "mr-IN") else language


def check_line(text: str, signature: str) -> None:
    """Refuse anything this server did not write."""
    if mode() != "sarvam":
        raise SpeechError("The interviewer's voice needs a Sarvam key.", 503)
    if not hmac.compare_digest(sign(text).encode(), signature.encode()):
        raise SpeechError("This line can't be spoken any more. Send your design again.", 403)


_recent: OrderedDict[tuple[str, str], bytes] = OrderedDict()  # audio of recent lines, so repeats are free


def is_free(text: str, chosen: str = "en-IN") -> bool:
    return (text, language_of(text, chosen)) in _recent


def speak(text: str, signature: str, chosen: str = "en-IN") -> bytes:
    """Return MP3 audio for a line this server wrote."""
    check_line(text, signature)
    line = (text, language_of(text, chosen))
    if line not in _recent:
        audio = _voice(*line)
        _recent[line] = audio
        if len(_recent) > 100:
            _recent.popitem(last=False)
        return audio
    return _recent[line]


def _voice(text: str, language: str) -> bytes:
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.text_to_speech.convert(
            text=text, model=VOICE_MODEL, speaker=SPEAKERS.get(language, SPEAKER), language_code=language,
            output_audio_codec="mp3")
        audio = b"".join(base64.b64decode(part) for part in response.audios)
    except Exception as error:
        print(f"Bulbul call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise SpeechError(sarvam_failure(error)) from error
    if not audio:
        raise SpeechError("Sarvam sent no audio for this line.")
    return audio
