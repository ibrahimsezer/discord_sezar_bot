import random
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from database import (
    get_economy_account,
    get_economy_leaderboard,
    set_economy_fields,
    update_economy_balance,
)

COIN = "🪙"
CURRENCY_NAME = "Sezar Coin"

WORK_JOBS = [
    ("Yazılım geliştirici olarak bug çözdün", 80, 180),
    ("Sunucuda DJ'lik yaptın", 60, 150),
    ("Roma İmparatorluğu'na kuryelik yaptın", 70, 160),
    ("Discord moderatörlüğü yaptın", 75, 170),
    ("Kahve dükkanında barista olarak çalıştın", 50, 130),
    ("E-spor turnuvasında dereceye girdin", 100, 220),
    ("Grafik tasarım siparişi teslim ettin", 85, 190),
]

SLOT_SYMBOLS = ["🍒", "🍋", "🍉", "🔔", "💎", "7️⃣"]


class Economy(commands.Cog):
    """Sezar Coin sanal ekonomi, günlük ödül, banka ve mini oyunlar."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(name="bakiye", aliases=["bal", "cuzdan"], description="Senin veya başka bir üyenin Sezar Coin bakiyesini gösterir.")
    @commands.guild_only()
    async def balance(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        acc = get_economy_account(ctx.guild.id, target.id)
        total = acc["wallet"] + acc["bank"]

        embed = discord.Embed(
            title=f"{COIN} {target.display_name} - Ekonomi Profili",
            color=discord.Color.gold(),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="👛 Cüzdan", value=f"**{acc['wallet']:,}** {COIN}", inline=True)
        embed.add_field(name="🏦 Banka", value=f"**{acc['bank']:,}** {COIN}", inline=True)
        embed.add_field(name="💰 Toplam", value=f"**{total:,}** {COIN}", inline=True)
        embed.add_field(name="🔥 Günlük Seri", value=f"`{acc['daily_streak']} gün`", inline=True)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="gunluk", aliases=["daily"], description="Günlük Sezar Coin ödülünü alırsın (seri bonusuyla!).")
    @commands.guild_only()
    async def daily(self, ctx: commands.Context):
        now = int(time.time())
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        last_daily = acc["last_daily"] or 0
        elapsed = now - last_daily

        if elapsed < 86400:
            remaining = 86400 - elapsed
            hours, rem = divmod(remaining, 3600)
            minutes = rem // 60
            return await ctx.reply(
                f"⏳ Günlük ödülünü zaten aldın! Tekrar alabilmek için **{hours} saat {minutes} dakika** beklemelisin."
            )

        streak = acc["daily_streak"] + 1 if elapsed < 172800 else 1
        bonus = min(streak * 25, 250)
        reward = 200 + bonus

        set_economy_fields(
            ctx.guild.id,
            ctx.author.id,
            wallet=acc["wallet"] + reward,
            daily_streak=streak,
            last_daily=now,
        )
        await ctx.reply(
            f"🎁 Günlük ödülünü aldın: **+{reward:,} {COIN}**!\n"
            f"🔥 Günlük serin: **{streak} gün** (Seri bonusu: `+{bonus}` {COIN})"
        )

    @commands.hybrid_command(name="calis", aliases=["work"], description="Çalışarak Sezar Coin kazanırsın (30 dk bekleme süresi).")
    @commands.guild_only()
    async def work(self, ctx: commands.Context):
        now = int(time.time())
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        elapsed = now - (acc["last_work"] or 0)
        cooldown = 1800  # 30 minutes

        if elapsed < cooldown:
            rem_min = max(1, (cooldown - elapsed) // 60)
            return await ctx.reply(f"⏳ Biraz dinlen! Tekrar çalışmak için **{rem_min} dakika** beklemelisin.")

        job_text, lo, hi = random.choice(WORK_JOBS)
        earned = random.randint(lo, hi)
        set_economy_fields(
            ctx.guild.id,
            ctx.author.id,
            wallet=acc["wallet"] + earned,
            last_work=now,
        )
        await ctx.reply(f"💼 {job_text} ve **{earned:,} {COIN}** kazandın!")

    @commands.hybrid_command(name="yatir", aliases=["deposit"], description="Cüzdandan bankaya Sezar Coin yatırır.")
    @commands.guild_only()
    async def deposit(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            return await ctx.reply("❌ 0'dan büyük bir miktar girmelisin.")
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        if acc["wallet"] < amount:
            return await ctx.reply(f"❌ Cüzdanında yeterli bakiye yok! Mevcut: **{acc['wallet']:,}** {COIN}")
        new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=-amount, bank_delta=amount)
        await ctx.reply(
            f"🏦 Bankaya **{amount:,} {COIN}** yatırıldı.\n"
            f"👛 Cüzdan: `{new_acc['wallet']:,}` • 🏦 Banka: `{new_acc['bank']:,}`"
        )

    @commands.hybrid_command(name="cek", aliases=["withdraw"], description="Bankadan cüzdana Sezar Coin çeker.")
    @commands.guild_only()
    async def withdraw(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            return await ctx.reply("❌ 0'dan büyük bir miktar girmelisin.")
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        if acc["bank"] < amount:
            return await ctx.reply(f"❌ Bankanda yeterli bakiye yok! Mevcut: **{acc['bank']:,}** {COIN}")
        new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=amount, bank_delta=-amount)
        await ctx.reply(
            f"💵 Bankadan **{amount:,} {COIN}** çekildi.\n"
            f"👛 Cüzdan: `{new_acc['wallet']:,}` • 🏦 Banka: `{new_acc['bank']:,}`"
        )

    @commands.hybrid_command(name="gonder", aliases=["pay", "transfer"], description="Başka bir üyeye Sezar Coin gönderir.")
    @commands.guild_only()
    async def transfer(self, ctx: commands.Context, member: discord.Member, amount: int):
        if member.bot or member.id == ctx.author.id:
            return await ctx.reply("❌ Kendine veya bir bota coin gönderemezsin.")
        if amount <= 0:
            return await ctx.reply("❌ Geçerli bir miktar girmelisin.")
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        if acc["wallet"] < amount:
            return await ctx.reply(f"❌ Cüzdanında yeterli {CURRENCY_NAME} yok.")

        update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=-amount)
        update_economy_balance(ctx.guild.id, member.id, wallet_delta=amount)
        await ctx.reply(f"💸 {ctx.author.mention} → {member.mention} kullanıcısına **{amount:,} {COIN}** gönderdi!")

    @commands.hybrid_command(name="bahis", aliases=["cf"], description="Yazı-tura bahsi oynar.")
    @commands.guild_only()
    @app_commands.choices(
        side=[
            app_commands.Choice(name="Yazı", value="yazi"),
            app_commands.Choice(name="Tura", value="tura"),
        ]
    )
    async def coinflip_bet(self, ctx: commands.Context, side: str, amount: int):
        side = side.lower()
        if side not in {"yazi", "tura"}:
            return await ctx.reply("❌ Seçimin `yazi` veya `tura` olmalıdır.")
        if amount < 10:
            return await ctx.reply("❌ Minimum bahis **10** Sezar Coin'dir.")
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        if acc["wallet"] < amount:
            return await ctx.reply(f"❌ Cüzdanında yeterli bakiye yok (`{acc['wallet']:,}` {COIN}).")

        result = random.choice(["yazi", "tura"])
        result_tr = "Yazı" if result == "yazi" else "Tura"
        if result == side:
            new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=amount)
            await ctx.reply(
                f"🪙 Para döndü ve **{result_tr}** geldi! Kazandın: **+{amount:,} {COIN}** (Cüzdan: `{new_acc['wallet']:,}`)"
            )
        else:
            new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=-amount)
            await ctx.reply(
                f"🪙 Para döndü ve **{result_tr}** geldi... Kaybettin: **-{amount:,} {COIN}** (Cüzdan: `{new_acc['wallet']:,}`)"
            )

    @commands.hybrid_command(name="slot", description="Slot makinesi oynar (3'lü eşleşmede büyük ödül!).")
    @commands.guild_only()
    async def slot(self, ctx: commands.Context, amount: int = 50):
        if amount < 10:
            return await ctx.reply("❌ Minimum bahis **10** Sezar Coin'dir.")
        acc = get_economy_account(ctx.guild.id, ctx.author.id)
        if acc["wallet"] < amount:
            return await ctx.reply(f"❌ Cüzdanında yeterli bakiye yok (`{acc['wallet']:,}` {COIN}).")

        reels = [random.choice(SLOT_SYMBOLS) for _ in range(3)]
        if reels[0] == reels[1] == reels[2]:
            mult = 6 if reels[0] == "7️⃣" else 4
            winnings = amount * mult
            new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=winnings - amount)
            msg = f"🎰 **[ {reels[0]} | {reels[1]} | {reels[2]} ]**\n🎉 JACKPOT! **+{winnings:,} {COIN}** kazandın! (Cüzdan: `{new_acc['wallet']:,}`)"
        elif reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
            winnings = int(amount * 1.5)
            new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=winnings - amount)
            msg = f"🎰 **[ {reels[0]} | {reels[1]} | {reels[2]} ]**\n✨ İkili eşleşme! **+{winnings - amount:,} {COIN}** kâr! (Cüzdan: `{new_acc['wallet']:,}`)"
        else:
            new_acc = update_economy_balance(ctx.guild.id, ctx.author.id, wallet_delta=-amount)
            msg = f"🎰 **[ {reels[0]} | {reels[1]} | {reels[2]} ]**\n😢 Eşleşme olmadı. **-{amount:,} {COIN}** (Cüzdan: `{new_acc['wallet']:,}`)"
        await ctx.reply(msg)

    @commands.hybrid_command(name="zenginler", aliases=["rich"], description="Sunucudaki en zengin 10 kullanıcıyı gösterir.")
    @commands.guild_only()
    async def richest(self, ctx: commands.Context):
        rows = get_economy_leaderboard(ctx.guild.id, limit=10)
        if not rows:
            return await ctx.reply("💰 Henüz bu sunucuda ekonomi kaydı yok.")
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, row in enumerate(rows, start=1):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"Kullanıcı ({row['user_id']})"
            prefix = medals[idx - 1] if idx <= 3 else f"`#{idx}`"
            lines.append(f"{prefix} **{name}** — **{row['total']:,}** {COIN}")
        embed = discord.Embed(
            title=f"💎 {ctx.guild.name} - En Zenginler",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Economy(bot))
