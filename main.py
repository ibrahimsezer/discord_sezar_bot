import asyncio
import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

from database import init_db

load_dotenv()

BOT_VERSION = "2.0.0"
TOKEN = os.getenv("DISCORD_BOT_TOKEN")
PREFIX = os.getenv("COMMAND_PREFIX", "!")

# Configure centralized logging with rotation (ideal for Wispbyte disk limits)
def setup_logging() -> logging.Logger:
    logger = logging.getLogger("sezar")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")

        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(fmt)
        logger.addHandler(console)

        try:
            file_handler = RotatingFileHandler(
                "sezar_bot.log", maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8"
            )
            file_handler.setFormatter(fmt)
            logger.addHandler(file_handler)
        except OSError:
            pass
    return logger


logger = setup_logging()

COGS_TO_LOAD = [
    "cogs.youtube_music",
    "cogs.moderation",
    "cogs.statistics",
    "cogs.economy",
    "cogs.fun",
    "cogs.utilities",
    "cogs.welcome",
    "cogs.check_afk",
    "cogs.answers",
    "cogs.help",
]


class SezarBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.guild_messages = True
        intents.voice_states = True
        intents.members = True

        super().__init__(
            command_prefix=commands.when_mentioned_or(PREFIX),
            intents=intents,
            help_command=None,
            case_insensitive=True,
        )
        self.version = BOT_VERSION
        self.start_time = datetime.datetime.now(datetime.timezone.utc)
        self._status_index = 0
        self._synced_once = False

    async def setup_hook(self) -> None:
        """Load database, cogs, and sync slash commands once on startup."""
        init_db()
        logger.info("Veritabanı başlatıldı.")

        loaded = 0
        for ext in COGS_TO_LOAD:
            try:
                await self.load_extension(ext)
                loaded += 1
                logger.info(f"✅ Modül yüklendi: {ext}")
            except Exception as exc:
                logger.exception(f"❌ Modül yüklenemedi ({ext}): {exc}")

        logger.info(f"Toplam {loaded}/{len(COGS_TO_LOAD)} modül yüklendi.")

        try:
            synced = await self.tree.sync()
            self._synced_once = True
            logger.info(f"✅ {len(synced)} global slash komutu senkronize edildi.")
        except Exception as exc:
            logger.error(f"❌ Slash komut senkronizasyon hatası: {exc}")

        if not self.rotate_status.is_running():
            self.rotate_status.start()

    @tasks.loop(seconds=60)
    async def rotate_status(self) -> None:
        if not self.is_ready():
            return
        guild_count = len(self.guilds)
        statuses = [
            (discord.ActivityType.listening, f"YouTube Müzik | /play"),
            (discord.ActivityType.watching, f"{guild_count} Sunucu | /help"),
            (discord.ActivityType.playing, f"Sezar Bot v{self.version} | /yardim"),
            (discord.ActivityType.listening, f"Sıralama & Ekonomi | /gunluk"),
        ]
        act_type, text = statuses[self._status_index % len(statuses)]
        self._status_index += 1
        try:
            await self.change_presence(
                activity=discord.Activity(type=act_type, name=text),
                status=discord.Status.online,
            )
        except Exception as exc:
            logger.debug(f"Durum güncellenemedi: {exc}")

    @rotate_status.before_loop
    async def before_rotate_status(self) -> None:
        await self.wait_until_ready()

    async def on_ready(self) -> None:
        guild_count = len(self.guilds)
        user_count = sum(g.member_count or 0 for g in self.guilds)
        logger.info(f"🔗 Giriş yapıldı: {self.user} (ID: {self.user.id})")
        logger.info(f"📊 Hizmet verilen sunucu: {guild_count} | Toplam kullanıcı: {user_count}")

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        """Unified user-friendly Turkish error handler for prefix & hybrid commands."""
        if isinstance(error, commands.CommandNotFound):
            return

        if isinstance(error, commands.CommandInvokeError):
            error = error.original

        if isinstance(error, commands.MissingPermissions):
            perms = ", ".join(error.missing_permissions)
            await ctx.reply(f"❌ Bu komutu kullanmak için yeterli iznin yok. Gerekli izin: `{perms}`", ephemeral=True)
        elif isinstance(error, commands.BotMissingPermissions):
            perms = ", ".join(error.missing_permissions)
            await ctx.reply(f"❌ Botun bu işlem için izni eksik: `{perms}`", ephemeral=True)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.reply(f"⚠️ Eksik parametre: `{error.param.name}`. Kullanım için `/help` yazabilirsin.", ephemeral=True)
        elif isinstance(error, commands.BadArgument):
            await ctx.reply("⚠️ Geçersiz parametre girdin. Lütfen girdiğin değerleri kontrol et.", ephemeral=True)
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.reply(
                f"⏳ Bu komutu tekrar kullanmak için **{error.retry_after:.1f} saniye** beklemelisin.",
                ephemeral=True,
            )
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.reply("❌ Bu komut sadece sunucularda kullanılabilir.", ephemeral=True)
        else:
            logger.exception(f"Komut hatası ({ctx.command}): {error}")
            try:
                await ctx.reply("❌ Komut çalıştırılırken beklenmeyen bir hata oluştu.", ephemeral=True)
            except discord.HTTPException:
                pass


bot = SezarBot()


@bot.command(name="sync")
@commands.is_owner()
async def sync_command(ctx: commands.Context) -> None:
    """Slash komutlarını manuel senkronize eder (sadece bot sahibi)."""
    msg = await ctx.reply("🔄 Slash komutları senkronize ediliyor...")
    try:
        synced = await bot.tree.sync()
        await msg.edit(content=f"✅ **{len(synced)}** slash komutu Discord ile senkronize edildi!")
    except Exception as exc:
        await msg.edit(content=f"❌ Senkronizasyon hatası: `{exc}`")


@bot.command(name="reload")
@commands.is_owner()
async def reload_command(ctx: commands.Context, cog: str) -> None:
    """Belirtilen modülü yeniden yükler (sadece bot sahibi)."""
    ext = cog if cog.startswith("cogs.") else f"cogs.{cog}"
    try:
        await bot.reload_extension(ext)
        await ctx.reply(f"✅ `{ext}` modülü yeniden yüklendi!")
    except Exception as exc:
        await ctx.reply(f"❌ `{ext}` yeniden yüklenemedi: `{exc}`")


async def main() -> None:
    if not TOKEN:
        logger.error(
            "❌ DISCORD_BOT_TOKEN bulunamadı! Lütfen .env dosyasını veya Wispbyte ortam değişkenlerini kontrol edin."
        )
        sys.exit(1)

    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Sezar Bot kapatıldı.")
