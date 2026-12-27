"""Discord bot plugin: your own Discord bot, running inside the player on this PC.

    rest.py      Discord's REST API (messages, commands, roles)
    gateway.py   the live line to Discord (online, commands and buttons come in)
    bot.py       the bot: what it knows of your server, and what comes in
    link.py      the link between the bot and the player (so the same bot can later run on a server of your own)
    outbox.py    what other plugins (Stream helper) post through the bot
    commands.py  the slash commands (/song, /request, …) and your own commands of Stream helper
    roles.py     the message with buttons that give roles
    page.py      its pages in Settings
    secret.py    the token, encrypted by Windows

Everyone makes their own bot: the token is yours, kept encrypted on this PC, and only ever sent to Discord.
"""

import os
import time

from . import secret
from .bot import Bot
from .commands import LIMIT, Commands
from .link import LocalLink
from .outbox import LIVE, Outbox
from .roles import RoleButtons
from .rest import DiscordError

TOKEN_FILE = "discord_bot_token.bin"
STATUS = {"song": "Streaming while live, else Listening to the song", "live": "Only Streaming, while live", "off": "Nothing"}
DEFAULTS = {"guild": "", "status": "song", "messages": {}, "fallback": True, "live": {},
            "commands": {}, "only_in": "", "private": False, "limits": [dict(LIMIT)], "twitch_roles": {"subs": "", "vips": "", "mods": ""}, "actions_role": "",
            "role_buttons": {}, "asked": 0, "own_webhooks": True}
POLL = 200                      # ms between handing over what came from Discord
PRESENCE = 15                   # seconds between looking at what the status should say

_plugin = None


