# Changelog

What's new in the Discord bot plugin for Music Player, newest first.

**1.0.0** (2026-12-27)
- Your own Discord bot, running in the player: make it in the Discord Developer Portal, paste its token (kept encrypted by
  Windows, never in the settings, a backup, a report or the log) and invite it with exactly the permissions it needs. It uses
  no privileged intents, so it never reads what people write in your channels. Settings › Plugins › Discord bot shows whether
  it's connected, the server it works in and a test message. Its status: “Streaming <game>” while you're live (with Stream
  helper 1.19.0), else “Listening to <song>”, only while live, or nothing.
- Settings › Plugins › Discord bot › Messages: for each kind of message of Stream helper (1.19.0) whether it's sent by the bot or
  by its webhook, and in which channel (a channel the bot can't send in says why). “Use the channels of my webhooks” fills them
  in. When the bot can't send, the webhook is used instead (a tick).
- The live message: the role of “Ping me when live” (a button on it that gives or takes that role; you choose the role, the bot
  never makes one), ping that role instead of @everyone, update it every 5 minutes while live, and the song now on it.
