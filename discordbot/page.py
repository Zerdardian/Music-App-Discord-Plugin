"""The pages of the Discord bot in Settings: setting it up (the bot), what goes through it (Messages), the slash commands
(Commands) and the buttons that give roles (Role buttons)."""

import tkinter as tk
import webbrowser
from tkinter import ttk

from .bot import FORUM, MEDIA, TEXT, invite_link
from .emojipicker import FONT as EMOJI_FONT, EmojiPicker, as_text, custom, picture
from .commands import BUILT_IN, LIMIT, MOST
from .roles import MOST as MOST_BUTTONS
from .outbox import KINDS
from .plugin import STATUS

TITLES = ["Discord bot", "Messages", "Commands", "Role buttons"]


def titles(plugin):
    """The pages now: with Stream helper's Discord pages (Live on Discord, Patch notes, Command list, Moderator log) after Messages
    when it lends them (see its lent.py)."""
    lent = plugin.link.helper_pages()
    if lent is None:
        return list(TITLES)
    try:
        theirs = [title for _key, title in lent.titles()]
    except Exception:
        return list(TITLES)
    return TITLES[:2] + theirs + TITLES[2:]
VIA = {"bot": "Bot", "webhook": "Webhook"}
NO_ROLE = "(no button)"
EVERYONE = "Everyone"
NOBODY = "(nobody: only the owner and admins)"
EVERY_CHANNEL = "(every channel)"
MOSTS = {0: "no limit", 1: "1", 2: "2", 3: "3", 5: "5", 10: "10"}
WAITS = {0: "none", 1: "1 min", 2: "2 min", 5: "5 min", 10: "10 min", 15: "15 min", 30: "30 min", 60: "1 hour"}
LONGEST = {0: "no limit", 4: "4 min", 5: "5 min", 6: "6 min", 8: "8 min", 10: "10 min", 15: "15 min", 20: "20 min"}
WIDTH = 600
PORTAL = "https://discord.com/developers/applications"
GREEN, ORANGE, RED = "#1db954", "#e0a030", "#ff6b6b"


def head(page, text, top=18):
    ttk.Label(page, text=text, style="Section.TLabel").pack(anchor="w", pady=(top, 6))


def note(page, text, top=0, width=WIDTH):
    label = ttk.Label(page, text=text, style="Muted.TLabel", wraplength=width, justify="left")
    label.pack(anchor="w", pady=(top, 0))
    return label


class Pages:
    def __init__(self, plugin, host, names=None):
        self.plugin, self.host, self.win = plugin, host, host.win
        self.colors = plugin.api.colors()
        self.names = list(names or TITLES)
        frame = {name: host.frames[n] for n, name in enumerate(self.names)}
        self.parts = []
        self.parts.append(SetupPage(self, frame["Discord bot"]))
        self.parts.append(MessagesPage(self, frame["Messages"]))
        self.parts.append(CommandsPage(self, frame["Commands"]))
        self.parts.append(RolesPage(self, frame["Role buttons"]))
        self.lent = {}                  # title -> [key, frame, the page once made] of Stream helper's pages shown here
        helper = plugin.link.helper_pages()
        for key, title in (helper.titles() if helper is not None else []):
            if title in frame:
                self.lent[title] = [key, frame[title], None]
        plugin.listeners.append(self.refresh)
        self.refresh()

    def refresh(self):
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        for part in self.parts:
            part.refresh()

    def shown(self, index):
        self.refresh()
        title = self.names[index] if 0 <= index < len(self.names) else ""
        if title in self.lent:
            self.show_lent(title)

    def show_lent(self, title):
        """One of Stream helper's pages: made the first time it's shown (by Stream helper, in our frame), then looked at again."""
        helper, one = self.plugin.link.helper_pages(), self.lent[title]
        if helper is None:
            return
        try:
            if one[2] is None:
                one[2] = helper.build(one[0], one[1])
            helper.shown(one[2])
        except Exception as exc:
            import traceback
            where = " < ".join(f"{f.name}:{f.lineno}" for f in reversed(traceback.extract_tb(exc.__traceback__)[-3:]))
            self.plugin.api.log(f"Discord bot: Stream helper's page {title}: {exc!r} ({where})")

    def closed(self):
        if self.refresh in self.plugin.listeners:
            self.plugin.listeners.remove(self.refresh)


