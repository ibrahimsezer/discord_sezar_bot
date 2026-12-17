import random
import time
from typing import Optional

import discord
from discord.ext import commands

from database import (
    get_guild_leaderboard,
    get_guild_settings,
    get_guild_total_messages,
    get_user_guild_stats,
    record_guild_message,
    update_message_stats,
    xp_needed_for_level,
)


def make_xp_bar(current: int, needed: int, length: int = 14) -> str:
    ratio = max(0.0, min(1.0, current / max(1, needed)))
    filled = int(round(ratio * length))
    return "🟦" * filled + "⬜" * (length - filled)


class Statistics(commands.Cog):
    """Seviye (XP), sıralama ve sunucu/kullanıcı istatistik sistemi."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if message.content.startswith(("!", "/")):
            return

        update_message_stats(message.author.id)
        xp_gain = random.randint(10, 22)
        leveled_up, new_level, _ = record_guild_message(
            message.guild.id, message.author.id, int(time.time()), xp_gain=xp_gain, cooldown_sec=45
        )
        if leveled_up:
            settings = get_guild_settings(message.guild.id)
            if settings.get("level_up_messages", 1):
                try:
                    await message.channel.send(
                        f"🎉 Tebrikler {message.author.mention}! **Seviye {new_level}** oldun! 🚀",
                        delete_after=15,
                    )
                except discord.HTTPException:
                    pass

    @commands.hybrid_command(name="rank", aliases=["seviye", "lvl"], description="Senin veya başka bir üyenin seviye ve XP kartını gösterir.")
    @commands.guild_only()
    async def rank(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        stats = get_user_guild_stats(ctx.guild.id, target.id)
        if not stats:
            return await ctx.reply(f"📊 {target.mention} henüz bu sunucuda hiç XP kazanmamış.")

        level = stats["level"]
        xp = stats["xp"]
        needed = xp_needed_for_level(level)
        bar = make_xp_bar(xp, needed)

        embed = discord.Embed(
            title=f"🏅 {target.display_name} - Seviye Kartı",
            color=discord.Color.blurple(),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="🏆 Sıralama", value=f"**#{stats['rank']}**", inline=True)
        embed.add_field(name="⭐ Seviye", value=f"**{level}**", inline=True)
        embed.add_field(name="💬 Mesajlar", value=f"**{stats['message_count']:,}**", inline=True)
        embed.add_field(
            name=f"📈 XP İlerlemesi ({xp}/{needed})",
            value=f"{bar} `%{int((xp / max(1, needed)) * 100)}`",
            inline=False,
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="siralama", aliases=["leaderboard", "top"], description="Sunucudaki en aktif ilk 10 üyeyi listeler.")
    @commands.guild_only()
    async def leaderboard(self, ctx: commands.Context):
        rows = get_guild_leaderboard(ctx.guild.id, limit=10)
        if not rows:
            return await ctx.reply("📊 Henüz bu sunucuda istatistik kaydı oluşmadı.")

        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, row in enumerate(rows, start=1):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"Kullanıcı ({row['user_id']})"
            prefix = medals[idx - 1] if idx <= 3 else f"`#{idx}`"
            lines.append(
                f"{prefix} **{name}** — Seviye `{row['level']}` • `{row['xp']} XP` • `{row['message_count']:,}` mesaj"
            )

        embed = discord.Embed(
            title=f"🏆 {ctx.guild.name} - Aktiflik Sıralaması",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="stats", aliases=["istatistik"], description="Sunucunun genel mesaj ve üye istatistiklerini gösterir.")
    @commands.guild_only()
    async def server_stats(self, ctx: commands.Context):
        guild = ctx.guild
        total_msgs = get_guild_total_messages(guild.id)
        bots = len([m for m in guild.members if m.bot])
        humans = max(0, (guild.member_count or len(guild.members)) - bots)
        in_voice = sum(len(vc.members) for vc in guild.voice_channels)

        embed = discord.Embed(
            title=f"📊 {guild.name} - Sunucu İstatistikleri",
            color=discord.Color.teal(),
        )
        embed.add_field(name="👥 Üyeler", value=f"İnsan: `{humans:,}`\nBot: `{bots:,}`", inline=True)
        embed.add_field(name="💬 Kayıtlı Mesaj", value=f"`{total_msgs:,}`", inline=True)
        embed.add_field(name="🔊 Seste Olanlar", value=f"`{in_voice}` kişi", inline=True)
        embed.add_field(name="📁 Kanallar", value=f"Metin: `{len(guild.text_channels)}` • Ses: `{len(guild.voice_channels)}`", inline=True)
        embed.add_field(name="🏷️ Roller", value=f"`{len(guild.roles)}`", inline=True)
        embed.add_field(name="📡 Bot Gecikmesi", value=f"`{round(self.bot.latency * 1000)}ms`", inline=True)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="userstats", aliases=["uyedurum"], description="Bir üyenin sunucudaki istatistiklerini gösterir.")
    @commands.guild_only()
    async def user_stats(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        stats = get_user_guild_stats(ctx.guild.id, target.id)
        embed = discord.Embed(
            title=f"📈 Kullanıcı İstatistikleri: {target.display_name}",
            color=target.color if target.color.value else discord.Color.blue(),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="⭐ Seviye", value=f"`{stats['level']}`" if stats else "`1`", inline=True)
        embed.add_field(name="🏆 Sıra", value=f"`#{stats['rank']}`" if stats else "`-`", inline=True)
        embed.add_field(name="💬 Mesaj Sayısı", value=f"`{stats['message_count']:,}`" if stats else "`0`", inline=True)
        if target.joined_at:
            embed.add_field(name="📥 Sunucuya Katılım", value=f"<t:{int(target.joined_at.timestamp())}:R>", inline=True)
        embed.add_field(name="🗓️ Hesap Açılışı", value=f"<t:{int(target.created_at.timestamp())}:R>", inline=True)
        embed.add_field(name="🏷️ En Yüksek Rol", value=target.top_role.mention, inline=True)
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Statistics(bot))
