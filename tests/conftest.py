import pytest

from sdbot import data
from sdbot.bot import Bot
from sdbot.itsm import Store
from sdbot.nlu import IntentClassifier


@pytest.fixture(scope="session")
def utts():
    return data.generate()


@pytest.fixture(scope="session")
def sets(utts):
    return data.split(utts)


@pytest.fixture(scope="session")
def clf(utts):
    """Trained on ALL phrasing so the flow tests are about flows, not about NLU generalisation (that has its own test)."""
    return IntentClassifier().fit([u.text for u in utts], [u.intent for u in utts])


@pytest.fixture()
def bot(clf):
    return Bot(clf, Store())
