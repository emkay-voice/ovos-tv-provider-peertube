# Copyright 2026 emkay-voice
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""PeerTube as television channels for ovos-media-provider-tv: follow a channel or a playlist on any PeerTube server, and its videos play
one after the other. In the server's own player, as PeerTube offers it for other pages. See README.md."""
import json
import logging
import re
import threading
import time
from pathlib import Path

from ovos_media_provider_tv.own import slug
from ovos_media_provider_tv.provider import PLAYER, Channel, TVProvider

LOG = logging.getLogger(__name__)
BUS = "ovos.tv.peertube."
#: what the players may do: begin by themselves, and not send the video on to other viewers (it shows them the device's address)
PLAYER_PAGE = "https://{host}/videos/embed/{id}?autoplay=1&p2p=0"
#: where the videos of each kind of link are read
LISTS = {"channel": "video-channels/{id}/videos?sort=-publishedAt&", "account": "accounts/{id}/videos?sort=-publishedAt&",
         "list": "video-playlists/{id}/videos?"}
#: so many videos of a channel
MOST = 30
#: a channel's videos are read again when they are older than this, and not sooner than that after a try (seconds)
STALE, AGAIN = 6 * 3600, 600
#: what one can follow with one press: id, name, what it is, language, who sends it, the server, kind of link and its id.
#: Each is run by those whose videos they are
SUGGESTED = (
    ("blender-films", "Blender Open Movies", "short animated films", "", "Blender", "video.blender.org", "list", "sAwZBgB3jjWRp78v83gxHU"),
    ("blender-studio", "Blender Studio", "how the films are made", "English", "Blender", "video.blender.org", "channel", "blender_studio"),
    ("blender", "Blender Today", "3D and animation", "English", "Blender", "video.blender.org", "channel", "blender_channel"),
    ("framasoft", "Framasoft", "free software and a free internet", "français, English", "Framasoft", "framatube.org", "channel",
     "bf54d359-cfad-4935-9d45-9d6be93f63e8"),
    ("linux-app-summit", "Linux App Summit", "talks", "English", "Linux App Summit", "tube.kockatoo.org", "channel", "linuxappsummit"),
)
#: {the id of a suggestion: {language or "": what else it may be called}}: "Blender film" for Blender Open Movies in Danish
NAMES = json.loads((Path(__file__).parent / "names.json").read_text(encoding="utf-8"))
#: so many names a channel may have: the device has to learn each of them in every sentence
NAMES_MOST = 6
_HOST = r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]"
_ID = r"[A-Za-z0-9-]{10,40}"
_NAME = rf"[\w.-]{{1,80}}(?:@{_HOST})?"
_PATHS = (("list", rf"(?:w/p|videos/watch/playlist|video-playlists/embed)/({_ID})"), ("video", rf"(?:w|videos/watch|videos/embed)/({_ID})"),
          ("channel", rf"(?:c|video-channels)/({_NAME})(?:/.*)?"), ("account", rf"(?:a|accounts)/({_NAME})(?:/.*)?"))


def link_of(text):
    """What a link is: (kind, server, id) with the kind "channel", "account", "list" or "video", or None. "name@server" is a
    channel. Whether PeerTube is there is only known when it is asked."""
    text = (text or "").strip()
    m = re.fullmatch(rf"@?([\w.-]{{1,80}})@({_HOST})", text, re.I)
    if m:
        return "channel", m[2].lower(), m[1]
    m = re.fullmatch(rf"(?:https://)?({_HOST})/([^\s?#]*)(?:[?#]\S*)?", text, re.I)
    for kind, path in _PATHS if m else ():
        found = re.fullmatch(path, m[2].rstrip("/"))
        if found:
            return kind, m[1].lower(), found[1]
    return None


def videos_of(answer):
    """[[id, seconds]] from the server's list, without those that are live or that only some may see."""
    out = []
    for row in answer.get("data") or []:
        v = row.get("video") if "video" in row else row          # in a playlist; None for one that is gone
        if v and not v.get("isLive") and not v.get("nsfw") and (v.get("privacy") or {}).get("id", 1) == 1 and (v.get("duration") or 0) > 0 \
                and re.fullmatch(_ID, str(v.get("uuid"))):
            out.append([v["uuid"], int(v["duration"])])
    return out


