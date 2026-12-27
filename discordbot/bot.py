"""The bot itself: the line to Discord (gateway.py), what it knows of your server (channels, roles, what it may do where), and what
comes in (a command, a button). It doesn't know the player: what it needs from there it asks through a link (see link.py), so the
same bot can later run on a server of your own.

Everything from Discord comes in on the gateway's thread; poll() (on the app's thread) hands commands and buttons to the handlers.
"""

import queue
import threading

from .gateway import Gateway
from .rest import DiscordError, Rest

# Permissions (bits) it asks for when it's invited, and what they're for.
VIEW, SEND, EMBED, ATTACH, HISTORY, EVERYONE = 1 << 10, 1 << 11, 1 << 14, 1 << 15, 1 << 16, 1 << 17
ROLES, THREADS, IN_THREADS, ADMIN, HOOKS = 1 << 28, 1 << 35, 1 << 38, 1 << 3, 1 << 29
ASKED = VIEW | SEND | EMBED | ATTACH | HISTORY | EVERYONE | ROLES | THREADS | IN_THREADS | HOOKS
# 224: each permission with its name in Discord and what the bot needs it for (the Discord bot page shows the missing ones).
NEEDS = [(VIEW, "View Channels", "to see your channels"), (SEND, "Send Messages", "for every message"),
         (EMBED, "Embed Links", "for the boxes of the live message and the patch notes"), (ATTACH, "Attach Files", "for pictures and clips"),
         (HISTORY, "Read Message History", "to change its own messages later"),
         (EVERYONE, "Mention @everyone, @here and All Roles", "for the ping when you go live"),
         (ROLES, "Manage Roles", "for the role buttons and “Ping me when live”"), (THREADS, "Create Public Threads", "for patch notes in a forum"),
         (IN_THREADS, "Send Messages in Threads", "for patch notes in a forum"),
         (HOOKS, "Manage Webhooks", "to post through webhooks of its own, so its posts can be changed later (228)")]
TEXT, CATEGORY, NEWS, FORUM, MEDIA = 0, 4, 5, 15, 16
POSTS_IN = {TEXT, NEWS, FORUM, MEDIA}


def invite_link(application):
    return ("https://discord.com/oauth2/authorize?client_id=" + str(application) + f"&permissions={ASKED}"
            "&scope=bot%20applications.commands")


