import asyncio
from datetime import datetime, timezone
import random
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from database import get_guild_settings


class Welcome(commands.Cog):
    """Hoş geldin sistemi, otomatik rol, sunucu bilgisi ve duyuru aracı."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.welcome_messages = [
            "🎉 Aramıza hoş geldin {user}! Seni burada görmek harika!",
            "🌟 {user} topluluğumuza katıldı! Merhaba ve hoş geldin!",
            "🚀 {user} sunucuya iniş yaptı! Hoş geldin!",
            "✨ {user} bize katıldı! Keyifli vakit geçirmeni dileriz!",
            "🔥 {user} aramıza katıldı! Seninle tanışmak için sabırsızlanıyoruz!",
        ]

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        channel = None
        for ch in guild.text_channels:
            if any(w in ch.name.lower() for w in ["genel", "chat", "sohbet", "hoşgeldin", "welcome", "bot"]):
                if ch.permissions_for(guild.me).send_messages:
                    channel = ch
                    break
        if not channel:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    channel = ch
                    break
        if not channel:
            return

        embed = discord.Embed(
            title="👋 Sezar Bot v2.0 Sunucunuza Katıldı!",
            description=f"Merhaba **{guild.name}**! Beni sunucunuza eklediğiniz için teşekkürler.",
            color=discord.Color.gold(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(
            name="🎵 YouTube Müzik",
            value="`/play <şarkı>` • `/search` • `/queue` • `/favoriler` + interaktif butonlar!",
            inline=False,
        )
        embed.add_field(
            name="🛡️ Moderasyon & Ayarlar",
            value="`/ayarlar` ile hoş geldin, log, AFK kanalı ve otomatik rolü ayarlayabilirsin.",
            inline=False,
        )
        embed.add_field(
            name="🧭 Tüm Komutlar",
            value="Kategorili yardım menüsü için `/help` yazman yeterli!",
            inline=False,
        )
        if self.bot.user and self.bot.user.avatar:
            embed.set_thumbnail(url=self.bot.user.avatar.url)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        settings = get_guild_settings(guild.id)

        # Auto-role assignment if configured
        auto_role_id = settings.get("auto_role_id")
        if auto_role_id and not member.bot:
            role = guild.get_role(auto_role_id)
            if role and role < guild.me.top_role:
                try:
                    await member.add_roles(role, reason="Sezar Bot Otomatik Rol")
                except discord.HTTPException:
                    pass

        welcome_channel = None
        if settings.get("welcome_channel_id"):
            ch = guild.get_channel(settings["welcome_channel_id"])
            if ch and isinstance(ch, discord.TextChannel) and ch.permissions_for(guild.me).send_messages:
                welcome_channel = ch

        if not welcome_channel:
            for ch in guild.text_channels:
                if any(w in ch.name.lower() for w in ["hoşgeldin", "hosgeldin", "welcome", "giriş", "giris", "join"]):
                    if ch.permissions_for(guild.me).send_messages:
                        welcome_channel = ch
                        break

        if not welcome_channel:
            return

        welcome_text = random.choice(self.welcome_messages).format(user=member.mention)
        human_count = len([m for m in guild.members if not m.bot])

        embed = discord.Embed(
            title="🎉 Yeni Üye Katıldı!",
            description=f"{welcome_text}\n\n**{guild.name}** sunucusunun **{human_count}.** üyesisin!",
            color=discord.Color.green(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(
            name="📜 Hızlı Başlangıç",
            value="• Sunucu kurallarını okumayı unutma\n• Komutlar için `/help` yazabilirsin\n• Günlük ödülün için `/gunluk` kullan!",
            inline=False,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"{guild.name} • Sezar Bot")

        try:
            msg = await welcome_channel.send(embed=embed)
            await msg.add_reaction("👋")
            await asyncio.sleep(0.3)
            await msg.add_reaction("🎉")
        except discord.HTTPException:
            pass

    @commands.hybrid_command(name="sunucubilgi", aliases=["serverinfo"], description="Sunucu hakkında detaylı bilgi verir.")
    @commands.guild_only()
    async def server_info(self, ctx: commands.Context):
        guild = ctx.guild
        total_members = guild.member_count or len(guild.members)
        bot_count = len([m for m in guild.members if m.bot])
        human_count = max(0, total_members - bot_count)
        days = (datetime.now(timezone.utc) - guild.created_at).days

        embed = discord.Embed(
            title=f"📊 {guild.name} - Sunucu Bilgileri",
            description=guild.description or "Sunucu açıklaması bulunmuyor.",
            color=discord.Color.blue(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(name="🆔 Sunucu ID", value=f"`{guild.id}`", inline=True)
        embed.add_field(name="👑 Sahip", value=guild.owner.mention if guild.owner else "Bilinmiyor", inline=True)
        embed.add_field(name="📅 Yaş", value=f"`{days:,} gün`", inline=True)
        embed.add_field(name="👥 Üyeler", value=f"Toplam: `{total_members:,}`\nİnsan: `{human_count:,}` • Bot: `{bot_count:,}`", inline=True)
        embed.add_field(
            name="💬 Kanallar",
            value=f"Metin: `{len(guild.text_channels)}` • Ses: `{len(guild.voice_channels)}` • Kategori: `{len(guild.categories)}`",
            inline=True,
        )
        embed.add_field(
            name="🚀 Boost & Roller",
            value=f"Seviye: `{guild.premium_tier}` ({guild.premium_subscription_count} boost)\nRol: `{len(guild.roles)}` • Emoji: `{len(guild.emojis)}`",
            inline=True,
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        if guild.banner:
            embed.set_image(url=guild.banner.url)
        embed.set_footer(text=f"Oluşturulma: {guild.created_at.strftime('%d/%m/%Y')}")
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="duyuru", description="Belirtilen kanala şık bir duyuru embed'i gönderir.")
    @commands.has_permissions(manage_messages=True)
    @commands.guild_only()
    @app_commands.describe(title="Duyuru başlığı", message="Duyuru içeriği", channel="Gönderilecek kanal (boşsa bu kanal)")
    async def announce(
        self,
        ctx: commands.Context,
        title: str,
        message: str,
        channel: Optional[discord.TextChannel] = None,
    ):
        target = channel or ctx.channel
        embed = discord.Embed(
            title=f"📢 {title}",
            description=message,
            color=discord.Color.gold(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"Duyuran: {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
        await target.send(embed=embed)
        if target.id != ctx.channel.id:
            await ctx.reply(f"✅ Duyuru {target.mention} kanalına gönderildi!", ephemeral=True)
        else:
            await ctx.reply("✅ Duyuru yayınlandı!", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Welcome(bot))
