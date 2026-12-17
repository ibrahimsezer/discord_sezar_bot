import ast
from datetime import datetime, timezone
import operator
import os
import re
import secrets
import string
import time
from typing import Dict, List, Optional, Set
from urllib.parse import quote

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from database import add_reminder, get_due_reminders, mark_reminder_completed

# Safe AST math operators
SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_eval_math(expression: str) -> float:
    """Safely evaluate basic arithmetic expressions without eval()."""
    node = ast.parse(expression, mode="eval").body

    def _eval(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in SAFE_OPS:
            left = _eval(n.left)
            right = _eval(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Üs değeri çok büyük (maks 100).")
            return SAFE_OPS[type(n.op)](left, right)
        if isinstance(n, ast.UnaryOp) and type(n.op) in SAFE_OPS:
            return SAFE_OPS[type(n.op)](_eval(n.operand))
        raise ValueError("Sadece temel matematiksel işlemler desteklenir.")

    return _eval(node)


def parse_duration_seconds(text: str) -> Optional[int]:
    """Parse duration strings like 30s, 15m, 2h, 1d into seconds."""
    match = re.fullmatch(r"(\d+)\s*([smhdgSMHDG])", text.strip())
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2).lower()
    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400, "g": 86400}
    return val * multipliers[unit]


