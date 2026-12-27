"""The link between the bot and the player: everything the bot wants to know or do in the player goes through here.

Now the bot runs inside the player, so this link asks the player (and Stream helper and Twitch, when they're on) directly. A bot on
a server of your own (later) would get the same answers over the internet instead: the bot's own code doesn't change.
"""


class LocalLink:
    def __init__(self, api):
        self.api = api

    # ------------------------------------------------------------ other plugins
    def helper(self):
        """What Stream helper (1.19.0 or newer) gives the bot, or None."""
        return self.api.shared("streamhelper", "for_discord")

    def helper_pages(self):
        """Stream helper's Discord pages that it lends to the bot (1.20.0 or newer), or None."""
        return self.api.shared("streamhelper", "discord_pages")

    def twitch(self, name):
        return self.api.shared("twitch", name)

    # ------------------------------------------------------------ the music
    def song(self):
        """{"title", "artist", "album", "length", "position", "playing", "path"} or None."""
        try:
            return self.api.current_song()
        except Exception:
            return None

    def coming(self, count=5):
        try:
            return self.api.coming_up(count)
        except Exception:
            return []

    def up_next(self):
        return list(self.api.up_next())

    def cover(self, path, size=160):
        """The cover of a song as PNG bytes, or b""."""
        try:
            image = self.api.cover(path, size)
        except Exception:
            return b""
        if image is None:
            return b""
        try:
            import io
            out = io.BytesIO()
            image.convert("RGB").save(out, "PNG")
            return out.getvalue()
        except Exception:
            return b""

    # ------------------------------------------------------------ the stream
    def live(self):
        """{"live": bool, "game", "title", "url", "began" (time.time() or 0)} — what Stream helper knows; not live without it."""
        helper = self.helper()
        if helper is None:
            return {"live": False, "game": "", "title": "", "url": "", "began": 0}
        try:
            return helper.live()
        except Exception:
            return {"live": False, "game": "", "title": "", "url": "", "began": 0}

    # ------------------------------------------------------------ doing
    def skip(self):
        self.api.next_song()

    def sounds(self):
        """Sound effects' sounds (its "player": sounds(), problem(), play()), or None while that plugin is off."""
        return self.api.shared("soundeffects", "player")

    def request(self):
        """Twitch's /request (1.15.0 or newer): ask(text, user_id, name, limits, answer), or None."""
        return self.twitch("discord_request")

    def choices(self, user_id):
        """The other songs this person can choose after /request (Twitch 1.15.0 or newer), or None."""
        get = self.twitch("discord_choices")
        try:
            return get(user_id) if get is not None else None
        except Exception:
            return None

    def take_back(self, user_id, path):
        """This /request of theirs out of Up next again: (what to say, did it work?)."""
        take = self.twitch("discord_take_back")
        if take is None:
            return "Song requests need the Twitch plugin, turned on.", False
        said, ok = take(user_id, path)
        return str(said), ok