class SetupPage:
    """214: make a bot, paste its token, invite it; then which server and what it shows."""

    def __init__(self, pages, page):
        self.pages, self.plugin, c = pages, pages.plugin, pages.colors
        self.state = tk.Label(page, anchor="w", justify="left", wraplength=WIDTH, padx=10, pady=8, bg=c["PANEL"], fg=c["FG"])
        self.state.pack(fill="x", pady=(0, 6))
        self.rights = tk.Frame(page, bg=c["PANEL"], highlightthickness=1, highlightbackground=ORANGE)    # 224: what it may not do
        self._rights_now = None

        head(page, "1. MAKE A BOT ON DISCORD", 8)
        note(page, "Once: in the Discord Developer Portal, New Application (any name, such as “ZerdBot”), then Bot on the left. "
                   "No privileged intents are needed: leave them all off.")
        ttk.Button(page, text="Open the portal ↗", takefocus=0, command=lambda: webbrowser.open(PORTAL)).pack(anchor="w", pady=(6, 0))

        head(page, "2. PASTE ITS TOKEN")
        row = ttk.Frame(page)
        row.pack(fill="x")
        self.token = ttk.Entry(row, show="•", width=46)
        self.token.pack(side="left", ipady=3)
        if self.plugin.token:
            self.token.insert(0, self.plugin.token)
        self.token.bind("<Return>", lambda e: self._keep())
        self.showing = False
        self.show_btn = ttk.Button(row, text="Show", takefocus=0, width=6, command=self._show)
        self.show_btn.pack(side="left", padx=(6, 0))
        ttk.Button(row, text="Save and connect", style="Accent.TButton", takefocus=0, command=self._keep).pack(side="left", padx=(6, 0))
        note(page, "Bot › Reset Token in the portal, then copy it. It's kept encrypted on this PC and only ever sent to Discord: never in "
                   "the settings, a backup, a report or the log. Keep it to yourself.", 4)

        head(page, "3. INVITE IT TO YOUR SERVER")
        row = ttk.Frame(page)
        row.pack(fill="x")
        self.invite = ttk.Button(row, text="Invite to my server… ↗", takefocus=0, command=self._invite)
        self.invite.pack(side="left")
        self.invite_note = ttk.Label(row, style="Muted.TLabel")
        self.invite_note.pack(side="left", padx=10)
        note(page, "Opens Discord with exactly the permissions it needs, nothing more (never Administrator): see messages, send them with "
                   "pictures and files, start posts in a forum, mention @everyone (only when you choose it), and give the roles you pick.", 4)

        head(page, "THE BOT")
        grid = ttk.Frame(page)
        grid.pack(fill="x")
        ttk.Label(grid, text="Server").grid(row=0, column=0, sticky="w", pady=3)
        self.server = ttk.Combobox(grid, state="readonly", width=40)
        self.server.grid(row=0, column=1, sticky="w", padx=(14, 0), pady=3)
        self.server.bind("<<ComboboxSelected>>", lambda e: self._server())
        ttk.Label(grid, text="Its status").grid(row=1, column=0, sticky="w", pady=3)
        self.status = ttk.Combobox(grid, state="readonly", width=40, values=list(STATUS.values()))
        self.status.grid(row=1, column=1, sticky="w", padx=(14, 0), pady=3)
        self.status.set(STATUS.get(self.plugin.settings["status"], STATUS["song"]))
        self.status.bind("<<ComboboxSelected>>", lambda e: self._status())
        note(page, "In the member list: “Streaming <game>” with a link while you're live, else “Listening to <song>”.", 2)

        row = ttk.Frame(page)
        row.pack(fill="x", pady=(14, 0))
        self.test = ttk.Button(row, text="Test: send a message…", takefocus=0, command=self._test)
        self.test.pack(side="left")
        ttk.Button(row, text="Disconnect", takefocus=0, command=self._disconnect).pack(side="left", padx=(8, 0))
        self.told = ttk.Label(page, style="Muted.TLabel", wraplength=WIDTH, justify="left")
        self.told.pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------ what it shows
    def refresh(self):
        plugin, bot = self.plugin, self.plugin.bot
        kind, text = plugin.state_text()
        self.state.configure(text=("● " if kind else "") + text, fg={"ok": GREEN, "wait": ORANGE, "bad": RED}.get(kind, self.pages.colors["MUTED"]))
        ready = bot is not None and bot.online
        self.invite.state(["!disabled"] if bot is not None and bot.application else ["disabled"])
        self.invite_note.configure(text="" if bot is not None and bot.application else "(after step 2)")
        guilds = bot.guild_list() if bot is not None else []
        self._guilds = guilds
        self.server.configure(values=[name for _, name in guilds])
        self.server.set(dict(guilds).get(plugin.guild, "") if guilds else "")
        self.test.state(["!disabled"] if ready and plugin.guild else ["disabled"])
        self._rights()

    # ------------------------------------------------------------ 224: what it may not do
    def _rights(self):
        missing, blocked, new = self.plugin.permissions()
        problem = self.plugin.commands.problem if self.plugin.bot is not None and self.plugin.bot.online else ""
        now = (tuple(missing), tuple(blocked), new, problem)
        if now == self._rights_now:
            return
        self._rights_now = now
        box, c = self.rights, self.pages.colors
        for child in box.winfo_children():
            child.destroy()
        if not (missing or blocked or problem):
            box.pack_forget()
            return
        box.pack(fill="x", pady=(0, 8), after=self.state)
        def say(text, fg=c["FG"], pady=0, **kw):
            tk.Label(box, text=text, anchor="w", justify="left", wraplength=WIDTH - 20, bg=c["PANEL"], fg=fg,
                     **kw).pack(fill="x", padx=10, pady=pady)
        if missing:
            say("Since this update the bot needs a new permission." if new else "The bot may not do everything it needs here.",
                fg=ORANGE, font=("Segoe UI", 10, "bold"), pady=(8, 2))
            for _bit, name, why in missing:
                say(f"✕  {name}: {why}")
            say("Add it again: Discord opens with the permissions it needs, and keeps it in your server with its settings. "
                "Then press Check again.", fg=c["MUTED"], pady=(4, 0))
        if blocked:
            say("Blocked by a channel's own settings", fg=ORANGE, font=("Segoe UI", 10, "bold"), pady=(8, 2))
            for channel, _bit, name, why, what in blocked:
                say(f"✕  #{channel} ({what}): “{name}” is off for the bot there, {why}.")
            say("Adding it again doesn't change those. On Discord: right-click the channel › Edit Channel › Permissions, add the bot "
                "(or its role) and allow what's turned off.", fg=c["MUTED"], pady=(4, 0))
        if problem:
            say(f"✕  Slash commands: {problem}", pady=(8, 0))
        row = tk.Frame(box, bg=c["PANEL"])
        row.pack(fill="x", padx=10, pady=8)
        if missing or problem:
            ttk.Button(row, text="Add it again ↗", style="Accent.TButton", takefocus=0, command=self._invite).pack(side="left")
        ttk.Button(row, text="Check again", takefocus=0, command=self._check_again).pack(side="left", padx=(6, 0))

    def _check_again(self):
        """Ask Discord for the server again (its roles and channels come in by the gateway), then show what's still missing."""
        self.plugin.recheck()
        self._rights_now = None
        self.refresh()

    # ------------------------------------------------------------ buttons
    def _keep(self):
        self.plugin.set_token(self.token.get())
        self.told.configure(text="")

    def _show(self):
        self.showing = not self.showing
        self.token.configure(show="" if self.showing else "•")
        self.show_btn.configure(text="Hide" if self.showing else "Show")

    def _invite(self):
        bot = self.plugin.bot
        if bot is not None and bot.application:
            webbrowser.open(invite_link(bot.application))

    def _server(self):
        name = self.server.get()
        guild = next((g for g, n in self._guilds if n == name), "")
        self.plugin.change(guild=guild)
        self.plugin.commands_changed()
        self.refresh()

    def _status(self):
        how = next((k for k, v in STATUS.items() if v == self.status.get()), "song")
        self.plugin.change(status=how)
        self.plugin._presence_at = 0

    def _disconnect(self):
        self.plugin.disconnect()
        self.token.delete(0, "end")
        self.told.configure(text="Disconnected: the token is forgotten. Messages go through the webhooks again.")

    def _test(self):
        TestWindow(self.pages, self.told)