class PollView(discord.ui.View):
    """Interactive poll with live percentage bars."""

    def __init__(self, question: str, options: List[str], author: discord.abc.User):
        super().__init__(timeout=3600)
        self.question = question
        self.options = options
        self.author = author
        self.votes: Dict[int, Set[int]] = {i: set() for i in range(len(options))}

        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]
        for idx, opt in enumerate(options):
            btn = discord.ui.Button(label=opt[:60], emoji=emojis[idx], style=discord.ButtonStyle.primary)
            btn.callback = self._make_callback(idx)
            self.add_item(btn)

    def _make_callback(self, idx: int):
        async def _cb(interaction: discord.Interaction):
            uid = interaction.user.id
            for s in self.votes.values():
                s.discard(uid)
            self.votes[idx].add(uid)
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

        return _cb

    def build_embed(self) -> discord.Embed:
        total = sum(len(v) for v in self.votes.values())
        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]
        lines = []
        for idx, opt in enumerate(self.options):
            count = len(self.votes[idx])
            pct = int((count / total) * 100) if total else 0
            bar = "🟦" * (pct // 10) + "⬜" * (10 - (pct // 10))
            lines.append(f"{emojis[idx]} **{opt}**\n{bar} `{count} oy (%{pct})`")

        embed = discord.Embed(
            title=f"📊 Anket: {self.question}",
            description="\n\n".join(lines),
            color=discord.Color.blurple(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"Toplam oy: {total} • Oluşturan: {self.author.display_name}")
        return embed


class Utilities(commands.Cog):
    """Anket, hatırlatıcı, hava durumu, döviz, hesap makinesi, şifre, QR ve Steam araçları."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None
        self.steam_api_key = os.getenv("STEAM_API_KEY")

    async def cog_load(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        if not self.check_reminders.is_running():
            self.check_reminders.start()

    async def cog_unload(self) -> None:
        if self.check_reminders.is_running():
            self.check_reminders.cancel()
        if self.session and not self.session.closed:
            await self.session.close()

    @tasks.loop(seconds=15)
    async def check_reminders(self) -> None:
        if not self.bot.is_ready():
            return
        due = get_due_reminders(int(time.time()))
        for rem in due:
            mark_reminder_completed(rem["id"])
            channel = self.bot.get_channel(rem["channel_id"])
            if channel and isinstance(channel, discord.abc.Messageable):
                try:
                    await channel.send(f"⏰ <@{rem['user_id']}> **Hatırlatma:** {rem['message']}")
                except discord.HTTPException:
                    pass

    @check_reminders.before_loop
    async def before_check_reminders(self) -> None:
        await self.bot.wait_until_ready()

    @commands.hybrid_command(name="ping", description="Botun Discord API gecikmesini ölçer.")
    async def ping(self, ctx: commands.Context):
        ms = round(self.bot.latency * 1000)
        status = "🟢 Mükemmel" if ms < 100 else "🟡 İyi" if ms < 250 else "🔴 Yüksek"
        await ctx.reply(f"🏓 Pong! Gecikme: **{ms}ms** ({status})")

    @commands.hybrid_command(name="anket", aliases=["poll"], description="Butonlu canlı anket oluşturur (2-4 seçenek).")
    @app_commands.describe(
        question="Anket sorusu",
        option1="1. Seçenek",
        option2="2. Seçenek",
        option3="3. Seçenek (isteğe bağlı)",
        option4="4. Seçenek (isteğe bağlı)",
    )
    async def poll(
        self,
        ctx: commands.Context,
        question: str,
        option1: str,
        option2: str,
        option3: Optional[str] = None,
        option4: Optional[str] = None,
    ):
        options = [o for o in [option1, option2, option3, option4] if o]
        view = PollView(question, options, ctx.author)
        await ctx.reply(embed=view.build_embed(), view=view)

    @commands.hybrid_command(name="hatirlat", aliases=["remind"], description="Belirtilen süre sonra seni etiketleyip hatırlatma yapar (ör: 10m, 2h, 1d).")
    @app_commands.describe(duration="Süre (ör: 30s, 10m, 2h, 1d)", message="Hatırlatılacak not")
    async def remind(self, ctx: commands.Context, duration: str, *, message: str):
        secs = parse_duration_seconds(duration)
        if not secs or secs < 10 or secs > 30 * 86400:
            return await ctx.reply("❌ Geçerli bir süre gir (10s - 30d arası). Örnek: `/hatirlat 15m Yemeği kapat`")
        remind_at = int(time.time()) + secs
        add_reminder(
            ctx.author.id,
            ctx.channel.id,
            ctx.guild.id if ctx.guild else 0,
            message[:300],
            remind_at,
        )
        await ctx.reply(f"⏰ Tamamdır! <t:{remind_at}:R> seni etiketleyip hatırlatacağım: `{message[:120]}`")

    @commands.hybrid_command(name="avatar", aliases=["pp"], description="Kullanıcının yüksek çözünürlüklü profil fotoğrafını gösterir.")
    async def avatar(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        url = target.display_avatar.with_size(1024).url
        embed = discord.Embed(title=f"🖼️ {target.display_name} - Avatar", color=discord.Color.blue())
        embed.set_image(url=url)
        embed.add_field(name="Bağlantı", value=f"[Tam Boyut İndir]({url})")
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="kullanicibilgi", aliases=["userinfo", "whois"], description="Bir üye hakkında detaylı Discord bilgilerini gösterir.")
    @commands.guild_only()
    async def user_info(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        roles = [r.mention for r in target.roles[1:][:10]]
        embed = discord.Embed(
            title=f"👤 {target.display_name}",
            color=target.color if target.color.value else discord.Color.blurple(),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="🆔 ID", value=f"`{target.id}`", inline=True)
        embed.add_field(name="🤖 Bot mu?", value="Evet" if target.bot else "Hayır", inline=True)
        embed.add_field(name="🗓️ Hesap Oluşturma", value=f"<t:{int(target.created_at.timestamp())}:D>", inline=True)
        if target.joined_at:
            embed.add_field(name="📥 Sunucuya Katılma", value=f"<t:{int(target.joined_at.timestamp())}:D>", inline=True)
        embed.add_field(name=f"🏷️ Roller ({len(target.roles) - 1})", value=" ".join(roles) if roles else "Yok", inline=False)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="hava", aliases=["weather"], description="Belirtilen şehrin anlık hava durumunu gösterir.")
    @app_commands.describe(city="Şehir adı (ör: Istanbul, Ankara, Izmir)")
    async def weather(self, ctx: commands.Context, *, city: str):
        await ctx.defer()
        url = f"https://wttr.in/{quote(city)}?format=j1&lang=tr"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    return await ctx.reply("❌ Hava durumu verisi alınamadı.")
                data = await resp.json()
            current = data["current_condition"][0]
            temp = current.get("temp_C", "?")
            feels = current.get("FeelsLikeC", "?")
            humidity = current.get("humidity", "?")
            wind = current.get("windspeedKmph", "?")
            desc_list = current.get("lang_tr") or current.get("weatherDesc") or [{"value": "Bilinmiyor"}]
            desc = desc_list[0].get("value", "Bilinmiyor")

            embed = discord.Embed(
                title=f"🌤️ {city.title()} - Hava Durumu",
                description=f"**{desc}**",
                color=discord.Color.from_rgb(52, 152, 219),
            )
            embed.add_field(name="🌡️ Sıcaklık", value=f"**{temp}°C** (Hissedilen: {feels}°C)", inline=True)
            embed.add_field(name="💧 Nem", value=f"%{humidity}", inline=True)
            embed.add_field(name="💨 Rüzgar", value=f"{wind} km/s", inline=True)
            await ctx.reply(embed=embed)
        except Exception:
            await ctx.reply("⚠️ Hava durumu servisine şu an ulaşılamıyor. Lütfen tekrar dene.")

    @commands.hybrid_command(name="doviz", aliases=["kur"], description="Güncel döviz kurlarını (USD, EUR, GBP -> TRY) gösterir.")
    async def exchange_rates(self, ctx: commands.Context):
        await ctx.defer()
        try:
            async with self.session.get("https://open.er-api.com/v6/latest/TRY") as resp:
                if resp.status != 200:
                    return await ctx.reply("❌ Döviz verisi alınamadı.")
                data = await resp.json()
            rates = data.get("rates", {})

            def to_try(code: str) -> str:
                val = rates.get(code)
                return f"**{1 / val:.2f} ₺**" if val else "N/A"

            embed = discord.Embed(
                title="💱 Güncel Döviz Kurları (TRY)",
                color=discord.Color.green(),
                timestamp=datetime.now(timezone.utc),
            )
            embed.add_field(name="🇺🇸 USD / TRY", value=to_try("USD"), inline=True)
            embed.add_field(name="🇪🇺 EUR / TRY", value=to_try("EUR"), inline=True)
            embed.add_field(name="🇬🇧 GBP / TRY", value=to_try("GBP"), inline=True)
            embed.add_field(name="🇨🇭 CHF / TRY", value=to_try("CHF"), inline=True)
            embed.add_field(name="🇯🇵 100 JPY / TRY", value=f"**{100 / rates['JPY']:.2f} ₺**" if rates.get("JPY") else "N/A", inline=True)
            embed.set_footer(text="Kaynak: open.er-api.com")
            await ctx.reply(embed=embed)
        except Exception:
            await ctx.reply("⚠️ Döviz servisine şu an ulaşılamıyor.")

    @commands.hybrid_command(name="hesapla", aliases=["calc"], description="Güvenli matematiksel işlem hesaplar (ör: (12+8)*3).")
    async def calculate(self, ctx: commands.Context, *, expression: str):
        if len(expression) > 80:
            return await ctx.reply("❌ İfade çok uzun (maks 80 karakter).")
        try:
            result = safe_eval_math(expression.replace(",", "."))
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            await ctx.reply(f"🧮 `{expression}` = **{result}**")
        except ZeroDivisionError:
            await ctx.reply("❌ Sıfıra bölme hatası!")
        except Exception as exc:
            await ctx.reply(f"❌ Geçersiz matematik ifadesi: `{exc}`")

    @commands.hybrid_command(name="sifre", aliases=["password"], description="Güçlü ve rastgele bir şifre üretir (sadece sana görünür).")
    async def generate_password(self, ctx: commands.Context, length: int = 16):
        if length < 8 or length > 64:
            return await ctx.reply("❌ Şifre uzunluğu 8 ile 64 arasında olmalıdır.", ephemeral=True)
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        await ctx.reply(f"🔐 Oluşturulan güçlü şifren (`{length}` karakter):\n||`{pwd}`||", ephemeral=True)

    @commands.hybrid_command(name="qr", description="Verilen metin veya link için QR kod üretir.")
    async def qr_code(self, ctx: commands.Context, *, text: str):
        qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=250x250&data={quote(text)}"
        embed = discord.Embed(title="📱 QR Kod Oluşturuldu", description=f"`{text[:100]}`", color=discord.Color.dark_theme())
        embed.set_image(url=qr_url)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="steamprofil", description="Steam kullanıcı adı ile profil bilgilerini getirir.")
    async def steam_profile(self, ctx: commands.Context, username: str):
        if not self.steam_api_key:
            return await ctx.reply("⚠️ `STEAM_API_KEY` ayarlanmadığı için Steam profil sorgusu şu an devre dışı.")
        await ctx.defer()
        vanity_url = f"https://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/?key={self.steam_api_key}&vanityurl={quote(username)}"
        try:
            async with self.session.get(vanity_url) as resp:
                data = await resp.json()
            steamid = data.get("response", {}).get("steamid")
            if not steamid:
                return await ctx.reply("❌ Geçersiz Steam kullanıcı adı.")

            summary_url = f"https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/?key={self.steam_api_key}&steamids={steamid}"
            async with self.session.get(summary_url) as resp:
                players = (await resp.json()).get("response", {}).get("players", [])
            if not players:
                return await ctx.reply("❌ Steam profil verisi bulunamadı.")

            player = players[0]
            states = {0: "Çevrimdışı", 1: "Çevrimiçi", 2: "Meşgul", 3: "Dışarıda", 4: "Uyuyor"}
            embed = discord.Embed(
                title=f"🎮 {player.get('personaname', 'Bilinmiyor')}",
                url=player.get("profileurl", ""),
                color=discord.Color.dark_blue(),
            )
            if player.get("avatarfull"):
                embed.set_thumbnail(url=player["avatarfull"])
            embed.add_field(name="Durum", value=states.get(player.get("personastate", 0), "Bilinmiyor"), inline=True)
            embed.add_field(name="Gerçek İsim", value=player.get("realname", "Gizli"), inline=True)
            embed.add_field(name="Ülke", value=player.get("loccountrycode", "Bilinmiyor"), inline=True)
            await ctx.reply(embed=embed)
        except Exception:
            await ctx.reply("⚠️ Steam API bağlantı hatası.")


async def setup(bot: commands.Bot):
    await bot.add_cog(Utilities(bot))
