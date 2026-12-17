import datetime
import platform
from typing import Dict, Optional

import discord
from discord.ext import commands

HELP_CATEGORIES: Dict[str, Dict[str, str]] = {
    "music": {
        "label": "🎵 YouTube Müzik",
        "desc": "Şarkı, arama, çalma listesi, butonlu kontrol paneli ve favoriler",
        "commands": (
            "`/play <şarkı/URL>` — YouTube'dan şarkı veya çalma listesi çalar\n"
            "`/search <sorgu>` — İlk 5 YouTube sonucunu menüden seçerek çalar\n"
            "`/pause` • `/resume` • `/stop` • `/skip` — Oynatma kontrolleri\n"
            "`/nowplaying` (`/np`) — İlerleme çubuğu ve butonlu kontrol paneli\n"
            "`/queue` (`/sira`) — Çalma sırasını gösterir\n"
            "`/volume <0-150>` — Canlı ses seviyesi ayarı\n"
            "`/loop <off|song|queue>` — Tekrar modunu değiştirir\n"
            "`/shuffle` — Çalma sırasını karıştırır\n"
            "`/remove <sıra>` • `/skipto <sıra>` • `/clearqueue` — Sıra yönetimi\n"
            "`/join` • `/leave` — Ses kanalına katıl / ayrıl\n"
            "`/favori` • `/favoriler` — Favori şarkı kaydet ve tek tıkla çal"
        ),
    },
    "moderation": {
        "label": "🛡️ Moderasyon & Ayarlar",
        "desc": "Yasaklama, susturma, uyarı, kanal kilitleme ve sunucu ayarları",
        "commands": (
            "`/ban <üye> [sebep]` • `/unban <id>` — Üye yasakla / yasağı kaldır\n"
            "`/kick <üye> [sebep]` — Üyeyi sunucudan at\n"
            "`/timeout <üye> <dk> [sebep]` • `/untimeout <üye>` — Susturma\n"
            "`/warn <üye> <sebep>` • `/warnings [üye]` • `/clearwarnings <üye>` — Uyarı sistemi\n"
            "`/clear <sayı> [üye]` — Toplu mesaj silme (1-100)\n"
            "`/slowmode <saniye>` — Kanal yavaş modu\n"
            "`/lock` • `/unlock` — Kanalı kilitle / kilidi aç\n"
            "`/nick <üye> [isim]` • `/rol <ekle|cikar> <üye> <rol>` — Üye yönetimi\n"
            "`/ayarlar` — Hoş geldin, log, AFK kanalı ve otomatik rol ayarları\n"
            "`/duyuru <başlık> <mesaj> [kanal]` — Şık duyuru embed'i gönder"
        ),
    },
    "economy": {
        "label": "💰 Ekonomi",
        "desc": "Sezar Coin, günlük seri, banka, transfer ve şans oyunları",
        "commands": (
            "`/bakiye [üye]` — Cüzdan ve banka bakiyeni gösterir\n"
            "`/gunluk` — Günlük Sezar Coin + seri bonusu al\n"
            "`/calis` — Çalışarak coin kazan (30 dk bekleme)\n"
            "`/yatir <miktar>` • `/cek <miktar>` — Banka işlemleri\n"
            "`/gonder <üye> <miktar>` — Başka üyeye coin transfer et\n"
            "`/bahis <yazi|tura> <miktar>` — Yazı-tura bahsi oyna\n"
            "`/slot <miktar>` — Slot makinesi çevir\n"
            "`/zenginler` — Sunucudaki en zengin 10 üye"
        ),
    },
    "stats": {
        "label": "📊 Seviye & İstatistik",
        "desc": "XP kazanma, seviye kartı, liderlik tablosu ve sunucu verileri",
        "commands": (
            "`/rank [üye]` — Seviye, XP ilerleme çubuğu ve sunucu sıran\n"
            "`/siralama` — En aktif ilk 10 üye liderlik tablosu\n"
            "`/stats` — Sunucunun genel mesaj, üye ve ses istatistikleri\n"
            "`/userstats [üye]` — Üyenin detaylı aktivite profili"
        ),
    },
    "fun": {
        "label": "🎮 Eğlence & Oyunlar",
        "desc": "Butonlu oyunlar, kelime türetme, sayı tahmin ve eğlenceli araçlar",
        "commands": (
            "`/tkm` — Butonlu Taş-Kağıt-Makas\n"
            "`/kelimeoyunu` • `/kelimebitir` — Türkçe son harf kelime oyunu\n"
            "`/sayitahmin` — 1-100 arası sayı tahmin oyunu\n"
            "`/zar [yüz]` • `/yazitura` — Zar at & yazı-tura\n"
            "`/8ball <soru>` — Sihirli küreye soru sor\n"
            "`/sec <seçenek1, seçenek2, ...>` — Rastgele karar verici\n"
            "`/ship <üye1> [üye2]` — İki üye arasındaki uyum ölçer\n"
            "`/espri` • `/soz` — Soğuk espriler ve Sezar'dan özlü sözler"
        ),
    },
    "utilities": {
        "label": "🛠️ Araçlar & Yardımcılar",
        "desc": "Canlı anket, hatırlatıcı, hava durumu, döviz, QR ve Steam",
        "commands": (
            "`/anket <soru> <s1> <s2> [s3] [s4]` — Butonlu canlı anket\n"
            "`/hatirlat <süre> <mesaj>` — Kalıcı zamanlı hatırlatıcı (ör: `15m`)\n"
            "`/hava <şehir>` — Anlık hava durumu\n"
            "`/doviz` — Canlı USD, EUR, GBP, CHF, JPY -> TRY kurları\n"
            "`/hesapla <ifade>` — Güvenli hesap makinesi\n"
            "`/sifre [uzunluk]` — Güçlü rastgele şifre üretici (sadece sana görünür)\n"
            "`/qr <metin>` — Metin veya linkten QR kod oluştur\n"
            "`/avatar [üye]` • `/kullanicibilgi [üye]` • `/sunucubilgi`\n"
            "`/steamprofil <kullanıcı_adı>` • `/ping`"
        ),
    },
    "general": {
        "label": "💬 Sohbet, AFK & Bot",
        "desc": "Sohbet, AFK modu, teknik bot bilgisi ve davet linki",
        "commands": (
            "`/afk [sebep]` — AFK moduna geç (etiketleyenlere otomatik bildirim)\n"
            "`/sorusor <soru>` • `/sohbet <mesaj>` — Sezar Bot ile sohbet et\n"
            "`/botbilgi` — Çalışma süresi, gecikme ve teknik bilgiler\n"
            "`/davet` — Botu kendi sunucuna ekleme bağlantısı\n"
            "`/help` (`/yardim`) — Bu interaktif yardım menüsü"
        ),
    },
}