class TestWindow:
    """Choose a channel; the bot says hello there."""

    def __init__(self, pages, told):
        plugin = pages.plugin
        self.plugin, self.told = plugin, told
        win = self.win = tk.Toplevel(pages.win, bg=pages.colors["BG"])
        win.title("Test: send a message")
        win.transient(pages.win)
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Channel").pack(anchor="w")
        self.items = [(cid, f"# {name}" + (f"  ({why})" if why else "")) for cid, name, kind, _cat, why in plugin.bot.channels(plugin.guild)
                      if kind == 0]
        self.choice = ttk.Combobox(frame, state="readonly", width=44, values=[t for _, t in self.items])
        self.choice.pack(anchor="w", pady=(4, 10))
        if self.items:
            self.choice.current(0)
        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Button(row, text="Send", style="Accent.TButton", takefocus=0, command=self._send).pack(side="right")
        ttk.Button(row, text="Cancel", takefocus=0, command=win.destroy).pack(side="right", padx=6)

    def _send(self):
        index = self.choice.current()
        if index < 0:
            return
        channel = self.items[index][0]
        bot = self.plugin.bot
        self.win.destroy()
        self.told.configure(text="Sending…")

        def done(_answer, error):
            try:
                self.told.configure(text=f"Not sent: {error}" if error else "Sent! Look in that channel on Discord.")
            except tk.TclError:
                pass
        self.plugin.api.run_in_background(
            lambda: bot.post(channel, {"content": "👋 Hello from the Music Player! (a test of the Discord bot)", "allowed_mentions": {"parse": []}}),
            done)


