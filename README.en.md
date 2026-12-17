# 🤖 Sezar Discord Bot v2.0 (English)

A modern, feature-rich, multi-purpose Discord bot built with **discord.py 2.x**, featuring **YouTube Music**, **Moderation**, **Economy**, **Leveling (XP)**, **Games**, and **Utilities**, optimized for **Wispbyte.com** hosting.

## ✨ Key Features (70+ Commands)

- **🎵 YouTube Music:** `/play` (songs, search, playlists), `/search` (interactive select menu), interactive playback control buttons, `/queue`, `/nowplaying` with progress bar, `/volume`, `/loop`, `/shuffle`, `/favori`, `/favoriler`, auto-leave on idle/empty voice, and automatic `imageio-ffmpeg` fallback.
- **🛡️ Moderation & Settings:** `/ban`, `/unban`, `/kick`, `/timeout`, `/untimeout`, `/warn`, `/warnings`, `/clearwarnings`, `/clear`, `/slowmode`, `/lock`, `/unlock`, `/nick`, `/rol`, `/ayarlar`, `/duyuru`.
- **💰 Economy:** `/bakiye`, `/gunluk`, `/calis`, `/yatir`, `/cek`, `/gonder`, `/bahis`, `/slot`, `/zenginler`.
- **📊 Leveling & Stats:** Automatic XP per message, `/rank`, `/siralama`, `/stats`, `/userstats`.
- **🎮 Fun & Games:** `/tkm` (button RPS), `/kelimeoyunu`, `/sayitahmin`, `/zar`, `/yazitura`, `/8ball`, `/sec`, `/ship`, `/espri`, `/soz`.
- **🛠️ Utilities:** `/anket` (live button polls), `/hatirlat` (persistent SQLite reminders), `/hava`, `/doviz`, `/hesapla`, `/sifre`, `/qr`, `/avatar`, `/kullanicibilgi`, `/sunucubilgi`, `/steamprofil`, `/ping`.
- **💬 Chat, AFK & Help:** `/afk` (text + voice AFK mover), `/sorusor`, `/sohbet`, `/help` (interactive category dropdown), `/botbilgi`, `/davet`.

## 🚀 Wispbyte.com Deployment

1. Upload the repository to your Wispbyte Python server.
2. Enable **Server Members Intent** and **Message Content Intent** in the Discord Developer Portal.
3. Set `DISCORD_BOT_TOKEN` in `.env` (see `.env.example`) or Wispbyte environment variables.
4. Set the startup file to `start.py` (or `main.py`).
5. *(Optional)* Drop a `cookies.txt` file in the root directory if YouTube requests sign-in verification on datacenter IPs.
6. Start the server!
