"""The registry version row (#701): the server's sentence, and the one button it offers."""

from comeni_core.settings.installation import Offer
from mendel_api.services import registry_releases
from mendel_api.services.registry_releases import FollowStatus


def test_following_latest_offers_to_stay_on_the_release_in_use(monkeypatch):
    found = FollowStatus(using="v0.9.1", wanted="latest")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    assert registry_releases.offers() == [Offer(label="Stop updating", value="v0.9.1")]


def test_a_pinned_release_offers_to_follow_latest_again(monkeypatch):
    found = FollowStatus(using="v0.9.1", wanted="v0.9.1")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    assert registry_releases.offers() == [Offer(label="Update again", value="latest")]


def test_nothing_is_offered_while_no_release_is_in_use(monkeypatch):
    found = FollowStatus(using=None, wanted="latest")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    assert registry_releases.offers() == []


def test_the_sentence_says_which_release_is_used_in_plain_words(monkeypatch):
    found = FollowStatus(using="v0.9.1", wanted="latest")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    said = registry_releases.describe()
    assert said == "Using v0.9.1. Newer versions are picked up as they come out."
    found = FollowStatus(using="v0.9.1", wanted="v0.9.1")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    assert registry_releases.describe() == "Staying on v0.9.1."
    found = FollowStatus(using=None, wanted="latest")
    monkeypatch.setattr(registry_releases, "status", lambda: found)
    assert registry_releases.describe() == "Using the tool folder this install was set up with."
