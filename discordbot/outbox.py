"""What other plugins post through the bot: Stream helper asks target(kind) for the channel of a kind of message; "" means: use
your webhook, as without this plugin. Shared as "bot" (api.share), so it's gone when this plugin is turned off.

post(), edit() and remove() wait for Discord: call them in the background.
"""

from .rest import DiscordError

KINDS = [("live", "📣 Live on Discord", "bot"), ("patchnotes", "📝 Patch notes", "bot"), ("schedule", "📅 Schedule (weekly)", "bot"),
         ("commandlist", "📋 List of commands", "bot"), ("modlog", "🛡 Moderator log", "webhook"), ("clips", "🎬 Clips", "bot"),
         ("screenshots", "📸 Screenshots", "bot"), ("action", "⚡ Action “Post to Discord”", "bot")]
LIVE = {"role": "", "ping_role": True, "button": True, "update": True, "song": True, "viewers": True}


class Outbox:
    def __init__(self, plugin):
        self.plugin = plugin

    def _settings(self, kind):
        default = next((via for key, _, via in KINDS if key == kind), "webhook")
        return {"via": default, "channel": "", **self.plugin.settings["messages"].get(kind, {})}

    # ------------------------------------------------------------ for Stream helper (the app's thread)
    def ready(self):
        return self.plugin.ready

    def target(self, kind):
        """The channel for this kind of message, or "" (then its webhook)."""
        if not self.plugin.ready:
            return ""
        chosen = self._settings(kind)
        if chosen["via"] != "bot" or not chosen["channel"]:
            return ""
        bot = self.plugin.bot
        return chosen["channel"] if bot.guild_of(chosen["channel"]) == self.plugin.guild else ""

    def fallback(self):
        """When the bot can't send: use the webhook instead (if there is one)?"""
        return bool(self.plugin.settings["fallback"])

    def live_options(self):
        """{"role": the role of “Ping me when live” or "", "ping_role": ping that role (not @everyone), "button", "update", "song", "viewers"}"""
        options = {**LIVE, **self.plugin.settings["live"]}
        bot = self.plugin.bot
        if options["role"] and (bot is None or not bot.role_name(self.plugin.guild, options["role"])):
            options["role"] = ""
        return options

    def guild(self):
        """The server the bot posts in."""
        return self.plugin.guild

    def channel_name(self, channel):
        bot = self.plugin.bot
        return bot.channel_name(channel) if bot is not None else ""

    def is_forum(self, channel):
        bot = self.plugin.bot
        return bot is not None and bot.is_forum(channel)

    # ------------------------------------------------------------ posting (in the background)
    def _bot(self):
        bot = self.plugin.bot
        if bot is None or not bot.online:
            raise OSError("The Discord bot isn't online.")
        return bot

    @staticmethod
    def _as_bot(body):
        """(A bot can't take another name or picture.)"""
        return {key: value for key, value in body.items() if key not in ("username", "avatar_url")}

    def post(self, channel, body, files=(), thread_name=""):
        return self._bot().post(channel, self._as_bot(body), files, thread_name)

    def post_as(self, kind, channel, body, files=(), thread_name="", look=None):
        """228: through its own webhook for this kind of message (look: (name, PNG bytes) for it), when it may make one there; else as
        the bot itself. Returns {"id", "channel_id"}."""
        bot = self._bot()
        hooks = self.plugin.hooks
        if hooks.wanted(channel):
            try:
                return hooks.post(kind, channel, body, files, thread_name, look)
            except DiscordError as exc:
                if exc.code == 220001 or exc.status not in (403, 404):
                    raise
                self.plugin.api.log(f"Discord bot: its own webhook didn't work ({exc}); posted as the bot")
        return bot.post(channel, self._as_bot(body), files, thread_name)

    def hooks_of(self, channel):
        """{kind: link} of its own webhooks where this channel is (Stream helper keeps them, to change its messages with the bot off)."""
        return self.plugin.hooks.links(channel)

    def thread_of(self, thread):
        """The channel a thread is in (for Stream helper), or ""."""
        where, inside = self.plugin.hooks.parent(thread)
        return where if inside else ""

    def edit(self, channel, message, body, files=()):
        """Through its webhook if it posted it that way (also when the bot is offline), else as the bot."""
        if self.plugin.hooks.change(channel, message, body, files):
            return
        self._bot().edit(channel, message, self._as_bot(body), files)

    def remove(self, channel, message):
        if self.plugin.hooks.change(channel, message):
            return
        self._bot().remove(channel, message)
