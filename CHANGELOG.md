# Changelog

What's new in the Discord bot plugin for Music Player, newest first.

**1.0.0** (2026-12-28)
- The bot posts Stream helper's messages through webhooks it makes itself: one for each kind of message in each channel, with
  that kind's name and picture (as in Stream helper's Settings › Webhooks), made the first time and used again after that. So
  every message can be changed later: by the bot while it runs, and by Stream helper (1.19.0) when the bot is off or offline,
  such as the live message turning into “was live” and Change… of the patch notes. Buttons keep working. The links are kept
  encrypted, never in the settings, a backup or the log; it only ever touches webhooks it made itself. A tick on the Messages
  page (on by default), and each row says “🔗 its webhook there”. It needs one more right, “Manage Webhooks”: without it the
  bot posts as itself, and the page says what's missing. Messages it posted as itself can still only be changed by the bot.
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
- Slash commands in your server (Settings › Plugins › Discord bot › Commands), answered by the player while it runs: /song (with
  its cover, the time and the next one), /queue, /request, /schedule (in each person's own time), /goals, /commands, /uptime and
  /skip (off, and only for the role you pick). Each can be turned off or given a role; the owner and admins always may. Answers
  only the one who asked, and Only in one channel, if you like.
- /request (with Twitch 1.15.0): the same rules as !sr, marked “(Discord)” in Up next. Limits per role (/request limits…): songs
  in Up next at once, the wait between and the longest song, for everyone and for each role you add; the most generous counts.
- Your own commands of Stream helper with “Also on Discord” as / commands (at most 100 in all). Which Discord roles are Twitch's
  Subs, VIPs and Mods (each its own), and which role may start sounds, alerts and OBS from Discord.
- Role buttons (Settings › Plugins › Discord bot › Role buttons): one message with buttons that give or take a role, such as
  “Pick your pings”. It starts empty: you add each button (an emoji, its text and a role). Only roles under the bot's own role
  can be given, so never mod or admin. Post it, and later Update it in place. When roles are missing from the list it says why:
  the bot's own role is below them (drag it higher in Server Settings › Roles), or it may not give roles yet (Manage Roles).
- /sounds for mods: play a sound of Sound effects from Discord. Discord suggests the sounds while you type (sounds that are
  turned off are never in it, and never play). Locked to Twitch's Mods role, or another role you pick; owner and admins always.
- An emoji picker for each role button: your server's own emojis (with their pictures; moving ones too), everyday emojis in
  groups, a search, or paste any other one.
- It checks its own permissions: when it may not do something it needs, Settings › Plugins › Discord bot says what and what for,
  with “Add it again” (Discord opens with the permissions it needs; it stays in your server with its settings) and “Check
  again”. A channel whose own settings block it is named, with how to allow it there. After an update that needs a new
  permission, it says so.
- With Stream helper (1.19.0) on, its Discord pages are here: Live on Discord, Patch notes, Command list and Moderator log come
  after Messages. They're still Stream helper's settings; turn the bot off and they're back in Stream helper.
- Messages: a button “Webhooks…” opens Stream helper's Settings › Webhooks, where all the webhooks are (the bot's backup).
- /request: the other songs that fit are buttons under the answer (up to 4, with their game or album), plus “✕ Take it out”.
  A button swaps the song in its own place in Up next, with the rules of !sr; the message changes into “Changed in Up next”. When
  Twitch would ask which one, numbered buttons and Cancel come first and nothing is added yet. Only the one who asked can press
  them, and they stop after 3 minutes. The Twitch text “!sr 2 for …” isn't shown on Discord any more.
- The live message: a tick “… with how many watch” (on by default), and after the stream “Watch it on Twitch” goes to the stream's
  video when Twitch keeps it (with Stream helper 1.19.0 and Twitch 1.15.0).