class MessagesPage:
    """215: for each kind of message of Stream helper: through the bot (in a channel picked from a list) or its webhook. And 216: the
    live message's button, ping and updates."""

    def __init__(self, pages, page):
        self.pages, self.plugin = pages, pages.plugin
        self._channels = []
        note(page, "Stream helper's messages go through the bot once it's connected, in the channel you pick here. A message without a "
                   "channel, or set to Webhook, goes through its webhook as before; without this plugin everything does.")
        table = ttk.Frame(page)
        table.pack(fill="x", pady=(10, 0))
        for column, text in enumerate(("Message", "Sent with", "Channel")):
            ttk.Label(table, text=text, style="Muted.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 14))
        self.rows = {}
        for n, (kind, label, _via) in enumerate(KINDS, 1):
            ttk.Label(table, text=label).grid(row=n, column=0, sticky="w", padx=(0, 14), pady=2)
            via = ttk.Combobox(table, state="readonly", width=9, values=list(VIA.values()))
            via.grid(row=n, column=1, sticky="w", padx=(0, 14), pady=2)
            channel = ttk.Combobox(table, state="readonly", width=34)
            channel.grid(row=n, column=2, sticky="w", pady=2)
            hooked = ttk.Label(table, text="", foreground="#57f287")       # 228: "🔗 its webhook there"
            hooked.grid(row=n, column=3, sticky="w", padx=(8, 0), pady=2)
            via.bind("<<ComboboxSelected>>", lambda e, k=kind: self._keep(k))
            channel.bind("<<ComboboxSelected>>", lambda e, k=kind: self._keep(k))
            self.rows[kind] = (via, channel)
            self.hooked = getattr(self, "hooked", {})
            self.hooked[kind] = hooked
        self.own = tk.BooleanVar(pages.win, bool(self.plugin.settings.get("own_webhooks", True)))
        ttk.Checkbutton(page, text="Post through a webhook the bot makes (recommended)", variable=self.own, takefocus=0,
                        command=self._keep_own).pack(anchor="w", pady=(10, 0))
        note(page, "So every message can be changed later, also when the bot is off; each kind posts with its own name and picture "
                   "(Settings › Webhooks). Needs the right “Manage Webhooks”: without it, the bot posts as itself.", 0)
        self.fallback = tk.BooleanVar(pages.win, self.plugin.settings["fallback"])
        self.fallback_note = None
        ttk.Checkbutton(page, text="When the bot can't send (offline, no rights), use the webhook instead", variable=self.fallback, takefocus=0,
                        command=lambda: self.plugin.change(fallback=bool(self.fallback.get()))).pack(anchor="w", pady=(10, 0))
        note(page, "Only for messages that have a webhook (with the tick above, the bot's own webhook works for that too, once it made one).", 0)
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 0))
        self.same = ttk.Button(row, text="Use the channels of my webhooks", takefocus=0, command=self._same)
        self.same.pack(side="left")
        self.hooks = ttk.Button(row, text="Webhooks…", takefocus=0, command=self._webhooks)   # (225: Stream helper's Settings › Webhooks)
        self.hooks.pack(side="left", padx=(6, 0))
        self.same_told = ttk.Label(row, style="Muted.TLabel", wraplength=WIDTH - 230, justify="left")
        self.same_told.pack(side="left", padx=10)

        head(page, "THE LIVE MESSAGE")
        live = self.plugin.outbox.live_options()
        grid = ttk.Frame(page)
        grid.pack(fill="x")
        ttk.Label(grid, text="🔔 Ping me when live").grid(row=0, column=0, sticky="w")
        self.role = ttk.Combobox(grid, state="readonly", width=30)
        self.role.grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.role.bind("<<ComboboxSelected>>", lambda e: self._keep_live())
        self.ticks = {}
        for key, text in (("button", "A button under the message that gives or takes that role"),
                          ("ping_role", "Ping that role instead of the mention chosen in Stream helper"),
                          ("update", "Keep it up to date while live: game, title and how long, every 5 minutes"),
                          ("song", "… with the song that plays now"),
                          ("viewers", "… with how many watch")):
            self.ticks[key] = tk.BooleanVar(pages.win, live[key])
            ttk.Checkbutton(page, text=text, variable=self.ticks[key], takefocus=0, command=self._keep_live).pack(anchor="w", pady=(4, 0))
        note(page, "After the stream: “Watch it on Twitch” (the stream's video, when Twitch keeps it) and “Songs of this stream” as buttons. "
                   "With the webhook, the live message works as before.", 4)

    def _webhooks(self):
        opener = self.plugin.api.shared("streamhelper", "open_webhooks")
        if opener is not None:
            opener()

    def refresh(self):
        plugin, bot = self.plugin, self.plugin.bot
        channels = bot.channels(plugin.guild) if bot is not None and plugin.guild else []
        self._channels = [(cid, ("📋 " if kind in (FORUM, MEDIA) else "# ") + name + (f"  ({why})" if why else "")) for cid, name, kind, _c, why in channels]
        names = ["(none: its webhook)"] + [text for _, text in self._channels]
        for kind, (via, channel) in self.rows.items():
            chosen = plugin.outbox._settings(kind)
            via.set(VIA[chosen["via"]])
            channel.configure(values=names)
            channel.set(next((text for cid, text in self._channels if cid == chosen["channel"]), names[0]))
            said = self._hook_text(kind, chosen)
            self.hooked[kind].configure(text=said, foreground="#e0b040" if said.startswith("needs") else "#57f287")
        roles = [(rid, name) for rid, name, can in (bot.roles(plugin.guild) if bot is not None and plugin.guild else []) if can]
        self._roles = roles
        self.role.configure(values=[NO_ROLE] + ["@" + name for _, name in roles])
        role = plugin.outbox.live_options()["role"]
        self.role.set(next(("@" + name for rid, name in roles if rid == role), NO_ROLE))
        self.same.state(["!disabled"] if plugin.ready else ["disabled"])

    def _keep(self, kind):
        via, channel = self.rows[kind]
        index = channel.current()
        messages = dict(self.plugin.settings["messages"])
        messages[kind] = {"via": next(k for k, v in VIA.items() if v == via.get()),
                          "channel": self._channels[index - 1][0] if index > 0 else ""}
        self.plugin.change(messages=messages)

    def _hook_text(self, kind, chosen):
        """“🔗 its webhook there” once it made one; what's missing when it can't."""
        plugin = self.plugin
        if chosen["via"] != "bot" or not chosen["channel"] or not plugin.settings.get("own_webhooks", True) or plugin.bot is None:
            return ""
        if kind in plugin.hooks.links(chosen["channel"]):
            return "🔗 its webhook there"
        return "🔗 made when it first posts" if plugin.hooks.wanted(chosen["channel"]) else "needs “Manage Webhooks”"

    def _keep_own(self):
        self.plugin.change(own_webhooks=bool(self.own.get()))
        self.refresh()

    def _keep_live(self):
        index = self.role.current()
        live = {key: bool(var.get()) for key, var in self.ticks.items()}
        live["role"] = self._roles[index - 1][0] if index > 0 else ""
        self.plugin.change(live=live)

    def _same(self):
        """The channel of each webhook of Stream helper, for the same kind here."""
        helper = self.plugin.link.helper()
        links = helper.webhook_links() if helper is not None and hasattr(helper, "webhook_links") else {}
        if not links:
            self.same_told.configure(text="Stream helper 1.19.0 or newer, with webhooks, is needed for this.")
            return
        self.same_told.configure(text="Asking Discord…")

        def work():
            import json
            import urllib.request
            found = {}
            for kind, link in links.items():
                try:
                    request = urllib.request.Request(link.partition("?")[0], headers={"User-Agent": "MusicPlayer/1"})
                    with urllib.request.urlopen(request, timeout=10) as answer:
                        found[kind] = str(json.loads(answer.read(100_000)).get("channel_id") or "")
                except (OSError, ValueError):
                    pass
            return found

        def done(found, error):
            if error is not None or not found:
                self.same_told.configure(text="Discord didn't say where your webhooks post.")
                return
            known = {cid for cid, _ in self._channels}
            messages = dict(self.plugin.settings["messages"])
            used = 0
            for kind, channel in found.items():
                if channel in known:
                    messages[kind] = {**self.plugin.outbox._settings(kind), "channel": channel}
                    used += 1
            self.plugin.change(messages=messages)
            self.refresh()
            self.same_told.configure(text=f"{used} channel{'s' if used != 1 else ''} filled in from your webhooks." if used else
                                     "Your webhooks post in channels of another server.")
        self.plugin.api.run_in_background(work, done)


