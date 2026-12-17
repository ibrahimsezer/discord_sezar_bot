# 🤖 Sezar Discord Bot v2.0

Modern, hızlı ve onlarca özelliğe sahip çok amaçlı Discord botu — **YouTube Müzik**, **Moderasyon**, **Ekonomi**, **Seviye (XP)**, **Eğlence & Oyunlar**, **Araçlar** ve **Wispbyte.com** uyumlu hafif mimari!

🌐 Dil / Language: [Türkçe](README.tr.md) | [English](README.en.md)

---

## ✨ Öne Çıkan Özellikler (70+ Komut)

| Kategori | Özellikler |
| :--- | :--- |
| 🎵 **YouTube Müzik** | `/play` (şarkı, arama, **YouTube çalma listesi**), `/search` (5 sonuçlu seçim menüsü), butonlu canlı kontrol paneli (⏯️ ⏭️ ⏹️ 🔁 🔀 🔉 🔊 📋 ❤️), `/queue`, `/nowplaying` (ilerleme çubuğu), `/volume`, `/loop`, `/shuffle`, `/remove`, `/skipto`, `/clearqueue`, `/favori`, `/favoriler`, otomatik kanal boşaltma & `imageio-ffmpeg` yedeği |
| 🛡️ **Moderasyon & Ayarlar** | `/ban`, `/unban`, `/kick`, `/timeout`, `/untimeout`, `/warn`, `/warnings`, `/clearwarnings`, `/clear`, `/slowmode`, `/lock`, `/unlock`, `/nick`, `/rol`, `/ayarlar` (hoş geldin, log, AFK kanalı, otomatik rol), `/duyuru` |
| 💰 **Ekonomi (Sezar Coin)** | `/bakiye`, `/gunluk` (seri bonusu), `/calis`, `/yatir`, `/cek`, `/gonder`, `/bahis`, `/slot`, `/zenginler` |
| 📊 **Seviye & İstatistik** | Otomatik XP & seviye atlama, `/rank`, `/siralama`, `/stats`, `/userstats` |
| 🎮 **Eğlence & Oyunlar** | `/tkm` (butonlu Taş-Kağıt-Makas), `/kelimeoyunu`, `/kelimebitir`, `/sayitahmin`, `/zar`, `/yazitura`, `/8ball`, `/sec`, `/ship`, `/espri`, `/soz` |
| 🛠️ **Araçlar** | `/anket` (butonlu canlı yüzde barlı anket), `/hatirlat` (kalıcı SQLite hatırlatıcı), `/hava`, `/doviz`, `/hesapla`, `/sifre`, `/qr`, `/avatar`, `/kullanicibilgi`, `/sunucubilgi`, `/steamprofil`, `/ping` |
| 💬 **Sohbet, AFK & Yardım** | `/afk` (metin + ses AFK taşıyıcı), `/sorusor`, `/sohbet`, `/help` (kategorili açılır menü), `/botbilgi`, `/davet` |

---

## 🚀 Wispbyte.com Üzerinde Kurulum Rehberi

Sezar Bot v2.0, **Wispbyte.com** (Pterodactyl tabanlı Python sunucuları) üzerinde sorunsuz çalışacak şekilde optimize edilmiştir:
- **Otomatik FFmpeg Desteği:** Sistemde `ffmpeg` yüklü olmasa bile `imageio-ffmpeg` üzerinden gömülü FFmpeg otomatik bulunur.
- **Düşük RAM & Disk Kullanımı:** Şarkılar diske indirilmez, doğrudan stream edilir; log dosyaları otomatik döndürülür (max 2MB); boş ses kanalından otomatik ayrılır.
- **Python 3.10 – 3.13 Uyumlu:** Python 3.13 için `audioop-lts` otomatik yüklenir.

### Adım Adım Kurulum

1. **Dosyaları Yükle:** Bu repoyu Wispbyte sunucuna Git üzerinden bağla veya dosyaları dosya yöneticisinden (SFTP / Files) yükle.
2. **Discord Developer Portal Ayarları:**
   - [Discord Developer Portal](https://discord.com/developers/applications) → Bot sekmesinden şu **Privileged Gateway Intents** seçeneklerini aç:
     - ✅ **Server Members Intent**
     - ✅ **Message Content Intent**
3. **Ortam Değişkenleri (`.env` veya Wispbyte Startup/Variables):**
   - `.env.example` dosyasını `.env` olarak kopyala ve `DISCORD_BOT_TOKEN` değerini gir:
     ```env
     DISCORD_BOT_TOKEN=senin_bot_tokenin
     COMMAND_PREFIX=!
     STEAM_API_KEY=
     ```
4. **Wispbyte Startup Ayarları:**
   - **App Py File (Başlatma Dosyası):** `start.py` (veya doğrudan `main.py`)
   - **Auto-install requirements:** `requirements.txt` otomatik kurulur.
5. **YouTube Bot Doğrulaması (İsteğe Bağlı):**
   - Eğer veri merkezi IP'si nedeniyle YouTube *"Sign in to confirm you're not a bot"* uyarısı verirse, tarayıcından dışa aktardığın `cookies.txt` dosyasını ana dizine atman yeterlidir; bot bunu otomatik algılar.
6. **Sunucuyu Başlat (Start):** Konsolda `✅ Global slash komutları senkronize edildi` mesajını gördüğünde botun Discord'da hazır!

---

## 💻 Yerel (Local) Kurulum

```bash
git clone https://github.com/ibrahimsezer/discord_sezar_bot.git
cd discord_sezar_bot
pip install -r requirements.txt
cp .env.example .env
# .env içine DISCORD_BOT_TOKEN değerini yaz
python start.py
```

---

## 📜 Lisans

MIT Lisansı altında dağıtılmaktadır.
