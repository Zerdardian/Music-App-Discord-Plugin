"""The slash commands in your server: /song, /queue, /request, /schedule, /goals, /commands, /uptime, /skip and /sounds, and your own
commands of Stream helper that have “Also on Discord”. Slash commands need no reading of your channels: Discord sends each use.

They're put on your server (not on all of Discord: so they're there at once) when the bot connects, and again whenever the list
changes. Who may use one: everyone, or a role you pick; the owner of the server and admins always may.

Settings: "commands" {name: {"on", "role"}}, "only_in" (a channel, or "" for all), "private" (answers only the one who asked),
"limits" [{"role" ("" for everyone), "most", "wait", "longest"}] (0: no limit) for /request, "twitch_roles" {"subs", "vips", "mods"}
(what Twitch's Subs and Mods are on Discord, for your own commands), "actions_role" (may start sounds, alerts and OBS).
"""

import itertools
import json
import threading
import time

from .rest import DiscordError

BUILT_IN = [("song", "The song that plays now, with its cover and the next one", True),
            ("queue", "The next 5 songs", True),
            ("request", "Request a song (the same rules as !sr)", True),
            ("schedule", "The next streams", True),
            ("goals", "Where the goals are now", True),
            ("commands", "A link to the list of commands", True),
            ("uptime", "Live or not, and for how long", True),
            ("skip", "Skip the song (only for the role you pick)", False),
            ("sounds", "Play a sound effect (for mods)", True)]
NAMES = [name for name, _, _ in BUILT_IN]
MOST = 100                      # slash commands on one server (Discord's limit)
LOOK = 5                        # seconds between looking whether the list on Discord is still right
AGAIN = 60                      # seconds before trying again when Discord said no
PICK_FOR = 180                  # seconds the buttons under /request work (as choosing by number on Twitch)
LIMIT = {"role": "", "most": 1, "wait": 10, "longest": 6}
BLURPLE, GREEN, PURPLE = 0x5865F2, 0x23A55A, 0x9B7FE0
GOAL_ICONS = {"follows": "❤", "subs": "★", "bits": "💎"}


def clock(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02}:{seconds % 60:02}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02}"


def lasted(seconds):
    minutes = max(0, int(seconds)) // 60
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def named(song):
    return f"{song['artist']} – {song['title']}" if song.get("artist") else song.get("title", "?")


def generous(rows):
    """The most generous of these limits: 0 (no limit) wins; else the most songs, the shortest wait, the longest song."""
    if not rows:
        return {"most": 0, "wait": 0, "longest": 0}
    def best(key, pick):
        values = [int(row.get(key) or 0) for row in rows]
        return 0 if 0 in values else pick(values)
    return {"most": best("most", max), "wait": min(int(row.get("wait") or 0) for row in rows), "longest": best("longest", max)}


