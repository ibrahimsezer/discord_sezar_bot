import random
import re
from typing import Dict, Optional, Set

import discord
from discord.ext import commands

EIGHT_BALL_ANSWERS = [
    "Kesinlikle evet! ✅",
    "Büyük ihtimalle evet. 🌟",
    "Görünüşe göre olumlu. 👍",
    "Şu an belirsiz, tekrar sor. 🔮",
    "Buna şimdi cevap veremem. ⏳",
    "Pek iyi görünmüyor... ⚠️",
    "Kesinlikle hayır! ❌",
    "Şüpheli, tekrar düşün. 🤔",
    "Sezar onaylıyor! 🏛️",
]

JOKES = [
    "Geçen gün taksi çevirdim, hâlâ dönüyor.",
    "Adamın biri gülmüş, saksıya koymuşlar.",
    "Yıkanan tona ne denir? Washington!",
    "Sinemada on dakika ara dedi, aradım açmadı.",
    "Bilgisayar neden doktora gitmiş? Virüs kaptığı için!",
    "Python geliştiricisi neden gözlük takar? Çünkü C# göremez!",
    "En hızlı sayı hangisidir? On, çünkü ondan sonra gelirler!",
    "Kelebekler, köstebekler ama ben beklemem.",
]

QUOTES = [
    "\"Veni, vidi, vici.\" (Geldim, gördüm, yendim.) — Julius Caesar",
    "\"Zarlar atıldı.\" (Alea iacta est.) — Julius Caesar",
    "\"Büyük işler, güçle değil azimle başarılır.\" — Samuel Johnson",
    "\"Başlamak için mükemmel olmak zorunda değilsin, ama mükemmel olmak için başlamak zorundasın.\" — Zig Ziglar",
    "\"Hayatta en hakiki mürşit ilimdir, fendir.\" — Mustafa Kemal Atatürk",
    "\"Düşünmeden öğrenmek faydasız, öğrenmeden düşünmek tehlikelidir.\" — Konfüçyüs",
]


