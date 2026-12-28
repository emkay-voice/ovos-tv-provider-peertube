# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-tv-provider-peertube/main/icon.png' card_color='#BF360C' width='50' height='50' style='vertical-align:bottom'/> PeerTube on TV

Follow a channel or a playlist on any [PeerTube](https://joinpeertube.org) server as a television channel: its videos play one after
the other, and you change channel by voice. A provider for [ovos-media-provider-tv](https://github.com/emkay-voice/ovos-media-provider-tv). Made for
[Emkay](https://emkay.ai), works on any OpenVoiceOS with a screen that shows web pages.

"Play …" works with that alone. [ovos-skill-tv](https://github.com/emkay-voice/ovos-skill-tv) adds the rest of a television: "show …", "next channel", what is on, and other rooms.

This is an alpha.

PeerTube is free software for showing videos. There isn't one PeerTube but many servers, run by associations, schools, projects and
single people, without adverts from PeerTube itself.

## Follow a channel

There are no channels to begin with. You choose them in the control panel (PeerTube on TV). One press follows one of these, each run by
those whose videos they are:

| Channel | What it is | Server |
|---|---|---|
| Blender Open Movies | short animated films, as Big Buck Bunny and Sintel | video.blender.org |
| Blender Studio | how the films are made | video.blender.org |
| Blender Today | 3D and animation | video.blender.org |
| Framasoft | free software and a free internet, mostly in French | framatube.org |
| Linux App Summit | talks | tube.kockatoo.org |

We have no agreement with any of them.

**Any other channel.** Add it with its link. Without a name it gets its own. [Sepia Search](https://sepiasearch.org) searches many
servers at once.

| Link | You get |
|---|---|
| a channel: `server/c/name`, or `name@server` | its newest videos, one after the other |
| an account: `server/a/name` | the newest from all its channels |
| a playlist: `server/w/p/…` | the playlist, in its order |
| a video: `server/w/…` | that one again and again, or what it sends live |

Then say "show *name*", "next channel" or "stop". In the control panel you can change what else a channel can be called: if Emkay hears
a name wrong, write it as Emkay heard it.

## Without the control panel

This provider's settings are in the television's file, `~/.config/mycroft/media_providers/tv.json`,
under `providers` → `peertube`:

| Setting | Default | What it does |
|---|---|---|
| `channels` | `[]` | The channels you follow: `{"id": …, "name": …, "kind": …, "host": …, "pt": …, "sender": …, "videos": [[…, …]], "read": 0}`. `id` is a short name of your own, different for each, and `name` is what you say. `kind` is `"channel"`, `"account"`, `"list"` or `"video"`, `host` the server, and `pt` what the link calls it. `sender` is who sends it, as it is shown. `says` is a list of what else it may be called, and can be left out |

For example, to follow Blender Studio:

```json
{
  "providers": {
    "peertube": {
      "channels": [
        {
          "id": "blender-studio",
          "name": "Blender Studio",
          "kind": "channel",
          "host": "video.blender.org",
          "pt": "blender_studio",
          "sender": "Blender",
          "videos": [["b29290cc-dc51-4a12-bcb2-2aa5fece7605", 70]],
          "read": 0
        }
      ]
    }
  }
}
```

Make the file if it isn't there. If it is, add your lines inside its `{ }` and keep the rest. If there already is
a `providers` part, put this provider's part inside it. Restart OpenVoiceOS afterwards.

`videos` must have at least one: the video's long ID, which `https://server/api/v1/videos/…` gives as `uuid`, and its length in
seconds. With `read` as `0` the provider soon reads the newest videos itself and writes them there, except for a single video.

To turn the provider off, write its name in `off` in the same file:
[ovos-media-provider-tv](https://github.com/emkay-voice/ovos-media-provider-tv#without-the-control-panel).

## Why it is made like this

Every PeerTube server offers a player for other pages, and that is what you see, with nothing on top of it.

- **Each server has its own rules,** and each video its own licence, or none said. We show it where its owner put it, and pass nothing on.
- **A video its maker won't have shown on other pages** can't be added, and in a channel the player says so instead of showing it.
- **Videos marked as sensitive are left out.** Apart from that, Emkay doesn't check whether the videos suit children.
- **The next video comes by the clock.** The television can't see into the player. If you pause in the player itself, the next one still
  comes when this one would have been over. Say "pause" instead: then it goes on where it was.
- **It stays on this screen.** The player is a web page, so it can't be sent to a television in another room as an ordinary stream can.
- **There are no programmes to ask for**, as there are for a station in a TV guide.

At most the 30 newest videos of a channel are in it. New ones are looked for every six hours.

## Privacy

The server you follow sees the device's internet address and what is played, and nobody else is asked. PeerTube can also let those who
watch send the video to each other; that is turned off here, since they would then see each other's addresses. When Emkay keeps to the
device ("local only"), no server is asked and the television stays off.

## Languages

The control panel's page is in the same 14 languages as the television. Everything except English and Danish is machine translated and
not checked by native speakers – corrections are very welcome.

## Tags

#television #peertube #fediverse #video #emkay

## Questions and ideas

Ask or share an idea in [Store & Skills](https://github.com/orgs/emkay-voice/discussions/categories/store-skills) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-tv-provider-peertube/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen. That is the provider; the videos
belong to those who made them. It is not made by or connected with PeerTube or Framasoft, whose names are only used to say what it works with.