class HelpCategorySelect(discord.ui.Select):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        options = [
            discord.SelectOption(label="🏠 Genel Bakış", value="overview", description="Sezar Bot özet ve istatistikler")
        ]
        for key, info in HELP_CATEGORIES.items():
            options.append(discord.SelectOption(label=info["label"], value=key, description=info["desc"][:95]))
        super().__init__(placeholder="Bir kategori seç...", options=options)

    async def callback(self, interaction: discord.Interaction):
        choice = self.values[0]
        if choice == "overview":
            embed = build_overview_embed(self.bot)
        else:
            cat = HELP_CATEGORIES[choice]
            embed = discord.Embed(
                title=f"{cat['label']} Komutları",
                description=cat["commands"],
                color=discord.Color.blurple(),
            )
            embed.set_footer(text=f"Sezar Bot v{getattr(self.bot, 'version', '2.0.0')} • Hem / hem de ! öneki desteklenir")
        await interaction.response.edit_message(embed=embed, view=self.view)


class HelpView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=180)
        self.add_item(HelpCategorySelect(bot))


def build_overview_embed(bot: commands.Bot) -> discord.Embed:
    version = getattr(bot, "version", "2.0.0")
    total_cmds = len(bot.tree.get_commands())
    embed = discord.Embed(
        title="🤖 Sezar Bot — Yardım Merkezi",
        description=(
            "Sezar Bot; **YouTube Müzik**, **Moderasyon**, **Ekonomi**, **Seviye (XP)**, "
            "**Eğlence** ve **Araçlar** modülleriyle sunucun için eksiksiz bir yardımcıdır.\n\n"
            "Aşağıdaki menüden kategori seçerek tüm komutları inceleyebilirsin!"
        ),
        color=discord.Color.gold(),
    )
    embed.add_field(
        name="📊 Hızlı Durum",
        value=(
            f"• Sürüm: `v{version}`\n"
            f"• Komut Sayısı: `{total_cmds}` slash komutu\n"
            f"• Sunucu Sayısı: `{len(bot.guilds)}`\n"
            f"• Gecikme: `{round(bot.latency * 1000)}ms`"
        ),
        inline=True,
    )
    embed.add_field(
        name="🚀 Popüler Komutlar",
        value=(
            "• `/play <şarkı>` — YouTube müzik\n"
            "• `/gunluk` — Günlük Sezar Coin\n"
            "• `/rank` — Seviye kartın\n"
            "• `/anket` — Canlı butonlu anket"
        ),
        inline=True,
    )
    if bot.user and bot.user.avatar:
        embed.set_thumbnail(url=bot.user.avatar.url)
    embed.set_footer(text="Kategori seçmek için aşağıdaki açılır menüyü kullanın.")
    return embed


