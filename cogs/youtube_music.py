import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import logging
import os
import platform
import random
import shutil
import sys
import time
from typing import Deque, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands
import yt_dlp

from database import add_favorite_track, get_favorite_tracks, remove_favorite_track

logger = logging.getLogger("sezar.music")

FFMPEG_BEFORE_OPTIONS = (
    "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -nostdin"
)
FFMPEG_OPTIONS = "-vn"


def find_ffmpeg_executable() -> str:
    """Resolve FFmpeg binary path with imageio-ffmpeg fallback for Wispbyte."""
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path

    in_path = shutil.which("ffmpeg")
    if in_path:
        return in_path

    candidates = (
        [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
        ]
        if platform.system() == "Windows"
        else [
            "/usr/bin/ffmpeg",
            "/usr/local/bin/ffmpeg",
            "/opt/ffmpeg/bin/ffmpeg",
            "/home/container/ffmpeg",
        ]
    )
    for path in candidates:
        if os.path.isfile(path):
            return path

    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            return bundled
    except Exception as exc:
        logger.warning(f"imageio-ffmpeg yüklenemedi: {exc}")

    return "ffmpeg"


def format_duration(seconds: Optional[int], allow_zero: bool = False) -> str:
    if seconds is None or seconds < 0 or (seconds == 0 and not allow_zero):
        return "Canlı / Bilinmiyor"
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def build_progress_bar(elapsed: float, total: int, length: int = 16) -> str:
    if total <= 0:
        return "🔴 Canlı Yayın"
    ratio = max(0.0, min(1.0, elapsed / total))
    pos = int(ratio * (length - 1))
    bar = "▬" * pos + "🔘" + "▬" * (length - 1 - pos)
    return f"`{format_duration(int(elapsed), allow_zero=True)}` {bar} `{format_duration(total)}`"


@dataclass
class Track:
    title: str
    webpage_url: str
    duration: int = 0
    thumbnail: Optional[str] = None
    uploader: Optional[str] = None
    requester_id: int = 0
    requester_name: str = "Bilinmiyor"
    stream_url: Optional[str] = None
    http_headers: Optional[Dict[str, str]] = None


@dataclass
class GuildMusicState:
    queue: Deque[Track] = field(default_factory=deque)
    current: Optional[Track] = None
    volume: float = 0.5
    loop_mode: str = "off"  # "off" | "song" | "queue"
    started_at: float = 0.0
    paused_at: Optional[float] = None
    total_paused: float = 0.0
    text_channel_id: Optional[int] = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    idle_task: Optional[asyncio.Task] = None

    def elapsed_seconds(self) -> float:
        if not self.current or self.started_at <= 0:
            return 0.0
        now = self.paused_at if self.paused_at is not None else time.monotonic()
        return max(0.0, now - self.started_at - self.total_paused)