def role_choices(plugin):
    """[(id, name)] of all roles of the server (with those of Discord's own connections, such as Twitch subs)."""
    bot = plugin.bot
    return [(rid, name) for rid, name, _can in (bot.roles(plugin.guild, linked=True) if bot is not None and plugin.guild else [])]


class RoleBox:
    """A combobox of roles: first a choice for none ("" as its value)."""

    def __init__(self, parent, none, width=24, changed=lambda: None):
        self.none, self.roles = none, []
        self.box = ttk.Combobox(parent, state="readonly", width=width)
        self.box.bind("<<ComboboxSelected>>", lambda e: changed())

    def fill(self, roles, value, others=None):
        """others: {id: words} for a role that is still there but can't be chosen now (such as one above the bot)."""
        self.roles = roles
        self.box.configure(values=[self.none] + ["@" + name for _, name in roles])
        self.box.set(next(("@" + name for rid, name in roles if rid == value),
                          self.none if not value else (others or {}).get(value) or "@(a removed role)"))

    @property
    def value(self):
        index = self.box.current()
        return self.roles[index - 1][0] if index > 0 else ""


class CommandsPage:
    """217: the slash commands, who may use them, where, and your own commands of Stream helper."""

    def __init__(self, pages, page):
        self.pages, self.plugin = pages, pages.plugin
        note(page, "/ commands in your server, answered by the player while it runs. Discord shows them with a short help when people type /.")
        table = ttk.Frame(page)
        table.pack(fill="x", pady=(10, 0))
        for column, text in enumerate(("", "Command", "What it does", "Who")):
            ttk.Label(table, text=text, style="Muted.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 10))
        self.rows = {}
        for n, (name, about, _on) in enumerate(BUILT_IN, 1):
            var = tk.BooleanVar(pages.win, self.plugin.commands.chosen(name)["on"])
            ttk.Checkbutton(table, variable=var, takefocus=0, command=lambda k=name: self._keep(k)).grid(row=n, column=0, sticky="w")
            ttk.Label(table, text="/" + name).grid(row=n, column=1, sticky="w", padx=(0, 10), pady=2)
            ttk.Label(table, text=about, style="Muted.TLabel", wraplength=250).grid(row=n, column=2, sticky="w", padx=(0, 10))
            who = RoleBox(table, NOBODY if name == "skip" else "(Twitch's Mods)" if name == "sounds" else EVERYONE, 18, lambda k=name: self._keep(k))
            who.box.grid(row=n, column=3, sticky="w", pady=2)
            self.rows[name] = (var, who)
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="/request limits…", takefocus=0, command=lambda: LimitsWindow(self.pages)).pack(side="left")
        note(row, "Everyone may request; each role can get its own limits. Someone with more roles gets the most generous one.", 0, WIDTH - 150).pack(
            side="left", padx=10)

        head(page, "FROM YOUR TWITCH COMMANDS")
        self.counted = ttk.Label(page, style="Muted.TLabel")
        self.counted.pack(anchor="w")
        self.theirs = ttk.Label(page, wraplength=WIDTH, justify="left")
        self.theirs.pack(anchor="w", pady=(4, 0))
        note(page, "Turned on in each command's editor in Stream helper (“Also on Discord”): the same answer, counter and wait. "
                   "On Discord, Twitch's Subs, VIPs and Mods are the roles below.", 4)
        grid = ttk.Frame(page)
        grid.pack(fill="x", pady=(6, 0))
        self.boxes = {}
        for n, (key, text, none) in enumerate((("subs", "Twitch's Subs are", "(nobody)"), ("vips", "Twitch's VIPs are", "(nobody)"),
                                               ("mods", "Twitch's Mods are", "(nobody)"),
                                               ("actions", "May start sounds, alerts and OBS", "(nobody)"))):
            ttk.Label(grid, text=text).grid(row=n, column=0, sticky="w", pady=2)
            box = RoleBox(grid, none, 26, self._keep_roles)
            box.box.grid(row=n, column=1, sticky="w", padx=(14, 0), pady=2)
            self.boxes[key] = box

        head(page, "ANSWERS")
        self.private = tk.BooleanVar(pages.win, self.plugin.settings["private"])
        ttk.Checkbutton(page, text="Answers only the one who asked", variable=self.private, takefocus=0,
                        command=lambda: self.plugin.change(private=bool(self.private.get()))).pack(anchor="w")
        note(page, "Off: everyone in the channel sees the answer.", 0)
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text="Only in").pack(side="left")
        self.only = ttk.Combobox(row, state="readonly", width=34)
        self.only.pack(side="left", padx=(14, 0))
        self.only.bind("<<ComboboxSelected>>", lambda e: self._keep_only())
        self.state = note(page, "", 8)

    def refresh(self):
        plugin, bot = self.plugin, self.plugin.bot
        roles = role_choices(plugin)
        for name, (var, who) in self.rows.items():
            chosen = plugin.commands.chosen(name)
            var.set(chosen["on"])
            who.fill(roles, chosen["role"])
        twitch = plugin.settings["twitch_roles"]
        self.boxes["subs"].fill(roles, twitch.get("subs", ""))
        self.boxes["vips"].fill(roles, twitch.get("vips", ""))
        self.boxes["mods"].fill(roles, twitch.get("mods", ""))
        self.boxes["actions"].fill(roles, plugin.settings["actions_role"])
        channels = [(cid, name) for cid, name, kind, _c, why in (bot.channels(plugin.guild) if bot is not None and plugin.guild else [])
                    if kind == TEXT]
        self._channels = channels
        self.only.configure(values=[EVERY_CHANNEL] + ["# " + name for _, name in channels])
        self.only.set(next(("# " + name for cid, name in channels if cid == plugin.settings["only_in"]), EVERY_CHANNEL))
        mine = plugin.commands.helper_commands()
        total, own = plugin.commands.counted()
        self.counted.configure(text=f"{total} of {MOST} / commands used · {own} of yours")
        self.theirs.configure(text="  ".join(f"/{c['name']} ({c['twitch']})" for c in mine) or
                              "None yet. Tick “Also on Discord” in a command's editor in Stream helper.")
        problem = plugin.commands.problem
        self.state.configure(text=f"Not on Discord yet: {problem}" if problem else "" if plugin.ready else
                             "The commands are put on Discord once the bot is connected.")

    def _keep(self, name):
        var, who = self.rows[name]
        commands = dict(self.plugin.settings["commands"])
        commands[name] = {"on": bool(var.get()), "role": who.value}
        self.plugin.change(commands=commands)

    def _keep_roles(self):
        self.plugin.change(twitch_roles={"subs": self.boxes["subs"].value, "vips": self.boxes["vips"].value,
                                         "mods": self.boxes["mods"].value},
                           actions_role=self.boxes["actions"].value)

    def _keep_only(self):
        index = self.only.current()
        self.plugin.change(only_in=self._channels[index - 1][0] if index > 0 else "")


