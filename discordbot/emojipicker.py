"""The emoji picker for a role button: your server's own emojis (with their pictures), everyday emojis in groups, a search, and
any other emoji pasted in. A server emoji is kept as Discord writes it (<:name:id>, <a:name:id> when it moves); see roles.py."""

import io
import os
import queue
import re
import threading
import tkinter as tk
import urllib.request
from tkinter import ttk

CDN = os.environ.get("MUSICPLAYER_DISCORD_CDN") or "https://cdn.discordapp.com"
CUSTOM = re.compile(r"^<(a?):(\w{2,32}):(\d{1,25})>$")
FONT = ("Segoe UI Emoji", 16)       # (naming the font: Windows doesn't look for one for each emoji)
PER_ROW = 9
SIZE = 28

GROUPS = (
    ("Pings and stream", "🔔 bell ping notify|📣 megaphone announce|📢 loudspeaker|🔴 red live dot|🟢 green online|🎥 camera stream|"
                         "📺 tv watch|🎬 clip film|📝 notes patch|📅 calendar schedule|⏰ alarm time|🎉 party celebrate|🎁 gift present|"
                         "🏆 trophy win|⭐ star|✨ sparkles new|🔥 fire hype|💬 chat talk|👋 wave hello|📌 pin"),
    ("Music", "🎵 note music|🎶 notes music|🎧 headphones listen|🎤 microphone sing|🎸 guitar|🎹 piano keys|🥁 drum|🎷 sax|"
              "🎺 trumpet|🎻 violin|📻 radio|💿 cd disc|🔊 loud sound|🔇 mute"),
    ("Games", "🎮 controller game|🕹 joystick arcade|👾 alien retro|🎲 dice|♟ chess|🃏 card|🧩 puzzle|🗡 dagger sword|🛡 shield|"
              "🏹 bow|🪄 wand magic|🍄 mushroom|💎 gem|👑 crown|🏁 flag race|⚔ swords fight"),
    ("Faces", "😀 grin happy|😂 joy laugh|🥰 love|😎 cool|🤔 think|😴 sleep|😭 cry|😱 scream|🤯 mind blown|🥳 party|😈 devil|"
              "👻 ghost|💀 skull dead|🤖 robot|👀 eyes look|🙏 please thanks|👍 thumbs up|👏 clap|💪 strong"),
    ("Hearts and symbols", "❤ red heart|🧡 orange heart|💛 yellow heart|💚 green heart|💙 blue heart|💜 purple heart|🖤 black heart|"
                           "🤍 white heart|✅ check yes|❌ cross no|⚠ warning|❓ question|❗ exclamation|💡 idea|🔗 link|🌈 rainbow"),
    ("Animals and food", "🐱 cat|🐶 dog|🦊 fox|🐸 frog|🐧 penguin|🦄 unicorn|🐉 dragon|🐝 bee|🦋 butterfly|🍕 pizza|🍔 burger|"
                         "🍩 donut|🍪 cookie|☕ coffee|🍵 tea|🧃 juice"),
)


def custom(value):
    """{"id", "name", "animated"} when value is a server emoji, else None."""
    found = CUSTOM.match(value or "")
    return {"id": found[3], "name": found[2], "animated": bool(found[1])} if found else None


def as_text(value):
    """How a kept emoji shows in a list: the emoji itself, or :name: for a server emoji."""
    one = custom(value)
    return f":{one['name']}:" if one else value


_pictures = {}          # emoji id -> PIL image (32 px), shared by every picker
_lock = threading.Lock()


def _fetch(ids, done):
    """The pictures of these server emojis, on another thread; done() after each one."""
    def run():
        from PIL import Image
        for eid, animated in ids:
            with _lock:
                if eid in _pictures:
                    continue
            try:
                url = f"{CDN}/emojis/{eid}.{'gif' if animated else 'png'}?size=32"
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "MusicPlayer-DiscordBot"}), timeout=8) as r:
                    image = Image.open(io.BytesIO(r.read()))
                    image.seek(0)                      # (a moving one: its first picture)
                    image = image.convert("RGBA")
                    image.thumbnail((SIZE, SIZE))
            except Exception:
                image = None
            with _lock:
                _pictures[eid] = image
            done()
    threading.Thread(target=run, daemon=True).start()


def picture(eid):
    with _lock:
        return _pictures.get(eid)