class MusicControlView(discord.ui.View):
    """Interactive control panel attached to Now Playing embeds."""

    def __init__(self, cog: "YoutubeMusic", guild_id: int):
        super().__init__(timeout=600)
        self.cog = cog
        self.guild_id = guild_id

    async def _check_voice(self, interaction: discord.Interaction) -> Optional[discord.VoiceClient]:
        vc = interaction.guild.voice_client if interaction.guild else None
        if not vc or not vc.is_connected():
            await interaction.response.send_message("❌ Bot şu anda bir ses kanalında değil.", ephemeral=True)
            return None
        if not interaction.user.voice or interaction.user.voice.channel != vc.channel:
            await interaction.response.send_message(
                "❌ Kontrol butonlarını kullanmak için botla aynı ses kanalında olmalısın.",
                ephemeral=True,
            )
            return None
        return vc

    @discord.ui.button(emoji="⏯️", style=discord.ButtonStyle.primary, row=0)
    async def pause_resume_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        if vc.is_playing():
            vc.pause()
            state.paused_at = time.monotonic()
            await interaction.response.send_message("⏸️ Müzik duraklatıldı.", ephemeral=True)
        elif vc.is_paused():
            vc.resume()
            if state.paused_at is not None:
                state.total_paused += time.monotonic() - state.paused_at
                state.paused_at = None
            await interaction.response.send_message("▶️ Müzik devam ediyor.", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Şu anda çalan bir müzik yok.", ephemeral=True)

    @discord.ui.button(emoji="⏭️", style=discord.ButtonStyle.secondary, row=0)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        if vc.is_playing() or vc.is_paused():
            vc.stop()
            await interaction.response.send_message("⏭️ Şarkı atlandı.", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Atlanacak bir şarkı yok.", ephemeral=True)

    @discord.ui.button(emoji="⏹️", style=discord.ButtonStyle.danger, row=0)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        state.queue.clear()
        state.loop_mode = "off"
        state.current = None
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        await interaction.response.send_message("⏹️ Müzik durduruldu ve sıra temizlendi.", ephemeral=True)

    @discord.ui.button(emoji="🔁", style=discord.ButtonStyle.secondary, row=0)
    async def loop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        order = ["off", "song", "queue"]
        next_mode = order[(order.index(state.loop_mode) + 1) % len(order)]
        state.loop_mode = next_mode
        labels = {"off": "Kapalı", "song": "Tek Şarkı 🔂", "queue": "Tüm Sıra 🔁"}
        await interaction.response.send_message(f"🔁 Tekrar modu: **{labels[next_mode]}**", ephemeral=True)

    @discord.ui.button(emoji="🔀", style=discord.ButtonStyle.secondary, row=0)
    async def shuffle_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        if len(state.queue) < 2:
            await interaction.response.send_message("⚠️ Karıştırmak için sırada en az 2 şarkı olmalı.", ephemeral=True)
            return
        items = list(state.queue)
        random.shuffle(items)
        state.queue = deque(items)
        await interaction.response.send_message("🔀 Çalma sırası karıştırıldı!", ephemeral=True)

    @discord.ui.button(emoji="🔉", style=discord.ButtonStyle.secondary, row=1)
    async def vol_down_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        state.volume = max(0.05, round(state.volume - 0.1, 2))
        if vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = state.volume
        await interaction.response.send_message(f"🔉 Ses seviyesi: **%{int(state.volume * 100)}**", ephemeral=True)

    @discord.ui.button(emoji="🔊", style=discord.ButtonStyle.secondary, row=1)
    async def vol_up_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._check_voice(interaction)
        if not vc:
            return
        state = self.cog.get_state(self.guild_id)
        state.volume = min(1.5, round(state.volume + 0.1, 2))
        if vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = state.volume
        await interaction.response.send_message(f"🔊 Ses seviyesi: **%{int(state.volume * 100)}**", ephemeral=True)

    @discord.ui.button(emoji="📋", style=discord.ButtonStyle.secondary, row=1)
    async def queue_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = self.cog.get_state(self.guild_id)
        embed = self.cog.build_queue_embed(state)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(emoji="❤️", style=discord.ButtonStyle.success, row=1)
    async def favorite_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = self.cog.get_state(self.guild_id)
        if not state.current:
            await interaction.response.send_message("❌ Şu anda çalan bir şarkı yok.", ephemeral=True)
            return
        added = add_favorite_track(
            interaction.user.id,
            state.current.title,
            state.current.webpage_url,
            state.current.duration,
        )
        if added:
            await interaction.response.send_message(
                f"❤️ **{state.current.title}** favorilerine eklendi!", ephemeral=True
            )
        else:
            await interaction.response.send_message("ℹ️ Bu şarkı zaten favorilerinde kayıtlı.", ephemeral=True)


class SearchSelectView(discord.ui.View):
    """Dropdown menu for selecting a YouTube search result."""

    def __init__(self, cog: "YoutubeMusic", ctx: commands.Context, tracks: List[Track]):
        super().__init__(timeout=45)
        self.cog = cog
        self.ctx = ctx
        self.tracks = tracks

        options = []
        for idx, track in enumerate(tracks[:5]):
            label = track.title[:95]
            desc = f"{track.uploader or 'YouTube'} • {format_duration(track.duration)}"[:95]
            options.append(discord.SelectOption(label=label, description=desc, value=str(idx)))

        select = discord.ui.Select(placeholder="Çalmak istediğin şarkıyı seç...", options=options)
        select.callback = self.on_select
        self.add_item(select)

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("❌ Bu arama menüsü sana ait değil.", ephemeral=True)
            return
        idx = int(interaction.data["values"][0])
        chosen = self.tracks[idx]
        await interaction.response.edit_message(
            content=f"✅ Seçildi: **{chosen.title}** — sıraya ekleniyor...", view=None
        )
        await self.cog.enqueue_and_play(self.ctx, [chosen], announce_single=True)
        self.stop()


class YoutubeMusic(commands.Cog):
    """Gelişmiş YouTube müzik çalma, çalma listesi ve interaktif kontrol sistemi."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.ffmpeg_path = find_ffmpeg_executable()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sezar_ytdlp")
        self.states: Dict[int, GuildMusicState] = {}
        logger.info(f"YoutubeMusic cog hazır | FFmpeg: {self.ffmpeg_path}")

    def cog_unload(self) -> None:
        self.executor.shutdown(wait=False)
        for state in self.states.values():
            if state.idle_task and not state.idle_task.done():
                state.idle_task.cancel()

    def get_state(self, guild_id: int) -> GuildMusicState:
        if guild_id not in self.states:
            self.states[guild_id] = GuildMusicState()
        return self.states[guild_id]

    def _base_ydl_opts(self, extract_flat: bool = False) -> dict:
        opts = {
            "format": (
                "bestaudio[protocol^=http][protocol!=m3u8_native][protocol!=http_dash_segments]/"
                "bestaudio[acodec!=none]/bestaudio/best"
            ),
            "quiet": True,
            "no_warnings": True,
            "default_search": "ytsearch",
            "source_address": "0.0.0.0",
            "geo_bypass": True,
            "nocheckcertificate": True,
            "ignoreerrors": True,
            "skip_download": True,
            "extract_flat": "in_playlist" if extract_flat else False,
        }
        cookies_path = os.getenv("YOUTUBE_COOKIES_PATH", "cookies.txt")
        if cookies_path and os.path.isfile(cookies_path):
            opts["cookiefile"] = cookies_path
        return opts

    async def _extract_tracks(
        self, query: str, requester: discord.abc.User, search_limit: int = 1
    ) -> List[Track]:
        """Extract single track, search results, or playlist entries asynchronously."""
        is_url = query.startswith(("http://", "https://"))
        target = query if is_url else f"ytsearch{search_limit}:{query}"
        is_playlist_url = is_url and ("list=" in query or "/playlist" in query)

        def _run():
            opts = self._base_ydl_opts(extract_flat=is_playlist_url)
            if not is_playlist_url:
                opts["noplaylist"] = True
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(target, download=False)

        loop = asyncio.get_running_loop()
        info = await loop.run_in_executor(self.executor, _run)
        if not info:
            return []

        entries = info.get("entries") if isinstance(info, dict) and "entries" in info else [info]
        tracks: List[Track] = []
        for entry in entries:
            if not entry:
                continue
            webpage_url = entry.get("webpage_url") or entry.get("url")
            if webpage_url and not webpage_url.startswith("http"):
                webpage_url = f"https://www.youtube.com/watch?v={webpage_url}"
            if not webpage_url:
                continue

            # Only store direct stream_url if we did a full (non-flat) extraction
            stream_url = None if is_playlist_url else entry.get("url")
            if stream_url and stream_url == webpage_url:
                stream_url = None

            tracks.append(
                Track(
                    title=entry.get("title") or "Bilinmeyen Şarkı",
                    webpage_url=webpage_url,
                    duration=int(entry.get("duration") or 0),
                    thumbnail=entry.get("thumbnail"),
                    uploader=entry.get("uploader") or entry.get("channel"),
                    requester_id=requester.id,
                    requester_name=requester.display_name,
                    stream_url=stream_url,
                    http_headers=entry.get("http_headers") if not is_playlist_url else None,
                )
            )
            if len(tracks) >= 50:  # Cap playlist size to protect Wispbyte memory
                break
        return tracks

    async def _resolve_stream_url(self, track: Track) -> Optional[str]:
        """Resolve a fresh direct audio stream URL right before playback."""
        def _run():
            opts = self._base_ydl_opts(extract_flat=False)
            opts["noplaylist"] = True
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(track.webpage_url, download=False)
                if not info:
                    return None
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]
                return info

        loop = asyncio.get_running_loop()
        info = await loop.run_in_executor(self.executor, _run)
        if not info:
            return None
        track.title = info.get("title") or track.title
        track.duration = int(info.get("duration") or track.duration or 0)
        track.thumbnail = info.get("thumbnail") or track.thumbnail
        track.uploader = info.get("uploader") or info.get("channel") or track.uploader
        track.http_headers = info.get("http_headers") or track.http_headers
        logger.info(
            f"Stream çözümlendi: {track.title} | ext={info.get('ext')} "
            f"acodec={info.get('acodec')} abr={info.get('abr')} protocol={info.get('protocol')}"
        )
        return info.get("url")

    async def _ensure_voice(self, ctx: commands.Context) -> Optional[discord.VoiceClient]:
        if not ctx.guild:
            await ctx.reply("❌ Müzik komutları sadece sunucularda kullanılabilir.")
            return None
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.reply("❌ Önce bir ses kanalına katılmalısın!")
            return None

        target_channel = ctx.author.voice.channel
        vc = ctx.voice_client
        try:
            if vc is None:
                vc = await target_channel.connect(timeout=15.0, reconnect=True)
            elif vc.channel != target_channel:
                await vc.move_to(target_channel)
            return vc
        except asyncio.TimeoutError:
            await ctx.reply("⚠️ Ses kanalına bağlanırken zaman aşımı oluştu. Lütfen tekrar dene.")
            return None
        except Exception as exc:
            logger.error(f"Ses kanalına bağlanma hatası: {exc}")
            await ctx.reply(f"❌ Ses kanalına bağlanılamadı: `{exc}`")
            return None

    def _schedule_idle_disconnect(self, guild: discord.Guild) -> None:
        state = self.get_state(guild.id)
        if state.idle_task and not state.idle_task.done():
            state.idle_task.cancel()

        async def _idle_watcher():
            try:
                await asyncio.sleep(300)  # 5 minutes idle timeout
                vc = guild.voice_client
                if vc and not vc.is_playing() and not vc.is_paused() and not state.queue:
                    await vc.disconnect(force=True)
                    state.current = None
                    if state.text_channel_id:
                        ch = guild.get_channel(state.text_channel_id)
                        if ch and isinstance(ch, discord.TextChannel):
                            try:
                                await ch.send("💤 5 dakikadır müzik çalınmadığı için ses kanalından ayrıldım.")
                            except discord.HTTPException:
                                pass
            except asyncio.CancelledError:
                pass

        state.idle_task = self.bot.loop.create_task(_idle_watcher())

    async def _play_next(self, guild: discord.Guild) -> None:
        state = self.get_state(guild.id)
        async with state.lock:
            vc = guild.voice_client
            if not vc or not vc.is_connected():
                state.current = None
                return

            if state.idle_task and not state.idle_task.done():
                state.idle_task.cancel()

            next_track: Optional[Track] = None
            if state.loop_mode == "song" and state.current is not None:
                next_track = state.current
                next_track.stream_url = None  # Refresh stream URL on loop
            else:
                if state.loop_mode == "queue" and state.current is not None:
                    old = state.current
                    old.stream_url = None
                    state.queue.append(old)
                if state.queue:
                    next_track = state.queue.popleft()

            if next_track is None:
                state.current = None
                self._schedule_idle_disconnect(guild)
                return

            stream_url = next_track.stream_url or await self._resolve_stream_url(next_track)
            if not stream_url:
                logger.warning(f"Ses kaynağı çözümlenemedi, atlanıyor: {next_track.title}")
                if state.text_channel_id:
                    ch = guild.get_channel(state.text_channel_id)
                    if ch:
                        try:
                            await ch.send(f"⚠️ **{next_track.title}** çalınamadı, sıradaki şarkıya geçiliyor.")
                        except discord.HTTPException:
                            pass
                self.bot.loop.create_task(self._play_next(guild))
                return

            try:
                before_opts = FFMPEG_BEFORE_OPTIONS
                if next_track.http_headers:
                    ua = next_track.http_headers.get("User-Agent")
                    if ua:
                        safe_ua = ua.replace('"', "")
                        before_opts = f'{before_opts} -user_agent "{safe_ua}"'

                audio_source = discord.FFmpegPCMAudio(
                    stream_url,
                    executable=self.ffmpeg_path,
                    before_options=before_opts,
                    options="-vn -loglevel warning",
                    stderr=sys.stderr,
                )
                volume_source = discord.PCMVolumeTransformer(audio_source, volume=state.volume)
            except Exception as exc:
                logger.error(f"FFmpeg kaynak hatası: {exc}")
                if state.text_channel_id:
                    ch = guild.get_channel(state.text_channel_id)
                    if ch:
                        try:
                            await ch.send(f"❌ FFmpeg oynatma hatası: `{exc}`")
                        except discord.HTTPException:
                            pass
                state.current = None
                return

            state.current = next_track
            state.started_at = time.monotonic()
            state.paused_at = None
            state.total_paused = 0.0

            def _after(error: Optional[Exception]):
                if error:
                    logger.error(f"Oynatma sonrası hata ({guild.id}): {error}")
                self.bot.loop.call_soon_threadsafe(
                    self.bot.loop.create_task, self._play_next(guild)
                )

            vc.play(volume_source, after=_after)
            logger.info(f"[{guild.name}] Çalınıyor: {next_track.title}")

            if state.text_channel_id:
                ch = guild.get_channel(state.text_channel_id)
                if ch and isinstance(ch, discord.TextChannel):
                    embed = self.build_now_playing_embed(state)
                    view = MusicControlView(self, guild.id)
                    try:
                        await ch.send(embed=embed, view=view)
                    except discord.HTTPException:
                        pass

    def build_now_playing_embed(self, state: GuildMusicState) -> discord.Embed:
        track = state.current
        if not track:
            return discord.Embed(
                title="🎵 Şu Anda Çalan Yok",
                description="Müzik başlatmak için `/play <şarkı adı veya URL>` yazabilirsin.",
                color=discord.Color.greyple(),
            )

        loop_labels = {"off": "Kapalı", "song": "Tek Şarkı 🔂", "queue": "Sıra 🔁"}
        embed = discord.Embed(
            title="🎵 Şimdi Çalınıyor",
            description=f"**[{track.title}]({track.webpage_url})**\n\n"
            f"{build_progress_bar(state.elapsed_seconds(), track.duration)}",
            color=discord.Color.from_rgb(29, 185, 84),
        )
        embed.add_field(name="👤 İsteyen", value=track.requester_name, inline=True)
        embed.add_field(name="⏱️ Süre", value=format_duration(track.duration), inline=True)
        embed.add_field(name="🔊 Ses", value=f"%{int(state.volume * 100)}", inline=True)
        embed.add_field(name="🔁 Tekrar", value=loop_labels.get(state.loop_mode, "Kapalı"), inline=True)
        embed.add_field(name="📋 Sırada", value=f"{len(state.queue)} şarkı", inline=True)
        if track.uploader:
            embed.add_field(name="📺 Kanal", value=track.uploader[:40], inline=True)
        if track.thumbnail:
            embed.set_thumbnail(url=track.thumbnail)
        embed.set_footer(text="Aşağıdaki butonlarla müziği anında kontrol edebilirsin.")
        return embed

    def build_queue_embed(self, state: GuildMusicState) -> discord.Embed:
        embed = discord.Embed(title="📋 Müzik Çalma Sırası", color=discord.Color.blurple())
        if state.current:
            embed.add_field(
                name="▶️ Şu Anda Çalan",
                value=f"**[{state.current.title}]({state.current.webpage_url})** (`{format_duration(state.current.duration)}`)",
                inline=False,
            )
        if not state.queue:
            embed.add_field(name="Sıradaki Şarkılar", value="Sırada başka şarkı yok.", inline=False)
        else:
            lines = []
            total_dur = 0
            for idx, track in enumerate(list(state.queue)[:15], start=1):
                total_dur += track.duration
                lines.append(f"`{idx}.` **[{track.title[:55]}]({track.webpage_url})** — `{format_duration(track.duration)}`")
            if len(state.queue) > 15:
                lines.append(f"*...ve {len(state.queue) - 15} şarkı daha*")
            embed.add_field(name=f"Sıradakiler ({len(state.queue)})", value="\n".join(lines), inline=False)
            embed.set_footer(text=f"Toplam sıra süresi (ilk 15): {format_duration(total_dur)}")
        return embed

    async def enqueue_and_play(
        self, ctx: commands.Context, tracks: List[Track], announce_single: bool = True
    ) -> None:
        vc = await self._ensure_voice(ctx)
        if not vc:
            return
        state = self.get_state(ctx.guild.id)
        state.text_channel_id = ctx.channel.id

        for track in tracks:
            state.queue.append(track)

        if not vc.is_playing() and not vc.is_paused():
            if len(tracks) > 1:
                await ctx.send(f"📃 **{len(tracks)} şarkı** çalma listesine eklendi ve oynatma başlatılıyor!")
            await self._play_next(ctx.guild)
        else:
            if len(tracks) == 1 and announce_single:
                t = tracks[0]
                embed = discord.Embed(
                    title="➕ Sıraya Eklendi",
                    description=f"**[{t.title}]({t.webpage_url})**",
                    color=discord.Color.blue(),
                )
                embed.add_field(name="Sıra Konumu", value=f"#{len(state.queue)}", inline=True)
                embed.add_field(name="Süre", value=format_duration(t.duration), inline=True)
                if t.thumbnail:
                    embed.set_thumbnail(url=t.thumbnail)
                await ctx.send(embed=embed)
            elif len(tracks) > 1:
                await ctx.send(f"📃 **{len(tracks)} şarkı** sıraya eklendi! (Toplam sıra: {len(state.queue)})")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        """Auto-leave voice channel if bot is left alone."""
        if member.bot:
            return
        vc = member.guild.voice_client
        if vc and vc.channel and before.channel == vc.channel:
            non_bots = [m for m in vc.channel.members if not m.bot]
            if not non_bots:
                state = self.get_state(member.guild.id)
                state.queue.clear()
                state.current = None
                await vc.disconnect(force=True)
                logger.info(f"[{member.guild.name}] Kanalda kimse kalmadığı için ayrıldı.")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="sestest", description="YouTube olmadan 4 saniyelik test sesi çalar ve ses bağlantısını teşhis eder.")
    async def voice_test(self, ctx: commands.Context):
        await ctx.defer()
        vc = await self._ensure_voice(ctx)
        if not vc:
            return

        if vc.is_playing() or vc.is_paused():
            vc.stop()

        try:
            import nacl  # noqa: F401
            nacl_ok = "✅ Yüklü"
        except ImportError:
            nacl_ok = "❌ Eksik"

        try:
            import davey  # noqa: F401
            dave_ok = "✅ Yüklü"
        except ImportError:
            dave_ok = "⚠️ Yok (DAVE E2EE)"

        opus_ok = "✅ Yüklü" if discord.opus.is_loaded() else "⚠️ Otomatik yüklenecek"

        try:
            test_source = discord.FFmpegPCMAudio(
                "sine=frequency=440:duration=4",
                executable=self.ffmpeg_path,
                before_options="-f lavfi",
                options="-vn -loglevel warning",
                stderr=sys.stderr,
            )
            test_source = discord.PCMVolumeTransformer(test_source, volume=0.5)
            vc.play(test_source)
            play_status = "✅ 4 saniyelik 440Hz bip sesi gönderiliyor!"
        except Exception as exc:
            logger.error(f"Ses testi FFmpeg hatası: {exc}")
            play_status = f"❌ FFmpeg hatası: `{exc}`"

        embed = discord.Embed(
            title="🔊 Ses Bağlantısı Teşhis Paneli",
            description=play_status,
            color=discord.Color.teal(),
        )
        embed.add_field(name="🛠️ FFmpeg", value=f"`{self.ffmpeg_path}`", inline=True)
        embed.add_field(name="🔐 PyNaCl", value=nacl_ok, inline=True)
        embed.add_field(name="🛡️ Davey (DAVE)", value=dave_ok, inline=True)
        embed.add_field(name="🎵 Opus", value=opus_ok, inline=True)
        embed.add_field(name="📡 Ses Gecikmesi", value=f"`{round(vc.latency * 1000)}ms`" if vc.latency else "`-`", inline=True)
        embed.add_field(name="🌐 Endpoint", value=f"`{vc.endpoint}`", inline=True)
        embed.set_footer(text="Bip sesini duyuyorsan Discord ses bağlantısı sağlamdır; duymuyorsan Wispbyte UDP kısıtlaması olabilir.")
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="join", aliases=["katil"], description="Botu bulunduğun ses kanalına davet eder.")
    async def join(self, ctx: commands.Context):
        vc = await self._ensure_voice(ctx)
        if vc:
            await ctx.reply(f"🔊 **{vc.channel.name}** ses kanalına bağlandım!")

    @commands.hybrid_command(name="leave", aliases=["ayril", "dc"], description="Botu ses kanalından çıkarır.")
    async def leave(self, ctx: commands.Context):
        if not ctx.voice_client:
            return await ctx.reply("❌ Şu anda herhangi bir ses kanalında değilim.")
        state = self.get_state(ctx.guild.id)
        state.queue.clear()
        state.current = None
        state.loop_mode = "off"
        await ctx.voice_client.disconnect(force=True)
        await ctx.reply("👋 Ses kanalından ayrıldım.")

    @commands.hybrid_command(
        name="play",
        aliases=["p", "cal"],
        description="YouTube'dan şarkı, arama veya çalma listesi çalar.",
    )
    @app_commands.describe(query="Şarkı adı, YouTube video linki veya çalma listesi linki")
    async def play(self, ctx: commands.Context, *, query: str):
        await ctx.defer()
        vc = await self._ensure_voice(ctx)
        if not vc:
            return

        try:
            tracks = await self._extract_tracks(query, ctx.author, search_limit=1)
        except Exception as exc:
            logger.error(f"YouTube arama/çekme hatası: {exc}")
            return await ctx.reply("❌ YouTube verisi alınırken bir hata oluştu. Lütfen tekrar dene.")

        if not tracks:
            return await ctx.reply("❌ Aradığın şarkı veya liste bulunamadı.")

        await ctx.reply(f"🔍 Bulundu: **{tracks[0].title}**" if len(tracks) == 1 else f"📃 **{len(tracks)}** şarkılık liste bulundu!")
        await self.enqueue_and_play(ctx, tracks, announce_single=True)

    @commands.hybrid_command(
        name="search",
        aliases=["ara"],
        description="YouTube'da arama yapar ve ilk 5 sonuçtan seçmeni sağlar.",
    )
    @app_commands.describe(query="Aranacak şarkı adı")
    async def search(self, ctx: commands.Context, *, query: str):
        await ctx.defer()
        try:
            tracks = await self._extract_tracks(query, ctx.author, search_limit=5)
        except Exception as exc:
            logger.error(f"YouTube search hatası: {exc}")
            return await ctx.reply("❌ Arama yapılırken hata oluştu.")

        if not tracks:
            return await ctx.reply("❌ Sonuç bulunamadı.")

        lines = [
            f"`{i}.` **{t.title[:70]}** (`{format_duration(t.duration)}`)"
            for i, t in enumerate(tracks[:5], start=1)
        ]
        embed = discord.Embed(
            title=f"🔎 YouTube Arama Sonuçları: {query}",
            description="\n".join(lines),
            color=discord.Color.red(),
        )
        view = SearchSelectView(self, ctx, tracks)
        await ctx.reply(embed=embed, view=view)

    @commands.hybrid_command(name="pause", aliases=["duraklat"], description="Çalan müziği duraklatır.")
    async def pause(self, ctx: commands.Context):
        vc = ctx.voice_client
        if vc and vc.is_playing():
            vc.pause()
            self.get_state(ctx.guild.id).paused_at = time.monotonic()
            await ctx.reply("⏸️ Müzik duraklatıldı.")
        else:
            await ctx.reply("❌ Şu anda çalan bir müzik yok.")

    @commands.hybrid_command(name="resume", aliases=["devam"], description="Duraklatılan müziği devam ettirir.")
    async def resume(self, ctx: commands.Context):
        vc = ctx.voice_client
        if vc and vc.is_paused():
            vc.resume()
            state = self.get_state(ctx.guild.id)
            if state.paused_at is not None:
                state.total_paused += time.monotonic() - state.paused_at
                state.paused_at = None
            await ctx.reply("▶️ Müzik devam ediyor.")
        else:
            await ctx.reply("❌ Devam ettirilecek duraklatılmış bir müzik yok.")

    @commands.hybrid_command(name="stop", aliases=["durdur"], description="Müziği durdurur ve çalma sırasını temizler.")
    async def stop(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc:
            return await ctx.reply("❌ Bot ses kanalında değil.")
        state = self.get_state(ctx.guild.id)
        state.queue.clear()
        state.current = None
        state.loop_mode = "off"
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        await ctx.reply("⏹️ Müzik durduruldu ve çalma sırası temizlendi.")

    @commands.hybrid_command(name="skip", aliases=["s", "gec"], description="Çalan şarkıyı atlar.")
    async def skip(self, ctx: commands.Context):
        vc = ctx.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
            await ctx.reply("⏭️ Şarkı atlandı.")
        else:
            await ctx.reply("❌ Atlanacak bir şarkı yok.")

    @commands.hybrid_command(name="queue", aliases=["q", "sira"], description="Müzik çalma sırasını gösterir.")
    async def queue(self, ctx: commands.Context):
        state = self.get_state(ctx.guild.id)
        await ctx.reply(embed=self.build_queue_embed(state))

    @commands.hybrid_command(name="nowplaying", aliases=["np", "suan"], description="Şu anda çalan şarkıyı ve kontrol panelini gösterir.")
    async def nowplaying(self, ctx: commands.Context):
        state = self.get_state(ctx.guild.id)
        embed = self.build_now_playing_embed(state)
        view = MusicControlView(self, ctx.guild.id) if state.current else None
        await ctx.reply(embed=embed, view=view)

    @commands.hybrid_command(name="volume", aliases=["vol", "ses"], description="Ses seviyesini ayarlar (0-150).")
    @app_commands.describe(level="0 ile 150 arasında ses seviyesi yüzdesi")
    async def volume(self, ctx: commands.Context, level: int):
        if not 0 <= level <= 150:
            return await ctx.reply("❌ Ses seviyesi **0** ile **150** arasında olmalıdır.")
        state = self.get_state(ctx.guild.id)
        state.volume = level / 100.0
        vc = ctx.voice_client
        if vc and vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = state.volume
        await ctx.reply(f"🔊 Ses seviyesi **%{level}** olarak ayarlandı.")

    @commands.hybrid_command(name="loop", aliases=["tekrar"], description="Tekrar modunu değiştirir (off, song, queue).")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="Kapalı", value="off"),
            app_commands.Choice(name="Tek Şarkı", value="song"),
            app_commands.Choice(name="Tüm Sıra", value="queue"),
        ]
    )
    async def loop(self, ctx: commands.Context, mode: str):
        mode = mode.lower()
        if mode not in {"off", "song", "queue"}:
            return await ctx.reply("❌ Geçerli modlar: `off`, `song`, `queue`")
        state = self.get_state(ctx.guild.id)
        state.loop_mode = mode
        labels = {"off": "Kapalı", "song": "Tek Şarkı 🔂", "queue": "Tüm Sıra 🔁"}
        await ctx.reply(f"🔁 Tekrar modu: **{labels[mode]}**")

    @commands.hybrid_command(name="shuffle", aliases=["karistir"], description="Çalma sırasını rastgele karıştırır.")
    async def shuffle(self, ctx: commands.Context):
        state = self.get_state(ctx.guild.id)
        if len(state.queue) < 2:
            return await ctx.reply("⚠️ Karıştırmak için sırada en az 2 şarkı olmalı.")
        items = list(state.queue)
        random.shuffle(items)
        state.queue = deque(items)
        await ctx.reply("🔀 Çalma sırası karıştırıldı!")

    @commands.hybrid_command(name="remove", aliases=["kaldir"], description="Sıradan belirli bir numaradaki şarkıyı kaldırır.")
    @app_commands.describe(index="Sıradaki şarkı numarası (1'den başlar)")
    async def remove(self, ctx: commands.Context, index: int):
        state = self.get_state(ctx.guild.id)
        if index < 1 or index > len(state.queue):
            return await ctx.reply(f"❌ Geçerli bir sıra numarası gir (1-{len(state.queue)}).")
        items = list(state.queue)
        removed = items.pop(index - 1)
        state.queue = deque(items)
        await ctx.reply(f"🗑️ **{removed.title}** sıradan kaldırıldı.")

    @commands.hybrid_command(name="clearqueue", aliases=["siratemizle"], description="Çalma sırasındaki tüm bekleyen şarkıları temizler.")
    async def clearqueue(self, ctx: commands.Context):
        state = self.get_state(ctx.guild.id)
        count = len(state.queue)
        state.queue.clear()
        await ctx.reply(f"🧹 Sıradaki **{count}** şarkı temizlendi.")

    @commands.hybrid_command(name="skipto", description="Sıradaki belirli bir şarkıya direkt atlar.")
    @app_commands.describe(index="Atlanacak şarkının sıra numarası")
    async def skipto(self, ctx: commands.Context, index: int):
        state = self.get_state(ctx.guild.id)
        if index < 1 or index > len(state.queue):
            return await ctx.reply(f"❌ Geçerli bir sıra numarası gir (1-{len(state.queue)}).")
        for _ in range(index - 1):
            state.queue.popleft()
        if ctx.voice_client and (ctx.voice_client.is_playing() or ctx.voice_client.is_paused()):
            ctx.voice_client.stop()
        await ctx.reply(f"⏭️ **{index}.** sıradaki şarkıya geçiliyor!")

    @commands.hybrid_command(name="favori", description="Şu anda çalan şarkıyı favorilerine ekler.")
    async def favorite(self, ctx: commands.Context):
        state = self.get_state(ctx.guild.id)
        if not state.current:
            return await ctx.reply("❌ Şu anda çalan bir şarkı yok.")
        added = add_favorite_track(
            ctx.author.id, state.current.title, state.current.webpage_url, state.current.duration
        )
        if added:
            await ctx.reply(f"❤️ **{state.current.title}** favorilerine eklendi!")
        else:
            await ctx.reply("ℹ️ Bu şarkı zaten favorilerinde kayıtlı.")

    @commands.hybrid_command(name="favoriler", description="Kayıtlı favori şarkılarını listeler veya çalar.")
    @app_commands.describe(action="listele, cal veya sil", fav_id="Silmek istediğin favori ID'si")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Listele", value="listele"),
            app_commands.Choice(name="Hepsini Çal", value="cal"),
            app_commands.Choice(name="ID ile Sil", value="sil"),
        ]
    )
    async def favorites(self, ctx: commands.Context, action: str = "listele", fav_id: Optional[int] = None):
        favs = get_favorite_tracks(ctx.author.id)
        if action == "sil":
            if not fav_id:
                return await ctx.reply("❌ Silmek için bir favori ID belirtmelisin.")
            if remove_favorite_track(ctx.author.id, fav_id):
                return await ctx.reply(f"🗑️ #{fav_id} numaralı favori şarkı silindi.")
            return await ctx.reply("❌ Bu ID'ye sahip bir favori bulunamadı.")

        if not favs:
            return await ctx.reply("💔 Henüz hiç favori şarkın yok. Müzik çalarken `/favori` kullanabilirsin!")

        if action == "cal":
            await ctx.defer()
            tracks = [
                Track(
                    title=f["title"],
                    webpage_url=f["url"],
                    duration=f["duration"],
                    requester_id=ctx.author.id,
                    requester_name=ctx.author.display_name,
                )
                for f in favs
            ]
            await ctx.reply(f"❤️ **{len(tracks)}** favori şarkın sıraya ekleniyor!")
            await self.enqueue_and_play(ctx, tracks, announce_single=False)
            return

        lines = [
            f"`ID:{f['id']}` • **[{f['title'][:55]}]({f['url']})** (`{format_duration(f['duration'])}`)"
            for f in favs[:15]
        ]
        embed = discord.Embed(
            title=f"❤️ {ctx.author.display_name} - Favori Şarkılar",
            description="\n".join(lines),
            color=discord.Color.red(),
        )
        embed.set_footer(text="Tümünü çalmak için: /favoriler cal")
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(YoutubeMusic(bot))