class Help(commands.Cog):
    """İnteraktif yardım menüsü, bot bilgisi ve davet bağlantısı."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.github_repo = "https://github.com/ibrahimsezer/discord_sezar_bot"

    @commands.hybrid_command(name="help", aliases=["yardim", "komutlar"], description="Kategorili interaktif yardım menüsünü açar.")
    async def help_command(self, ctx: commands.Context, category: Optional[str] = None):
        if category and category.lower() in HELP_CATEGORIES:
            cat = HELP_CATEGORIES[category.lower()]
            embed = discord.Embed(
                title=f"{cat['label']} Komutları",
                description=cat["commands"],
                color=discord.Color.blurple(),
            )
        else:
            embed = build_overview_embed(self.bot)
        await ctx.reply(embed=embed, view=HelpView(self.bot))

    @commands.hybrid_command(name="botbilgi", aliases=["botinfo", "info"], description="Sezar Bot hakkında teknik bilgileri gösterir.")
    async def show_bot_info(self, ctx: commands.Context):
        start_time = getattr(self.bot, "start_time", None)
        if start_time:
            delta = datetime.datetime.now(datetime.timezone.utc) - start_time
            uptime = str(delta).split(".")[0]
        else:
            uptime = "Bilinmiyor"

        version = getattr(self.bot, "version", "2.0.0")
        total_users = sum(g.member_count or 0 for g in self.bot.guilds)

        embed = discord.Embed(
            title="ℹ️ Sezar Bot - Teknik Bilgiler",
            description=f"Sezar Bot **v{version}**, modern Discord.py 2.x mimarisi ile Wispbyte üzerinde çalışmaya hazır çok amaçlı bottur.",
            color=discord.Color.blue(),
        )
        embed.add_field(name="📊 Sunucular", value=f"`{len(self.bot.guilds):,}`", inline=True)
        embed.add_field(name="👥 Kullanıcılar", value=f"`{total_users:,}`", inline=True)
        embed.add_field(name="📡 Gecikme", value=f"`{round(self.bot.latency * 1000)}ms`", inline=True)
        embed.add_field(name="⏱️ Çalışma Süresi", value=f"`{uptime}`", inline=True)
        embed.add_field(name="🔧 Discord.py", value=f"`v{discord.__version__}`", inline=True)
        embed.add_field(name="🐍 Python", value=f"`v{platform.python_version()}`", inline=True)
        embed.add_field(name="💻 Sistem", value=f"`{platform.system()} {platform.release()}`", inline=True)
        embed.add_field(name="📦 Modül Sayısı", value=f"`{len(self.bot.cogs)}`", inline=True)
        embed.add_field(name="⚡ Slash Komutu", value=f"`{len(self.bot.tree.get_commands())}`", inline=True)
        if self.bot.user and self.bot.user.avatar:
            embed.set_thumbnail(url=self.bot.user.avatar.url)
        embed.set_footer(text=f"GitHub: {self.github_repo}")
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="davet", aliases=["invite"], description="Sezar Bot'u kendi sunucuna eklemek için davet bağlantısı verir.")
    async def invite(self, ctx: commands.Context):
        client_id = self.bot.user.id if self.bot.user else "1369772830937317437"
        invite_url = (
            f"https://discord.com/oauth2/authorize?client_id={client_id}"
            "&permissions=8&scope=bot%20applications.commands"
        )
        embed = discord.Embed(
            title="🔗 Sezar Bot'u Sunucuna Ekle!",
            description=f"[Buraya tıklayarak Sezar Bot'u sunucuna davet edebilirsin.]({invite_url})",
            color=discord.Color.green(),
        )
        embed.add_field(name="💻 Kaynak Kodu", value=f"[GitHub Deposu]({self.github_repo})", inline=False)
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Help(bot))
