"""228: the bot posts Stream helper's messages through webhooks it makes itself: one for each kind of message in each channel, with
that kind's name and picture. A message of a webhook can be changed by whoever has its link, so the bot changes them while it runs,
and Stream helper (which keeps the links too) when the bot is off. The bot only ever touches webhooks it made itself.

The links are kept in a file Windows encrypts for this Windows user (secret.py): {"hooks": {"channel/kind": {"link", "look"}},
"threads": {thread: its channel}}. Never in the settings, a backup, a report or the log. Everything here waits for Discord: call it in
the background.
"""

import base64
import hashlib
import json
import os
import threading

from . import secret
from .rest import DiscordError, Rest

FILE = "webhooks.bin"
NAMES = {"live": "Live on Twitch", "patchnotes": "Patch notes", "schedule": "Schedule", "commandlist": "Commands",
         "modlog": "Moderator log", "clips": "Clips", "screenshots": "Screenshots", "action": "Stream helper"}
GONE = (10015, 50027)           # Discord: unknown webhook, wrong webhook token
NOT_ITS = (10008, 50006, 50035)  # (a message that isn't of this webhook, or nothing to change: try the next way)


def fingerprint(name, picture):
    return hashlib.sha256(name.encode() + b"|" + picture).hexdigest()[:16]


class Hooks:
    def __init__(self, plugin):
        self.plugin = plugin
        self._file = os.path.join(plugin.api.data_dir, FILE)
        self._kept = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ kept
    def _all(self):
        if self._kept is None:
            try:
                self._kept = json.loads(secret.load(self._file) or "{}")
            except ValueError:
                self._kept = {}
            self._kept.setdefault("hooks", {})
            self._kept.setdefault("threads", {})
        return self._kept

    def _save(self):
        secret.save(self._file, json.dumps(self._kept), self.plugin.api.log)

    def forget_all(self):
        """(Disconnect: the token is forgotten, and so are its webhooks' links.)"""
        with self._lock:
            self._kept = {"hooks": {}, "threads": {}}
            secret.save(self._file, "", self.plugin.api.log)

    def parent(self, channel):
        """(the channel its webhooks are in, the thread or "")."""
        bot = self.plugin.bot
        above = (bot.parent_of(channel) if bot is not None else "") or self._all()["threads"].get(channel, "")
        return (above, channel) if above else (channel, "")

    def links(self, channel):
        """{kind: link} of its webhooks where this channel (or thread) is."""
        where, _thread = self.parent(channel)
        with self._lock:
            return {key.partition("/")[2]: one["link"] for key, one in self._all()["hooks"].items() if key.partition("/")[0] == where}

    def remember_thread(self, thread, channel):
        with self._lock:
            threads = self._all()["threads"]
            if thread and threads.get(thread) != channel:
                threads[thread] = channel
                for old in list(threads)[:-500]:        # (only the newest)
                    del threads[old]
                self._save()

    # ------------------------------------------------------------ when it's used
    def wanted(self, channel):
        """Post through a webhook of its own in this channel? (The tick, and the right “Manage Webhooks” there.)"""
        from .bot import HOOKS
        bot, plugin = self.plugin.bot, self.plugin
        if not plugin.settings.get("own_webhooks", True) or bot is None or not plugin.guild:
            return False
        where, _thread = self.parent(channel)
        return bot.may(plugin.guild, where, HOOKS)

    def _link(self, rest, where, kind, look):
        """The link of its webhook for this kind there, made (or given the new name and picture) when needed."""
        name, picture = look if look else ("", b"")
        name = " ".join((name or NAMES.get(kind, "Stream helper")).split())[:80] or "Stream helper"
        print_ = fingerprint(name, picture or b"")
        avatar = "data:image/png;base64," + base64.b64encode(picture).decode() if picture else ""
        key = f"{where}/{kind}"
        with self._lock:
            kept = dict(self._all()["hooks"].get(key) or {})
        if kept.get("link"):
            if kept.get("look") != print_:
                try:
                    rest.change_webhook(kept["link"], name, avatar)
                except DiscordError as exc:
                    if exc.code not in GONE and exc.status != 404:
                        raise
                    kept = {}
                else:
                    kept["look"] = print_
                    with self._lock:
                        self._all()["hooks"][key] = kept
                        self._save()
            if kept.get("link"):
                return kept["link"]
        made = rest.make_webhook(where, name, avatar)
        link = f"{rest.base}/webhooks/{made['id']}/{made['token']}"
        with self._lock:
            self._all()["hooks"][key] = {"link": link, "look": print_}
            self._save()
        self.plugin.api.log(f"Discord bot: made a webhook of its own for {NAMES.get(kind, kind)} in #{self.plugin.bot.channel_name(where) or where}")
        return link

    def _drop(self, link):
        with self._lock:
            hooks = self._all()["hooks"]
            for key in [key for key, one in hooks.items() if one.get("link") == link]:
                del hooks[key]
            self._save()

    # ------------------------------------------------------------ posting (in the background)
    def post(self, kind, channel, body, files=(), thread_name="", look=None):
        """Like Bot.post(), through its webhook for this kind. Returns {"id", "channel_id"}."""
        rest = self.plugin.bot.rest
        where, thread = self.parent(channel)
        if self.plugin.bot.is_forum(where) and not thread:
            if not thread_name:
                raise DiscordError("That's a forum channel: a message there starts a post, which needs a name.", 400, 220001)
            body = {**body, "thread_name": thread_name[:100]}
        for _ in range(2):
            link = self._link(rest, where, kind, look)
            try:
                sent = rest.hook_send(link, body, files, thread)
                break
            except DiscordError as exc:
                if exc.code not in GONE and exc.status != 404:     # (its webhook was taken away on Discord: make it again)
                    raise
                self._drop(link)
        else:
            raise DiscordError("Its webhook there can't be used.", 404)
        channel_id = str(sent.get("channel_id") or channel)
        if channel_id != where and channel_id != channel:
            self.remember_thread(channel_id, where)
        return {"id": str(sent.get("id") or ""), "channel_id": channel_id}

    def change(self, channel, message, body=None, files=()):
        """Change (body) or take away (None) a message through one of its webhooks there. True when one of them could."""
        rest = self.plugin.bot.rest if self.plugin.bot is not None else Rest("")      # (a webhook needs no token: also offline)
        _where, thread = self.parent(channel)
        for link in self.links(channel).values():
            try:
                if body is None:
                    rest.hook_delete(link, message, thread)
                else:
                    rest.hook_edit(link, message, body, files, thread)
                return True
            except DiscordError as exc:
                if exc.code in GONE:
                    self._drop(link)
                elif exc.status not in (400, 403, 404) and exc.code not in NOT_ITS:
                    raise
        return False
