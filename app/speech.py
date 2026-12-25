"""Speech to text with Saaras. Audio is passed straight through and never stored or logged."""
import os
from typing import Literal

from .interpreter import mode, sarvam_failure

MODEL = "saaras:v4"
MAX_AUDIO_BYTES = 5 * 1024 * 1024
Language = Literal["en-IN", "hi-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"]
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


def transcribe(audio: bytes, content_type: str, language: str = "en-IN") -> str:
    if mode() != "sarvam":
        raise SpeechError("Voice needs a Sarvam key. You can type your design instead.", 503)
    kind = content_type.split(";")[0].strip().lower()
    if kind not in AUDIO_TYPES:
        raise SpeechError("This audio format is not supported. You can type your design instead.", 415)
    if not audio:
        raise SpeechError("The recording was empty. Try again.", 422)
    if len(audio) > MAX_AUDIO_BYTES:
        raise SpeechError("The recording is too large. Keep it under 28 seconds.", 413)

    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.speech_to_text.transcribe(
            file=(f"speech.{AUDIO_TYPES[kind]}", audio, kind),
            model=MODEL, mode="transcribe", language_code=language, keyterms=KEYTERMS,
        )
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Saaras call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise SpeechError(sarvam_failure(error)) from error
    text = (response.transcript or "").strip()
    if not text:
        raise SpeechError("I didn't hear any words. Try again, closer to the microphone.", 422)
    return text
