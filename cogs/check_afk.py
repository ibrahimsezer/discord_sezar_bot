import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

import discord
from discord.ext import commands

from database import get_guild_settings


class AFKChecker(commands.Cog):
    """Hem ses kanalı AFK taşıyıcı hem de metin AFK durum sistemi."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.voice_afk_tasks: Dict[int, asyncio.Task] = {}
        # (guild_id, user_id) -> (reason, timestamp)
        self.text_afk: Dict[Tuple[int, int], Tuple[str, datetime]] = {}

    def cog_unload(self) -> None:
        for task in self.voice_afk_tasks.values():
            task.cancel()

    @commands.hybrid_command(name="afk", description="Kendini AFK olarak işaretler; seni etiketleyenlere bilgi verilir.")
    @commands.guild_only()
    async def set_afk(self, ctx: commands.Context, *, reason: str = "Şu an bilgisayar başında değilim"):
        key = (ctx.guild.id, ctx.author.id)
        self.text_afk[key] = (reason, datetime.now(timezone.utc))
        await ctx.reply(f"💤 **AFK moduna geçtin!** Sebep: `{reason}`")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        # Clear AFK if the user sends a message (ignore if they just ran the afk command)
        key = (message.guild.id, message.author.id)
        if key in self.text_afk and not message.content.lower().startswith(("!afk", "/afk")):
            _, since = self.text_afk.pop(key)
            elapsed = int((datetime.now(timezone.utc) - since).total_seconds() // 60)
            try:
                await message.channel.send(
                    f"👋 Tekrar hoş geldin {message.author.mention}! AFK modun kapatıldı ({elapsed} dk).",
                    delete_after=8,
                )
            except discord.HTTPException:
                pass

        # Notify if someone mentions an AFK user
        for mentioned in message.mentions:
            m_key = (message.guild.id, mentioned.id)
            if m_key in self.text_afk and mentioned.id != message.author.id:
                reason, since = self.text_afk[m_key]
                ts = int(since.timestamp())
                try:
                    await message.reply(
                        f"💤 **{mentioned.display_name}** şu an AFK (<t:{ts}:R>): `{reason}`",
                        delete_after=12,
                    )
                except discord.HTTPException:
                    pass

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        if member.bot:
            return

        if after.self_deaf and not before.self_deaf:
            if member.id not in self.voice_afk_tasks:
                self.voice_afk_tasks[member.id] = asyncio.create_task(self._handle_voice_afk(member))
        elif (not after.self_deaf and before.self_deaf) or (after.channel is None and before.channel is not None):
            task = self.voice_afk_tasks.pop(member.id, None)
            if task:
                task.cancel()

    async def _handle_voice_afk(self, member: discord.Member):
        try:
            await asyncio.sleep(300)  # 5 minutes
            if member.voice and member.voice.self_deaf:
                afk_channel = self._get_afk_voice_channel(member.guild)
                if afk_channel and member.voice.channel != afk_channel:
                    await member.move_to(afk_channel, reason="5 dakika boyunca sağır (AFK)")
        except (asyncio.CancelledError, discord.HTTPException):
            pass
        finally:
            self.voice_afk_tasks.pop(member.id, None)

    def _get_afk_voice_channel(self, guild: discord.Guild) -> Optional[discord.VoiceChannel]:
        settings = get_guild_settings(guild.id)
        if settings.get("afk_channel_id"):
            ch = guild.get_channel(settings["afk_channel_id"])
            if isinstance(ch, discord.VoiceChannel):
                return ch

        if guild.afk_channel:
            return guild.afk_channel

        for channel in guild.voice_channels:
            if channel.name.lower() in {"otopark", "afk", "uyku"}:
                return channel
        return None


async def setup(bot: commands.Bot):
    await bot.add_cog(AFKChecker(bot))