class Commands:
    def __init__(self, plugin):
        self.plugin = plugin
        self._sent = None               # the list as it was put on Discord (JSON), for the server it's in
        self._busy = False
        self._next = 0.0                # when to look again (time.monotonic())
        self.problem = ""
        self.mine = {}                  # Discord name -> id of a Stream helper command
        self.picks = {}                 # id -> what the buttons under an answer to /request are about
        self._pick_ids = itertools.count(1)

    @property
    def settings(self):
        return self.plugin.settings

    def chosen(self, name):
        default = next((on for n, _, on in BUILT_IN if n == name), False)
        return {"on": default, "role": "", **self.settings["commands"].get(name, {})}

    # ------------------------------------------------------------ the list on Discord
    def wanted(self):
        """[command as Discord takes it], the built-in ones that are on and then yours, at most 100."""
        out = []
        for name, about, _ in BUILT_IN:
            if not self.chosen(name)["on"]:
                continue
            one = {"name": name, "type": 1, "description": about, "dm_permission": False}
            if name == "request":
                one["options"] = [{"type": 3, "name": "song", "description": "The title, the artist or both", "required": True, "max_length": 200}]
            elif name == "sounds":
                one["options"] = [{"type": 3, "name": "sound", "description": "Start typing its name", "required": True, "autocomplete": True,
                                   "max_length": 100}]
            out.append(one)
        self.mine = {}
        for item in self.helper_commands():
            if len(out) >= MOST:
                break
            if item["name"] in NAMES or item["name"] in self.mine:
                continue
            self.mine[item["name"]] = item["id"]
            out.append({"name": item["name"], "type": 1, "description": item["about"][:100] or item["twitch"], "dm_permission": False,
                        "options": [{"type": 3, "name": "text", "description": "What you'd type after it on Twitch", "required": False,
                                     "max_length": 200}]})
        return out

    def helper_commands(self):
        helper = self.plugin.link.helper()
        try:
            return helper.commands() if helper is not None and hasattr(helper, "commands") else []
        except Exception as exc:
            self.plugin.api.log(f"Discord bot: Stream helper's commands: {exc!r}")
            return []

    def counted(self):
        """(how many there are, how many of them are your own)"""
        wanted = self.wanted()
        return len(wanted), sum(1 for one in wanted if one["name"] not in NAMES)

    def changed(self):
        """(The list or the server changed: put it on Discord again soon.)"""
        self._next = 0.0

    def tick(self):
        """(The app's thread, often.) Keep the handlers and the list on Discord as they should be."""
        bot, plugin = self.plugin.bot, self.plugin
        if bot is None or not bot.online or not plugin.guild or self._busy or time.monotonic() < self._next:
            return
        self._next = time.monotonic() + LOOK
        wanted = self.wanted()
        bot.commands.clear()
        bot.commands.update({one["name"]: (lambda asked, name=one["name"]: self.use(asked, name)) for one in wanted})
        bot.suggestions.clear()
        if any(one["name"] == "sounds" for one in wanted):
            bot.suggestions["sounds"] = self._sound_choices
        key = json.dumps([plugin.guild, bot.application, wanted], sort_keys=True)
        if key == self._sent:
            return
        self._busy = True
        guild, application = plugin.guild, bot.application

        def done(_answer, error):
            self._busy = False
            if error is not None:
                self.problem = str(error) if isinstance(error, DiscordError) else "The commands couldn't be put on Discord."
                self._next = time.monotonic() + AGAIN
                plugin.api.log(f"Discord bot: {self.problem}")
            else:
                self._sent, self.problem = key, ""
            plugin._changed()
        plugin.api.run_in_background(lambda: bot.rest.commands(application, guild, wanted), done)

    # ------------------------------------------------------------ who, where
    def _may(self, asked, role):
        return asked.boss or not role or role in asked.roles

    def use(self, asked, name):
        only = self.settings["only_in"]
        if only and asked.channel != only and not asked.boss:
            where = self.plugin.bot.channel_name(only)
            asked.reply(f"Use the commands in #{where}." if where else "The commands can't be used here.", private=True)
            return
        if name in self.mine:
            self._theirs(asked, name)
            return
        role = self.role_of(name)
        if name == "sounds" and not role and not asked.boss:
            asked.reply("/sounds is for mods: choose Twitch's Mods role first (Settings › Discord bot › Commands).", private=True)
            return
        if not self._may(asked, role):
            asked.reply("You don't have the role for this command.", private=True)
            return
        getattr(self, "_" + name)(asked)

    def role_of(self, name):
        """The role a command needs ("" for everyone). /sounds: Twitch's Mods role unless you picked another."""
        role = self.chosen(name)["role"]
        if name == "sounds" and not role:
            role = self.settings["twitch_roles"].get("mods", "")
        return role

    @property
    def private(self):
        return bool(self.settings["private"])

    # ------------------------------------------------------------ the built-in ones
    def _song(self, asked):
        link = self.plugin.link
        song = link.song()
        if song is None or not song.get("playing") and not song.get("position"):
            asked.reply("Nothing plays right now.", private=self.private)
            return
        lines = [f"**{named(song)}**"]
        if song.get("length"):
            lines.append(f"{clock(song.get('position') or 0)} / {clock(song['length'])}" + ("" if song.get("playing") else " · paused"))
        coming = link.coming(1)
        if coming:
            lines.append(f"Next: {named(coming[0])}")
        card = {"title": "▶ Now playing", "description": "\n".join(lines), "color": BLURPLE}
        cover = link.cover(song["path"]) if song.get("path") else b""
        if cover:
            card["thumbnail"] = {"url": "attachment://cover.png"}
        asked.reply(embeds=[card], private=self.private, files=[("cover.png", cover)] if cover else ())

    def _queue(self, asked):
        coming = self.plugin.link.coming(5)
        if not coming:
            asked.reply("Nothing is coming up.", private=self.private)
            return
        lines = [f"{n}. {named(song)}" + (" · in Up next" if song.get("queued") else "") for n, song in enumerate(coming, 1)]
        asked.reply(embeds=[{"title": "⏭ Coming up", "description": "\n".join(lines)[:4000], "color": BLURPLE}], private=self.private)

    def limits(self, asked):
        """The /request limits of this person: the most generous of their roles."""
        if asked.boss:
            return {"most": 0, "wait": 0, "longest": 0}
        rows = [row for row in self.settings["limits"] if not row.get("role") or row["role"] in asked.roles]
        return generous(rows or [LIMIT])

    def _request(self, asked):
        link = self.plugin.link
        ask = link.request()
        if ask is None:
            asked.reply("Song requests need the Twitch plugin (1.15.0 or newer), turned on.", private=True)
            return
        text = str(asked.options.get("song") or "").strip()
        asked.wait(private=self.private)
        limits = self.limits(asked)

        def answer(said, ok, request):
            try:
                choices = link.choices(asked.user_id)
                if not ok or request is None:
                    if said == "Which one?" and choices and not choices["added"]:
                        pid = self._remember(asked, choices, limits)
                        asked.reply("**Which one?**", components=self._buttons(pid, choices["songs"], None))
                    else:
                        asked.reply(said or "That didn't work.")
                    return
                card, files = self._card(request, "🎵 Added to Up next", f"asked by {asked.name} (Discord)")
                parts = ()
                if choices and choices["added"] == request["path"] and len(choices["songs"]) > 1:
                    pid = self._remember(asked, choices, limits)
                    parts = self._buttons(pid, choices["songs"], request["path"])
                asked.reply(embeds=[card], files=files, components=parts)
            except Exception as exc:
                self.plugin.api.log(f"Discord bot: /request: {exc!r}")
                asked.reply("That didn't work.")
        try:
            ask(text, asked.user_id, f"{asked.name} (Discord)", limits, answer)
        except Exception as exc:
            self.plugin.api.log(f"Discord bot: /request: {exc!r}")
            asked.reply("That didn't work.")

    def _card(self, request, title, who):
        """The card about a request in Up next: (embed, files)."""
        link = self.plugin.link
        waiting = link.up_next()
        place = waiting.index(request["path"]) + 1 if request["path"] in waiting else 0
        now, before = link.song(), 0.0
        if now is not None and now.get("length"):
            before += max(0, now["length"] - (now.get("position") or 0))
        songs = {song["path"]: song for song in link.coming(max(place, 1))}
        before += sum((songs.get(path) or {}).get("length") or 0 for path in waiting[:max(place - 1, 0)])
        lines = [f"**{named(request)}**"]
        if place:
            lines.append(f"Place {place}" + (f" · in about {max(1, round(before / 60))} min" if before else ""))
        lines.append(who)
        card = {"title": title, "description": "\n".join(lines), "color": GREEN}
        cover = link.cover(request["path"])
        if cover:
            card["thumbnail"] = {"url": "attachment://cover.png"}
        return card, ([("cover.png", cover)] if cover else [])

    # ------------------------------------------------------------ /request: the other songs as buttons (226)
    def _remember(self, asked, choices, limits):
        """Keep what these buttons are about; they stop after the time Twitch gives to choose (3 minutes)."""
        pid = format(next(self._pick_ids), "x")
        self.picks[pid] = {"user": asked.user_id, "name": asked.name, "token": asked.token, "limits": limits, "done": False,
                           "added": choices["added"], "songs": {s["number"]: s for s in choices["songs"]}}
        timer = threading.Timer(max(1.0, min(PICK_FOR, choices.get("left", PICK_FOR))), self._expire, (pid,))
        timer.daemon = True
        timer.start()
        return pid

    @staticmethod
    def _buttons(pid, songs, added):
        """One row: up to 4 other songs and “✕ Take it out”, or (nothing added yet) numbered songs and Cancel."""
        def label(song, number=None):
            text = f"{song['title']} · {song['album']}" if song.get("album") else named(song)
            text = (f"{number} · " if number else "") + text
            return text if len(text) <= 80 else text[:79].rstrip() + "…"
        if added:
            row = [{"type": 2, "style": 2, "label": label(s), "custom_id": f"pick:{pid}:{s['number']}"}
                   for s in songs if s["path"] != added][:4]
            row.append({"type": 2, "style": 2, "label": "✕ Take it out", "custom_id": f"pick:{pid}:out"})
        else:
            row = [{"type": 2, "style": 1, "label": label(s, s["number"]), "custom_id": f"pick:{pid}:{s['number']}"} for s in songs[:4]]
            row.append({"type": 2, "style": 2, "label": "Cancel", "custom_id": f"pick:{pid}:cancel"})
        return [{"type": 1, "components": row}]

    def _expire(self, pid):
        pick = self.picks.pop(pid, None)
        bot = self.plugin.bot
        if pick is None or pick["done"] or bot is None:
            return
        pick["done"] = True
        try:
            bot.rest.follow_up(bot.application, pick["token"], {"components": []})
        except Exception as exc:
            self.plugin.api.log(f"Discord bot: taking the /request buttons away: {exc!r}")

    def picked(self, asked, rest):
        """A button under the answer to /request."""
        pid, _, what = rest.partition(":")
        pick = self.picks.get(pid)
        if pick is None or pick["done"]:
            asked.reply("Too late: choosing is over. Use /request again.", private=True)
            return
        if asked.user_id != pick["user"]:
            asked.reply(f"Only {pick['name']} can choose here. Use /request for a song of your own.", private=True)
            return
        link = self.plugin.link
        if what == "cancel":
            pick["done"] = True
            self.picks.pop(pid, None)
            asked.update({"content": "No song chosen.", "components": []})
            return
        if what == "out":
            said, ok = link.take_back(pick["user"], pick["added"] or "")
            if not ok:
                asked.whisper(said or "That didn't work.")
                return
            pick["done"] = True
            self.picks.pop(pid, None)
            old = next((s for s in pick["songs"].values() if s["path"] == pick["added"]), None)
            card = {"title": "↩ Taken out", "description": (f"~~{named(old)}~~\n" if old else "") + f"asked by {pick['name']} (Discord)",
                    "color": 0x80848E}
            asked.update({"embeds": [card], "components": [], "attachments": []})
            return
        try:
            number = int(what)
        except ValueError:
            asked.whisper("That button doesn't do anything any more.")
            return
        ask = link.request()
        if ask is None or number not in pick["songs"]:
            asked.whisper("Song requests need the Twitch plugin (1.15.0 or newer), turned on.")
            return
        asked.hold()
        before = next((s for s in pick["songs"].values() if s["path"] == pick["added"]), None)

        def answer(said, ok, request):
            try:
                if not ok or request is None:
                    asked.whisper(said or "That didn't work.")
                    return
                pick["done"] = True
                self.picks.pop(pid, None)
                who = f"asked by {pick['name']} (Discord)" + (f" · was {named(before)}" if before else "")
                card, files = self._card(request, "🎵 Changed in Up next" if before else "🎵 Added to Up next", who)
                asked.change({"content": "", "embeds": [card], "components": []}, files)
            except Exception as exc:
                self.plugin.api.log(f"Discord bot: /request button: {exc!r}")
                asked.whisper("That didn't work.")
        try:
            ask(str(number), pick["user"], f"{pick['name']} (Discord)", pick["limits"], answer)
        except Exception as exc:
            self.plugin.api.log(f"Discord bot: /request button: {exc!r}")
            asked.whisper("That didn't work.")

    def _schedule(self, asked):
        helper = self.plugin.link.helper()
        if helper is None or not hasattr(helper, "schedule"):
            asked.reply("The schedule needs Stream helper (1.19.0 or newer).", private=True)
            return
        week, back = helper.schedule()
        lines = [f"<t:{int(start)}:F> · {what}" for start, what in week]
        if back:
            lines.append(f"🌴 On a break; back {back}.")
        text = "\n".join(lines) or "Nothing planned in the coming week."
        asked.reply(embeds=[{"title": "📅 The next streams", "description": text[:4000], "color": PURPLE}], private=self.private)

    def _goals(self, asked):
        helper = self.plugin.link.helper()
        if helper is None or not hasattr(helper, "goals"):
            asked.reply("The goals need Stream helper (1.19.0 or newer).", private=True)
            return
        lines = []
        for goal in helper.goals():
            share = min(1.0, goal["now"] / goal["target"]) if goal["target"] else 1.0
            bar = "▰" * round(share * 10) + "▱" * (10 - round(share * 10))
            lines.append(f"{GOAL_ICONS.get(goal['kind'], '•')} **{goal['text'] or goal['kind']}**\n{bar} {goal['now']:,} / {goal['target']:,}")
        asked.reply(embeds=[{"title": "🎯 Goals", "description": "\n".join(lines)[:4000] or "There are no goals right now.",
                             "color": PURPLE}], private=self.private)

    def _commands(self, asked):
        helper = self.plugin.link.helper()
        found = helper.command_list_link() if helper is not None and hasattr(helper, "command_list_link") else ""
        asked.reply(f"📋 The commands: {found}" if found else "There's no list of commands on Discord yet.", private=self.private)

    def _uptime(self, asked):
        live = self.plugin.link.live()
        if not live.get("live"):
            asked.reply("Not live right now.", private=self.private)
            return
        began = live.get("began") or 0
        text = "🔴 Live" + (f" for {lasted(time.time() - began)}" if began else "") + (f", playing {live['game']}" if live.get("game") else "")
        asked.reply(text + (f": <{live['url']}>" if live.get("url") else "."), private=self.private)

    def _skip(self, asked):
        if not self.chosen("skip")["role"] and not asked.boss:
            asked.reply("/skip needs a role first (Settings › Discord bot › Commands).", private=True)
            return
        song = self.plugin.link.song()
        if song is None:
            asked.reply("Nothing plays right now.", private=True)
            return
        self.plugin.link.skip()
        asked.reply(f"⏭ Skipped {named(song)} ({asked.name}).", private=self.private)

    # ------------------------------------------------------------ yours (Stream helper)
    def _theirs(self, asked, name):
        helper = self.plugin.link.helper()
        command = next((c for c in self.helper_commands() if c["name"] == name), None)
        if helper is None or command is None:
            asked.reply("That command isn't there any more.", private=True)
            return
        roles = self.settings["twitch_roles"]
        need = {"subs": [roles.get("subs"), roles.get("vips"), roles.get("mods")], "vips": [roles.get("vips"), roles.get("mods")],
                "mods": [roles.get("mods")]}.get(command["who"], [])
        if command["who"] != "all" and not asked.boss and not {role for role in need if role} & asked.roles:
            asked.reply("You don't have the role for this command.", private=True)
            return
        actions_role = self.settings["actions_role"]
        actions = asked.boss or bool(actions_role) and actions_role in asked.roles

        def answer(text):
            if text.strip():
                asked.reply(text, private=self.private)
        problem = helper.run(command["id"], asked.name, asked.user_id, str(asked.options.get("text") or ""), actions, answer)
        if problem:
            asked.reply(problem, private=True)
        elif not asked.answered:
            asked.wait(private=self.private)      # (it says something later: after a wait, or once Twitch answered)
            self.plugin.api.after(8000, lambda: None if asked.answered else asked.reply("✓"))

    # ------------------------------------------------------------ /sounds (for mods)
    def usable_sounds(self):
        """[{"id", "name", "group"}] of Sound effects' sounds that aren't turned off, or None without that plugin."""
        player = self.plugin.link.sounds()
        if player is None:
            return None
        out = []
        for sound in player.sounds():
            try:
                problem = player.problem("sound:" + sound["id"])
            except Exception:
                problem = ""
            if problem not in ("the sound is turned off", "the sound is gone"):
                out.append(sound)
        return out

    def _sound_choices(self, asked):
        role = self.role_of("sounds")
        if not asked.boss and (not role or role not in asked.roles):
            return []
        typed = str(asked.options.get("sound") or "").strip().casefold()
        found = [s for s in self.usable_sounds() or [] if typed in s["name"].casefold() or typed in (s.get("group") or "").casefold()]
        found.sort(key=lambda s: (not s["name"].casefold().startswith(typed), s["name"].casefold()))
        return [{"name": (s["name"] + (f" · {s['group']}" if s.get("group") else ""))[:100], "value": s["id"][:100]} for s in found[:25]]

    def _sounds(self, asked):
        player, sounds = self.plugin.link.sounds(), self.usable_sounds()
        if player is None or sounds is None:
            asked.reply("/sounds needs the Sound effects plugin, turned on.", private=True)
            return
        typed = str(asked.options.get("sound") or "").strip()
        sound = next((s for s in sounds if s["id"] == typed), None) or next((s for s in sounds if s["name"].casefold() == typed.casefold()), None)
        if sound is None:
            off = next((s for s in player.sounds() if s["id"] == typed or s["name"].casefold() == typed.casefold()), None)
            asked.reply(f"“{off['name']}” is turned off." if off else f"There's no sound called “{typed}”: pick one from the list.",
                        private=True)
            return
        problem = player.problem("sound:" + sound["id"])
        if problem:
            asked.reply(f"“{sound['name']}” can't play now: {problem}.", private=True)
            return
        played = player.play("sound:" + sound["id"], who=asked.name)
        if played:
            asked.reply(f"🔊 {played} (by {asked.name}, from Discord)", private=self.private)
        else:
            asked.reply(f"“{sound['name']}” didn't play.", private=True)
