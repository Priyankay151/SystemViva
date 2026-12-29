"""Usage limits, so a public link can't use up the Sarvam credits. Only counts are kept, in memory."""
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

MAX_TURNS = 25  # designs, fixes and checked answers
MAX_AUDIO_SECONDS = 5 * 60
MAX_SPOKEN_CHARS = 5_000
MAX_TRANSLATED_CHARS = 10_000
MAX_SCORECARDS = 10
MAX_PHOTOS = 5
MAX_SESSIONS = 10_000  # oldest are forgotten first; the daily cap still holds
DEFAULT_DAILY_CREDITS = 100

# Credits, from Sarvam's pay-as-you-go prices on Dec 26, 2026 (1 credit = 1 rupee). Model calls are rounded up.
PER_AUDIO_SECOND = 0.49 / 60
PER_SPOKEN_CHAR = 2 / 1000
PER_TRANSLATED_CHAR = 2 / 1000
PER_DESIGN = 0.1
PER_CHECK = 0.01
PER_SCORECARD = 0.1
PER_LISTEN = 0.01  # each question Prism answers about what the learner said
PER_PHOTO = 0.5  # one page of Document AI

IST = timezone(timedelta(hours=5, minutes=30))
SESSION_USED_UP = "You've used this session's share of AI help."
DAY_USED_UP = "Today's shared Sarvam credits are used up. They reset at midnight, India time."


class LimitReached(Exception):
    pass


@dataclass
class Session:
    turns: int = 0
    audio: float = 0
    chars: int = 0
    translated: int = 0
    scorecards: int = 0
    photos: int = 0


def daily_cap() -> float:
    try:
        return max(float(os.environ.get("DAILY_CREDITS") or DEFAULT_DAILY_CREDITS), 0)
    except ValueError:
        return DEFAULT_DAILY_CREDITS  # a typo in .env must not remove the cap


def today():
    return datetime.now(IST).date()


class Limits:
    def __init__(self):
        self._lock = threading.Lock()
        self._day = None
        self.spent = 0.0
        self.sessions: OrderedDict[str, Session] = OrderedDict()

    def spend(self, session_id: str, turns: int = 0, audio: float = 0, chars: int = 0, translated: int = 0,
              scorecards: int = 0, photos: int = 0, credits: float = 0) -> None:
        """Count something before it is paid for. Raises LimitReached, and counts nothing, if it would go over."""
        cost = credits + audio * PER_AUDIO_SECOND + chars * PER_SPOKEN_CHAR + translated * PER_TRANSLATED_CHAR
        with self._lock:
            if self._day != today():
                self._day, self.spent = today(), 0.0
                self.sessions.clear()
            session = self.sessions.get(session_id) or Session()
            if turns and session.turns + turns > MAX_TURNS:
                raise LimitReached(SESSION_USED_UP)
            if audio and session.audio + audio > MAX_AUDIO_SECONDS:
                raise LimitReached("You've used this session's 5 minutes of voice. You can keep typing.")
            if chars and session.chars + chars > MAX_SPOKEN_CHARS:
                raise LimitReached("The interviewer has used up its voice for this session. You can keep reading.")
            if translated and session.translated + translated > MAX_TRANSLATED_CHARS:
                raise LimitReached("This session's translations are used up. You can keep going in English.")
            if scorecards and session.scorecards + scorecards > MAX_SCORECARDS:
                raise LimitReached("You've used all the scorecards for this session.")
            if photos and session.photos + photos > MAX_PHOTOS:
                raise LimitReached("You've used all the photos for this session. You can keep typing or speaking.")
            if self.spent + cost > daily_cap():
                raise LimitReached(DAY_USED_UP)
            session.turns += turns
            session.audio += audio
            session.chars += chars
            session.translated += translated
            session.scorecards += scorecards
            session.photos += photos
            self.spent += cost
            self.sessions[session_id] = session
            self.sessions.move_to_end(session_id)
            if len(self.sessions) > MAX_SESSIONS:
                self.sessions.popitem(last=False)

    def give_back_audio(self, session_id: str, seconds: float) -> None:
        """A recording is counted at full length first, then corrected once Saaras says how long it was."""
        with self._lock:
            self.spent = max(self.spent - seconds * PER_AUDIO_SECOND, 0)
            if session := self.sessions.get(session_id):
                session.audio = max(session.audio - seconds, 0)


limits = Limits()