class Plugin:
    def __init__(self, api):
        self.api = api
        self.link = LocalLink(api)
        self.settings = {**DEFAULTS, **api.load_settings({})}
        self.outbox = Outbox(self)
        from .hooks import Hooks
        self.hooks = Hooks(self)        # 228: its own webhooks
        self.commands = Commands(self)
        self.role_buttons = RoleButtons(self)
        self._file = os.path.join(api.data_dir, TOKEN_FILE)
        self._token = None
        self.bot = None
        self.problem = ""
        self.page = None
        self._closed = False
        self._presence_at = 0.0
        self.listeners = []             # (the app's thread) called after the bot's state or what it knows changed

    # ------------------------------------------------------------ settings
    def change(self, **values):
        self.settings.update(values)
        self.api.save_settings(self.settings)
        if {"guild", "commands"} & set(values):
            self.commands.changed()

    @property
    def token(self):
        if self._token is None:
            self._token = secret.load(self._file)
        return self._token

    def set_token(self, token):
        token = "".join((token or "").split())
        if token.lower().startswith("bot"):
            token = token[3:]
        self._token = token
        secret.save(self._file, token, self.api.log)
        self.connect()

    # ------------------------------------------------------------ the bot
    @property
    def guild(self):
        """The server it works in: the chosen one, else the only (or first) one it's in."""
        if self.bot is None:
            return ""
        guilds = [g for g, _ in self.bot.guild_list()]
        chosen = self.settings["guild"]
        return chosen if chosen in guilds else guilds[0] if guilds else ""

    def connect(self):
        if self.bot is not None:
            self.bot.stop()
            self.bot = None
        self.problem = ""
        if not self.token:
            self._changed()
            return
        bot = Bot(self.token, self.api.log)
        bot.changed = self._changed
        bot.buttons.update(live=self._live_button, songs=self._songs_button, role=self.role_buttons.pressed,
                           pick=self.commands.picked)
        self.bot = bot
        bot.state = "connecting"
        self._changed()

        def done(_answer, error):
            if bot is not self.bot:
                bot.stop()
                return
            if error is not None:
                self.problem = str(error) if isinstance(error, DiscordError) else "The bot couldn't start."
                bot.state = "stopped"
                self.api.log(f"Discord bot: {self.problem}")
            else:
                self._presence_at = 0
            self._changed()
        self.api.run_in_background(bot.start, done)

    def disconnect(self):
        """Forget the token: the bot goes offline, and everything goes through the webhooks again."""
        if self.bot is not None:
            self.bot.stop()
        self.bot = None
        self._token = ""
        secret.save(self._file, "", self.api.log)
        self.hooks.forget_all()
        self.problem = ""
        self._changed()

    @property
    def ready(self):
        return self.bot is not None and self.bot.online and bool(self.guild)

    def state_text(self):
        """(colour: "ok" | "wait" | "bad" | "", text)"""
        bot = self.bot
        if not self.token:
            return "", "Not set up yet: make a bot and paste its token below."
        if bot is None or bot.state in ("connecting", "off"):
            return "wait", "Connecting to Discord…"
        if bot.state == "stopped":
            return "bad", self.problem or bot.problem or "The bot stopped."
        if bot.state == "offline":
            return "wait", bot.problem or "The connection dropped; trying again…"
        name = bot.user.get("global_name") or bot.user.get("username") or "the bot"
        guilds = bot.guild_list()
        if not guilds:
            return "wait", f"Connected as {name}, but it isn't in a server yet: invite it (step 3)."
        server = dict(guilds).get(self.guild, "?")
        return "ok", f"Connected as {name} in {server} · answers while the player runs"

    def uses(self):
        """The channels it posts in, with what it needs there: [(channel id, bits, what)] (for bot.check)."""
        from .bot import ATTACH, EMBED, EVERYONE, HISTORY, HOOKS, IN_THREADS, SEND, THREADS, VIEW
        from .outbox import KINDS
        out = []
        for kind, title, _via in KINDS:
            now = self.outbox._settings(kind)
            if now["via"] == "bot" and now["channel"]:
                bits = VIEW | SEND | EMBED | ATTACH | HISTORY | (HOOKS if self.settings.get("own_webhooks", True) else 0)
                if kind == "live" and {**LIVE, **self.settings["live"]}.get("role"):
                    bits |= EVERYONE
                if self.bot is not None and self.bot.is_forum(now["channel"]):
                    bits |= THREADS | IN_THREADS
                out.append((now["channel"], bits, title.split(" ", 1)[-1]))
        buttons = self.settings["role_buttons"].get("channel")
        if buttons:
            out.append((buttons, VIEW | SEND | EMBED | HISTORY, "Role buttons"))
        return out

    def permissions(self):
        """224: (missing in the server, blocked in channels, new since an update?) for the Discord bot page; nothing when it isn't
        connected to a server. When nothing is missing, what it asks for now is remembered (so a later update that asks more can say so)."""
        from .bot import ASKED
        bot = self.bot
        if bot is None or not bot.online or not self.guild:
            return [], [], False
        missing, blocked = bot.check(self.guild, self.uses())
        if not self.settings.get("own_webhooks", True):         # (228: only needed for its own webhooks)
            from .bot import HOOKS
            missing = [one for one in missing if one[0] != HOOKS]
        asked = int(self.settings.get("asked") or 0)
        if not missing and asked != ASKED:
            self.change(asked=ASKED)
        new = bool(asked) and any(bit & ~asked for bit, _n, _w in missing)
        return missing, blocked, new

    def recheck(self):
        """Check again (224): the server anew from Discord, and the slash commands put there again."""
        bot = self.bot
        if bot is None or not bot.online or not self.guild:
            return
        def done(_answer, error):
            if error:
                self.api.log(f"Discord bot: checking again: {error}")
            self.commands.changed()
            self._changed()
        self.api.run_in_background(lambda: bot.reload(self.guild), done)

    def _changed(self):
        for listener in list(self.listeners):
            try:
                listener()
            except Exception as exc:
                self.api.log(f"a listener failed: {exc!r}")

    # ------------------------------------------------------------ its pages in Settings
    def pages_now(self):
        """Put its pages in Settings again when they change (Stream helper lends its Discord pages, or stops)."""
        from .page import Pages, titles
        names = titles(self)
        if names != getattr(self, "_names", None):
            self._names = names
            self.api.add_settings(names, lambda host, names=names: Pages(self, host, names))

    def open_page(self, key):
        """Open Settings on one of Stream helper's pages here (key of its lent.py: live, patch, list, modlog)."""
        helper = self.link.helper_pages()
        title = next((t for k, t in (helper.titles() if helper is not None else []) if k == key), "")
        names = getattr(self, "_names", [])
        self.api.open_settings(names.index(title) if title in names else 0)

    # ------------------------------------------------------------ every moment
    def tick(self):
        if self._closed:
            return
        if time.monotonic() >= getattr(self, "_pages_at", 0):
            self._pages_at = time.monotonic() + 3
            self.pages_now()
        if self.bot is not None:
            self.bot.poll()
            self.commands.tick()
            if self.bot.online and time.monotonic() >= self._presence_at:
                self._presence_at = time.monotonic() + PRESENCE
                self.bot.set_presence(self.activity())
        self.api.after(POLL, self.tick)

    def activity(self):
        """What the bot shows in the member list: “Streaming <game>” while you're live, else “Listening to <song>”."""
        how = self.settings["status"]
        if how == "off":
            return None
        live = self.link.live()
        if live.get("live"):
            return {"type": 1, "name": live.get("game") or live.get("title") or "on Twitch", "url": live.get("url") or "https://twitch.tv"}
        if how == "live":
            return None
        song = self.link.song()
        if song is None or not song.get("playing"):
            return None
        name = f"{song['title']} – {song['artist']}" if song.get("artist") else song.get("title", "")
        return {"type": 2, "name": name[:120]} if name else None

    def commands_changed(self):
        """(Another server, or other commands: the slash commands are put on Discord again; see commands.py.)"""
        self.commands.changed()

    # ------------------------------------------------------------ buttons
    def _live_button(self, asked, _rest):
        """🔔 Ping me when live: gives the role, or takes it back."""
        role = self.outbox.live_options()["role"]
        if not role:
            asked.reply("That button isn't set up (any more).", private=True)
            return
        self.toggle_role(asked, role, "you're pinged when the stream starts")

    def toggle_role(self, asked, role, what):
        """Give the role, or take it back if they have it. what: what it's for, such as "you're pinged when the stream starts"."""
        bot = self.bot
        name, taking = bot.role_name(asked.guild, role) or "?", role in asked.roles
        asked.wait(private=True)

        def work():
            (bot.rest.take_role if taking else bot.rest.give_role)(asked.guild, asked.user_id, role)

        def done(_answer, error):
            if error is not None:
                asked.reply("The bot can't give that role: in Server Settings › Roles it has to be under the bot's own role.")
            elif taking:
                asked.reply(f"You don't have @{name} any more." + (" No more pings when the stream starts." if what else ""))
            else:
                asked.reply(f"You get the role @{name}" + (f": {what}" if what else "") + ". Press again to lose it.")
        self.api.run_in_background(work, done)

    def _songs_button(self, asked, stream):
        """Songs of this stream (under the live message after a stream)."""
        helper = self.link.helper()
        text = helper.stream_songs(stream) if helper is not None and hasattr(helper, "stream_songs") else ""
        if len(text) > 1900:
            text = text[:1900].rpartition("\n")[0] + "\n…"
        asked.reply(text or "The songs of that stream aren't known (any more).", private=True)

    def song_started(self, _song=None):
        self._presence_at = 0

    def close(self):
        self._closed = True
        if self.bot is not None:
            self.bot.stop()


def activate(api):
    global _plugin
    _plugin = Plugin(api)
    api.add_secret(TOKEN_FILE, "Discord bot token", lambda: api.open_settings())
    _plugin.pages_now()
    api.share("open_page", _plugin.open_page)
    api.on("song_started", _plugin.song_started)
    api.share("bot", _plugin.outbox)
    _plugin.connect()
    api.after(POLL, _plugin.tick)


def deactivate(api):
    if _plugin is not None:
        _plugin.close()