class EmojiPicker:
    """A small window under `anchor`. chosen(value) with the emoji ("" for none)."""

    def __init__(self, anchor, colors, server_emojis, current, chosen):
        self.chosen, self.colors, self.server = chosen, colors, server_emojis
        self._photos, self._news = [], queue.Queue()
        win = self.win = tk.Toplevel(anchor, bg=colors["BG"])
        win.title("Choose an emoji")
        win.transient(anchor.winfo_toplevel())
        win.resizable(False, True)
        x, y = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height() + 4
        win.geometry(f"420x460+{x}+{y}")
        win.bind("<Escape>", lambda e: win.destroy())
        top = ttk.Frame(win, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Search").pack(side="left")
        self.search = ttk.Entry(top, width=30)
        self.search.pack(side="left", padx=(8, 0), fill="x", expand=True)
        self.search.bind("<KeyRelease>", lambda e: self._draw())
        middle = ttk.Frame(win)
        middle.pack(fill="both", expand=True, padx=(12, 4))
        self.canvas = tk.Canvas(middle, highlightthickness=0, bg=colors["BG"])
        bar = ttk.Scrollbar(middle, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=colors["BG"])
        self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120) * 2, "units"))
        foot = ttk.Frame(win, padding=(12, 6, 12, 10))
        foot.pack(fill="x")
        ttk.Label(foot, text="Or paste one").pack(side="left")
        self.own = ttk.Entry(foot, width=8)
        self.own.pack(side="left", padx=(8, 6))
        if current and not custom(current):
            self.own.insert(0, current)
        ttk.Button(foot, text="Use it", takefocus=0, command=lambda: self._choose(self.own.get().strip()[:8])).pack(side="left")
        ttk.Button(foot, text="No emoji", takefocus=0, command=lambda: self._choose("")).pack(side="right")
        self._draw()
        missing = [(e["id"], e["animated"]) for e in server_emojis if picture(e["id"]) is None]
        if missing:
            _fetch(missing, lambda: self._news.put(1))
            self._watch()
        self.search.focus_set()

    def _watch(self):
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        if not self._news.empty():
            while not self._news.empty():
                self._news.get_nowait()
            self._draw()
        if any(picture(e["id"]) is None for e in self.server):
            self.win.after(200, self._watch)

    def _choose(self, value):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.chosen(value)

    def _section(self, title):
        tk.Label(self.inner, text=title.upper(), bg=self.colors["BG"], fg=self.colors["MUTED"], font=("Segoe UI Semibold", 8),
                 anchor="w").pack(fill="x", pady=(8, 2))
        grid = tk.Frame(self.inner, bg=self.colors["BG"])
        grid.pack(fill="x")
        return grid

    def _cell(self, grid, n, value, tip, image=None, text=None):
        c = self.colors
        kind = dict(image=image) if image is not None else dict(text=text, font=FONT if text and not text.startswith(":") else ("Segoe UI", 8))
        cell = tk.Label(grid, bg=c["BG"], fg=c["FG"], width=3 if image is None and not text.startswith(":") else None,
                        cursor="hand2", padx=3, pady=1, **kind)
        cell.grid(row=n // PER_ROW, column=n % PER_ROW, padx=1, pady=1)
        cell.bind("<Button-1>", lambda e: self._choose(value))
        cell.bind("<Enter>", lambda e: cell.configure(bg=c.get("TRACK_BG", "#333")))
        cell.bind("<Leave>", lambda e: cell.configure(bg=c["BG"]))
        cell.tip = tip

    def _draw(self):
        from PIL import ImageTk
        for child in self.inner.winfo_children():
            child.destroy()
        self._photos = []
        self.cells = []
        words = self.search.get().strip().lower()
        server = [e for e in self.server if not words or words in e["name"].lower()]
        if server:
            grid = self._section("Your server")
            for n, one in enumerate(server):
                value = f"<{'a' if one['animated'] else ''}:{one['name']}:{one['id']}>"
                image = picture(one["id"])
                if image is not None:
                    photo = ImageTk.PhotoImage(image)
                    self._photos.append(photo)
                    self._cell(grid, n, value, one["name"], image=photo)
                else:
                    self._cell(grid, n, value, one["name"], text=f":{one['name']}:")
                self.cells.append(value)
        for title, items in GROUPS:
            found = []
            for item in items.split("|"):
                emoji, _, names = item.partition(" ")
                if not words or words in names:
                    found.append((emoji, names))
            if not found:
                continue
            grid = self._section(title)
            for n, (emoji, names) in enumerate(found):
                self._cell(grid, n, emoji, names, text=emoji)
                self.cells.append(emoji)
        if not self.cells:
            tk.Label(self.inner, text="Nothing found. You can paste any emoji below.", bg=self.colors["BG"], fg=self.colors["MUTED"],
                     anchor="w").pack(fill="x", pady=10)
        self.canvas.yview_moveto(0)
