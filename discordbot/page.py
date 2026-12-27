"""The pages of the Discord bot in Settings: setting it up (the bot), what goes through it (Messages), the slash commands
(Commands) and the buttons that give roles (Role buttons)."""

import tkinter as tk
import webbrowser
from tkinter import ttk

from .bot import invite_link
from .plugin import STATUS

TITLES = ["Discord bot"]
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
    def __init__(self, plugin, host):
        self.plugin, self.host, self.win = plugin, host, host.win
        self.colors = plugin.api.colors()
        self.parts = []
        self.parts.append(SetupPage(self, host.frames[0]))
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

    def closed(self):
        if self.refresh in self.plugin.listeners:
            self.plugin.listeners.remove(self.refresh)


class SetupPage:
    """214: make a bot, paste its token, invite it; then which server and what it shows."""

    def __init__(self, pages, page):
        self.pages, self.plugin, c = pages, pages.plugin, pages.colors
        self.state = tk.Label(page, anchor="w", justify="left", wraplength=WIDTH, padx=10, pady=8, bg=c["PANEL"], fg=c["FG"])
        self.state.pack(fill="x", pady=(0, 6))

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
