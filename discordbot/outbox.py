"""What other plugins post through the bot: Stream helper asks target(kind) for the channel of a kind of message; "" means: use
your webhook, as without this plugin. Shared as "bot" (api.share), so it's gone when this plugin is turned off.

post(), edit() and remove() wait for Discord: call them in the background.
"""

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

    def post(self, channel, body, files=(), thread_name=""):
        return self._bot().post(channel, body, files, thread_name)

    def edit(self, channel, message, body, files=()):
        self._bot().edit(channel, message, body, files)

    def remove(self, channel, message):
        self._bot().remove(channel, message)
