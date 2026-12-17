from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from database import (
    add_moderation_action,
    clear_moderation_actions,
    get_guild_settings,
    get_moderation_actions,
    update_guild_setting,
)


class Moderation(commands.Cog):
    """Kapsamlı moderasyon, kanal yönetimi ve sunucu ayarları."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _send_mod_log(
        self,
        guild: discord.Guild,
        title: str,
        description: str,
        moderator: discord.abc.User,
        color: discord.Color = discord.Color.orange(),
    ) -> None:
        settings = get_guild_settings(guild.id)
        log_channel_id = settings.get("log_channel_id")
        if not log_channel_id:
            return
        channel = guild.get_channel(log_channel_id)
        if not channel or not isinstance(channel, discord.TextChannel):
            return
        embed = discord.Embed(
            title=f"🛡️ {title}",
            description=description,
            color=color,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"Moderatör: {moderator} ({moderator.id})")
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    @commands.hybrid_command(name="ban", description="Belirtilen üyeyi sunucudan yasaklar.")
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def ban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Sebep belirtilmedi"):
        if member == ctx.author:
            return await ctx.reply("❌ Kendini yasaklayamazsın.")
        if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            return await ctx.reply("❌ Senden yüksek veya eşit role sahip birini yasaklayamazsın.")

        await member.ban(reason=f"{ctx.author}: {reason}")
        add_moderation_action(member.id, "ban", reason, guild_id=ctx.guild.id, moderator_id=ctx.author.id)
        await self._send_mod_log(
            ctx.guild,
            "Üye Yasaklandı",
            f"**Üye:** {member.mention} (`{member.id}`)\n**Sebep:** {reason}",
            ctx.author,
            discord.Color.red(),
        )
        await ctx.reply(f"🔨 **{member}** sunucudan yasaklandı. Sebep: `{reason}`")

    @commands.hybrid_command(name="unban", description="Kullanıcı ID ile yasağı kaldırır.")
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def unban(self, ctx: commands.Context, user_id: str, *, reason: str = "Yasak kaldırıldı"):
        try:
            uid = int(user_id)
            user = await self.bot.fetch_user(uid)
            await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
            add_moderation_action(uid, "unban", reason, guild_id=ctx.guild.id, moderator_id=ctx.author.id)
            await self._send_mod_log(
                ctx.guild,
                "Yasak Kaldırıldı",
                f"**Kullanıcı:** {user} (`{uid}`)\n**Sebep:** {reason}",
                ctx.author,
                discord.Color.green(),
            )
            await ctx.reply(f"✅ **{user}** kullanıcısının yasağı kaldırıldı.")
        except ValueError:
            await ctx.reply("❌ Geçerli bir sayısal kullanıcı ID'si girmelisin.")
        except discord.NotFound:
            await ctx.reply("❌ Bu kullanıcı sunucuda yasaklı değil.")

    @commands.hybrid_command(name="kick", description="Belirtilen üyeyi sunucudan atar.")
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @commands.guild_only()
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Sebep belirtilmedi"):
        if member == ctx.author:
            return await ctx.reply("❌ Kendini atamazsın.")
        if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            return await ctx.reply("❌ Senden yüksek veya eşit role sahip birini atamazsın.")

        await member.kick(reason=f"{ctx.author}: {reason}")
        add_moderation_action(member.id, "kick", reason, guild_id=ctx.guild.id, moderator_id=ctx.author.id)
        await self._send_mod_log(
            ctx.guild,
            "Üye Atıldı",
            f"**Üye:** {member.mention} (`{member.id}`)\n**Sebep:** {reason}",
            ctx.author,
            discord.Color.orange(),
        )
        await ctx.reply(f"👢 **{member}** sunucudan atıldı. Sebep: `{reason}`")

    @commands.hybrid_command(name="timeout", aliases=["sustur", "mute"], description="Üyeyi belirtilen dakika boyunca susturur.")
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    @app_commands.describe(member="Susturulacak üye", minutes="Susturma süresi (dakika, maks 40320)", reason="Sebep")
    async def timeout(
        self, ctx: commands.Context, member: discord.Member, minutes: int = 10, *, reason: str = "Sebep belirtilmedi"
    ):
        if minutes < 1 or minutes > 40320:
            return await ctx.reply("❌ Süre **1 dakika** ile **28 gün (40320 dk)** arasında olmalıdır.")
        until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
        await member.timeout(until, reason=f"{ctx.author}: {reason}")
        add_moderation_action(
            member.id, "timeout", f"{minutes} dk - {reason}", guild_id=ctx.guild.id, moderator_id=ctx.author.id
        )
        await self._send_mod_log(
            ctx.guild,
            "Üye Susturuldu",
            f"**Üye:** {member.mention}\n**Süre:** {minutes} dakika\n**Sebep:** {reason}",
            ctx.author,
        )
        await ctx.reply(f"🔇 **{member.mention}** `{minutes} dakika` susturuldu. Sebep: `{reason}`")

    @commands.hybrid_command(name="untimeout", aliases=["susturmaac", "unmute"], description="Üyenin susturmasını kaldırır.")
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    async def untimeout(self, ctx: commands.Context, member: discord.Member):
        await member.timeout(None, reason=f"Susturma kaldırıldı: {ctx.author}")
        await ctx.reply(f"🔊 **{member.mention}** kullanıcısının susturması kaldırıldı.")

    @commands.hybrid_command(name="warn", aliases=["uyar"], description="Bir üyeyi uyarır ve veritabanına kaydeder.")
    @commands.has_permissions(manage_messages=True)
    @commands.guild_only()
    async def warn_user(self, ctx: commands.Context, member: discord.Member, *, reason: str):
        add_moderation_action(member.id, "warn", reason, guild_id=ctx.guild.id, moderator_id=ctx.author.id)
        warns = get_moderation_actions(member.id, guild_id=ctx.guild.id, action_type="warn")
        await self._send_mod_log(
            ctx.guild,
            "Üye Uyarıldı",
            f"**Üye:** {member.mention}\n**Sebep:** {reason}\n**Toplam Uyarı:** {len(warns)}",
            ctx.author,
            discord.Color.gold(),
        )
        await ctx.reply(f"⚠️ {member.mention} uyarıldı! Sebep: `{reason}` (Toplam uyarı: **{len(warns)}**)")

    @commands.hybrid_command(name="warnings", aliases=["uyarilar"], description="Bir üyenin uyarı ve ceza geçmişini gösterir.")
    @commands.guild_only()
    async def list_warnings(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        actions = get_moderation_actions(target.id, guild_id=ctx.guild.id)
        if not actions:
            return await ctx.reply(f"✅ {target.mention} kullanıcısının hiç moderasyon kaydı yok.")

        embed = discord.Embed(
            title=f"📋 Moderasyon Geçmişi: {target.display_name}",
            color=discord.Color.gold(),
        )
        lines = []
        for idx, act in enumerate(actions[:12], start=1):
            lines.append(f"`{idx}.` **{act['action_type'].upper()}** — {act['reason']} *(Tarih: {act['timestamp']})*")
        embed.description = "\n".join(lines)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="clearwarnings", aliases=["uyaritemizle"], description="Bir üyenin tüm uyarılarını siler.")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def clear_warnings(self, ctx: commands.Context, member: discord.Member):
        deleted = clear_moderation_actions(member.id, ctx.guild.id, action_type="warn")
        await ctx.reply(f"🧹 {member.mention} kullanıcısının **{deleted}** uyarısı temizlendi.")

    @commands.hybrid_command(name="clear", aliases=["sil", "purge"], description="Belirtilen sayıda mesajı kanaldan siler.")
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    @commands.guild_only()
    @app_commands.describe(amount="Silinecek mesaj sayısı (1-100)", member="Sadece belirli bir üyenin mesajlarını sil (isteğe bağlı)")
    async def clear(self, ctx: commands.Context, amount: int, member: Optional[discord.Member] = None):
        if amount < 1 or amount > 100:
            return await ctx.reply("❌ 1 ile 100 arasında bir sayı belirtmelisin.", ephemeral=True)
        await ctx.defer(ephemeral=True)
        check = (lambda m: m.author.id == member.id) if member else None
        deleted = await ctx.channel.purge(limit=amount, check=check)
        await ctx.reply(f"🧹 **{len(deleted)}** mesaj başarıyla silindi.", ephemeral=True)

    @commands.hybrid_command(name="slowmode", aliases=["yavasmod"], description="Kanalın yavaş mod süresini ayarlar (0 kapatır).")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def slowmode(self, ctx: commands.Context, seconds: int):
        if seconds < 0 or seconds > 21600:
            return await ctx.reply("❌ Süre 0 ile 21600 saniye arasında olmalıdır.")
        await ctx.channel.edit(slowmode_delay=seconds)
        if seconds == 0:
            await ctx.reply("⚡ Yavaş mod kapatıldı.")
        else:
            await ctx.reply(f"🐢 Yavaş mod **{seconds} saniye** olarak ayarlandı.")

    @commands.hybrid_command(name="lock", aliases=["kilitle"], description="Bulunulan metin kanalını @everyone için kilitler.")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def lock(self, ctx: commands.Context):
        overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
        await ctx.reply("🔒 Kanal mesaj gönderimine kilitlendi.")

    @commands.hybrid_command(name="unlock", aliases=["kilitac"], description="Kilitli metin kanalının kilidini açar.")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def unlock(self, ctx: commands.Context):
        overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
        await ctx.reply("🔓 Kanalın kilidi açıldı.")

    @commands.hybrid_command(name="nick", aliases=["takmaad"], description="Bir üyenin sunucudaki takma adını değiştirir.")
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    @commands.guild_only()
    async def nick(self, ctx: commands.Context, member: discord.Member, *, new_nick: Optional[str] = None):
        await member.edit(nick=new_nick)
        if new_nick:
            await ctx.reply(f"✏️ {member.mention} kullanıcısının takma adı **{new_nick}** olarak güncellendi.")
        else:
            await ctx.reply(f"✏️ {member.mention} kullanıcısının takma adı sıfırlandı.")

    @commands.hybrid_command(name="rol", description="Bir üyeye rol ekler veya çıkarır.")
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Ekle", value="ekle"),
            app_commands.Choice(name="Çıkar", value="cikar"),
        ]
    )
    async def manage_role(self, ctx: commands.Context, action: str, member: discord.Member, role: discord.Role):
        if role >= ctx.guild.me.top_role:
            return await ctx.reply("❌ Bu rol botun rolünden yüksek veya eşit olduğu için yönetilemiyor.")
        if action == "ekle":
            await member.add_roles(role, reason=f"Rol eklendi: {ctx.author}")
            await ctx.reply(f"✅ {member.mention} kullanıcısına {role.mention} rolü verildi.")
        else:
            await member.remove_roles(role, reason=f"Rol çıkarıldı: {ctx.author}")
            await ctx.reply(f"✅ {member.mention} kullanıcısından {role.mention} rolü alındı.")

    @commands.hybrid_command(name="ayarlar", description="Sunucu bot ayarlarını görüntüler veya günceller.")
    @commands.has_permissions(manage_guild=True)
    @commands.guild_only()
    @app_commands.describe(
        welcome_channel="Hoş geldin mesajlarının gönderileceği metin kanalı",
        log_channel="Moderasyon log kanalı",
        afk_channel="AFK kullanıcıların taşınacağı ses kanalı",
        auto_role="Yeni katılan üyelere verilecek otomatik rol",
    )
    async def server_settings(
        self,
        ctx: commands.Context,
        welcome_channel: Optional[discord.TextChannel] = None,
        log_channel: Optional[discord.TextChannel] = None,
        afk_channel: Optional[discord.VoiceChannel] = None,
        auto_role: Optional[discord.Role] = None,
    ):
        updated = []
        if welcome_channel:
            update_guild_setting(ctx.guild.id, "welcome_channel_id", welcome_channel.id)
            updated.append(f"Hoş Geldin Kanalı: {welcome_channel.mention}")
        if log_channel:
            update_guild_setting(ctx.guild.id, "log_channel_id", log_channel.id)
            updated.append(f"Log Kanalı: {log_channel.mention}")
        if afk_channel:
            update_guild_setting(ctx.guild.id, "afk_channel_id", afk_channel.id)
            updated.append(f"AFK Ses Kanalı: **{afk_channel.name}**")
        if auto_role:
            update_guild_setting(ctx.guild.id, "auto_role_id", auto_role.id)
            updated.append(f"Otomatik Rol: {auto_role.mention}")

        settings = get_guild_settings(ctx.guild.id)
        embed = discord.Embed(
            title=f"⚙️ {ctx.guild.name} - Sezar Bot Ayarları",
            description=("✅ **Güncellendi:**\n" + "\n".join(updated)) if updated else "Mevcut sunucu yapılandırması:",
            color=discord.Color.blurple(),
        )
        w_ch = ctx.guild.get_channel(settings["welcome_channel_id"]) if settings["welcome_channel_id"] else None
        l_ch = ctx.guild.get_channel(settings["log_channel_id"]) if settings["log_channel_id"] else None
        a_ch = ctx.guild.get_channel(settings["afk_channel_id"]) if settings["afk_channel_id"] else None
        role = ctx.guild.get_role(settings["auto_role_id"]) if settings["auto_role_id"] else None

        embed.add_field(name="👋 Hoş Geldin Kanalı", value=w_ch.mention if w_ch else "Otomatik", inline=True)
        embed.add_field(name="🛡️ Mod Log Kanalı", value=l_ch.mention if l_ch else "Ayarlanmadı", inline=True)
        embed.add_field(name="💤 AFK Ses Kanalı", value=a_ch.name if a_ch else "Otomatik (otopark/afk)", inline=True)
        embed.add_field(name="🏷️ Otomatik Rol", value=role.mention if role else "Ayarlanmadı", inline=True)
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