class LimitsWindow:
    """/request › Limits…: a row per role; the first is everyone."""

    def __init__(self, pages):
        self.pages, self.plugin = pages, pages.plugin
        win = self.win = tk.Toplevel(pages.win, bg=pages.colors["BG"])
        win.title("/request limits")
        win.transient(pages.win)
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Frame(frame)
        self.table.pack(fill="x")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(10, 0))
        ttk.Button(row, text="+ Role", takefocus=0, command=self._add).pack(side="left")
        ttk.Label(row, text="more roles: the most generous limit counts", style="Muted.TLabel").pack(side="left", padx=10)
        ttk.Button(row, text="Close", takefocus=0, command=win.destroy).pack(side="right")
        self.rows = [dict(r) for r in self.plugin.settings["limits"]] or [dict(LIMIT)]
        if self.rows[0].get("role"):
            self.rows.insert(0, dict(LIMIT))
        self._draw()

    def _draw(self):
        for child in self.table.winfo_children():
            child.destroy()
        for column, text in enumerate(("Role", "In Up next at once", "Wait between", "Longest song", "")):
            ttk.Label(self.table, text=text, style="Muted.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 10))
        roles = role_choices(self.plugin)
        self.widgets = []
        for n, one in enumerate(self.rows, 1):
            if n == 1:
                ttk.Label(self.table, text=EVERYONE).grid(row=n, column=0, sticky="w", pady=2)
                role = None
            else:
                role = RoleBox(self.table, "(choose a role)", 20, self._keep)
                role.fill(roles, one.get("role", ""))
                role.box.grid(row=n, column=0, sticky="w", pady=2, padx=(0, 10))
            boxes = []
            for column, (key, values) in enumerate((("most", MOSTS), ("wait", WAITS), ("longest", LONGEST)), 1):
                box = ttk.Combobox(self.table, state="readonly", width=10, values=list(values.values()))
                box.set(values.get(int(one.get(key) or 0), str(one.get(key))))
                box.grid(row=n, column=column, sticky="w", padx=(0, 10), pady=2)
                box.bind("<<ComboboxSelected>>", lambda e: self._keep())
                boxes.append((key, values, box))
            if n > 1:
                ttk.Button(self.table, text="✕", width=3, takefocus=0, command=lambda i=n - 1: self._remove(i)).grid(row=n, column=4)
            self.widgets.append((role, boxes))

    def _read(self):
        rows = []
        for one, (role, boxes) in zip(self.rows, self.widgets):
            row = {"role": role.value if role is not None else ""}
            for key, values, box in boxes:
                row[key] = next((k for k, v in values.items() if v == box.get()), one.get(key, 0))
            rows.append(row)
        return rows

    def _keep(self):
        self.rows = self._read()
        self.plugin.change(limits=[self.rows[0]] + [r for r in self.rows[1:] if r["role"]])

    def _add(self):
        self.rows = self._read() + [{"role": "", "most": 0, "wait": 0, "longest": 0}]
        self._draw()

    def _remove(self, index):
        self.rows = self._read()
        del self.rows[index]
        self._keep()
        self._draw()


class EmojiButton:
    """The emoji of a role button: shows it, and opens the emoji picker."""

    def __init__(self, page, value):
        self.page, self.value, self._photo = page, value, None
        self.button = tk.Button(page.table, relief="flat", cursor="hand2", width=4, takefocus=0, command=self.pick,
                                bg=page.pages.colors["PANEL"], fg=page.pages.colors["FG"], activebackground=page.pages.colors["PANEL"])
        self.show()

    def get(self):
        return self.value

    def show(self):
        one = custom(self.value)
        image = picture(one["id"]) if one else None
        if image is not None:
            from PIL import ImageTk
            self._photo = ImageTk.PhotoImage(image)
            self.button.configure(image=self._photo, text="", width=36)
        elif one:
            self.button.configure(image="", text=as_text(self.value), font=("Segoe UI", 8), width=10)
        else:
            self.button.configure(image="", text=self.value or "☺ ▾", font=EMOJI_FONT if self.value else ("Segoe UI", 9), width=4)

    def pick(self):
        plugin = self.page.plugin
        server = plugin.bot.emojis(plugin.guild) if plugin.bot is not None and plugin.guild else []
        self.picker = EmojiPicker(self.button, self.page.pages.colors, server, self.value, self.chosen)

    def chosen(self, value):
        self.value = value
        self.show()
        self.page._keep()
        if custom(value) and picture(custom(value)["id"]) is None:
            self.button.after(1500, self.show)     # (its picture may still be on its way)


class RolesPage:
    """218: one message with buttons that give or take roles. Starts empty: you add each button."""

    def __init__(self, pages, page):
        self.pages, self.plugin = pages, pages.plugin
        self.roles = self.plugin.role_buttons
        note(page, "One message with buttons; each gives or takes a role you pick. Only roles under the bot's own role can be given, "
                   "so never mod or admin. A role can also be the ping of the live message (Messages).")
        self.why = ttk.Label(page, style="Accent.TLabel", wraplength=WIDTH, justify="left")
        self.why.pack(anchor="w", pady=(6, 0))
        grid = ttk.Frame(page)
        grid.pack(fill="x", pady=(10, 0))
        now = self.roles.settings
        ttk.Label(grid, text="Title").grid(row=0, column=0, sticky="w", pady=2)
        self.title = ttk.Entry(grid, width=44)
        self.title.insert(0, now["title"])
        self.title.grid(row=0, column=1, sticky="w", padx=(14, 0), pady=2)
        ttk.Label(grid, text="Text").grid(row=1, column=0, sticky="w", pady=2)
        self.text = ttk.Entry(grid, width=44)
        self.text.insert(0, now["text"])
        self.text.grid(row=1, column=1, sticky="w", padx=(14, 0), pady=2)
        ttk.Label(grid, text="In").grid(row=2, column=0, sticky="w", pady=2)
        self.channel = ttk.Combobox(grid, state="readonly", width=42)
        self.channel.grid(row=2, column=1, sticky="w", padx=(14, 0), pady=2)
        for widget in (self.title, self.text):
            widget.bind("<FocusOut>", lambda e: self._keep())
        self.channel.bind("<<ComboboxSelected>>", lambda e: self._keep())

        head(page, "BUTTONS")
        self.table = ttk.Frame(page)
        self.table.pack(fill="x")
        self.empty = note(page, "No buttons yet: + Button adds one (an emoji, its text and a role).", 2)
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 0))
        self.add = ttk.Button(row, text="+ Button", takefocus=0, command=self._add)
        self.add.pack(side="left")
        self.send = ttk.Button(row, text="Post / update", style="Accent.TButton", takefocus=0, command=self._post)
        self.send.pack(side="left", padx=(8, 0))
        self.told = note(page, "", 6)
        self.rows = []
        self._draw()

    def _draw(self):
        for child in self.table.winfo_children():
            child.destroy()
        self.rows = []
        buttons = self.roles.settings["buttons"]
        if buttons:
            for column, text in enumerate(("Emoji", "Text", "Role", "")):
                ttk.Label(self.table, text=text, style="Muted.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 10))
        for n, one in enumerate(buttons, 1):
            emoji = EmojiButton(self, one.get("emoji", ""))
            emoji.button.grid(row=n, column=0, sticky="w", padx=(0, 10), pady=2)
            label = ttk.Entry(self.table, width=22)
            label.insert(0, one.get("label", ""))
            label.grid(row=n, column=1, sticky="w", padx=(0, 10), pady=2)
            role = RoleBox(self.table, "(choose a role)", 22, self._keep)
            role.box.grid(row=n, column=2, sticky="w", padx=(0, 10), pady=2)
            role.wanted = one.get("role", "")
            ttk.Button(self.table, text="✕", width=3, takefocus=0, command=lambda i=n - 1: self._remove(i)).grid(row=n, column=3)
            label.bind("<FocusOut>", lambda e: self._keep())
            self.rows.append((emoji, label, role))
        if buttons:
            self.empty.pack_forget()
        else:
            self.empty.pack(anchor="w", pady=(2, 0), before=self.add.master)
        self.refresh()

    def refresh(self):
        plugin, bot = self.plugin, self.plugin.bot
        channels = [(cid, name) for cid, name, kind, _c, why in (bot.channels(plugin.guild) if bot is not None and plugin.guild else [])
                    if kind == TEXT and not why]
        self._channels = channels
        self.channel.configure(values=["# " + name for _, name in channels])
        self.channel.set(next(("# " + name for cid, name in channels if cid == self.roles.settings["channel"]), ""))
        every = bot.roles(plugin.guild) if bot is not None and plugin.guild else []
        roles = [(rid, name) for rid, name, can in every if can]
        above = {rid: f"@{name} (above the bot)" for rid, name, can in every if not can}
        for _emoji, _label, role in self.rows:
            role.fill(roles, getattr(role, "wanted", "") or role.value, above)
        self.why.configure(text=self._why(bot, every))
        self.add.state(["!disabled"] if len(self.rows) < MOST_BUTTONS else ["disabled"])
        self.send.state(["!disabled"] if plugin.ready else ["disabled"])
        posted = self.roles.settings
        self.send.configure(text="Update the message" if posted["message"] and posted["posted_in"] == posted["channel"] else "Post the message")

    def _why(self, bot, every):
        """Why roles are missing from the list, in words ("" when none are)."""
        if bot is None or not self.plugin.guild or not self.plugin.ready:
            return ""
        mine, may = bot.role_power(self.plugin.guild)
        if not may:
            return (f"⚠ The bot may not give roles yet: in Discord, Server Settings › Roles › @{mine or 'its role'}, turn on "
                    "“Manage Roles”. Then this list fills itself.")
        missing = [name for _rid, name, can in every if not can]
        if not missing:
            return ""
        shown = ", ".join("@" + name for name in missing[:6]) + (f" and {len(missing) - 6} more" if len(missing) > 6 else "")
        return (f"⚠ Not in the list: {shown}. They're above the bot's own role @{mine}. In Discord, Server Settings › Roles, drag "
                f"@{mine} above the roles it should give (keep mod and admin roles above it). The list updates by itself.")

    def _read(self):
        buttons = []
        for emoji, label, role in self.rows:
            value = role.value if role.box.current() > 0 else getattr(role, "wanted", "")
            role.wanted = value
            buttons.append({"emoji": emoji.get().strip()[:64], "label": " ".join(label.get().split())[:80], "role": value})
        return buttons

    def _keep(self):
        index = self.channel.current()
        channel = self._channels[index][0] if index >= 0 and index < len(self._channels) else self.roles.settings["channel"]
        self.roles.change(title=" ".join(self.title.get().split())[:256], text=self.text.get().strip()[:2000], channel=channel,
                          buttons=self._read())

    def _add(self):
        self.roles.change(buttons=self._read() + [{"emoji": "", "label": "", "role": ""}])
        self._draw()

    def _remove(self, index):
        buttons = self._read()
        del buttons[index]
        self.roles.change(buttons=buttons)
        self._draw()

    def _post(self):
        self._keep()
        self.told.configure(text="Posting…")

        def told(problem, anew):
            try:
                self.told.configure(text=f"Not posted: {problem}" if problem else "Posted: look in that channel." if anew else "Updated on Discord.")
                self.refresh()
            except tk.TclError:
                pass
        self.roles.post(told)