class RPSView(discord.ui.View):
    """Interactive Rock-Paper-Scissors button view."""

    def __init__(self, author_id: int):
        super().__init__(timeout=30)
        self.author_id = author_id

    async def _play(self, interaction: discord.Interaction, choice: str):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("❌ Bu oyun sana ait değil!", ephemeral=True)

        bot_choice = random.choice(["tas", "kagit", "makas"])
        names = {"tas": "🪨 Taş", "kagit": "📄 Kağıt", "makas": "✂️ Makas"}

        if choice == bot_choice:
            result = "🤝 **Berabere!**"
            color = discord.Color.gold()
        elif (
            (choice == "tas" and bot_choice == "makas")
            or (choice == "kagit" and bot_choice == "tas")
            or (choice == "makas" and bot_choice == "kagit")
        ):
            result = "🎉 **Kazandın!**"
            color = discord.Color.green()
        else:
            result = "🤖 **Sezar kazandı!**"
            color = discord.Color.red()

        embed = discord.Embed(
            title="🎮 Taş - Kağıt - Makas",
            description=f"Senin seçimin: **{names[choice]}**\nSezar'ın seçimi: **{names[bot_choice]}**\n\n{result}",
            color=color,
        )
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

    @discord.ui.button(label="Taş", emoji="🪨", style=discord.ButtonStyle.primary)
    async def rock(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._play(interaction, "tas")

    @discord.ui.button(label="Kağıt", emoji="📄", style=discord.ButtonStyle.primary)
    async def paper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._play(interaction, "kagit")

    @discord.ui.button(label="Makas", emoji="✂️", style=discord.ButtonStyle.primary)
    async def scissors(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._play(interaction, "makas")


class Fun(commands.Cog):
    """Eğlence komutları, mini oyunlar ve modern kelime türetme oyunu."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # channel_id -> {"last_word": str|None, "used": set[str], "last_user": int|None, "scores": dict[int, int]}
        self.word_games: Dict[int, dict] = {}
        # channel_id -> target_number
        self.guess_games: Dict[int, int] = {}

    @commands.hybrid_command(name="tkm", aliases=["rps"], description="Botla butonlu Taş-Kağıt-Makas oynar.")
    async def rps(self, ctx: commands.Context):
        embed = discord.Embed(
            title="🎮 Taş - Kağıt - Makas",
            description="Aşağıdaki butonlardan birini seç!",
            color=discord.Color.blurple(),
        )
        await ctx.reply(embed=embed, view=RPSView(ctx.author.id))

    @commands.hybrid_command(name="zar", aliases=["dice", "roll"], description="Zar atar (varsayılan 6 yüzlü).")
    async def dice(self, ctx: commands.Context, sides: int = 6):
        if sides < 2 or sides > 1000:
            return await ctx.reply("❌ Zar yüzü 2 ile 1000 arasında olmalıdır.")
        result = random.randint(1, sides)
        await ctx.reply(f"🎲 **{sides}** yüzlü zar atıldı: **{result}**!")

    @commands.hybrid_command(name="yazitura", aliases=["coinflip"], description="Yazı-tura atar.")
    async def coinflip(self, ctx: commands.Context):
        res = random.choice(["Yazı", "Tura"])
        await ctx.reply(f"🪙 Para havaya atıldı ve **{res}** geldi!")

    @commands.hybrid_command(name="8ball", aliases=["sihirlikure"], description="Sihirli 8-Ball küresine soru sorar.")
    async def eight_ball(self, ctx: commands.Context, *, question: str):
        embed = discord.Embed(
            title="🎱 Sihirli Küre",
            description=f"**Soru:** {question}\n**Cevap:** {random.choice(EIGHT_BALL_ANSWERS)}",
            color=discord.Color.purple(),
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="sec", aliases=["choose"], description="Virgülle ayrılmış seçenekler arasından rastgele seçim yapar.")
    async def choose(self, ctx: commands.Context, *, options: str):
        items = [opt.strip() for opt in options.split(",") if opt.strip()]
        if len(items) < 2:
            return await ctx.reply("❌ Virgülle ayrılmış en az 2 seçenek girmelisin. Örnek: `/sec Pizza, Burger, Kebap`")
        await ctx.reply(f"🎯 Seçimim: **{random.choice(items)}**!")

    @commands.hybrid_command(name="espri", aliases=["saka"], description="Rastgele bir soğuk espri yapar.")
    async def joke(self, ctx: commands.Context):
        await ctx.reply(f"😂 {random.choice(JOKES)}")

    @commands.hybrid_command(name="soz", aliases=["quote"], description="Sezar'dan veya ünlü düşünürlerden özlü bir söz paylaşır.")
    async def quote(self, ctx: commands.Context):
        embed = discord.Embed(title="🏛️ Günün Sözü", description=random.choice(QUOTES), color=discord.Color.gold())
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="ship", description="İki üye arasındaki uyum yüzdesini hesaplar.")
    @commands.guild_only()
    async def ship(self, ctx: commands.Context, member1: discord.Member, member2: Optional[discord.Member] = None):
        target2 = member2 or ctx.author
        seed = min(member1.id, target2.id) ^ max(member1.id, target2.id)
        pct = (seed % 101)
        filled = pct // 10
        bar = "❤️" * filled + "🖤" * (10 - filled)
        comment = (
            "🔥 Mükemmel uyum!" if pct >= 80 else "💖 Harika bir ikili!" if pct >= 55 else "🤝 İyi arkadaşlar!" if pct >= 30 else "😅 Belki başka bahara..."
        )
        embed = discord.Embed(
            title="💘 Uyum Ölçer",
            description=f"{member1.mention} + {target2.mention}\n\n{bar} **%{pct}**\n*{comment}*",
            color=discord.Color.magenta(),
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="sayitahmin", description="1 ile 100 arasında sayı tahmin oyunu başlatır.")
    async def start_guess(self, ctx: commands.Context):
        if ctx.channel.id in self.guess_games:
            return await ctx.reply("ℹ️ Bu kanalda zaten aktif bir sayı tahmin oyunu var! Sohbete bir sayı yaz.")
        self.guess_games[ctx.channel.id] = random.randint(1, 100)
        await ctx.reply("🔢 **Sayı Tahmin Oyunu Başladı!** 1 ile 100 arasında bir sayı tuttum. Sohbete tahminini yaz!")

    @commands.hybrid_command(name="kelimeoyunu", description="Bulunulan kanalda Türkçe son harf kelime oyunu başlatır.")
    @commands.guild_only()
    async def start_wordgame(self, ctx: commands.Context):
        if ctx.channel.id in self.word_games:
            return await ctx.reply("⚠️ Bu kanalda kelime oyunu zaten aktif! Bitirmek için `/kelimebitir` kullanabilirsin.")
        self.word_games[ctx.channel.id] = {
            "last_word": None,
            "used": set(),
            "last_user": None,
            "scores": {},
        }
        await ctx.reply(
            "🔤 **Kelime Oyunu Başladı!**\n"
            "• İlk Türkçe kelimeyi yazın (en az 2 harf).\n"
            "• Her yeni kelime bir öncekinin **son harfiyle** başlamalı.\n"
            "• Aynı kelime tekrar kullanılamaz ve üst üste aynı kişi yazamaz.\n"
            "• Bitirmek için `/kelimebitir` yazın."
        )

    @commands.hybrid_command(name="kelimebitir", description="Aktif kelime oyununu bitirir ve skorları gösterir.")
    @commands.guild_only()
    async def end_wordgame(self, ctx: commands.Context):
        game = self.word_games.pop(ctx.channel.id, None)
        if not game:
            return await ctx.reply("❌ Bu kanalda aktif bir kelime oyunu yok.")
        scores = sorted(game["scores"].items(), key=lambda x: x[1], reverse=True)
        if scores:
            lines = [f"`{i}.` <@{uid}> — **{pts}** kelime" for i, (uid, pts) in enumerate(scores[:5], start=1)]
            desc = "\n".join(lines)
        else:
            desc = "Hiç geçerli kelime oynanmadı."
        embed = discord.Embed(title="🏁 Kelime Oyunu Sona Erdi!", description=desc, color=discord.Color.green())
        await ctx.reply(embed=embed)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        # Handle number guessing game
        if message.channel.id in self.guess_games:
            content = message.content.strip()
            if content.isdigit():
                guess = int(content)
                target = self.guess_games[message.channel.id]
                if guess == target:
                    del self.guess_games[message.channel.id]
                    await message.reply(f"🎉 Doğru bildin {message.author.mention}! Tuttuğum sayı **{target}** idi!")
                elif guess < target:
                    await message.add_reaction("⬆️")
                else:
                    await message.add_reaction("⬇️")
                return

        # Handle word chain game
        if message.channel.id in self.word_games:
            text = message.content.strip().lower()
            if " " in text or text.startswith(("!", "/")):
                return
            if not re.match(r"^[a-zçğıöşü]{2,30}$", text):
                return

            game = self.word_games[message.channel.id]
            if game["last_user"] == message.author.id:
                await message.add_reaction("⏳")
                return
            if text in game["used"]:
                await message.add_reaction("❌")
                await message.reply("⚠️ Bu kelime daha önce kullanıldı!", delete_after=5)
                return
            if game["last_word"] and text[0] != game["last_word"][-1]:
                await message.add_reaction("❌")
                await message.reply(
                    f"⚠️ Kelime **`{game['last_word'][-1]}`** harfiyle başlamalı!", delete_after=5
                )
                return

            game["last_word"] = text
            game["used"].add(text)
            game["last_user"] = message.author.id
            game["scores"][message.author.id] = game["scores"].get(message.author.id, 0) + 1
            await message.add_reaction("✅")


async def setup(bot: commands.Bot):
    await bot.add_cog(Fun(bot))
