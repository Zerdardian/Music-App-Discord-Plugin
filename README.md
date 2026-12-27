# Discord bot for Music Player

A plugin for [Music Player](https://github.com/Zerdardian/Music-App): your own Discord bot, running inside the player on your PC.

- Stream helper's messages (Live on Discord, patch notes, schedule, the list of commands, clips, “Post to Discord”) go through
  the bot, in channels you pick from a list. Without this plugin (or with it off) they go through their webhooks, as always.
- A live message that stays up to date, with a button that gives a “ping me when live” role.
- `/song`, `/queue`, `/request`, `/schedule`, `/goals`, `/commands`, `/uptime` and your own Stream helper commands in Discord.
- A message with buttons that give roles.
- Its status: “Streaming <game>” while you're live, else “Listening to <song>”.

Everyone makes their own bot. Its token is yours: it's kept encrypted on your PC (by Windows) and only ever sent to Discord.

## Install

It needs Music Player 1.28.0 or newer and `websockets` (the Twitch plugin needs it too).

1. In the player, open **Settings › Plugins › Downloaded** and press **Add a plugin…**. Choose the zip file of this plugin.
2. Turn it on and open its page: **Settings › Plugins › Discord bot**. It shows the three steps:
   1. Make a bot in the [Discord Developer Portal](https://discord.com/developers/applications): New Application, then Bot.
      No privileged intents are needed.
   2. Bot › Reset Token, copy it, paste it in the player and press **Save and connect**.
   3. Press **Invite to my server…** and choose your server.

The bot is online while the player runs.

## Make the zip file

`python make_zip.py` makes `dist/discordbot-<version>.zip`.
