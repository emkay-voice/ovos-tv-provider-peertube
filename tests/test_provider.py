"""Links, what a server says, the queue, following and leaving channels. The answers are cut from real ones."""
import json
import re
import time
from pathlib import Path

import pytest
from ovos_bus_client.message import Message
from ovos_media_provider_tv.provider import fits
from ovos_utils.fakebus import FakeBus

from ovos_tv_provider_peertube import AGAIN, NAMES, NAMES_MOST, STALE, SUGGESTED, PeerTubeProvider, link_of, said, videos_of

ROOT = Path(__file__).resolve().parents[1]
A, B, C = ("cccc3e60-0291-4ecc-aa56-39b2e2c7d0d5", "264ff760-803e-430e-8d81-15648e904183", "bf1f3fb5-b119-4f9f-9930-8e20e892b898")


def video(uuid, seconds, **more):
    return {"uuid": uuid, "name": "A film", "duration": seconds, "nsfw": False, "isLive": False, "privacy": {"id": 1}, "channel": {"displayName": "Somebody"}, **more}


ANSWERS = {
    "https://video.example.org/api/v1/video-channels/films": {"displayName": "The films", "ownerAccount": {"displayName": "The makers"}},
    "https://video.example.org/api/v1/video-channels/films/videos": {"data": [
        video(A, 654), video(B, 0, isLive=True), video(C, 60, nsfw=True), video(B, 100, privacy={"id": 4}), video(C, 81)]},
    "https://video.example.org/api/v1/accounts/makers": {"displayName": "The makers"},
    "https://video.example.org/api/v1/accounts/makers/videos": {"data": [video(A, 654)]},
    "https://video.example.org/api/v1/video-playlists/sAwZBgB3jjWRp78v83gxHU": {"displayName": "Best of", "ownerAccount": {"displayName": "The makers"}},
    "https://video.example.org/api/v1/video-playlists/sAwZBgB3jjWRp78v83gxHU/videos": {"data": [{"position": 1, "video": video(B, 30)}, {"position": 2, "video": None}]},
    "https://video.example.org/api/v1/videos/rhMeBiBURa2KgsAfkC6kda": video(A, 654, embedPrivacyPolicy={"id": 1}),
    "https://video.example.org/api/v1/videos/liveliveliveliveli": video(B, 0, isLive=True),
    "https://video.example.org/api/v1/videos/nonononononononono": video(B, 10, embedPrivacyPolicy={"id": 2}),
    "https://video.example.org/api/v1/video-channels/none": {"displayName": "None", "ownerAccount": {"displayName": "x"}},
    "https://video.example.org/api/v1/video-channels/none/videos": {"data": []}}


@pytest.fixture
def tv(monkeypatch):
    p = PeerTubeProvider(bus=FakeBus(), settings={})
    p.asked, p.answers = [], dict(ANSWERS)

    def ask(address):
        p.asked.append(address)
        return p.answers[address.partition("?")[0]]
    p._ask = ask
    yield p
    p.shutdown()


def ask(tv, name, /, **data):
    answers = []
    tv.bus.on(f"ovos.tv.peertube.{name}.response", lambda m: answers.append(m.data))
    tv.bus.emit(Message(f"ovos.tv.peertube.{name}", data))
    return answers[0]


@pytest.mark.parametrize("text, found", [
    ("https://video.example.org/c/films/videos", ("channel", "video.example.org", "films")), ("films@video.example.org", ("channel", "video.example.org", "films")),
    ("@films@Video.example.org", ("channel", "video.example.org", "films")), ("video.example.org/video-channels/films?s=1", ("channel", "video.example.org", "films")),
    ("https://a.org/c/films@b.org", ("channel", "a.org", "films@b.org")), ("https://a.org/a/makers/video-channels", ("account", "a.org", "makers")),
    ("https://a.org/w/rhMeBiBURa2KgsAfkC6kda", ("video", "a.org", "rhMeBiBURa2KgsAfkC6kda")), (f"https://a.org/videos/watch/{A}", ("video", "a.org", A)),
    (f"https://a.org/videos/embed/{A}?autoplay=1", ("video", "a.org", A)), ("https://a.org/w/p/sAwZBgB3jjWRp78v83gxHU?playlistPosition=2", ("list", "a.org", "sAwZBgB3jjWRp78v83gxHU")),
    (f"https://a.org/videos/watch/playlist/{A}", ("list", "a.org", A)), ("http://a.org/c/films", None), ("https://192.168.1.4/c/films", None), ("https://localhost/c/films", None),
    ("https://a.org/", None), ("https://a.org/about", None), ("https://a.org:9000/c/films", None), ("https://x@a.org/c/films", None), ('https://a.org/c/"x', None), ("", None), (None, None)])
def test_links(text, found):
    assert link_of(text) == found


def test_a_channel_becomes_a_queue(tv):
    assert tv.channels("en-US", "US") == []
    assert ask(tv, "add", link="https://video.example.org/c/films", name="") == {"added": "The films"}
    channel = tv.channels("en-US", "US")[0]
    assert not fits(channel) and channel.says == ["the films"] and channel.sender == "The makers · video.example.org"
    assert [s for _, s in channel.queue] == [654, 81]          # not the live one, the sensitive one, or the one only some may see
    first = channel.queue[0][0]
    assert first == f"https://video.example.org/videos/embed/{A}?autoplay=1&p2p=0&start={{at}}" and channel.url == first.partition("&start")[0]
    assert "nsfw=false" in tv.asked[1] and "sort=-publishedAt" in tv.asked[1]
    assert ask(tv, "add", link="films@video.example.org", name="Again") == {"error": "tv_peertube.there"}
    assert ask(tv, "remove", id=channel.id) == {"removed": True} and tv.channels("en-US", "US") == []


