import random
import re

import discord
from discord.ext import commands


class Answer(commands.Cog):
    """Soru-cevap ve doğal sohbet modülü."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.responses = [
            "Kesinlikle katılıyorum!",
            "Bence bu konuyu tekrar değerlendirmelisin.",
            "Belki de öyledir, kim bilir!",
            "Denemeye kesinlikle değer!",
            "Sezar'ın stratejisine göre bu doğru bir hamle.",
            "Şu an için beklemek daha mantıklı olabilir.",
            "Evet, bence harekete geçmelisin!",
            "Pek sanmıyorum ama şansını deneyebilirsin.",
        ]

        self.greetings = {
            r"\b(merhaba|selam|hey|hi|hello|sa|sea|selamün aleyküm|selamun aleykum)\b": [
                "Aleykümselam! Hoş geldin!",
                "Merhaba! Bugün sana nasıl yardımcı olabilirim?",
                "Selamlar! Müzik mi açalım yoksa biraz sohbet mi edelim?",
                "Hoş geldin! Tüm özelliklerim için `/help` yazabilirsin.",
            ],
            r"\b(nasılsın|nasilsin|naber|ne haber)\b": [
                "Harikayım, sunucular tıkır tıkır çalışıyor! Sen nasılsın?",
                "İyiyim, teşekkürler! Senden ne haber?",
                "Her zamanki gibi enerjik ve hizmetindeyim! Sen nasılsın?",
            ],
            r"\b(teşekkür|tesekkur|teşekkürler|sağol|sagol|eyvallah)\b": [
                "Rica ederim, ne demek!",
                "Her zaman yanındayım!",
                "Yardımcı olabildiysem ne mutlu bana!",
            ],
        }

        self.categorized_answers = {
            "time": [
                "Zamanı geldiğinde her şey netleşecek!",
                "Doğru zaman tam da harekete geçtiğin andır.",
                "Biraz sabır, çok yakında göreceğiz!",
            ],
            "decision": [
                "İçgüdülerine güven, ama planlı ol!",
                "Eğer gerçekten istiyorsan hemen başla!",
                "Riskleri tartıp öyle karar vermen en iyisi.",
            ],
            "prediction": [
                "Olasılıklar oldukça olumlu görünüyor!",
                "Büyük ihtimalle evet!",
                "Şu an belirsiz ama senin çabanla mümkün.",
            ],
            "identity": [
                "Ben **Sezar Bot**! YouTube müzik, moderasyon, ekonomi, oyunlar ve araçlarla sunucunun yardımcısıyım.",
                "Adım Sezar Bot! `/help` yazarak yapabildiğim onlarca özelliği görebilirsin.",
            ],
        }

    def _pick_answer(self, text: str) -> str:
        lower = text.lower()
        if any(w in lower for w in ["kimsin", "sen kimsin", "kendini tanıt", "bot musun", "nesin sen"]):
            return random.choice(self.categorized_answers["identity"])
        if any(w in lower for w in ["ne zaman", "zaman", "süre", "saat"]):
            return random.choice(self.categorized_answers["time"])
        if any(w in lower for w in ["yapmalı mıyım", "etmeli miyim", "karar", "seçmeli miyim"]):
            return random.choice(self.categorized_answers["decision"])
        if any(w in lower for w in ["olacak mı", "gerçekleşecek mi", "başarılı olacak mıyım"]):
            return random.choice(self.categorized_answers["prediction"])
        return random.choice(self.responses)

    @commands.hybrid_command(name="sorusor", description="Sezar Bot'a bir soru sorarsın ve cevap alırsın.")
    async def ask_question(self, ctx: commands.Context, *, question: str):
        response = self._pick_answer(question)
        embed = discord.Embed(
            title="💬 Sezar'ın Cevabı",
            description=f"**Soru:** {question}\n**Cevap:** {response}",
            color=discord.Color.purple(),
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="sohbet", description="Sezar Bot ile sohbet edersin.")
    async def chat(self, ctx: commands.Context, *, message: str):
        lower = message.lower()
        if any(w in lower for w in ["kimsin", "sen kimsin", "kendini tanıt", "bot musun"]):
            return await ctx.reply(random.choice(self.categorized_answers["identity"]))
        for pattern, replies in self.greetings.items():
            if re.search(pattern, lower):
                return await ctx.reply(random.choice(replies))
        await ctx.reply(self._pick_answer(message))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not self.bot.user:
            return
        if not self.bot.user.mentioned_in(message) or message.mention_everyone:
            return

        content = (
            message.content.replace(f"<@!{self.bot.user.id}>", "")
            .replace(f"<@{self.bot.user.id}>", "")
            .strip()
        )
        # Skip if it looks like a command invocation via mention prefix
        if not content:
            await message.reply("Merhaba! Komutlarımı görmek için `/help` yazabilirsin.")
            return
        first_word = content.split()[0].lower()
        if self.bot.get_command(first_word):
            return

        lower = content.lower()
        for pattern, replies in self.greetings.items():
            if re.search(pattern, lower):
                await message.reply(random.choice(replies))
                return

        if content.endswith("?"):
            await message.reply(self._pick_answer(content))
        else:
            await message.reply("Merhaba! Bir şey mi sormak istiyorsun? `/help` veya `/sorusor` kullanabilirsin.")


async def setup(bot: commands.Bot):
    await bot.add_cog(Answer(bot))