class Bot:
    def __init__(self, token, log, rest=None):
        self.rest = rest or Rest(token)
        self._token, self._log = token, log
        self.state, self.problem = "off", ""         # off, connecting, online, offline, stopped
        self.user = {}                  # the bot as Discord has it: {"id", "username"}
        self.application = ""
        self.guilds = {}                # id -> {"name", "channels": {id: channel}, "roles": {id: role}, "mine": [role ids], "owner"}
        self._lock = threading.RLock()
        self._in = queue.Queue()
        self._gateway = None
        self._presence = None
        self.commands = {}              # name -> handler(interaction)
        self.buttons = {}               # first part of custom_id (before ":") -> handler(interaction, rest)
        self.suggestions = {}           # command name -> handler(interaction) giving [{"name", "value"}] while someone types
        self.changed = lambda: None     # (the app's thread) after the state, the servers, channels or roles changed

    # ------------------------------------------------------------ starting and stopping
    def start(self):
        """(In the background.) Check the token, then connect. Raises DiscordError when it can't."""
        self.user = self.rest.me()
        self.application = str(self.rest.application().get("id") or self.user.get("id") or "")
        url = self.rest.gateway().get("url") or "wss://gateway.discord.gg"
        self._gateway = Gateway(self._token, url, self._event, self._presence)
        self._gateway.start()

    def stop(self):
        if self._gateway is not None:
            self._gateway.stop()
            self._gateway = None
        self.state = "off"

    @property
    def online(self):
        return self.state == "online"

    def set_presence(self, activity):
        """activity: {"name", "type" (1 streaming, 2 listening), "url"} or None."""
        presence = {"activities": [activity] if activity else [], "status": "online"}
        if presence == self._presence:
            return
        self._presence = presence
        if self._gateway is not None:
            self._gateway.set_presence(presence)

    # ------------------------------------------------------------ what Discord tells (on the gateway's thread)
    def _event(self, kind, data):
        if kind == "_state":
            self._in.put(("state", data))
            return
        with self._lock:
            if kind == "READY":
                self.user = data.get("user") or self.user
                self.application = str((data.get("application") or {}).get("id") or self.application)
                self.guilds = {g["id"]: self.guilds.get(g["id"], {"name": "", "channels": {}, "roles": {}, "mine": [], "owner": "", "emojis": {}})
                               for g in data.get("guilds", ())}
            elif kind in ("GUILD_CREATE", "GUILD_UPDATE"):
                old = self.guilds.get(data["id"], {"channels": {}, "roles": {}, "mine": [], "emojis": {}})
                me = next((m for m in data.get("members", ()) if (m.get("user") or {}).get("id") == self.user.get("id")), None)
                self.guilds[data["id"]] = {
                    "name": data.get("name", ""), "owner": data.get("owner_id", ""),
                    "channels": {c["id"]: c for c in data["channels"]} if "channels" in data else old["channels"],
                    "roles": {r["id"]: r for r in data.get("roles", ())} or old["roles"],
                    "mine": me.get("roles", []) if me is not None else old["mine"],
                    "emojis": {e["id"]: e for e in data["emojis"]} if "emojis" in data else old.get("emojis", {})}
                for thread in data.get("threads", ()):
                    self.guilds[data["id"]]["channels"].setdefault(thread["id"], thread)
            elif kind == "GUILD_EMOJIS_UPDATE":
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None:
                    guild["emojis"] = {e["id"]: e for e in data.get("emojis", ())}
            elif kind == "GUILD_DELETE":
                if not data.get("unavailable"):
                    self.guilds.pop(data.get("id"), None)
            elif kind in ("CHANNEL_CREATE", "CHANNEL_UPDATE", "THREAD_CREATE", "THREAD_UPDATE"):
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None:
                    guild["channels"][data["id"]] = data
            elif kind in ("CHANNEL_DELETE", "THREAD_DELETE"):
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None:
                    guild["channels"].pop(data.get("id"), None)
            elif kind in ("GUILD_ROLE_CREATE", "GUILD_ROLE_UPDATE"):
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None:
                    guild["roles"][data["role"]["id"]] = data["role"]
            elif kind == "GUILD_ROLE_DELETE":
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None:
                    guild["roles"].pop(data.get("role_id"), None)
            elif kind == "GUILD_MEMBER_UPDATE":
                guild = self.guilds.get(data.get("guild_id"))
                if guild is not None and (data.get("user") or {}).get("id") == self.user.get("id"):
                    guild["mine"] = data.get("roles", [])
            elif kind == "INTERACTION_CREATE":
                self._in.put(("interaction", data))
                return
            else:
                return
        self._in.put(("changed", None))

    # ------------------------------------------------------------ on the app's thread
    def poll(self):
        """Hand over what came in. (Called often by the plugin.)"""
        changed = False
        while True:
            try:
                kind, data = self._in.get_nowait()
            except queue.Empty:
                break
            if kind == "state":
                self.state = data["state"]
                if data.get("problem") or data["state"] == "online":
                    self.problem = data.get("problem", "")
                changed = True
            elif kind == "changed":
                changed = True
            elif kind == "interaction":
                self._interaction(data)
        if changed:
            self.changed()

    def _interaction(self, data):
        kind = data.get("type")
        try:
            if kind == 2:               # a slash command
                handler = self.commands.get((data.get("data") or {}).get("name", ""))
                if handler is not None:
                    handler(Interaction(self, data))
                else:
                    Interaction(self, data).reply("That command isn't there any more.", private=True)
            elif kind == 3:             # a button
                custom = (data.get("data") or {}).get("custom_id", "")
                first, _, rest = custom.partition(":")
                handler = self.buttons.get(first)
                if handler is not None:
                    handler(Interaction(self, data), rest)
                else:
                    Interaction(self, data).reply("That button doesn't do anything any more.", private=True)
            elif kind == 4:             # someone types in a command's option: what fits
                handler = self.suggestions.get((data.get("data") or {}).get("name", ""))
                Interaction(self, data).suggest(handler(Interaction(self, data)) if handler is not None else [])
        except Exception as exc:        # (one bad command mustn't stop the bot)
            self._log(f"a command or button failed: {exc!r}")

    # ------------------------------------------------------------ what it knows
    def guild_list(self):
        with self._lock:
            return sorted(((gid, g["name"] or gid) for gid, g in self.guilds.items()), key=lambda item: item[1].casefold())

    def roles(self, guild, linked=False):
        """[(id, name, can give it?)] without @everyone and the roles of bots, highest first. linked: also the roles that Discord's
        own connections give (such as Twitch subs); the bot can never give those."""
        with self._lock:
            g = self.guilds.get(guild)
            if g is None:
                return []
            top = max((g["roles"][r]["position"] for r in g["mine"] if r in g["roles"]), default=0)
            base = self._base(g, guild)
            out = []
            for role in sorted(g["roles"].values(), key=lambda r: -r.get("position", 0)):
                if role["id"] == guild or (role.get("tags") or {}).get("bot_id") or role.get("managed") and not linked:
                    continue
                out.append((role["id"], role["name"], not role.get("managed") and bool(base & (ROLES | ADMIN)) and role.get("position", 0) < top))
            return out

    def emojis(self, guild):
        """[{"id", "name", "animated"}] of the server's own emojis that can be used now, by name."""
        with self._lock:
            g = self.guilds.get(guild)
            found = list((g or {}).get("emojis", {}).values())
        return [{"id": e["id"], "name": e.get("name") or "emoji", "animated": bool(e.get("animated"))}
                for e in sorted(found, key=lambda e: (e.get("name") or "").lower()) if e.get("available", True) and e.get("id")]

    def role_power(self, guild):
        """(the name of the bot's own highest role or "", may it give roles at all?) in this server."""
        with self._lock:
            g = self.guilds.get(guild)
            if g is None:
                return "", False
            mine = [g["roles"][r] for r in g["mine"] if r in g["roles"]]
            top = max(mine, key=lambda r: r.get("position", 0))["name"] if mine else ""
            return top, bool(self._base(g, guild) & (ROLES | ADMIN))

    def role_name(self, guild, role):
        with self._lock:
            g = self.guilds.get(guild)
            return (g["roles"].get(role) or {}).get("name", "") if g else ""

    def channels(self, guild):
        """[(id, name, kind, category name, why it can't post there or "")] of the channels it could post in, in Discord's order."""
        with self._lock:
            g = self.guilds.get(guild)
            if g is None:
                return []
            cats = {c["id"]: c for c in g["channels"].values() if c.get("type") == CATEGORY}
            out = []
            for c in g["channels"].values():
                if c.get("type") not in POSTS_IN:
                    continue
                cat = cats.get(c.get("parent_id"))
                allowed = self._allowed(g, guild, c)
                why = ("it can't see it" if not allowed & VIEW else "it can't send there" if not allowed & SEND else
                       "it can't start a post there" if c["type"] in (FORUM, MEDIA) and not allowed & THREADS else "")
                out.append(((cat or {}).get("position", -1), c.get("position", 0), c["id"], c.get("name", "?"), c["type"],
                            (cat or {}).get("name", ""), why))
            out.sort(key=lambda o: (o[0], o[1]))
            return [o[2:] for o in out]

    def channel(self, guild, channel):
        with self._lock:
            g = self.guilds.get(guild)
            return dict(g["channels"].get(channel) or {}) if g else {}

    def channel_name(self, channel):
        with self._lock:
            for g in self.guilds.values():
                if channel in g["channels"]:
                    return g["channels"][channel].get("name", "")
        return ""

    def guild_of(self, channel):
        with self._lock:
            return next((gid for gid, g in self.guilds.items() if channel in g["channels"]), "")

    def check(self, guild, uses=()):
        """224: what it may not do. (missing in the whole server: [(bit, name, what for)], blocked by a channel's own settings:
        [(channel name, bit, name, what for, what uses it)]). uses: [(channel id, bits it needs there, what uses it)]."""
        with self._lock:
            g = self.guilds.get(guild)
            if g is None:
                return [], []
            owner = self.user.get("id") and g.get("owner") == self.user.get("id")
            base = -1 if owner or self._base(g, guild) & ADMIN else self._base(g, guild)
            missing = [need for need in NEEDS if not base & need[0]]
            blocked, seen = [], set()
            for channel, bits, what in uses:
                c = g["channels"].get(channel)
                if not c:
                    continue
                allowed = self._allowed(g, guild, c)
                for bit, name, why in NEEDS:
                    if bits & bit and base & bit and not allowed & bit and (channel, bit) not in seen:
                        seen.add((channel, bit))
                        blocked.append((c.get("name", "?"), bit, name, why, what))
            return missing, blocked

    def reload(self, guild):
        """(In the background) ask Discord again for the server's roles, channels and the bot's own roles (Check again, 224)."""
        roles, channels, me = self.rest.server(guild, self.user.get("id"))
        with self._lock:
            g = self.guilds.get(guild)
            if g is None:
                return
            g["roles"] = {r["id"]: r for r in roles}
            threads = {cid: c for cid, c in g["channels"].items() if c.get("type") in (10, 11, 12)}
            g["channels"] = {**threads, **{c["id"]: c for c in channels}}
            g["mine"] = list(me.get("roles", []))

    def may(self, guild, channel, bits):
        with self._lock:
            g = self.guilds.get(guild)
            c = g["channels"].get(channel) if g else None
            return bool(c) and self._allowed(g, guild, c) & bits == bits

    @staticmethod
    def _base(g, guild):
        """What the bot's roles (and @everyone, whose id is the server's) let it do in the whole server."""
        perms = 0
        for role in [guild, *g["mine"]]:
            perms |= int((g["roles"].get(role) or {}).get("permissions", 0))
        return perms

    def _allowed(self, g, guild, channel):
        """What the bot may do in this channel (Discord's own way of counting)."""
        if self.user.get("id") and g.get("owner") == self.user.get("id"):
            return -1
        perms = self._base(g, guild)
        if perms & ADMIN:
            return -1
        over = {o["id"]: o for o in channel.get("permission_overwrites", ())}
        if channel.get("parent_id") and channel.get("type") in (10, 11, 12):        # (a thread: its channel counts)
            parent = g["channels"].get(channel["parent_id"]) or {}
            over = {o["id"]: o for o in parent.get("permission_overwrites", ())}
        if guild in over:
            perms = (perms & ~int(over[guild]["deny"])) | int(over[guild]["allow"])
        deny = allow = 0
        for role in g["mine"]:
            if role in over:
                deny |= int(over[role]["deny"])
                allow |= int(over[role]["allow"])
        perms = (perms & ~deny) | allow
        mine = over.get(self.user.get("id"))
        if mine is not None:
            perms = (perms & ~int(mine["deny"])) | int(mine["allow"])
        return perms

    # ------------------------------------------------------------ posting (in the background)
    def post(self, channel, body, files=(), thread_name=""):
        """A message in a channel; in a forum channel a new post (needs thread_name). Returns {"id", "channel_id"}: in a forum the
        channel_id is that of the new post (thread)."""
        kind = self.channel(self.guild_of(channel), channel).get("type")
        if kind in (FORUM, MEDIA):
            if not thread_name:
                raise DiscordError("That's a forum channel: a message there starts a post, which needs a name.", 400, 220001)
            made = self.rest.thread(channel, thread_name, body, files)
            message = made.get("message") or {}
            return {"id": str(message.get("id") or made.get("id") or ""), "channel_id": str(made.get("id") or "")}
        sent = self.rest.send(channel, body, files)
        return {"id": str(sent.get("id") or ""), "channel_id": str(sent.get("channel_id") or channel)}

    def edit(self, channel, message, body, files=()):
        self.rest.edit(channel, message, body, files)

    def remove(self, channel, message):
        self.rest.delete(channel, message)

    def is_forum(self, channel):
        return self.channel(self.guild_of(channel), channel).get("type") in (FORUM, MEDIA)

    def parent_of(self, channel):
        """A thread's channel (forum or text), else ""."""
        found = self.channel(self.guild_of(channel), channel)
        return str(found.get("parent_id") or "") if found.get("type") in (10, 11, 12) else ""


