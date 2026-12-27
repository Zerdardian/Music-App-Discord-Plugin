"""218: a message with buttons that give or take roles (“Pick your pings”). It starts empty: you add each button yourself (an emoji,
its text and a role the bot can give). Only the roles on its buttons can be given, and only roles under the bot's own role, so it can
never give mod or admin.

Settings "role_buttons": {"channel", "title", "text", "buttons": [{"emoji" (itself, or <:name:id> for one of the server's own), "label", "role"}], "message" (posted: its id),
"posted_in" (its channel)}.
"""

from .emojipicker import custom
from .rest import DiscordError

MOST = 25                       # buttons on one message (5 rows of 5)
BLURPLE = 0x5865F2
STANDARD = {"channel": "", "title": "Pick your pings", "text": "Press a button to get or lose a role.", "buttons": [], "message": "", "posted_in": ""}


class RoleButtons:
    def __init__(self, plugin):
        self.plugin = plugin

    @property
    def settings(self):
        return {**STANDARD, **self.plugin.settings.get("role_buttons", {})}

    def change(self, **values):
        self.plugin.change(role_buttons={**self.settings, **values})

    def body(self):
        now = self.settings
        buttons = [b for b in now["buttons"] if b.get("role")][:MOST]
        rows = []
        for n, one in enumerate(buttons):
            if n % 5 == 0:
                rows.append({"type": 1, "components": []})
            button = {"type": 2, "style": 1 if n == 0 else 2, "label": (one.get("label") or "Role")[:80], "custom_id": "role:" + one["role"]}
            if one.get("emoji"):
                button["emoji"] = custom(one["emoji"]) or {"name": one["emoji"]}
            rows[-1]["components"].append(button)
        card = {"title": (now["title"] or STANDARD["title"])[:256], "description": (now["text"] or "")[:2000], "color": BLURPLE}
        return {"embeds": [card], "components": rows, "allowed_mentions": {"parse": []}}

    def problem(self):
        """Why it can't be posted now, or ""."""
        now, plugin = self.settings, self.plugin
        if not plugin.ready:
            return "The bot isn't connected."
        if not now["channel"]:
            return "Choose a channel first."
        if not any(b.get("role") for b in now["buttons"]):
            return "Add a button with a role first."
        can = {rid for rid, _name, give in plugin.bot.roles(plugin.guild) if give}
        cannot = [b.get("label") or "?" for b in now["buttons"] if b.get("role") and b["role"] not in can]
        if cannot:
            return f"The bot can't give the role of “{cannot[0]}”: in Server Settings › Roles it has to be under the bot's own role."
        return ""

    def post(self, told):
        """Post the message, or change the one that's there (in the same channel). told(problem or "", posted anew?)."""
        problem = self.problem()
        if problem:
            told(problem, False)
            return
        now, bot, body = self.settings, self.plugin.bot, self.body()
        channel, message = now["channel"], now["message"] if now["posted_in"] == now["channel"] else ""

        def work():
            if message:
                try:
                    bot.edit(channel, message, body)
                    return message, False
                except DiscordError as exc:
                    if exc.status != 404:
                        raise
            return str(bot.post(channel, body).get("id") or ""), True

        def done(answer, error):
            if error is not None:
                told(str(error) if isinstance(error, DiscordError) else "It couldn't be posted.", False)
                return
            self.change(message=answer[0], posted_in=channel)
            told("", answer[1])
        self.plugin.api.run_in_background(work, done)

    # ------------------------------------------------------------ pressed
    def pressed(self, asked, role):
        if not any(b.get("role") == role for b in self.settings["buttons"]):
            asked.reply("That button doesn't give a role any more.", private=True)
            return
        self.plugin.toggle_role(asked, role, "")
