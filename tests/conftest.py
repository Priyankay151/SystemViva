import pytest

from app import main
from app.limits import Limits


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    """Every test starts with nothing used."""
    fresh = Limits()
    monkeypatch.setattr(main, "limits", fresh)
    monkeypatch.delenv("DAILY_CREDITS", raising=False)
    return fresh