def said(name):
    return " ".join(re.findall(r"\w+", name.lower().replace("'", "").replace("’", "")))


class PeerTubeProvider(TVProvider):
    """Settings: "channels": {"id", "name", "kind", "host", "pt", "sender", "videos": [[id, seconds]], "read": when, "live"}."""

    name = "peertube"
    title = "PeerTube"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._heard, self._local_only, self._lang = [], False, ""
        self._tried, self._reading = 0, None
        for name, handler in (("list", self.panel_list), ("add", self.panel_add), ("remove", self.panel_remove),
                              ("suggested", self.panel_suggested), ("follow", self.panel_follow), ("says", self.panel_says)):
            self._hear(BUS + name, handler)
        for name in ("ovos.local_only.changed", "ovos.local_only.status.response"):
            self._hear(name, self.handle_local_only)

    def _hear(self, name, handler):
        if self.bus:
            self.bus.on(name, handler)
            self._heard.append((name, handler))

    def shutdown(self):
        for name, handler in self._heard:
            self.bus.remove(name, handler)
        self._heard = []
        if self._reading:
            self._reading.cancel()

    def handle_local_only(self, message):
        """Emkay's "local only": nothing may leave the device."""
        self._local_only = bool(message.data.get("enabled"))

    def _mine(self):
        return self.settings.get("channels") or []

    def _heard_as(self, c, lang):
        """What else a channel can be called: the user's own words, or for a suggestion what it is called in the language."""
        if c.get("says"):
            return c["says"]
        names = NAMES.get(c.get("suggested")) or {}
        return list(dict.fromkeys([*names.get(lang[:2].lower(), []), *names.get("", [])]))

    def channels(self, lang, country):
        self._lang = lang
        self._read_soon()
        out, taken = [], {said(c["name"]) for c in self._mine()}
        for c in self._mine():
            more = [n for n in self._heard_as(c, lang) if n not in taken][:NAMES_MOST - 1]     # one channel each, the first followed
            taken.update(more)
            again = "&loop=1" if len(c["videos"]) == 1 and not c.get("live") else ""       # one alone begins again itself
            pages = [(PLAYER_PAGE.format(host=c["host"], id=id_) + again, seconds) for id_, seconds in c["videos"]]
            out.append(Channel(id=c["id"], name=c["name"], kind=PLAYER, sender=f"{c['sender']} · {c['host']}",
                               why="Shown in the player PeerTube offers for other pages; the user chose the channel",
                               says=[said(c["name"]), *more], url=pages[0][0], site=f"https://{c['host']}",
                               queue=() if c.get("live") else tuple((f"{page}&start={{at}}", seconds) for page, seconds in pages)))
        return out

    # -- what a server says -----------------------------------------------------------------

    @staticmethod
    def _ask(address):
        """PeerTube lets every page read this, also in a browser."""
        import requests
        answer = requests.get(address, timeout=15)
        answer.raise_for_status()
        return answer.json()

    def _look_up(self, kind, host, id_):
        """What is there: {"name", "sender", "videos", "live"}."""
        api = f"https://{host}/api/v1/"
        if kind == "video":
            v = self._ask(f"{api}videos/{id_}")
            if (v.get("embedPrivacyPolicy") or {}).get("id", 1) != 1:
                return {"error": "tv_peertube.not_here"}
            live = bool(v.get("isLive"))
            videos = [[v["uuid"], 0]] if live else videos_of({"data": [v]})
            return {"name": v["name"], "sender": v["channel"]["displayName"], "videos": videos, "live": live}
        about = self._ask(api + LISTS[kind].format(id=id_).partition("/videos")[0])
        owner = about.get("ownerAccount") or about
        return {"name": about["displayName"], "sender": owner["displayName"], "videos": self._videos(kind, host, id_), "live": False}

    def _videos(self, kind, host, id_):
        return videos_of(self._ask(f"https://{host}/api/v1/{LISTS[kind].format(id=id_)}count={MOST}&nsfw=false"))

    def _old(self):
        return [c for c in self._mine() if c["kind"] in LISTS and time.time() - c["read"] > STALE]

    def _read_soon(self):
        """New videos are looked for in the background: nobody waits for them."""
        if self._local_only or self._reading or time.time() - self._tried < AGAIN or not self._old():
            return
        self._tried = time.time()
        self._reading = threading.Timer(1, self.read_again)
        self._reading.daemon = True
        self._reading.start()

    def read_again(self):
        try:
            for old in self._old():
                if self._local_only:
                    return
                try:
                    videos = self._videos(old["kind"], old["host"], old["pt"])
                except Exception as e:  # noqa: BLE001 - offline, or the server is gone: those we know stay
                    LOG.info(f"no answer from {old['host']}: {type(e).__name__}")
                    continue
                self.settings["channels"] = [{**c, "videos": videos or c["videos"], "read": int(time.time())} if c["id"] == old["id"] else c
                                             for c in self._mine()]
                self.save()
        finally:
            self._reading = None

    # -- its page in the control panel --------------------------------------------------

    def _new(self):
        self.save()
        self.changed()

    def panel_list(self, message):
        self.bus.emit(message.response({"items": [{"id": c["id"], "name": c["name"], "says": ", ".join(self._heard_as(c, self._lang))} for c in self._mine()]}))

    def panel_add(self, message):
        self.bus.emit(message.response(self._add(message.data or {})))

    def _add(self, data):
        found = link_of(data.get("link"))
        return self._follow(*found, name=" ".join((data.get("name") or "").split())[:80]) if found else {"error": "tv_peertube.bad"}

    def _follow(self, kind, host, id_, name="", **more):
        if any((c["kind"], c["host"], c["pt"]) == (kind, host, id_) for c in self._mine()):
            return {"error": "tv_peertube.there"}
        if self._local_only:
            return {"error": "tv_peertube.unreachable"}
        try:
            about = self._look_up(kind, host, id_)
        except Exception as e:  # noqa: BLE001 - offline, not PeerTube, or not there
            LOG.info(f"can't look up {kind} at {host}: {type(e).__name__}")
            return {"error": "tv_peertube.unreachable"}
        if about.get("error"):
            return about
        if not about["videos"]:
            return {"error": "tv_peertube.empty"}
        name = name if re.search(r"\w", name) else " ".join(about["name"].split())[:80]
        self.settings["channels"] = self._mine() + [{**about, "id": slug(name, {c["id"] for c in self._mine()}), "name": name, "kind": kind,
                                                     "host": host, "pt": id_, "read": int(time.time()), **more}]
        self._new()
        return {"added": name}

    def panel_suggested(self, message):
        mine = {c.get("suggested") for c in self._mine()}
        self.bus.emit(message.response({"items": [{"id": s[0], "name": s[1], "about": " · ".join(filter(None, (s[2], s[3], s[4])))}
                                                  for s in SUGGESTED if s[0] not in mine]}))

    def panel_follow(self, message):
        s = next((s for s in SUGGESTED if s[0] == (message.data or {}).get("id")), None)
        self.bus.emit(message.response(self._follow(s[6], s[5], s[7], name=s[1], suggested=s[0]) if s else {"error": "tv_peertube.bad"}))

    def panel_remove(self, message):
        gone = (message.data or {}).get("id")
        left = [c for c in self._mine() if c["id"] != gone]
        self.bus.emit(message.response({"removed": len(left) < len(self._mine())}))
        self.settings["channels"] = left
        self._new()

    def panel_says(self, message):
        """The user's own words for a channel, with commas between them; none: ours again."""
        data = message.data or {}
        words = list(dict.fromkeys(filter(None, (said(w) for w in str(data.get("says") or "").split(",")))))
        mine = [dict(c) for c in self._mine()]
        found = next((c for c in mine if c["id"] == data.get("id")), None)
        if not found:
            self.bus.emit(message.response({"error": "tv_peertube.bad"}))
            return
        found["says"] = [w for w in words if w != said(found["name"])][:NAMES_MOST - 1]
        self.settings["channels"] = mine
        self._new()
        self.bus.emit(message.response({"saved": True}))
