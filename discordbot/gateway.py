"""The bot's live line to Discord (the gateway): Discord tells what happens (servers, channels, roles, a command or a button that was
used), and the bot says it's online and what it's doing. It runs on a thread of its own and comes back by itself after a drop.

Only the intent GUILDS (1): no Message Content and no Members, so it never reads what people write in your channels.
"""

import json
import random
import threading
import time

from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.sync.client import connect

INTENTS = 1 | 1 << 3            # GUILDS, GUILD_EXPRESSIONS (the server's own emojis; not a privileged one)
FATAL = {4004: "Discord doesn't take this token: copy a new one in the Developer Portal (Bot › Reset Token).",
         4010: "Discord refused the connection (shard).", 4011: "Discord refused the connection (shard).",
         4012: "Discord refused the connection (version).", 4013: "Discord refused the connection (intents).",
         4014: "Discord refused the connection (intents that aren't allowed for this bot)."}
WAITS = (2, 5, 10, 30, 60)      # seconds before trying again, after drops in a row


class Gateway:
    """on(event, data) is called on this thread for each event Discord sends ("READY", "GUILD_CREATE", "INTERACTION_CREATE", …),
    and on("_state", {"state": "connecting" | "online" | "offline" | "stopped", "problem": text}) when the connection changes."""

    def __init__(self, token, url, on, presence=None):
        self._token, self._url, self._on = token, url, on
        self._presence = presence
        self._stop = threading.Event()
        self._out = []                  # what's still to be sent (from other threads)
        self._lock = threading.Lock()
        self._session = self._resume_url = None
        self._seq = None
        self._thread = threading.Thread(target=self._run, name="Discord gateway", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def set_presence(self, presence):
        """{"activities": [...], "status": "online"}: sent now if connected, and on every connection after."""
        self._presence = presence
        self._send({"op": 3, "d": self._presence_body()})

    def _presence_body(self):
        return {"since": None, "afk": False, "status": "online", "activities": [], **(self._presence or {})}

    def _send(self, message):
        with self._lock:
            self._out.append(message)

    def _state(self, state, problem=""):
        try:
            self._on("_state", {"state": state, "problem": problem})
        except Exception:
            pass

    # ------------------------------------------------------------ on its own thread
    def _run(self):
        drops = 0
        while not self._stop.is_set():
            self._state("connecting")
            try:
                fatal = self._connection()
            except (OSError, WebSocketException, ValueError, TimeoutError) as exc:
                fatal = None
                self._state("offline", f"The connection with Discord dropped ({type(exc).__name__}); trying again.")
            if fatal:
                self._state("stopped", fatal)
                return
            if self._stop.is_set():
                break
            wait = WAITS[min(drops, len(WAITS) - 1)] * (0.8 + 0.4 * random.random())
            drops += 1
            self._stop.wait(wait)
        self._state("stopped")

    def _connection(self):
        """One connection, until it drops. Returns the reason when it can't ever work, or None."""
        resuming = bool(self._session and self._resume_url)
        url = (self._resume_url if resuming else self._url).rstrip("/") + "/?v=10&encoding=json"
        with connect(url, open_timeout=15, close_timeout=2, ping_interval=None, max_size=16 * 1024 * 1024) as ws:
            hello = json.loads(ws.recv(timeout=15))
            every = hello["d"]["heartbeat_interval"] / 1000.0
            beat_at = time.monotonic() + every * random.random()
            acked = True
            if resuming:
                ws.send(json.dumps({"op": 6, "d": {"token": self._token, "session_id": self._session, "seq": self._seq}}))
            else:
                ws.send(json.dumps({"op": 2, "d": {"token": self._token, "intents": INTENTS, "presence": self._presence_body(),
                                                   "properties": {"os": "windows", "browser": "MusicPlayer", "device": "MusicPlayer"}}}))
            with self._lock:
                self._out = [m for m in self._out if m.get("op") != 3]      # (the presence went with identify)
            while not self._stop.is_set():
                now = time.monotonic()
                if now >= beat_at:
                    if not acked:
                        return None             # (a dead connection: start again, and resume)
                    ws.send(json.dumps({"op": 1, "d": self._seq}))
                    acked, beat_at = False, now + every
                with self._lock:
                    out, self._out = self._out, []
                for message in out:
                    ws.send(json.dumps(message))
                try:
                    raw = ws.recv(timeout=0.25)
                except TimeoutError:
                    continue
                except ConnectionClosed as exc:
                    code = exc.rcvd.code if exc.rcvd is not None else 0
                    if code in FATAL:
                        return FATAL[code]
                    if code in (4007, 4009):        # (resuming can't: start a new session)
                        self._session = self._resume_url = None
                    return None
                message = json.loads(raw)
                op = message.get("op")
                if message.get("s") is not None:
                    self._seq = message["s"]
                if op == 11:
                    acked = True
                elif op == 1:
                    ws.send(json.dumps({"op": 1, "d": self._seq}))
                elif op == 7:
                    return None
                elif op == 9:
                    if not message.get("d"):
                        self._session = self._resume_url = None
                        self._seq = None
                    self._stop.wait(1 + 4 * random.random())
                    return None
                elif op == 0:
                    kind, data = message.get("t"), message.get("d") or {}
                    if kind == "READY":
                        self._session, self._resume_url = data.get("session_id"), data.get("resume_gateway_url") or self._url
                        self._state("online")
                    elif kind == "RESUMED":
                        self._state("online")
                    self._on(kind, data)
            ws.close()
        return None