class Interaction:
    """A command or a button that somebody used. Answer within 3 seconds: reply(), or wait() and later done()."""

    def __init__(self, bot, data):
        self.bot, self.data = bot, data
        self.id, self.token = data.get("id", ""), data.get("token", "")
        member = data.get("member") or {}
        self.user = member.get("user") or data.get("user") or {}
        self.user_id = self.user.get("id", "")
        self.name = member.get("nick") or self.user.get("global_name") or self.user.get("username") or "someone"
        self.roles = set(member.get("roles", ()))
        self.guild = data.get("guild_id", "")
        self.channel = data.get("channel_id", "")
        self.options = {o["name"]: o.get("value") for o in (data.get("data") or {}).get("options", ())}
        self.custom = (data.get("data") or {}).get("custom_id", "")
        try:
            self.permissions = int(member.get("permissions") or 0)
        except ValueError:
            self.permissions = 0
        self._waited = self._answered = False
        self.private = False            # (as the first answer was: the others are the same)

    @property
    def boss(self):
        """The owner of the server, or an admin: always allowed."""
        owner = (self.bot.guilds.get(self.guild) or {}).get("owner", "")
        return bool(self.user_id and self.user_id == owner) or bool(self.permissions & ADMIN)

    def _background(self, work):
        """(One after the other: the answer of a command that waited comes after “thinking…”.)"""
        before = getattr(self, "_last", None)

        def run():
            if before is not None:
                before.join(20)
            try:
                work()
            except DiscordError as exc:
                self.bot._log(f"answering on Discord: {exc}")
        self._last = threading.Thread(target=run, daemon=True)
        self._last.start()

    @staticmethod
    def _message(text="", embeds=(), private=False, components=()):
        data = {"content": text[:2000], "allowed_mentions": {"parse": []}}
        if embeds:
            data["embeds"] = list(embeds)
        if components:
            data["components"] = list(components)
        if private:
            data["flags"] = 64
        return data

    def reply(self, text="", embeds=(), private=False, components=(), files=()):
        """The answer; after the first one, another message under it (as private as the first)."""
        rest, files = self.bot.rest, list(files)
        if self._answered:
            data = self._message(text, embeds, self.private, components)
            self._background(lambda: rest.more(self.bot.application, self.token, data, files))
        elif self._waited:
            data = self._message(text, embeds, False, components)
            data.pop("flags", None)
            self._background(lambda: rest.follow_up(self.bot.application, self.token, data, files))
        else:
            self.private = private
            data = self._message(text, embeds, private, components)
            if files:
                self._background(lambda: rest.respond_files(self.id, self.token, data, files))
            else:
                self._background(lambda: rest.respond(self.id, self.token, 4, data))
        self._answered = True

    def suggest(self, choices):
        """(While someone types an option.) At most 25 of [{"name", "value"}]."""
        rest = self.bot.rest
        data = {"choices": list(choices)[:25]}
        self._background(lambda: rest.respond(self.id, self.token, 8, data))
        self._answered = True

    @property
    def answered(self):
        return self._answered

    def wait(self, private=False):
        """“ZerdBot is thinking…”: for an answer that takes longer than 3 seconds."""
        self._waited, self.private = True, private
        self._background(lambda: self.bot.rest.respond(self.id, self.token, 5, {"flags": 64} if private else None))

    # ------------------------------------------------------------ for buttons: the message the button is on
    def update(self, data, files=()):
        """Change the message the button is on, at once."""
        rest = self.bot.rest
        if files:
            self._background(lambda: rest.ask("POST", f"/interactions/{self.id}/{self.token}/callback", {"type": 7, "data": data}, files,
                                              auth=False))
        else:
            self._background(lambda: rest.respond(self.id, self.token, 7, data))
        self._answered = True

    def hold(self):
        """(A button whose answer takes longer.) Nothing shows; change() or whisper() later."""
        self._background(lambda: self.bot.rest.respond(self.id, self.token, 6))
        self._answered = self._held = True

    def change(self, data, files=()):
        """After hold(): change the message the button is on."""
        rest = self.bot.rest
        self._background(lambda: rest.follow_up(self.bot.application, self.token, data, files))

    def whisper(self, text):
        """A message only the one who pressed sees: after hold(), or as the answer."""
        if getattr(self, "_held", False):
            data = self._message(text, private=True)
            self._background(lambda: self.bot.rest.more(self.bot.application, self.token, data))
        else:
            self.reply(text, private=True)
