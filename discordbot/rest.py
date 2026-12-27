"""Talking to Discord's REST API as the bot (in the background: everything here waits for an answer).

The address is Discord's, unless MUSICPLAYER_DISCORD_API says otherwise (only for tests with a pretend Discord). The token is
only ever put in the Authorization header; it's never in an error, the log or a report.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = os.environ.get("MUSICPLAYER_DISCORD_API") or "https://discord.com/api/v10"
AGENT = "DiscordBot (https://github.com/Zerdardian/Music-App-Discord-Plugin, 1.0)"
LONGEST_WAIT = 10.0             # seconds: waiting longer than this for a rate limit is giving up


class DiscordError(OSError):
    def __init__(self, text, status=0, code=0):
        super().__init__(text)
        self.status, self.code = status, code


def _say(status, said):
    """Plain words for what went wrong."""
    message = said.get("message", "") if isinstance(said, dict) else ""
    code = said.get("code", 0) if isinstance(said, dict) else 0
    if status == 401:
        return "Discord doesn't take this token: copy a new one in the Developer Portal (Bot › Reset Token)."
    if status == 403:
        return "The bot isn't allowed to do that there (" + (message or "missing permissions") + ")."
    if status == 404:
        return "That isn't there any more on Discord" + (f" ({message})" if message else "") + "."
    return f"Discord said no (error {status}{', ' + message if message else ''}{f', {code}' if code else ''})."


class Rest:
    def __init__(self, token, base=None):
        self._token = token
        self.base = (base or API).rstrip("/")

    def ask(self, method, path, body=None, files=(), auth=True, query=None):
        """The answer as a dict or list ({} for none). files: [(name, bytes)], shown in embeds as attachment://name. path can be a
        whole address too (a webhook's: then auth=False)."""
        url = (path if path.startswith("https://") or path.startswith("http://") else self.base + path) + (
            ("&" if "?" in path else "?") + urllib.parse.urlencode(query) if query else "")
        headers = {"User-Agent": AGENT}
        if auth:
            headers["Authorization"] = "Bot " + self._token
        if files:
            data, kind = _multipart(body or {}, list(files))
            headers["Content-Type"] = kind
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        else:
            data = None
        for _ in range(3):
            request = urllib.request.Request(url, data, headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=15) as answer:
                    raw = answer.read(5_000_000)
                return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                try:
                    said = json.loads(exc.read(20_000) or b"{}")
                except (OSError, ValueError):
                    said = {}
                if exc.code == 429:
                    wait = float(said.get("retry_after", 1)) if isinstance(said, dict) else 1.0
                    if wait > LONGEST_WAIT:
                        raise DiscordError("Discord asks to wait a while (too many messages); try again later.", 429) from None
                    time.sleep(wait + 0.05)
                    continue
                raise DiscordError(_say(exc.code, said), exc.code, said.get("code", 0) if isinstance(said, dict) else 0) from None
            except ValueError:
                raise DiscordError("Discord gave an answer that can't be read.") from None
            except OSError:
                raise DiscordError("Discord can't be reached (is the internet on?).") from None
        raise DiscordError("Discord asks to wait a while (too many messages); try again later.", 429)

    # ------------------------------------------------------------ often used
    def me(self):
        return self.ask("GET", "/users/@me")

    def application(self):
        return self.ask("GET", "/oauth2/applications/@me")

    def gateway(self):
        return self.ask("GET", "/gateway/bot")

    def send(self, channel, body, files=()):
        return self.ask("POST", f"/channels/{channel}/messages", body, files)

    def edit(self, channel, message, body, files=()):
        return self.ask("PATCH", f"/channels/{channel}/messages/{message}", body, files)

    def delete(self, channel, message):
        return self.ask("DELETE", f"/channels/{channel}/messages/{message}")

    def thread(self, forum, name, body, files=()):
        """A new post (thread) in a forum channel: the channel of the thread, with "message" (its first message)."""
        return self.ask("POST", f"/channels/{forum}/threads", {"name": name[:100], "message": body}, files)

    def commands(self, application, guild, commands):
        return self.ask("PUT", f"/applications/{application}/guilds/{guild}/commands", commands)

    def respond(self, interaction, token, kind, data=None):
        """An answer to a command or button: kind 4 (a message), 5 (wait: “thinking…”), 6 (wait, for a button), 7 (change it)."""
        return self.ask("POST", f"/interactions/{interaction}/{token}/callback", {"type": kind, **({"data": data} if data else {})},
                        auth=False)

    def respond_files(self, interaction, token, data, files):
        return self.ask("POST", f"/interactions/{interaction}/{token}/callback", {"type": 4, "data": data}, files, auth=False)

    def follow_up(self, application, token, data, files=()):
        """Change the answer of an interaction that waited (kind 5)."""
        return self.ask("PATCH", f"/webhooks/{application}/{token}/messages/@original", data, files, auth=False)

    def more(self, application, token, data, files=()):
        """Another message after the answer of an interaction."""
        return self.ask("POST", f"/webhooks/{application}/{token}", data, files, auth=False)

    def server(self, guild, user):
        """(its roles, its channels, this member) of a server: to look again at what the bot may do (224)."""
        return (self.ask("GET", f"/guilds/{guild}/roles"), self.ask("GET", f"/guilds/{guild}/channels"),
                self.ask("GET", f"/guilds/{guild}/members/{user}"))

    # ------------------------------------------------------------ its own webhooks (228)
    def webhooks(self, channel):
        return self.ask("GET", f"/channels/{channel}/webhooks")

    def make_webhook(self, channel, name, avatar=""):
        """avatar: "data:image/png;base64,…" or ""."""
        return self.ask("POST", f"/channels/{channel}/webhooks", {"name": name, **({"avatar": avatar} if avatar else {})})

    def change_webhook(self, link, name, avatar=""):
        return self.ask("PATCH", link, {"name": name, **({"avatar": avatar} if avatar else {})}, auth=False)

    def hook_send(self, link, body, files=(), thread=""):
        return self.ask("POST", link, body, files, auth=False, query={"wait": "true", **({"thread_id": thread} if thread else {})})

    def hook_edit(self, link, message, body, files=(), thread=""):
        return self.ask("PATCH", f"{link}/messages/{message}", body, files, auth=False, query={"thread_id": thread} if thread else None)

    def hook_delete(self, link, message, thread=""):
        return self.ask("DELETE", f"{link}/messages/{message}", auth=False, query={"thread_id": thread} if thread else None)

    def give_role(self, guild, user, role):
        return self.ask("PUT", f"/guilds/{guild}/members/{user}/roles/{role}")

    def take_role(self, guild, user, role):
        return self.ask("DELETE", f"/guilds/{guild}/members/{user}/roles/{role}")


def _multipart(body, files):
    """(data, content type) of a message with files."""
    edge = uuid.uuid4().hex
    payload = dict(body)
    inner = next((key for key in ("message", "data") if isinstance(payload.get(key), dict)), None)
    target = payload
    if inner is not None:                       # (a new post in a forum, or the answer to a command)
        target = payload[inner] = dict(payload[inner])
    target["attachments"] = [{"id": n, "filename": name} for n, (name, _) in enumerate(files)]
    data = (f"--{edge}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n".encode()
            + json.dumps(payload).encode())
    for n, (name, content) in enumerate(files):
        data += (f"\r\n--{edge}\r\nContent-Disposition: form-data; name=\"files[{n}]\"; filename=\"{name}\"\r\n"
                 f"Content-Type: {'image/png' if name.endswith('.png') else 'application/octet-stream'}\r\n\r\n".encode() + content)
    return data + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"