def test_the_other_kinds(tv):
    for link in ("a/makers", "w/p/sAwZBgB3jjWRp78v83gxHU", "w/rhMeBiBURa2KgsAfkC6kda", "w/liveliveliveliveli"):
        assert "added" in ask(tv, "add", link=f"https://video.example.org/{link}", name=link[-5:])
    account, playlist, one, live = tv.channels("en-US", "US")
    assert [[s for _, s in c.queue] for c in (account, playlist, one, live)] == [[654], [30], [654], []]
    assert all("&loop=1&start={at}" in c.queue[0][0] for c in (account, playlist, one)) and "loop" not in live.url
    assert live.url.startswith(f"https://video.example.org/videos/embed/{B}?") and not any(fits(c) for c in (account, playlist, one, live))


def test_what_goes_wrong_is_said(tv):
    assert ask(tv, "add", link="https://example.org") == {"error": "tv_peertube.bad"}
    assert tv._add({"link": "nobody@video.example.org"}) == {"error": "tv_peertube.unreachable"}
    assert tv._add({"link": "none@video.example.org"}) == {"error": "tv_peertube.empty"}
    assert tv._add({"link": "https://video.example.org/w/nonononononononono"}) == {"error": "tv_peertube.not_here"}
    assert not tv.settings.get("channels")


def test_new_videos_are_found_in_the_background(tv, monkeypatch):
    tv._add({"link": "films@video.example.org"}), tv._add({"link": "https://video.example.org/w/rhMeBiBURa2KgsAfkC6kda"})
    tv.channels("en-US", "US")
    assert tv._reading is None                    # they are new
    now = time.time()
    monkeypatch.setattr("ovos_tv_provider_peertube.time.time", lambda: now + STALE + 5)
    tv.answers["https://video.example.org/api/v1/video-channels/films/videos"] = {"data": [video(B, 12)]}
    before = len(tv.asked)
    tv.channels("en-US", "US")
    tv._reading.cancel(), tv.read_again()
    assert len(tv.asked) == before + 1 and [s for _, s in tv.channels("en-US", "US")[0].queue] == [12]
    monkeypatch.setattr("ovos_tv_provider_peertube.time.time", lambda: now + 3 * STALE)
    tv.answers.clear()
    tv.channels("en-US", "US")
    tv._reading.cancel(), tv.read_again()         # no answer: those we know stay, and it isn't asked again at once
    assert [s for _, s in tv.channels("en-US", "US")[0].queue] == [12] and tv._reading is None and AGAIN


def test_local_only_asks_nobody(tv):
    tv._add({"link": "films@video.example.org"})
    tv.bus.emit(Message("ovos.local_only.changed", {"enabled": True}))
    asked, tv.settings["channels"][0]["read"] = len(tv.asked), 0
    tv.channels("en-US", "US"), tv.read_again()
    assert tv._add({"link": "makers@video.example.org"}) == {"error": "tv_peertube.unreachable"} and len(tv.asked) == asked and tv._reading is None


def test_a_suggestion_is_followed_with_one_press(tv):
    tv._look_up = lambda kind, host, id_: {"name": "x", "sender": "Blender", "videos": [[A, 5]], "live": False}
    assert len(ask(tv, "suggested")["items"]) == len(SUGGESTED)
    assert ask(tv, "follow", id="blender-films") == {"added": "Blender Open Movies"} and "error" in ask(tv, "follow", id="nobody")
    assert "blender-films" not in [r["id"] for r in ask(tv, "suggested")["items"]]
    assert "blender film" in tv.channels("da-DK", "DK")[0].says and "blender film" not in tv.channels("es-ES", "ES")[0].says
    assert ask(tv, "says", id="blender-open-movies", says="Tegnefilm,, tegnefilm ") == {"saved": True}
    assert tv.channels("da-DK", "DK")[0].says == ["blender open movies", "tegnefilm"] and "error" in ask(tv, "says", id="nobody", says="x")


def test_the_suggestions():
    assert len({s[0] for s in SUGGESTED}) == len(SUGGESTED) and all(link_of(f"https://{s[5]}/{ {'list': 'w/p', 'channel': 'c'}[s[6]] }/{s[7]}") == (s[6], s[5], s[7]) for s in SUGGESTED)
    assert set(NAMES) <= {s[0] for s in SUGGESTED}
    for by_lang in NAMES.values():
        assert all(n == said(n) for names in by_lang.values() for n in names)
        assert all(len(names) + len(by_lang.get("", [])) <= NAMES_MOST - 1 for names in by_lang.values())


def test_odd_answers():
    assert videos_of({}) == [] and videos_of({"data": [video('"x', 5)]}) == []


@pytest.mark.parametrize("lang", sorted(p.name for p in (ROOT / "locale").iterdir()))
def test_texts(lang):
    page = (ROOT / "controlpanel.json").read_text(encoding="utf-8") + (ROOT / "__init__.py").read_text(encoding="utf-8")
    assert set(re.findall(r'"(tv_peertube\.\w+)"', page)) == set(json.loads((ROOT / "locale" / lang / "controlpanel.json").read_text(encoding="utf-8")))
