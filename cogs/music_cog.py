import asyncio
import base64
import logging
import os
import random
import re
import shlex
import shutil
import sys
import tempfile
import time
import urllib.parse
from typing import Any, Optional

import aiohttp
import discord
from discord.ext import commands
import yt_dlp

from data.database import db_manager

try:
    from ytmusicapi import YTMusic
except ImportError:
    YTMusic = None

logger = logging.getLogger("AyakaMusic")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


_YT_VIDEO_ID_RE = re.compile(
    r"(?:(?:music\.)?youtube\.com/(?:watch\?.*?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
_NOTE_ONLY_RE = re.compile(r"^[♪♫🎵🎶\s]+$")
_LRC_TAG_RE = re.compile(r"^\[\d{2,}:\d{2}(?:\.\d{1,3})?\]\s*")


def _extract_youtube_video_id(url: str) -> str:
    m = _YT_VIDEO_ID_RE.search(url or "")
    return m.group(1) if m else ""


def _write_temp_cookies_bytes(raw_bytes: bytes) -> str:
    target = os.path.join(tempfile.gettempdir(), "ayaka_yt_cookies.txt")
    with open(target, "wb") as f:
        f.write(raw_bytes)
    if os.name != "nt":
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    return target


def _resolve_youtube_cookies_file() -> str:
    """Sao chép cookies YouTube vào file tạm có quyền ghi (tránh lỗi read-only /etc/secrets trên Render)."""
    cookies_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if cookies_file and os.path.exists(cookies_file):
        try:
            with open(cookies_file, "rb") as src:
                raw = src.read()
            if raw.strip():
                return _write_temp_cookies_bytes(raw)
        except Exception as err:
            logger.warning(f"Không thể đọc YOUTUBE_COOKIES_FILE: {err}")

    cookies_b64 = os.getenv("YOUTUBE_COOKIES_B64", "").strip()
    if cookies_b64:
        try:
            compact = re.sub(r"\s+", "", cookies_b64)
            decoded = base64.b64decode(compact, validate=True)
            if decoded.strip():
                return _write_temp_cookies_bytes(decoded)
        except Exception as err:
            logger.warning(f"YOUTUBE_COOKIES_B64 không hợp lệ: {err}")
            return ""

    cookies_text = os.getenv("YOUTUBE_COOKIES_CONTENT", "")
    if cookies_text and cookies_text.strip():
        if "\n" not in cookies_text and "\\n" in cookies_text:
            cookies_text = cookies_text.replace("\\r\\n", "\n").replace("\\n", "\n")
        try:
            return _write_temp_cookies_bytes(cookies_text.encode("utf-8"))
        except Exception as err:
            logger.warning(f"Không thể ghi YOUTUBE_COOKIES_CONTENT: {err}")

    return ""


def format_lrc_timestamp(ms: int) -> str:
    total_cs = max(0, int(round(max(0, ms) / 10.0)))
    minutes, rem_cs = divmod(total_cs, 6000)
    seconds, centi = divmod(rem_cs, 100)
    return f"[{minutes:02d}:{seconds:02d}.{centi:02d}]"


def ytmusic_lyrics_to_lrc(lyrics_payload: Optional[dict]) -> str:
    """Chuyển kết quả ytmusicapi.get_lyrics(timestamps=True) sang chuẩn LRC [MM:SS.xx]."""
    if not isinstance(lyrics_payload, dict) or not lyrics_payload.get("hasTimestamps"):
        return ""
    raw_lines = lyrics_payload.get("lyrics") or []
    if not raw_lines:
        return ""

    out: list[str] = []
    text_lines = 0
    for entry in raw_lines:
        if isinstance(entry, dict):
            start_raw = entry.get("start_time")
            text_raw = entry.get("text")
        else:
            start_raw = getattr(entry, "start_time", None)
            text_raw = getattr(entry, "text", None)

        if start_raw is None:
            continue
        try:
            start_ms = int(start_raw)
        except (TypeError, ValueError):
            continue
        if start_ms < 0:
            continue

        text = str(text_raw or "").strip()
        ts = format_lrc_timestamp(start_ms)
        if not text or _NOTE_ONLY_RE.match(text):
            if start_ms == 0:
                continue
            out.append(ts)
            continue

        out.append(f"{ts} {text}")
        text_lines += 1

    return "\n".join(out) if text_lines >= 3 else ""


def empty_now_playing_state(queue_len: int = 0) -> dict[str, Any]:
    """Trả payload chuẩn khi chưa có bài hát nào đang phát (dùng chung MusicCog & AIRI Bridge)."""
    return {
        "active": False,
        "is_playing": False,
        "is_paused": False,
        "title": "",
        "clean_title": "",
        "artist": "",
        "album": "",
        "duration_ms": 0,
        "position_ms": 0,
        "art_url": "",
        "webpage_url": "",
        "source": "",
        "audio_mode": "",
        "queue_len": queue_len,
        "video_id": "",
        "synced_lrc": "",
        "lyrics_source": "",
    }


def strip_lrc_timestamps(lrc_text: str) -> str:
    """Bỏ thẻ [MM:SS.xx] để hiển thị lời thường gọn gàng trên Discord."""
    lines: list[str] = []
    for raw in (lrc_text or "").splitlines():
        cleaned = _LRC_TAG_RE.sub("", raw).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def build_ytdl_options(default_search: str) -> dict:
    """Tạo cấu hình yt-dlp tối ưu cho luồng âm thanh ổn định."""
    opts = {
        'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
        'restrictfilenames': True,
        'noplaylist': True,
        'nocheckcertificate': True,
        'ignoreerrors': False,
        'logtostderr': False,
        'quiet': True,
        'no_warnings': True,
        'default_search': default_search,
        'source_address': '0.0.0.0',
        'socket_timeout': 8,
    }
    if default_search == 'ytsearch':
        opts['format'] = (
            'bestaudio[ext=webm]/bestaudio[ext=m4a]/'
            'bestaudio[protocol^=http][protocol!=m3u8_native]/bestaudio/best'
        )
        cookies_path = _resolve_youtube_cookies_file()
        if cookies_path:
            opts['cookiefile'] = cookies_path
            opts['extractor_args'] = {'youtube': {'player_client': ['web', 'tv']}}
        else:
            # Ưu tiên client tv/web thay vì android để giảm yêu cầu PO token & lỗi 403
            opts['extractor_args'] = {'youtube': {'player_client': ['tv', 'web']}}
    else:
        opts['format'] = (
            'bestaudio[protocol=http]/'
            'bestaudio[protocol^=http][protocol!=m3u8_native]/bestaudio/best'
        )
    return opts


def format_duration(seconds):
    if not seconds:
        return "00:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


_TRACK_NOISE_RE = re.compile(
    r"\s*[\(\[]\s*(?:"
    r"official\s*(?:music\s*)?(?:video|mv|audio|visualizer|lyric\s*video)"
    r"|mv|m/v|lyrics?|audio|vietsub|engsub|hd|4k|full\s*ver\.?"
    r"|live(?:\s+at\s+[^)\]]+)?|feat\.?[^)\]]*"
    r"|[^)\]]*\b(?:remix|lofi|lo-fi|slowed|speed\s*up|sped\s*up|nightcore|cover|karaoke|mashup|instrumental|beat|tiktok|version|ver\.?)\b[^)\]]*"
    r"|prod\.?\s+[^)\]]+"
    r")\s*[\)\]]",
    flags=re.IGNORECASE,
)
_VARIANT_RE = re.compile(
    r"\b(?:remix|lofi|lo-fi|slowed|speed\s*up|sped\s*up|nightcore|cover|karaoke|mashup|instrumental|8d|bass\s*boost(?:ed)?|live|acoustic|piano\s*ver(?:sion)?)\b",
    flags=re.IGNORECASE,
)
_AUDIO_EXT_RE = re.compile(r"\.(?:mp3|wav|flac|m4a|ogg)$", flags=re.IGNORECASE)
_GENERIC_ARTISTS = {"youtube", "youtube music", "soundcloud", "unknown", "various artists", ""}
_CHANNEL_TOKENS = (
    "music", "records", "entertainment", "channel", "official",
    "remix", "mix", "dj", "lofi", "vpop", "media", "beats", "tv",
)
_REMIX_CHANNEL_TOKENS = ("remix", "dj", "mix")


def _has_variant_tag(text: str) -> bool:
    return bool(_VARIANT_RE.search(text or ""))


def _parse_duration_str(value: Any) -> int:
    """Chuyển chuỗi thời lượng 'M:SS' / 'H:MM:SS' hoặc số giây sang int giây."""
    if value is None or isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return max(0, int(round(value)))
    raw = str(value).strip()
    if not raw:
        return 0
    if raw.replace(".", "", 1).isdigit():
        try:
            return max(0, int(round(float(raw))))
        except ValueError:
            return 0
    parts = raw.split(":")
    if not (2 <= len(parts) <= 3) or not all(p.isdigit() for p in parts):
        return 0
    total = 0
    for p in parts:
        total = total * 60 + int(p)
    return max(0, total)


def _tokenize_title(text: str) -> set[str]:
    return {tok for tok in re.findall(r"\w+", (text or "").lower()) if len(tok) >= 2}


def parse_track_metadata(raw_title: str, raw_artist: str = "") -> tuple[str, str]:
    """Chuẩn hóa (clean_title, artist) để LRCLIB/NetEase tìm lời đồng bộ chính xác nhất."""
    title = (raw_title or "").strip()
    artist = (raw_artist or "").strip()

    if " | " in title:
        title = title.split(" | ", 1)[0].strip()

    title = _AUDIO_EXT_RE.sub("", title).strip()
    title = _TRACK_NOISE_RE.sub("", title)
    title = re.sub(r"\s{2,}", " ", title).strip(" -–—")

    artist = re.sub(r"\s*-\s*Topic$", "", artist, flags=re.IGNORECASE).strip()
    artist = re.sub(r"VEVO$", "", artist, flags=re.IGNORECASE).strip()
    artist = re.sub(r"\s+Official$", "", artist, flags=re.IGNORECASE).strip()

    if " - " in title:
        left, right = title.split(" - ", 1)
        left, right = left.strip(), right.strip()
        artist_low = artist.lower()
        is_vn_order = (
            bool(left and right)
            and (
                artist_low == right.lower()
                or (
                    any(tok in artist_low for tok in _REMIX_CHANNEL_TOKENS)
                    and len(left.split()) >= 3
                    and len(right.split()) <= 2
                )
            )
        )
        if is_vn_order:
            title = left
            artist = right
        else:
            is_label_or_generic = (
                artist_low in _GENERIC_ARTISTS
                or artist_low == left.lower()
                or (raw_artist or "").strip().lower().endswith("vevo")
                or any(tok in artist_low for tok in _CHANNEL_TOKENS)
            )
            if left and right and is_label_or_generic:
                artist = left
                title = right

    return (title or (raw_title or "").strip()), artist


class MusicPlayerView(discord.ui.View):
    def __init__(self, cog, guild_id, suggestions=None):
        super().__init__(timeout=None)
        self.cog = cog
        self.guild_id = guild_id

        # Menu thả xuống gợi ý bài hát tương tự (Row 2)
        if suggestions:
            options = []
            for s in suggestions[:5]:
                desc = s.get('channel') or 'SoundCloud'
                options.append(discord.SelectOption(
                    label=s['title'][:90],
                    value=s['url'],
                    description=desc[:90],
                    emoji="🎵"
                ))
            if options:
                select = discord.ui.Select(
                    placeholder="🎶 Chọn bài hát gợi ý tương tự...",
                    options=options,
                    row=2
                )
                select.callback = self.select_callback
                self.add_item(select)

    async def select_callback(self, interaction: discord.Interaction):
        url = interaction.data['values'][0]
        await interaction.response.send_message("🔍 Ayaka đang chuẩn bị bài hát gợi ý...", ephemeral=True)

        try:
            song_info = await self.cog.extract_info(url, interaction.user.mention)
            queue = self.cog.get_queue(self.guild_id)
            queue.append(song_info)

            vc = interaction.guild.voice_client
            if not self.cog.is_playing.get(self.guild_id, False) and (not vc or not vc.is_playing()):
                self.cog.bot.loop.create_task(self.cog._async_play_next(self.guild_id))
            else:
                await self.cog.update_player_message(self.guild_id)

            await interaction.edit_original_response(content=f"✅ Đã thêm **{song_info['title']}** vào hàng đợi!")
        except Exception as e:
            logger.error(f"Lỗi phát bài gợi ý: {e}")
            await interaction.edit_original_response(content="❌ Có lỗi xảy ra khi tải bài hát này.")

    @discord.ui.button(emoji="⏯️", style=discord.ButtonStyle.primary, row=0)
    async def play_pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        vc = interaction.guild.voice_client
        if vc:
            if vc.is_playing():
                vc.pause()
                self.cog.mark_paused(self.guild_id)
            elif vc.is_paused():
                vc.resume()
                self.cog.mark_resumed(self.guild_id)
        await self.cog.update_player_message(self.guild_id)

    @discord.ui.button(emoji="⏭️", style=discord.ButtonStyle.secondary, row=0)
    async def skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        vc = interaction.guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            self.cog._manual_action[self.guild_id] = 'skip'
            vc.stop()
        else:
            await self.cog.update_player_message(self.guild_id)

    @discord.ui.button(emoji="⏹️", style=discord.ButtonStyle.danger, row=0)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        vc = interaction.guild.voice_client
        await self.cog._stop_playback(self.guild_id, vc)

    @discord.ui.button(emoji="🔀", style=discord.ButtonStyle.secondary, row=0)
    async def shuffle(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        queue = self.cog.get_queue(self.guild_id)
        if len(queue) > 1:
            random.shuffle(queue)
        await self.cog.update_player_message(self.guild_id)

    @discord.ui.button(emoji="🔁", style=discord.ButtonStyle.secondary, row=0)
    async def loop(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        current_loop = self.cog.loop_mode.get(self.guild_id, 0)
        self.cog.loop_mode[self.guild_id] = (current_loop + 1) % 3
        await self.cog.update_player_message(self.guild_id)

    async def _adjust_volume(self, interaction: discord.Interaction, delta: float):
        await interaction.response.defer()
        vc = interaction.guild.voice_client
        current_vol = self.cog.volumes.get(self.guild_id, 1.0)
        new_vol = min(1.0, max(0.1, round(current_vol + delta, 2)))
        self.cog.volumes[self.guild_id] = new_vol
        if vc and vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = new_vol
        elif vc and vc.source:
            await interaction.followup.send(
                f"🎵 Đã đặt âm lượng **{int(new_vol * 100)}%** (giữ trần 100% tránh vỡ tiếng; áp dụng từ bài kế tiếp vì bài hiện tại đang phát Opus Passthrough nguyên bản).",
                ephemeral=True
            )
        await self.cog.update_player_message(self.guild_id)

    @discord.ui.button(emoji="🔉", style=discord.ButtonStyle.secondary, row=1)
    async def vol_down(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._adjust_volume(interaction, -0.1)

    @discord.ui.button(emoji="🔊", style=discord.ButtonStyle.secondary, row=1)
    async def vol_up(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._adjust_volume(interaction, 0.1)

    @discord.ui.button(emoji="📜", label="Lyrics", style=discord.ButtonStyle.success, row=1)
    async def lyrics(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = self.cog.current_song.get(self.guild_id)
        if not current:
            await interaction.response.send_message("Không có bài hát nào đang phát.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        synced_lrc = str(current.get('synced_lrc') or '').strip()
        lyrics_text = (
            strip_lrc_timestamps(synced_lrc)
            if synced_lrc
            else await self.cog.fetch_lyrics(current.get('clean_title') or current['title'], current.get('artist', ''))
        )
        if not lyrics_text:
            await interaction.followup.send("Tớ không tìm thấy lời bài hát chuẩn cho bản remix/cover này! 😥", ephemeral=True)
            return

        if len(lyrics_text) > 3000:
            lyrics_text = lyrics_text[:3000] + "..."

        embed = discord.Embed(title=f"📜 {current['title']}", description=lyrics_text, color=discord.Color.blue())
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(emoji="❤️", label="Lưu", style=discord.ButtonStyle.secondary, row=1)
    async def favorite(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = self.cog.current_song.get(self.guild_id)
        if not current:
            await interaction.response.send_message("Không có bài hát nào đang phát để lưu.", ephemeral=True)
            return

        uid = str(interaction.user.id)
        url = str(current.get('webpage_url') or current.get('url') or '').strip()
        title = current.get('clean_title') or current.get('title') or 'Bài hát'
        already = await db_manager.is_music_favorite(uid, url)
        if already:
            await db_manager.remove_music_favorite(uid, url)
            await interaction.response.send_message(f"💔 Đã bỏ **{title}** khỏi danh sách Yêu thích của cậu.", ephemeral=True)
        else:
            await db_manager.add_music_favorite(uid, current)
            await interaction.response.send_message(f"❤️ Đã lưu **{title}** vào danh sách Yêu thích! Gõ `!fav` để xem lại nhé.", ephemeral=True)

    @discord.ui.button(emoji="♾️", label="Radio", style=discord.ButtonStyle.secondary, row=1)
    async def toggle_autoplay(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        new_state = not bool(self.cog.autoplay_mode.get(self.guild_id, False))
        self.cog.autoplay_mode[self.guild_id] = new_state
        await self.cog.update_player_message(self.guild_id)


class MusicCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.ffmpeg_path = self._find_ffmpeg()
        try:
            raw_bitrate = int(os.getenv("MUSIC_BITRATE", "192"))
        except ValueError:
            raw_bitrate = 192
        self.music_bitrate = max(64, min(384, raw_bitrate))
        self.opus_passthrough = os.getenv("MUSIC_OPUS_PASSTHROUGH", "true").strip().lower() not in ("0", "false", "no", "off")
        self.ytmusic = None
        if YTMusic is not None:
            try:
                self.ytmusic = YTMusic()
            except Exception as e:
                logger.warning(f"Không thể khởi tạo YTMusic: {e}")

        self.youtube_cookies_path: str = _resolve_youtube_cookies_file()
        self._ytm_lrc_cache: dict[str, tuple[str, str]] = {}

        self._ensure_opus_loaded()

        self.ytdl_yt = yt_dlp.YoutubeDL(build_ytdl_options('ytsearch'))
        self.ytdl_sc = yt_dlp.YoutubeDL(build_ytdl_options('scsearch'))

        self.song_queues = {}
        self.is_playing = {}
        self.current_song = {}
        self.loop_mode = {}
        self.autoplay_mode: dict[int, bool] = {}
        self._autoplay_seen: dict[int, list[str]] = {}
        self.volumes = {}
        self.player_messages = {}
        self.current_suggestions = {}
        self.last_text_channel = {}
        self.disconnect_tasks = {}
        self.track_started_at = {}
        self.track_paused_at = {}
        self.track_paused_total = {}
        self._manual_action = {}
        self._play_locks = {}
        self._http_session = None
        self._yt_bot_blocked_until: float = 0.0

    def _find_ffmpeg(self) -> str:
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin:
            return ffmpeg_bin
        local_ffmpeg = os.path.join(ROOT_DIR, "ffmpeg.exe")
        if os.path.exists(local_ffmpeg):
            return local_ffmpeg
        return "ffmpeg"

    def _ensure_opus_loaded(self):
        if not discord.opus.is_loaded():
            try:
                discord.opus._load_default()
            except Exception:
                pass
        if not discord.opus.is_loaded():
            for lib_name in ('libopus.so.0', 'libopus.so', 'libopus.dylib', 'opus'):
                try:
                    discord.opus.load_opus(lib_name)
                    if discord.opus.is_loaded():
                        break
                except Exception:
                    continue

        opus_status = "OK" if discord.opus.is_loaded() else "MISSING"
        try:
            import davey
            davey_status = f"OK (v{getattr(davey, '__version__', 'installed')})"
        except ImportError:
            davey_status = "MISSING (Discord Voice E2EE/DAVE yêu cầu gói davey)"

        ytm_status = "OK" if self.ytmusic else "UNAVAILABLE"
        cookies_status = "OK" if getattr(self, "youtube_cookies_path", "") else "NONE"
        audio_summary = (
            f"Audio init -> FFmpeg: {self.ffmpeg_path} | Opus: {opus_status} | davey: {davey_status} "
            f"| Bitrate: {self.music_bitrate} kbps | Passthrough: {self.opus_passthrough} "
            f"| YTMusic: {ytm_status} | Cookies: {cookies_status}"
        )
        if opus_status == "MISSING" or davey_status.startswith("MISSING"):
            logger.warning(audio_summary)
        else:
            logger.info(audio_summary)

    def cog_unload(self):
        for task in self.disconnect_tasks.values():
            if task and not task.done():
                task.cancel()
        self.disconnect_tasks.clear()
        if self._http_session and not self._http_session.closed:
            self.bot.loop.create_task(self._http_session.close())

    async def _get_http_session(self) -> aiohttp.ClientSession:
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
        return self._http_session

    def _get_play_lock(self, guild_id: int) -> asyncio.Lock:
        lock = self._play_locks.get(guild_id)
        if lock is None:
            lock = asyncio.Lock()
            self._play_locks[guild_id] = lock
        return lock

    def _cancel_idle_disconnect(self, guild_id: int):
        task = self.disconnect_tasks.pop(guild_id, None)
        if task and not task.done():
            task.cancel()

    def get_queue(self, guild_id):
        if guild_id not in self.song_queues:
            self.song_queues[guild_id] = []
        return self.song_queues[guild_id]

    @staticmethod
    def is_playlist_url(url: str) -> bool:
        raw = (url or "").strip()
        if not raw.lower().startswith(("http://", "https://")):
            return False
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.netloc or "").lower()
        if "youtube.com" not in host and "youtu.be" not in host:
            return False
        if "/playlist" in (parsed.path or "").lower():
            return True
        qs = urllib.parse.parse_qs(parsed.query)
        return bool(qs.get("list"))

    @staticmethod
    def extract_playlist_id(url: str) -> str:
        raw = (url or "").strip()
        if not raw:
            return ""
        parsed = urllib.parse.urlparse(raw)
        qs = urllib.parse.parse_qs(parsed.query)
        return str((qs.get("list") or [""])[0]).strip()

    @staticmethod
    def build_lazy_track(meta: dict[str, Any], requester: str, requester_id: str = "") -> dict[str, Any]:
        vid = str(meta.get("video_id") or "").strip()
        webpage_url = str(
            meta.get("webpage_url")
            or meta.get("url")
            or (f"https://music.youtube.com/watch?v={vid}" if vid else "")
        ).strip()
        raw_title = str(meta.get("title") or meta.get("track_title") or "Unknown Title").strip()
        artist = str(meta.get("artist") or "").strip()
        clean_title, inferred_artist = parse_track_metadata(raw_title, artist)
        if not artist:
            artist = inferred_artist
        display_title = (
            f"{clean_title} - {artist}"
            if artist and artist.lower() not in raw_title.lower()
            else raw_title
        )
        dur_val = meta.get("duration")
        if dur_val is None:
            dur_val = meta.get("duration_sec") or meta.get("duration_seconds")
        duration = _parse_duration_str(dur_val)
        return {
            "lazy": True,
            "url": "",
            "title": display_title,
            "clean_title": clean_title or raw_title,
            "artist": artist,
            "album": str(meta.get("album") or "").strip(),
            "webpage_url": webpage_url,
            "video_id": vid or _extract_youtube_video_id(webpage_url),
            "duration": duration,
            "thumbnail": str(meta.get("thumbnail") or meta.get("art_url") or "").strip(),
            "requester": requester,
            "requester_id": str(requester_id or ""),
            "http_headers": {},
            "protocol": "",
            "acodec": "",
            "abr": 0,
            "ext": "",
            "audio_mode": "",
            "source": str(meta.get("source") or ("ytmusic" if "music.youtube.com" in webpage_url or vid else "youtube")),
            "prefer_ytmusic": bool(meta.get("prefer_ytmusic", True)),
            "extracted_at": 0.0,
            "fallback_tried": False,
        }

    def _ytm_item_to_meta(self, item: dict[str, Any]) -> Optional[dict[str, Any]]:
        vid = str(item.get("videoId") or "").strip()
        if not vid:
            return None
        title = str(item.get("title") or "").strip()
        if not title:
            return None
        artists = [str(a.get("name")).strip() for a in (item.get("artists") or []) if isinstance(a, dict) and a.get("name")]
        artist_str = ", ".join(artists)
        thumbs = item.get("thumbnails") or []
        best_thumb = str(thumbs[-1].get("url", "")) if thumbs and isinstance(thumbs[-1], dict) else ""
        return {
            "video_id": vid,
            "webpage_url": f"https://music.youtube.com/watch?v={vid}",
            "title": f"{title} - {artist_str}" if artist_str else title,
            "track_title": title,
            "artist": artist_str,
            "duration": _parse_duration_str(item.get("duration") or item.get("duration_seconds")),
            "thumbnail": best_thumb,
            "source": "ytmusic",
            "prefer_ytmusic": True,
        }

    async def extract_playlist_tracks(
        self,
        url: str,
        requester: str,
        limit: int = 20,
        requester_id: str = "",
    ) -> list[dict[str, Any]]:
        """Trích danh sách bài từ link playlist YouTube/YTMusic dưới dạng lazy-queue."""
        lim = max(1, min(30, int(limit)))
        playlist_id = self.extract_playlist_id(url)
        loop = asyncio.get_running_loop()

        if self.ytmusic and playlist_id:
            def _fetch_ytm_pl() -> list[dict[str, Any]]:
                data = self.ytmusic.get_playlist(playlist_id, limit=lim) or {}
                out: list[dict[str, Any]] = []
                for item in (data.get("tracks") or [])[:lim]:
                    meta = self._ytm_item_to_meta(item)
                    if meta:
                        out.append(self.build_lazy_track(meta, requester, requester_id))
                return out

            try:
                tracks = await loop.run_in_executor(None, _fetch_ytm_pl)
                if tracks:
                    return tracks
            except Exception as err:
                logger.warning(f"Lỗi ytmusic.get_playlist({playlist_id}): {err}")

        # Fallback yt-dlp flat extraction
        def _fetch_flat() -> list[dict[str, Any]]:
            opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "noplaylist": False,
                "playlistend": lim,
                "socket_timeout": 8,
            }
            cookies_path = getattr(self, "youtube_cookies_path", "") or _resolve_youtube_cookies_file()
            if cookies_path:
                opts["cookiefile"] = cookies_path
            with yt_dlp.YoutubeDL(opts) as ydl:
                data = ydl.extract_info(url, download=False) or {}
            out: list[dict[str, Any]] = []
            for entry in (data.get("entries") or [])[:lim]:
                if not entry:
                    continue
                vid = str(entry.get("id") or "").strip()
                e_url = str(entry.get("url") or entry.get("webpage_url") or "").strip()
                if e_url and not e_url.startswith(("http://", "https://")) and vid:
                    e_url = f"https://www.youtube.com/watch?v={vid}"
                if not e_url:
                    continue
                out.append(self.build_lazy_track({
                    "video_id": vid if len(vid) == 11 else "",
                    "webpage_url": e_url,
                    "title": str(entry.get("title") or "Unknown Title"),
                    "artist": str(entry.get("uploader") or entry.get("channel") or ""),
                    "duration": entry.get("duration") or 0,
                    "thumbnail": str(entry.get("thumbnail") or ""),
                    "source": "ytmusic" if "music.youtube.com" in e_url else "youtube",
                    "prefer_ytmusic": "music.youtube.com" in e_url,
                }, requester, requester_id))
            return out

        try:
            return await loop.run_in_executor(None, _fetch_flat)
        except Exception as err:
            logger.warning(f"Lỗi trích playlist '{url}': {err}")
            return []

    async def get_ytmusic_radio_tracks(
        self,
        seed_song: dict[str, Any],
        requester: str,
        limit: int = 8,
        exclude_ids: Optional[set[str]] = None,
        requester_id: str = "",
    ) -> list[dict[str, Any]]:
        """Lấy danh sách bài liên quan (Radio/Autoplay) từ YouTube Music."""
        if not self.ytmusic:
            return []
        excluded = {str(x).strip() for x in (exclude_ids or set()) if str(x).strip()}
        seed_vid = str(seed_song.get("video_id") or "").strip() or _extract_youtube_video_id(str(seed_song.get("webpage_url") or ""))
        if seed_vid:
            excluded.add(seed_vid)
        lim = max(1, min(20, int(limit)))
        loop = asyncio.get_running_loop()

        def _fetch_radio() -> list[dict[str, Any]]:
            vid = seed_vid
            if not vid:
                q = f"{seed_song.get('clean_title') or seed_song.get('title') or ''} {seed_song.get('artist') or ''}".strip()
                if q:
                    hits = self.ytmusic.search(q, filter="songs", limit=3) or []
                    for h in hits:
                        if h.get("videoId"):
                            vid = str(h["videoId"])
                            excluded.add(vid)
                            break
            if not vid:
                return []
            wp = self.ytmusic.get_watch_playlist(videoId=vid, radio=True, limit=lim + 8) or {}
            out: list[dict[str, Any]] = []
            seen = set(excluded)
            for item in (wp.get("tracks") or []):
                meta = self._ytm_item_to_meta(item)
                if not meta or meta["video_id"] in seen:
                    continue
                seen.add(meta["video_id"])
                out.append(self.build_lazy_track(meta, requester, requester_id))
                if len(out) >= lim:
                    break
            return out

        try:
            return await loop.run_in_executor(None, _fetch_radio)
        except Exception as err:
            logger.debug(f"Lỗi lấy radio YTMusic: {err}")
            return []

    async def search_playlist_by_query(
        self,
        query: str,
        requester: str,
        limit: int = 10,
        requester_id: str = "",
    ) -> list[dict[str, Any]]:
        """Tìm một list nhạc theo tên ca sĩ hoặc chủ đề (vd: 'Đạt Ka', 'nhạc chill đêm')."""
        clean_q = (query or "").strip()
        if not clean_q:
            return []
        lim = max(1, min(20, int(limit)))
        wants_variant = _has_variant_tag(clean_q)
        loop = asyncio.get_running_loop()
        tracks: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        if self.ytmusic:
            def _search_songs() -> list[dict[str, Any]]:
                out: list[dict[str, Any]] = []
                for filter_type in ("songs", "videos"):
                    if len(out) >= lim:
                        break
                    try:
                        results = self.ytmusic.search(clean_q, filter=filter_type, limit=lim * 2) or []
                    except Exception as err:
                        logger.warning(f"Lỗi tìm list YTMusic ({filter_type}) cho '{clean_q}': {err}")
                        results = []
                    for item in results:
                        meta = self._ytm_item_to_meta(item)
                        if not meta or meta["video_id"] in seen_ids:
                            continue
                        if not wants_variant and _has_variant_tag(meta["title"]):
                            continue
                        seen_ids.add(meta["video_id"])
                        out.append(self.build_lazy_track(meta, requester, requester_id))
                        if len(out) >= lim:
                            break
                return out

            tracks = await loop.run_in_executor(None, _search_songs)
            if 0 < len(tracks) < min(3, lim):
                extra = await self.get_ytmusic_radio_tracks(
                    tracks[0],
                    requester,
                    limit=lim - len(tracks),
                    exclude_ids=seen_ids,
                    requester_id=requester_id,
                )
                tracks.extend(extra)

        if not tracks:
            def _sc_flat() -> list[dict[str, Any]]:
                opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "socket_timeout": 8}
                with yt_dlp.YoutubeDL(opts) as ydl:
                    data = ydl.extract_info(f"scsearch{lim}:{clean_q}", download=False) or {}
                out: list[dict[str, Any]] = []
                for entry in (data.get("entries") or [])[:lim]:
                    e_url = str((entry or {}).get("url") or (entry or {}).get("webpage_url") or "").strip()
                    if not e_url:
                        continue
                    out.append(self.build_lazy_track({
                        "webpage_url": e_url,
                        "title": str(entry.get("title") or clean_q),
                        "artist": str(entry.get("uploader") or ""),
                        "duration": entry.get("duration") or 0,
                        "thumbnail": str(entry.get("thumbnail") or ""),
                        "source": "soundcloud",
                        "prefer_ytmusic": False,
                    }, requester, requester_id))
                return out

            try:
                tracks = await loop.run_in_executor(None, _sc_flat)
            except Exception as err:
                logger.warning(f"Lỗi fallback scsearch playlist '{clean_q}': {err}")

        return tracks[:lim]

    async def enqueue_tracks(
        self,
        guild_id: int,
        tracks: list[dict[str, Any]],
        shuffle: bool = False,
        start_if_idle: bool = True,
    ) -> tuple[int, Optional[dict[str, Any]]]:
        """Nạp danh sách bài vào Lazy-Queue (chỉ trích stream ngay bài đầu nếu bot đang rảnh)."""
        if not tracks:
            return 0, None
        items = list(tracks)
        if shuffle and len(items) > 1:
            random.shuffle(items)

        queue = self.get_queue(guild_id)
        guild = self.bot.get_guild(guild_id) if self.bot and callable(getattr(self.bot, "get_guild", None)) else None
        vc = getattr(guild, "voice_client", None) if guild is not None else None
        is_busy = bool(self.is_playing.get(guild_id, False)) or bool(vc and (vc.is_playing() or vc.is_paused()))

        first_resolved: Optional[dict[str, Any]] = None
        if not is_busy and start_if_idle:
            head = items[0]
            if head.get("lazy") or not head.get("url"):
                target = head.get("webpage_url") or head.get("title") or ""
                try:
                    resolved = await self.extract_info(
                        target,
                        str(head.get("requester") or "Nhà Lữ Hành"),
                        prefer_soundcloud=(head.get("source") == "soundcloud"),
                        prefer_ytmusic=bool(head.get("prefer_ytmusic", True)),
                    )
                    resolved["requester_id"] = str(head.get("requester_id") or "")
                    first_resolved = resolved
                    items[0] = resolved
                except Exception as err:
                    logger.warning(f"Không giải mã trước bài đầu playlist '{target}': {err}")
                    first_resolved = head
            else:
                first_resolved = head
        else:
            first_resolved = items[0]

        queue.extend(items)
        if not is_busy and start_if_idle and self.bot and getattr(self.bot, "loop", None):
            self.bot.loop.create_task(self._async_play_next(guild_id))
        else:
            await self.update_player_message(guild_id)
        return len(items), first_resolved

    def get_queue_summary(self, guild_id: int, limit: int = 10) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for idx, q in enumerate(self.get_queue(guild_id)[:limit], start=1):
            out.append({
                "index": idx,
                "title": str(q.get("title") or ""),
                "clean_title": str(q.get("clean_title") or q.get("title") or ""),
                "artist": str(q.get("artist") or ""),
                "duration": int(round(float(q.get("duration") or 0))),
                "webpage_url": str(q.get("webpage_url") or ""),
                "video_id": str(q.get("video_id") or ""),
                "requester": str(q.get("requester") or ""),
                "lazy": bool(q.get("lazy", False)),
            })
        return out

    async def _record_play_history(self, guild_id: int, song: dict[str, Any]) -> None:
        vid = str(song.get("video_id") or "").strip()
        if vid:
            seen = self._autoplay_seen.setdefault(guild_id, [])
            if vid not in seen:
                seen.append(vid)
                if len(seen) > 50:
                    del seen[:-50]
        try:
            await db_manager.record_music_play(str(guild_id), str(song.get("requester_id") or ""), song)
        except Exception as err:
            logger.debug(f"Không ghi được lịch sử phát nhạc: {err}")

    @staticmethod
    def _get_ffmpeg_stderr():
        try:
            sys.stderr.fileno()
            return sys.stderr
        except Exception:
            return None

    def _build_ffmpeg_options(self, song: dict) -> dict:
        protocol = (song.get('protocol') or '').lower()
        is_hls = 'm3u8' in protocol or 'hls' in protocol

        if is_hls:
            args = ['-nostdin', '-loglevel', 'warning']
        else:
            args = [
                '-nostdin', '-loglevel', 'warning',
                '-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '5'
            ]

        headers = song.get('http_headers') or {}
        user_agent = str(headers.get('User-Agent') or '').replace('\r', '').replace('\n', '').strip()
        if user_agent:
            args.extend(['-user_agent', user_agent])

        referer = str(headers.get('Referer') or '').replace('\r', '').replace('\n', '').strip()
        if referer:
            args.extend(['-headers', f'Referer: {referer}\r\n'])

        return {
            'before_options': shlex.join(args),
            'options': '-vn'
        }

    async def _verify_stream_url(self, stream_url: str, http_headers: dict) -> bool:
        """Kiểm tra nhanh xem URL stream có đọc được không (tránh HTTP 403/410 im lặng)."""
        if not stream_url:
            return False
        headers = dict(http_headers or {})
        headers['Range'] = 'bytes=0-1023'
        try:
            session = await self._get_http_session()
            async with session.get(stream_url, headers=headers, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status in (200, 206):
                    return True
                logger.warning(f"Stream URL kiểm tra trước trả về HTTP {resp.status}")
                return False
        except Exception as e:
            logger.warning(f"Lỗi kiểm tra trước Stream URL: {e}")
            return False

    async def _resolve_youtube_title(self, url: str) -> str:
        """Lấy tiêu đề video YouTube/YouTube Music qua oEmbed công khai khi yt-dlp bị chặn IP."""
        try:
            normalized_url = url.replace("music.youtube.com", "www.youtube.com")
            session = await self._get_http_session()
            oembed = f"https://www.youtube.com/oembed?url={urllib.parse.quote(normalized_url, safe='')}&format=json"
            async with session.get(oembed, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    return payload.get('title', '')
        except Exception as e:
            logger.debug(f"Không lấy được oEmbed YouTube: {e}")
        return ''

    async def _search_ytmusic(self, query: str):
        """Tìm kiếm bài hát chính thức trên YouTube Music (ưu tiên songs, fallback videos)."""
        if not self.ytmusic:
            return None
        loop = asyncio.get_running_loop()
        wants_variant = _has_variant_tag(query)

        def _do_search():
            first_valid = None
            for filter_type in ("songs", "videos"):
                try:
                    results = self.ytmusic.search(query, filter=filter_type, limit=6) or []
                except Exception as err:
                    logger.warning(f"Lỗi tìm YTMusic ({filter_type}) cho '{query}': {err}")
                    results = []
                for item in results:
                    vid = item.get("videoId")
                    if not vid:
                        continue
                    title = str(item.get("title") or query).strip()
                    artists = [str(a.get("name")).strip() for a in (item.get("artists") or []) if a.get("name")]
                    artist_str = ", ".join(artists)
                    formatted_title = f"{title} - {artist_str}" if artist_str else title
                    thumbs = item.get("thumbnails") or []
                    best_thumb = thumbs[-1].get("url", "") if thumbs else ""
                    meta = {
                        "video_id": vid,
                        "url": f"https://music.youtube.com/watch?v={vid}",
                        "title": formatted_title,
                        "track_title": title,
                        "artist": artist_str,
                        "duration_sec": _parse_duration_str(item.get("duration") or item.get("duration_seconds")),
                        "thumbnail": best_thumb,
                    }
                    if first_valid is None:
                        first_valid = meta
                    if wants_variant or not _has_variant_tag(f"{title} {artist_str}"):
                        return meta
            return first_valid

        return await loop.run_in_executor(None, _do_search)

    @staticmethod
    def _select_best_soundcloud_entry(
        entries: list[dict],
        original_query: str,
        ytm_meta: Optional[dict] = None,
    ) -> Optional[dict]:
        """Chọn kết quả SoundCloud sát bản gốc nhất (tránh chọn nhầm remix/mashup/clip ngắn)."""
        candidates = [e for e in (entries or []) if e and (e.get("url") or e.get("webpage_url"))]
        if not candidates:
            return None

        wants_variant = _has_variant_tag(original_query)
        expected_dur = int((ytm_meta or {}).get("duration_sec") or 0)
        ytm_track_title = str((ytm_meta or {}).get("track_title") or "")
        ytm_artist = str((ytm_meta or {}).get("artist") or "")
        ref_tokens = _tokenize_title(f"{original_query} {ytm_track_title} {ytm_artist}")
        allow_x = (" x " in (original_query or "").lower()) or (" x " in ytm_track_title.lower())

        best_entry = None
        best_score = float("-inf")
        for idx, entry in enumerate(candidates):
            e_title = str(entry.get("title") or "")
            e_uploader = str(entry.get("uploader") or "")
            combined = f"{e_title} {e_uploader}"
            score = -idx * 0.5

            if not wants_variant:
                if _has_variant_tag(combined):
                    score -= 60.0
                if " x " in e_title.lower() and not allow_x:
                    score -= 35.0
            elif _has_variant_tag(combined):
                score += 20.0

            dur = float(entry.get("duration") or 0)
            use_expected_dur = expected_dur > 0 and dur > 0 and (not wants_variant or _has_variant_tag(ytm_track_title))
            if use_expected_dur:
                diff = abs(dur - expected_dur)
                if diff <= 6:
                    score += 55.0
                elif diff <= 14:
                    score += 35.0
                elif diff <= 22:
                    score += 5.0
                else:
                    score -= 45.0
            if dur > 0 and dur < 45 and (expected_dur == 0 or expected_dur >= 60):
                score -= 50.0

            if ref_tokens:
                overlap = len(ref_tokens & _tokenize_title(combined))
                score += min(24.0, overlap * 4.0)

            if score > best_score:
                best_score = score
                best_entry = entry

        return best_entry

    async def _extract_soundcloud_best(
        self,
        search_term: str,
        original_query: str,
        ytm_meta: Optional[dict] = None,
    ) -> dict:
        """Tìm 8 kết quả SoundCloud, chấm điểm chọn bản gốc sát nhất rồi mới trích luồng."""
        loop = asyncio.get_running_loop()
        search_opts = {'quiet': True, 'no_warnings': True, 'extract_flat': True, 'socket_timeout': 8}
        flat_ytdl = yt_dlp.YoutubeDL(search_opts)
        try:
            flat_data = await loop.run_in_executor(
                None,
                lambda: flat_ytdl.extract_info(f"scsearch8:{search_term}", download=False),
            )
            entries = (flat_data or {}).get("entries") or []
            best = self._select_best_soundcloud_entry(entries, original_query, ytm_meta=ytm_meta)
            best_url = (best or {}).get("url") or (best or {}).get("webpage_url")
            if best_url:
                return await loop.run_in_executor(None, lambda: self.ytdl_sc.extract_info(best_url, download=False))
        except Exception as err:
            logger.debug(f"scsearch5 fallback lỗi ({search_term}): {err}")
        return await loop.run_in_executor(None, lambda: self.ytdl_sc.extract_info(search_term, download=False))

    async def search_ytmusic_tracks(self, query: str, limit: int = 4) -> list[dict[str, str]]:
        """Tìm danh sách bài hát trên YouTube Music phục vụ gợi ý & nút phát 1 chạm."""
        if not self.ytmusic or not (query or "").strip():
            return []
        loop = asyncio.get_running_loop()

        def _do_multi_search() -> list[dict[str, str]]:
            tracks: list[dict[str, str]] = []
            seen_ids: set[str] = set()
            for filter_type in ("songs", "videos"):
                if len(tracks) >= limit:
                    break
                try:
                    results = self.ytmusic.search(query, filter=filter_type, limit=limit * 2) or []
                except Exception as err:
                    logger.warning(f"Lỗi tìm nhiều bài YTMusic ({filter_type}) cho '{query}': {err}")
                    results = []
                for item in results:
                    vid = item.get("videoId")
                    if not vid or vid in seen_ids:
                        continue
                    seen_ids.add(vid)
                    title = str(item.get("title") or query).strip()
                    artists = [str(a.get("name")).strip() for a in (item.get("artists") or []) if a.get("name")]
                    tracks.append({
                        "video_id": str(vid),
                        "url": f"https://music.youtube.com/watch?v={vid}",
                        "title": title,
                        "artist": ", ".join(artists),
                        "duration": str(item.get("duration") or ""),
                    })
                    if len(tracks) >= limit:
                        break
            return tracks

        return await loop.run_in_executor(None, _do_multi_search)

    async def enqueue_and_play_from_interaction(
        self,
        interaction: discord.Interaction,
        url: str,
        title_hint: str = "",
    ) -> tuple[bool, str]:
        """Thêm bài vào hàng đợi & phát ngay khi user bấm nút từ gợi ý của Ayaka."""
        guild = interaction.guild
        if not guild:
            return False, "Tớ chỉ phát nhạc trong kênh thoại của máy chủ thôi cậu nhé! 🌸"
        member_voice = getattr(interaction.user, "voice", None)
        if not member_voice or not member_voice.channel:
            return False, "Cậu hãy vào một kênh thoại trước rồi bấm lại nút phát nhé! 🌸"

        voice_channel = member_voice.channel
        vc = guild.voice_client
        self.last_text_channel[guild.id] = interaction.channel
        try:
            if vc is None:
                vc = await voice_channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != voice_channel:
                await vc.move_to(voice_channel)
        except Exception as err:
            logger.error(f"Lỗi kết nối voice từ nút gợi ý: {err}", exc_info=True)
            return False, f"Không thể kết nối vào kênh thoại: `{str(err)[:100]}`"

        try:
            song_info = await self.extract_info(url, interaction.user.mention, prefer_ytmusic=True)
            queue = self.get_queue(guild.id)
            queue.append(song_info)
            if not self.is_playing.get(guild.id, False) and (not vc.is_playing() and not vc.is_paused()):
                self.bot.loop.create_task(self._async_play_next(guild.id))
                return True, f"Đang phát **{song_info['title']}** trong **{voice_channel.name}**! 🎵"
            await self.update_player_message(guild.id)
            return True, f"Đã thêm **{song_info['title']}** vào hàng đợi phát nhạc! 🎶"
        except Exception as err:
            logger.error(f"Lỗi phát bài '{title_hint or url}' từ nút gợi ý: {err}")
            return False, f"Chưa tải được bài **{title_hint or 'này'}** lúc này, cậu thử `!ytm` nhé!"

    def _parse_ytdl_data(
        self,
        data: dict,
        original_query: str,
        requester: str,
        fallback_tried: bool = False,
        is_ytmusic: bool = False,
        ytm_meta: Optional[dict[str, Any]] = None,
    ) -> dict:
        if not data:
            raise ValueError("Không nhận được dữ liệu từ nguồn nhạc.")

        if 'entries' in data:
            entries = [e for e in data['entries'] if e]
            if not entries:
                raise ValueError("Không tìm thấy bài hát phù hợp.")
            entry = entries[0]
        else:
            entry = data

        chosen_fmt = entry
        stream_url = entry.get('url')
        if not stream_url and entry.get('formats'):
            audio_formats = [f for f in entry['formats'] if f.get('acodec') != 'none' and f.get('url')]
            if audio_formats:
                chosen_fmt = audio_formats[-1]
                stream_url = chosen_fmt['url']

        if not stream_url:
            raise ValueError("Không trích xuất được URL âm thanh trực tiếp.")

        extractor = (entry.get('extractor') or entry.get('extractor_key') or '').lower()
        webpage_url = entry.get('webpage_url') or original_query
        if 'soundcloud' in extractor:
            source = 'soundcloud'
        elif is_ytmusic or 'music.youtube.com' in f"{original_query} {webpage_url}".lower():
            source = 'ytmusic'
        else:
            source = 'youtube'

        acodec = str(chosen_fmt.get('acodec') or entry.get('acodec') or '').lower()
        raw_abr = chosen_fmt.get('abr') or entry.get('abr') or chosen_fmt.get('tbr') or entry.get('tbr') or 0
        abr = int(round(float(raw_abr))) if raw_abr else 0
        ext = str(chosen_fmt.get('ext') or entry.get('ext') or '').lower()

        raw_entry_title = str(entry.get('title') or '')
        title = raw_entry_title or (ytm_meta or {}).get('title') or 'Unknown Title'
        raw_artist = (
            (ytm_meta or {}).get('artist')
            or entry.get('artist')
            or entry.get('creator')
            or entry.get('uploader')
            or ''
        )
        ytm_track_title = str((ytm_meta or {}).get('track_title') or '').strip()
        if ytm_track_title and not _has_variant_tag(original_query):
            clean_title, artist = parse_track_metadata(ytm_track_title, str((ytm_meta or {}).get('artist') or ''))
            is_messy_filename = (
                bool(_AUDIO_EXT_RE.search(raw_entry_title))
                or any(tok.count('-') >= 4 for tok in raw_entry_title.split())
            )
            if is_messy_filename and (ytm_meta or {}).get('title'):
                title = str(ytm_meta['title'])
        else:
            clean_title, artist = parse_track_metadata(str(title), str(raw_artist))
        album = str(entry.get('album') or '').strip()
        thumbnail = entry.get('thumbnail') or (ytm_meta or {}).get('thumbnail') or ''

        return {
            'url': stream_url,
            'title': title,
            'clean_title': clean_title,
            'artist': artist,
            'album': album,
            'webpage_url': webpage_url,
            'duration': entry.get('duration') or 0,
            'thumbnail': thumbnail,
            'requester': requester,
            'http_headers': chosen_fmt.get('http_headers') or entry.get('http_headers') or {},
            'protocol': chosen_fmt.get('protocol') or entry.get('protocol') or '',
            'acodec': acodec,
            'abr': abr,
            'ext': ext,
            'audio_mode': '',
            'source': source,
            'extracted_at': time.monotonic(),
            'fallback_tried': fallback_tried,
        }

    async def _fetch_ytmusic_synced_lrc(self, video_id: str) -> tuple[str, str]:
        """Lấy lời đồng bộ LRC trực tiếp từ chính videoId YouTube Music (1 nguồn duy nhất)."""
        vid = (video_id or "").strip()
        if not vid or not getattr(self, "ytmusic", None):
            return "", ""

        cache = getattr(self, "_ytm_lrc_cache", None)
        if isinstance(cache, dict) and vid in cache:
            return cache[vid]

        loop = asyncio.get_running_loop()

        def _do_fetch() -> tuple[str, str]:
            wp = self.ytmusic.get_watch_playlist(vid) or {}
            lyrics_id = wp.get("lyrics")
            if not lyrics_id:
                return "", ""
            payload = self.ytmusic.get_lyrics(lyrics_id, timestamps=True)
            lrc = ytmusic_lyrics_to_lrc(payload)
            if not lrc:
                return "", ""
            raw_src = str((payload or {}).get("source") or "").lower()
            src = "ytmusic-lyricfind" if "lyricfind" in raw_src else "ytmusic"
            return lrc, src

        try:
            lrc, src = await asyncio.wait_for(loop.run_in_executor(None, _do_fetch), timeout=6.0)
        except Exception as err:
            logger.debug(f"Không lấy được lời đồng bộ YTMusic ({vid}): {err}")
            return "", ""

        if lrc and isinstance(cache, dict):
            if len(cache) >= 100:
                oldest_key = next(iter(cache))
                cache.pop(oldest_key, None)
            cache[vid] = (lrc, src)
        return lrc, src

    async def _attach_synced_lrc(
        self,
        song: dict,
        lrc_task: Optional[asyncio.Task],
        ytm_meta: Optional[dict],
        ytm_video_id: str,
    ) -> dict:
        lrc, src = "", ""
        if lrc_task is not None:
            try:
                lrc, src = await lrc_task
            except Exception:
                lrc, src = "", ""

        song['video_id'] = ytm_video_id or str(song.get('video_id') or '')
        expected_dur = int((ytm_meta or {}).get('duration_sec') or 0)
        song_dur = float(song.get('duration') or 0)
        dur_matches = (
            song.get('source') in ('youtube', 'ytmusic')
            or expected_dur <= 0
            or song_dur <= 0
            or abs(song_dur - expected_dur) <= 15
        )
        if lrc and dur_matches:
            song['synced_lrc'] = lrc
            song['lyrics_source'] = src
        else:
            song.setdefault('synced_lrc', '')
            song.setdefault('lyrics_source', '')
        return song

    async def extract_info(
        self,
        url: str,
        requester: str,
        prefer_soundcloud: bool = False,
        prefer_ytmusic: bool = False,
    ) -> dict:
        loop = asyncio.get_running_loop()
        clean_url = (url or '').strip()
        lower_url = clean_url.lower()
        is_direct_url = lower_url.startswith(('http://', 'https://'))
        is_ytm_url = 'music.youtube.com/' in lower_url

        if prefer_soundcloud or 'soundcloud.com/' in lower_url:
            data = await loop.run_in_executor(None, lambda: self.ytdl_sc.extract_info(clean_url, download=False))
            return self._parse_ytdl_data(data, clean_url, requester, fallback_tried=prefer_soundcloud)

        has_cookies = bool(getattr(self, "youtube_cookies_path", "") or _resolve_youtube_cookies_file())

        ytm_meta = None
        target_query = clean_url
        if not is_direct_url and (prefer_ytmusic or (not has_cookies and time.monotonic() < self._yt_bot_blocked_until)):
            ytm_meta = await self._search_ytmusic(clean_url)
            if ytm_meta:
                target_query = ytm_meta['url']
            elif prefer_ytmusic:
                target_query = f"{clean_url} official audio"

        ytm_video_id = str((ytm_meta or {}).get('video_id') or '') or _extract_youtube_video_id(target_query)
        lrc_task: Optional[asyncio.Task] = (
            asyncio.create_task(self._fetch_ytmusic_synced_lrc(ytm_video_id))
            if ytm_video_id
            else None
        )

        if not is_direct_url and not has_cookies and time.monotonic() < self._yt_bot_blocked_until:
            search_term = (ytm_meta or {}).get('title') or clean_url
            logger.info(f"YouTube đang chặn bot (tạm bỏ qua) — tìm thẳng SoundCloud bản gốc cho '{search_term}'")
            fb_data = await self._extract_soundcloud_best(search_term, clean_url, ytm_meta=ytm_meta)
            song = self._parse_ytdl_data(fb_data, clean_url, requester, fallback_tried=True, ytm_meta=ytm_meta)
            return await self._attach_synced_lrc(song, lrc_task, ytm_meta, ytm_video_id)

        use_ytmusic = prefer_ytmusic or is_ytm_url

        try:
            data = await loop.run_in_executor(None, lambda: self.ytdl_yt.extract_info(target_query, download=False))
            song = self._parse_ytdl_data(
                data,
                target_query,
                requester,
                fallback_tried=False,
                is_ytmusic=use_ytmusic,
                ytm_meta=ytm_meta,
            )

            if song['source'] in ('youtube', 'ytmusic'):
                is_live_stream = await self._verify_stream_url(song['url'], song['http_headers'])
                if not is_live_stream:
                    logger.warning(f"Stream {song['source']} bị từ chối cho '{song['title']}'. Thử fallback sang SoundCloud...")
                    fb_term = (ytm_meta or {}).get('title') or song['title']
                    fb_data = await self._extract_soundcloud_best(fb_term, clean_url, ytm_meta=ytm_meta)
                    fb_song = self._parse_ytdl_data(fb_data, clean_url, requester, fallback_tried=True, ytm_meta=ytm_meta)
                    return await self._attach_synced_lrc(fb_song, lrc_task, ytm_meta, ytm_video_id)

            if not ytm_video_id:
                ytm_video_id = _extract_youtube_video_id(str(song.get('webpage_url') or ''))
                if ytm_video_id:
                    lrc_task = asyncio.create_task(self._fetch_ytmusic_synced_lrc(ytm_video_id))
            return await self._attach_synced_lrc(song, lrc_task, ytm_meta, ytm_video_id)
        except Exception as e:
            err_low = str(e).lower()
            if not has_cookies and any(tok in err_low for tok in ("sign in to confirm", "not a bot")):
                self._yt_bot_blocked_until = time.monotonic() + 1800
            logger.warning(f"Lỗi nguồn chính ({target_query}): {e}. Thử SoundCloud...")
            if ytm_meta is None and not is_direct_url:
                ytm_meta = await self._search_ytmusic(clean_url)
                if not ytm_video_id and ytm_meta and ytm_meta.get('video_id'):
                    ytm_video_id = str(ytm_meta['video_id'])
                    lrc_task = asyncio.create_task(self._fetch_ytmusic_synced_lrc(ytm_video_id))
            search_term = (ytm_meta or {}).get('title') or clean_url
            if 'youtube.com/' in search_term.lower() or 'youtu.be/' in search_term.lower():
                resolved_title = await self._resolve_youtube_title(search_term)
                if resolved_title:
                    search_term = resolved_title
            data = await self._extract_soundcloud_best(search_term, clean_url, ytm_meta=ytm_meta)
            fb_song = self._parse_ytdl_data(data, clean_url, requester, fallback_tried=True, ytm_meta=ytm_meta)
            return await self._attach_synced_lrc(fb_song, lrc_task, ytm_meta, ytm_video_id)

    async def get_suggestions(self, title: str):
        """Lấy danh sách bài hát gợi ý từ SoundCloud để tránh Rate Limit."""
        loop = asyncio.get_running_loop()
        search_opts = {'quiet': True, 'no_warnings': True, 'extract_flat': True}
        search_ytdl = yt_dlp.YoutubeDL(search_opts)
        try:
            clean_track = re.sub(r'\(.*?\)|\[.*?\]', '', title).strip()
            clean_track = re.sub(r'\b(Official|MV|Music Video|Lyric Video|Audio)\b', '', clean_track, flags=re.IGNORECASE).strip()
            if not clean_track:
                clean_track = title

            query = f"scsearch5:{clean_track}"
            data = await loop.run_in_executor(None, lambda: search_ytdl.extract_info(query, download=False))

            suggestions = []
            for e in (data.get('entries') or []):
                if e and e.get('title') and e.get('url') and e.get('title') != title:
                    suggestions.append({
                        'title': e['title'],
                        'url': e['url'],
                        'channel': e.get('uploader', 'SoundCloud')
                    })
            return suggestions
        except Exception as e:
            logger.error(f"Lỗi get suggestions: {e}")
            return []

    async def update_player_message(self, guild_id: int):
        channel = self.last_text_channel.get(guild_id)
        if not channel:
            return

        current = self.current_song.get(guild_id)
        queue = self.get_queue(guild_id)

        if not current and not queue:
            embed = discord.Embed(title="⏹️ Trình phát nhạc đã dừng", color=discord.Color.dark_grey())
            if guild_id in self.player_messages:
                try:
                    await self.player_messages[guild_id].edit(embed=embed, view=None)
                except Exception:
                    pass
                del self.player_messages[guild_id]
            return

        loop_icons = ["", "🔂 (Bật: 1 Bài)", "🔁 (Bật: Hàng Đợi)"]
        loop_status = loop_icons[self.loop_mode.get(guild_id, 0)]
        vol = int(self.volumes.get(guild_id, 1.0) * 100)

        guild = self.bot.get_guild(guild_id)
        vc = guild.voice_client if guild else None
        is_paused = bool(vc and vc.is_paused())

        embed = discord.Embed(color=0x99ccff)
        suggestions = []

        if current:
            dur = format_duration(current["duration"])
            author_label = "⏸️ Đang tạm dừng" if is_paused else "Đang phát hiện tại"
            embed.set_author(
                name=author_label,
                icon_url=self.bot.user.avatar.url if self.bot.user.avatar else None
            )
            embed.title = current["title"]
            embed.url = current.get("webpage_url", "")

            source_labels = {
                "ytmusic": "YouTube Music",
                "youtube": "YouTube",
                "soundcloud": "SoundCloud",
            }
            source_name = source_labels.get(current.get("source"), "YouTube")
            audio_mode = current.get("audio_mode") or f"Opus {self.music_bitrate} kbps"

            desc = f"**Người gọi:** {current['requester']}\n"
            desc += f"**Thời lượng:** `{dur}` | **Âm lượng:** {vol}%\n"
            desc += f"**Nguồn:** {source_name} | **Âm thanh:** `{audio_mode}`\n"
            if loop_status:
                desc += f"**Lặp lại:** {loop_status}\n"
            if self.autoplay_mode.get(guild_id, False):
                desc += "**Autoplay (Radio):** ♾️ Đang bật\n"
            embed.description = desc

            if current["thumbnail"]:
                embed.set_thumbnail(url=current["thumbnail"])

            suggestions = self.current_suggestions.get(guild_id, [])
        else:
            embed.title = "Đang tải nhạc..."

        if queue:
            queue_str = ""
            for i, q in enumerate(queue[:10]):
                dur = format_duration(q['duration'])
                queue_str += f"**{i+1}.** {q['title']} `[{dur}]` - {q['requester']}\n"

            if len(queue) > 10:
                queue_str += f"\n*+ {len(queue) - 10} bài hát nữa trong hàng đợi...*"

            embed.add_field(name="Up Next:", value=queue_str, inline=False)
        else:
            embed.add_field(name="Up Next:", value="*Trống*", inline=False)

        view = MusicPlayerView(self, guild_id, suggestions=suggestions)

        old_msg = self.player_messages.get(guild_id)
        if old_msg:
            old_ch_id = getattr(getattr(old_msg, "channel", None), "id", None)
            cur_ch_id = getattr(channel, "id", None)
            if old_ch_id is not None and cur_ch_id is not None and old_ch_id != cur_ch_id:
                try:
                    await old_msg.delete()
                except Exception:
                    pass
                self.player_messages.pop(guild_id, None)
            else:
                try:
                    await old_msg.edit(embed=embed, view=view)
                    return
                except discord.NotFound:
                    pass
                except Exception as e:
                    logger.error(f"Lỗi edit player: {e}")

        new_msg = await channel.send(embed=embed, view=view)
        self.player_messages[guild_id] = new_msg

    def _after_play(self, guild_id: int, song: dict, error):
        asyncio.run_coroutine_threadsafe(
            self._on_track_end(guild_id, song, error),
            self.bot.loop
        )

    async def _on_track_end(self, guild_id: int, song: dict, error):
        manual = self._manual_action.pop(guild_id, None)
        elapsed = time.monotonic() - self.track_started_at.get(guild_id, time.monotonic())

        if error:
            logger.error(f"[Guild {guild_id}] Lỗi AudioPlayer khi phát '{song.get('title')}': {error}")

        if manual == 'stop':
            self.is_playing[guild_id] = False
            return

        guild = self.bot.get_guild(guild_id)
        vc = guild.voice_client if guild else None

        # Nếu FFmpeg thoát quá sớm (< 3s) trên bài có thời lượng > 5s => luồng audio bị chặn/chết
        if not manual and elapsed < 3.0 and song.get('duration', 0) > 5 and vc and vc.is_connected():
            if song.get('source') in ('youtube', 'ytmusic') and not song.get('fallback_tried', False):
                logger.warning(f"[Guild {guild_id}] Stream YouTube '{song['title']}' ngắt sớm sau {elapsed:.2f}s. Thử SoundCloud fallback...")
                self.current_song.pop(guild_id, None)
                try:
                    fb_song = await self.extract_info(song['title'], song['requester'], prefer_soundcloud=True)
                    fb_song['fallback_tried'] = True
                    self.get_queue(guild_id).insert(0, fb_song)
                except Exception as fb_err:
                    logger.error(f"[Guild {guild_id}] Fallback SoundCloud thất bại cho '{song['title']}': {fb_err}")
                    channel = self.last_text_channel.get(guild_id)
                    if channel:
                        try:
                            await channel.send(f"⚠️ Không thể phát âm thanh cho **{song['title']}** (nguồn phát bị chặn). Đang bỏ qua...")
                        except Exception:
                            pass
            else:
                logger.error(f"[Guild {guild_id}] Stream thoát sớm sau {elapsed:.2f}s dù đã thử fallback: {song.get('title')}")
                self.current_song.pop(guild_id, None)
                channel = self.last_text_channel.get(guild_id)
                if channel:
                    try:
                        await channel.send(f"⚠️ Không thể phát âm thanh cho **{song['title']}** (FFmpeg không đọc được luồng). Đang bỏ qua...")
                    except Exception:
                        pass

        await self._async_play_next(guild_id)

    async def _idle_disconnect(self, guild_id: int):
        try:
            await asyncio.sleep(60)
            guild = self.bot.get_guild(guild_id)
            if guild and guild.voice_client and not self.is_playing.get(guild_id) and not self.get_queue(guild_id):
                await guild.voice_client.disconnect()
        except asyncio.CancelledError:
            pass
        finally:
            self.disconnect_tasks.pop(guild_id, None)

    def reset_track_timing(self, guild_id: int) -> None:
        self.track_started_at[guild_id] = time.monotonic()
        self.track_paused_at.pop(guild_id, None)
        self.track_paused_total[guild_id] = 0.0

    def mark_paused(self, guild_id: int) -> None:
        if guild_id not in self.track_paused_at:
            self.track_paused_at[guild_id] = time.monotonic()

    def mark_resumed(self, guild_id: int) -> None:
        paused_at = self.track_paused_at.pop(guild_id, None)
        if paused_at is not None:
            self.track_paused_total[guild_id] = self.track_paused_total.get(guild_id, 0.0) + max(0.0, time.monotonic() - paused_at)

    def get_now_playing_state(self, guild_id: int) -> dict:
        guild = self.bot.get_guild(guild_id) if self.bot and callable(getattr(self.bot, "get_guild", None)) else None
        vc = getattr(guild, "voice_client", None) if guild is not None else None
        song = self.current_song.get(guild_id)
        queue_len = len(self.get_queue(guild_id))

        if not song:
            return empty_now_playing_state(queue_len)

        is_paused = bool(vc.is_paused()) if vc is not None else (guild_id in self.track_paused_at)
        is_playing = bool(vc.is_playing()) if vc is not None else bool(self.is_playing.get(guild_id) and not is_paused)
        if is_paused:
            self.mark_paused(guild_id)

        duration_ms = max(0, int(round(float(song.get("duration") or 0) * 1000)))
        started_at = self.track_started_at.get(guild_id)
        if started_at is not None:
            now_ref = self.track_paused_at.get(guild_id, time.monotonic())
            elapsed_sec = max(0.0, (now_ref - started_at) - float(self.track_paused_total.get(guild_id, 0.0)))
            position_ms = int(round(elapsed_sec * 1000))
        else:
            position_ms = 0

        if duration_ms > 0:
            position_ms = min(duration_ms, position_ms)

        raw_title = str(song.get("title") or "")
        clean_title = str(song.get("clean_title") or "")
        artist = str(song.get("artist") or "")
        if not clean_title:
            clean_title, inferred_artist = parse_track_metadata(raw_title, artist)
            if not artist:
                artist = inferred_artist

        return {
            "active": bool(is_playing or is_paused),
            "is_playing": is_playing,
            "is_paused": is_paused,
            "title": raw_title,
            "clean_title": clean_title,
            "artist": artist,
            "album": str(song.get("album") or ""),
            "duration_ms": duration_ms,
            "position_ms": position_ms,
            "art_url": str(song.get("thumbnail") or ""),
            "webpage_url": str(song.get("webpage_url") or ""),
            "source": str(song.get("source") or ""),
            "audio_mode": str(song.get("audio_mode") or ""),
            "queue_len": queue_len,
            "video_id": str(song.get("video_id") or ""),
            "synced_lrc": str(song.get("synced_lrc") or ""),
            "lyrics_source": str(song.get("lyrics_source") or ""),
            "loop_mode": int(getattr(self, "loop_mode", {}).get(guild_id, 0)),
            "autoplay": bool(getattr(self, "autoplay_mode", {}).get(guild_id, False)),
            "volume": int(round(float(getattr(self, "volumes", {}).get(guild_id, 1.0)) * 100)),
            "queue": self.get_queue_summary(guild_id, limit=10),
        }

    async def _stop_playback(self, guild_id: int, vc):
        self._manual_action[guild_id] = 'stop'
        self._cancel_idle_disconnect(guild_id)
        self.get_queue(guild_id).clear()
        self.is_playing[guild_id] = False
        self.current_song.pop(guild_id, None)
        self.current_suggestions.pop(guild_id, None)
        self.track_started_at.pop(guild_id, None)
        self.track_paused_at.pop(guild_id, None)
        self.track_paused_total.pop(guild_id, None)
        if vc:
            if vc.is_playing() or vc.is_paused():
                vc.stop()
            if vc.is_connected():
                await vc.disconnect()
        await self.update_player_message(guild_id)

    async def _async_play_next(self, guild_id: int):
        retry_next = False

        async with self._get_play_lock(guild_id):
            guild = self.bot.get_guild(guild_id)
            if not guild or not guild.voice_client or not guild.voice_client.is_connected():
                self.is_playing[guild_id] = False
                self.current_song.pop(guild_id, None)
                return

            vc = guild.voice_client
            if vc.is_playing() or vc.is_paused():
                return

            queue = self.get_queue(guild_id)
            prev_song = self.current_song.get(guild_id)
            lmode = self.loop_mode.get(guild_id, 0)

            if prev_song:
                if lmode == 1:
                    queue.insert(0, prev_song)
                elif lmode == 2:
                    queue.append(prev_song)

            # Autoplay / Radio: hết hàng đợi tự tìm bài cùng gu trên YouTube Music
            if len(queue) == 0 and prev_song and lmode == 0 and self.autoplay_mode.get(guild_id, False):
                seen_ids = set(self._autoplay_seen.get(guild_id, []))
                radio_tracks = await self.get_ytmusic_radio_tracks(
                    prev_song,
                    requester=str(prev_song.get("requester") or "Autoplay Radio"),
                    limit=3,
                    exclude_ids=seen_ids,
                    requester_id=str(prev_song.get("requester_id") or ""),
                )
                if radio_tracks:
                    queue.extend(radio_tracks)

            if len(queue) > 0:
                self._cancel_idle_disconnect(guild_id)
                self.is_playing[guild_id] = True
                song = queue.pop(0)
                self.current_song[guild_id] = song

                # Lazy-Queue hoặc làm mới URL nếu đã trích xuất quá 20 phút
                needs_extract = (
                    bool(song.get('lazy'))
                    or not song.get('url')
                    or (time.monotonic() - song.get('extracted_at', 0) > 1200)
                )
                if needs_extract:
                    try:
                        target_q = song.get('webpage_url') or song['title']
                        refreshed = await self.extract_info(
                            target_q,
                            song['requester'],
                            prefer_soundcloud=(song.get('source') == 'soundcloud'),
                            prefer_ytmusic=bool(song.get('prefer_ytmusic', song.get('source') == 'ytmusic')),
                        )
                        refreshed['fallback_tried'] = song.get('fallback_tried', False)
                        refreshed['requester_id'] = str(song.get('requester_id') or '')
                        song = refreshed
                        self.current_song[guild_id] = song
                    except Exception as refresh_err:
                        logger.warning(f"[Guild {guild_id}] Không thể trích luồng cho '{song['title']}': {refresh_err}")
                        if song.get('lazy') or not song.get('url'):
                            self.current_song.pop(guild_id, None)
                            retry_next = True

                if not retry_next:
                    try:
                        ffmpeg_opts = self._build_ffmpeg_options(song)
                        vol = min(1.0, max(0.1, self.volumes.get(guild_id, 1.0)))
                        protocol = (song.get('protocol') or '').lower()
                        is_hls = 'm3u8' in protocol or 'hls' in protocol
                        can_passthrough = (
                            self.opus_passthrough
                            and vol >= 0.99
                            and song.get('acodec') == 'opus'
                            and not is_hls
                        )

                        if can_passthrough:
                            source = discord.FFmpegOpusAudio(
                                song['url'],
                                codec='copy',
                                executable=self.ffmpeg_path,
                                stderr=self._get_ffmpeg_stderr(),
                                **ffmpeg_opts
                            )
                            self.reset_track_timing(guild_id)
                            vc.play(source, after=lambda e, gid=guild_id, s=song: self._after_play(gid, s, e))
                            song['audio_mode'] = (
                                f"Opus Passthrough ({song['abr']} kbps)" if song.get('abr') else "Opus Passthrough"
                            )
                        else:
                            pcm_source = discord.FFmpegPCMAudio(
                                song['url'],
                                executable=self.ffmpeg_path,
                                stderr=self._get_ffmpeg_stderr(),
                                **ffmpeg_opts
                            )
                            source = discord.PCMVolumeTransformer(pcm_source, volume=vol)
                            self.reset_track_timing(guild_id)
                            vc.play(
                                source,
                                after=lambda e, gid=guild_id, s=song: self._after_play(gid, s, e),
                                application='audio',
                                bitrate=self.music_bitrate,
                                bandwidth='full',
                                signal_type='music',
                                fec=True,
                                expected_packet_loss=0.15,
                            )
                            song['audio_mode'] = f"Opus {self.music_bitrate} kbps (Music)"

                        dave_ready = getattr(getattr(vc, '_connection', None), 'can_encrypt', None)
                        logger.info(
                            f"[Guild {guild_id}] Bắt đầu phát ({song['source']}): {song['title']} "
                            f"| mode={song['audio_mode']} | acodec={song.get('acodec')} | abr={song.get('abr')} "
                            f"| protocol={song.get('protocol')} | dave_ready={dave_ready}"
                        )
                        self.bot.loop.create_task(self._record_play_history(guild_id, song))
                    except Exception as e:
                        logger.error(f"[Guild {guild_id}] Lỗi khởi tạo phát nhạc cho '{song.get('title')}': {e}", exc_info=True)
                        self.current_song.pop(guild_id, None)
                        channel = self.last_text_channel.get(guild_id)
                        if channel:
                            try:
                                await channel.send(f"❌ Không thể phát bài **{song.get('title')}**: `{str(e)[:120]}`")
                            except Exception:
                                pass
                        retry_next = True

                if not retry_next:
                    await self.update_player_message(guild_id)
                    self.bot.loop.create_task(self._fetch_and_update_suggestions(guild_id, song))
            else:
                self.is_playing[guild_id] = False
                self.current_song.pop(guild_id, None)
                self.current_suggestions.pop(guild_id, None)
                await self.update_player_message(guild_id)
                self._cancel_idle_disconnect(guild_id)
                self.disconnect_tasks[guild_id] = self.bot.loop.create_task(self._idle_disconnect(guild_id))

        if retry_next:
            self.bot.loop.create_task(self._async_play_next(guild_id))

    async def _fetch_and_update_suggestions(self, guild_id: int, song: dict):
        suggestions = await self.get_suggestions(song['title'])
        if self.current_song.get(guild_id) is song:
            self.current_suggestions[guild_id] = suggestions
            await self.update_player_message(guild_id)

    @commands.command(name="join", aliases=["j"])
    async def join(self, ctx):
        if not ctx.guild:
            await ctx.reply("Tớ chỉ có thể vào kênh thoại ở trong Máy Chủ (Server) thôi. 🌸")
            return
        if not ctx.author.voice:
            await ctx.reply("Cậu phải vào một kênh thoại (Voice Channel) trước nhé! 🌸")
            return

        voice_channel = ctx.author.voice.channel
        vc = ctx.voice_client
        try:
            if vc is None:
                await voice_channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != voice_channel:
                await vc.move_to(voice_channel)
            await ctx.reply(f"🎵 Ayaka đã vào kênh thoại **{voice_channel.name}** rồi đây!")
        except Exception as e:
            logger.error(f"Lỗi kết nối kênh thoại: {e}", exc_info=True)
            await ctx.reply(f"❌ Không thể tham gia kênh thoại lúc này: `{str(e)[:120]}`")

    async def _handle_play_command(self, ctx, search: Optional[str] = None, prefer_ytmusic: bool = False):
        if not ctx.guild:
            await ctx.reply("Tớ chỉ có thể phát nhạc ở trong Máy Chủ (Server) thôi. 🌸")
            return

        if not search:
            hint = "!ytm Nhạc Lofi" if prefer_ytmusic else "!play Nhạc Lofi"
            await ctx.reply(f"Cậu muốn tớ phát bài gì nào? Hãy gõ thêm tên bài hát nhé (VD: `{hint}`) 🌸")
            return

        if not ctx.author.voice:
            await ctx.reply("Cậu phải vào một kênh thoại (Voice Channel) trước thì tớ mới biết phải hát ở đâu chứ! 🌸")
            return

        voice_channel = ctx.author.voice.channel
        vc = ctx.voice_client
        self.last_text_channel[ctx.guild.id] = ctx.channel

        try:
            if vc is None:
                vc = await voice_channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != voice_channel:
                await vc.move_to(voice_channel)
        except Exception as e:
            logger.error(f"Lỗi kết nối kênh thoại: {e}", exc_info=True)
            await ctx.reply(f"❌ Ayaka không thể kết nối vào kênh thoại: `{str(e)[:120]}` ❄️")
            return

        try:
            await ctx.message.delete(delay=2)
        except Exception:
            pass

        source_hint = "YouTube Music" if prefer_ytmusic else "nhạc"
        status_msg = await ctx.send(f"🔍 Đang tìm kiếm {source_hint}: `{search}`...")

        try:
            if self.is_playlist_url(search):
                tracks = await self.extract_playlist_tracks(
                    search,
                    ctx.author.mention,
                    limit=20,
                    requester_id=str(ctx.author.id),
                )
                if not tracks:
                    await status_msg.edit(content="❌ Không trích xuất được bài hát nào từ link playlist này.")
                    return
                added, first = await self.enqueue_tracks(ctx.guild.id, tracks, shuffle=False, start_if_idle=True)
                first_title = (first or {}).get("title") or search
                await status_msg.edit(content=f"🎶 Đã nạp **{added} bài** từ playlist! Bắt đầu với **{first_title}**.")
                return

            song_info = await self.extract_info(search, ctx.author.mention, prefer_ytmusic=prefer_ytmusic)
            song_info["requester_id"] = str(ctx.author.id)
            queue = self.get_queue(ctx.guild.id)
            queue.append(song_info)

            await status_msg.delete()

            if not self.is_playing.get(ctx.guild.id, False) and not vc.is_playing():
                self.bot.loop.create_task(self._async_play_next(ctx.guild.id))
            else:
                await self.update_player_message(ctx.guild.id)

        except Exception as e:
            logger.error(f"Lỗi tìm nhạc: {e}", exc_info=True)
            await status_msg.edit(content=f"Tớ xin lỗi... Không tìm hoặc phát được bài này: `{str(e)[:100]}` ❄️")

    @commands.command(name="play", aliases=["p"])
    async def play(self, ctx, *, search: Optional[str] = None):
        await self._handle_play_command(ctx, search, prefer_ytmusic=False)

    @commands.command(name="ytm", aliases=["ytmusic", "ym"])
    async def ytm(self, ctx, *, search: Optional[str] = None):
        await self._handle_play_command(ctx, search, prefer_ytmusic=True)

    @commands.command(name="pause")
    async def pause(self, ctx):
        vc = ctx.voice_client
        if vc and vc.is_playing():
            vc.pause()
            self.mark_paused(ctx.guild.id)
            await self.update_player_message(ctx.guild.id)
            try:
                await ctx.message.delete()
            except Exception:
                pass
        else:
            await ctx.reply("Hiện tại không có bản nhạc nào đang phát cả cậu ạ.")

    @commands.command(name="resume")
    async def resume(self, ctx):
        vc = ctx.voice_client
        if vc and vc.is_paused():
            vc.resume()
            self.mark_resumed(ctx.guild.id)
            await self.update_player_message(ctx.guild.id)
            try:
                await ctx.message.delete()
            except Exception:
                pass
        else:
            await ctx.reply("Trình phát nhạc hiện không ở trạng thái tạm dừng cậu ạ.")

    @commands.command(name="skip", aliases=["s"])
    async def skip(self, ctx):
        vc = ctx.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            self._manual_action[ctx.guild.id] = 'skip'
            vc.stop()
            try:
                await ctx.message.delete()
            except Exception:
                pass
        else:
            await ctx.reply("Hiện tại không có bản nhạc nào đang phát cả cậu ạ.")

    @commands.command(name="stop", aliases=["leave", "disconnect"])
    async def stop(self, ctx):
        vc = ctx.voice_client
        if vc:
            self.last_text_channel[ctx.guild.id] = ctx.channel
            await self._stop_playback(ctx.guild.id, vc)
            try:
                await ctx.message.delete()
            except Exception:
                pass
        else:
            await ctx.reply("Tớ không ở trong kênh thoại nào cả.")

    async def fetch_lyrics(self, track_name: str, artist: str = "") -> Optional[str]:
        try:
            clean_track, clean_artist = parse_track_metadata(track_name, artist)
            if not clean_track:
                clean_track = track_name

            session = await self._get_http_session()
            params = {'track_name': clean_track}
            if clean_artist:
                params['artist_name'] = clean_artist
            urls = [
                f"https://lrclib.net/api/search?{urllib.parse.urlencode(params)}",
                f"https://lrclib.net/api/search?{urllib.parse.urlencode({'q': clean_track})}",
            ]
            for url in urls:
                async with session.get(url, headers={'User-Agent': 'AyakaBot/1.0'}) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data:
                            for hit in data:
                                if hit.get('plainLyrics'):
                                    return hit.get('plainLyrics')
        except Exception as e:
            logger.error(f"Lỗi khi tìm lyrics: {e}")
        return None

    @commands.command(name="playlist", aliases=["pl", "list", "mix"])
    async def playlist(self, ctx, *, query: Optional[str] = None):
        """Phát list nhạc theo tên ca sĩ/chủ đề hoặc link playlist YouTube/YTMusic."""
        if not ctx.guild:
            await ctx.reply("Tớ chỉ có thể phát nhạc ở trong Máy Chủ (Server) thôi. 🌸")
            return
        if not query:
            await ctx.reply("🎶 Dùng: `!playlist <ca sĩ / chủ đề / link>` (VD: `!playlist Đạt Ka` hoặc `!playlist nhạc chill đêm`).")
            return
        if not ctx.author.voice:
            await ctx.reply("Cậu phải vào một kênh thoại (Voice Channel) trước nhé! 🌸")
            return

        voice_channel = ctx.author.voice.channel
        vc = ctx.voice_client
        self.last_text_channel[ctx.guild.id] = ctx.channel
        try:
            if vc is None:
                vc = await voice_channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != voice_channel:
                await vc.move_to(voice_channel)
        except Exception as e:
            await ctx.reply(f"❌ Không vào được kênh thoại: `{str(e)[:100]}`")
            return

        status_msg = await ctx.send(f"🎶 Đang chuẩn bị list nhạc: `{query}`...")
        req_id = str(ctx.author.id)
        if self.is_playlist_url(query):
            tracks = await self.extract_playlist_tracks(query, ctx.author.mention, limit=20, requester_id=req_id)
        else:
            tracks = await self.search_playlist_by_query(query, ctx.author.mention, limit=12, requester_id=req_id)

        if not tracks:
            await status_msg.edit(content=f"❌ Tớ chưa tìm thấy danh sách bài hát nào cho **{query}**.")
            return

        added, first = await self.enqueue_tracks(ctx.guild.id, tracks, shuffle=False, start_if_idle=True)
        await status_msg.edit(content=f"🎶 Đã nạp **{added} bài** vào hàng đợi cho **{query}**! Bài đầu: **{(first or {}).get('title', '')}**.")

    @commands.command(name="history", aliases=["lichsu", "danghe", "recent"])
    async def history(self, ctx, mode: str = ""):
        """Xem lịch sử bài đã nghe hoặc phát lại: `!history [play|top]`."""
        if not ctx.guild:
            await ctx.reply("Lệnh này chỉ dùng trong máy chủ Discord nhé cậu! 🌸")
            return
        m = (mode or "").strip().lower()
        sort_by = "top" if m == "top" else "recent"
        rows = await db_manager.get_music_history(str(ctx.guild.id), limit=15, sort_by=sort_by)
        if not rows:
            await ctx.reply("🕘 Server chưa ghi nhận lịch sử phát nhạc nào cả. Hãy phát vài bài bằng `!play` hoặc `!playlist` nhé!")
            return

        if m in ("play", "phat"):
            if not ctx.author.voice:
                await ctx.reply("Cậu vào kênh thoại trước rồi gõ `!history play` nhé! 🌸")
                return
            vc = ctx.voice_client
            self.last_text_channel[ctx.guild.id] = ctx.channel
            if vc is None:
                await ctx.author.voice.channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != ctx.author.voice.channel:
                await vc.move_to(ctx.author.voice.channel)
            tracks = [self.build_lazy_track(r, ctx.author.mention, str(ctx.author.id)) for r in rows]
            added, first = await self.enqueue_tracks(ctx.guild.id, tracks, shuffle=True, start_if_idle=True)
            await ctx.reply(f"🕘 Đã trộn và nạp **{added} bài đã từng nghe**! Mở đầu với **{(first or {}).get('title', '')}**.")
            return

        title = "🔥 Top Bài Nghe Nhiều Nhất" if sort_by == "top" else "🕘 Lịch Sử Bài Đã Nghe Gần Đây"
        lines = [
            f"**{i}.** [{r['title']}]({r['webpage_url']}) — *{r.get('artist') or 'Không rõ'}* (`{r.get('play_count', 1)} lượt`)"
            for i, r in enumerate(rows[:12], start=1)
        ]
        embed = discord.Embed(title=title, description="\n".join(lines), color=0x8ACBEB)
        embed.set_footer(text="Gõ !history play để phát trộn lại • !history top để xem nghe nhiều nhất")
        await ctx.reply(embed=embed)

    @commands.command(name="fav", aliases=["yeuthich", "favorite", "favorites"])
    async def favorites(self, ctx, action: str = "", arg: str = ""):
        """Quản lý list nhạc yêu thích: `!fav`, `!fav add`, `!fav play`, `!fav remove <số>`."""
        uid = str(ctx.author.id)
        act = (action or "").strip().lower()

        if act in ("add", "luu", "save"):
            if not ctx.guild:
                await ctx.reply("Hãy đứng trong server đang phát nhạc nhé cậu!")
                return
            current = self.current_song.get(ctx.guild.id)
            if not current:
                await ctx.reply("Hiện không có bài hát nào đang phát để lưu.")
                return
            added = await db_manager.add_music_favorite(uid, current)
            t = current.get("clean_title") or current.get("title") or "bài hát"
            if added:
                await ctx.reply(f"❤️ Đã lưu **{t}** vào danh sách Yêu thích của cậu!")
            else:
                await ctx.reply(f"💖 Bài **{t}** đã có sẵn trong danh sách Yêu thích của cậu rồi.")
            return

        favs = await db_manager.get_music_favorites(uid, limit=30)

        if act in ("remove", "rm", "del", "xoa"):
            if not arg.isdigit():
                await ctx.reply("Dùng: `!fav remove <số thứ tự>` (xem số bằng `!fav`).")
                return
            idx = int(arg) - 1
            if not (0 <= idx < len(favs)):
                await ctx.reply("Không tìm thấy bài hát ở vị trí đó.")
                return
            target = favs[idx]
            await db_manager.remove_music_favorite(uid, target["webpage_url"])
            await ctx.reply(f"🗑️ Đã xóa **{target['title']}** khỏi danh sách Yêu thích.")
            return

        if act in ("play", "phat"):
            if not ctx.guild:
                await ctx.reply("Lệnh phát nhạc chỉ dùng trong máy chủ Discord thôi cậu nhé!")
                return
            if not favs:
                await ctx.reply("❤️ Danh sách Yêu thích của cậu đang trống. Dùng `!fav add` hoặc bấm nút ❤️ trên bảng nhạc nhé!")
                return
            if not ctx.author.voice:
                await ctx.reply("Cậu vào kênh thoại trước rồi gõ `!fav play` nhé! 🌸")
                return
            vc = ctx.voice_client
            self.last_text_channel[ctx.guild.id] = ctx.channel
            if vc is None:
                await ctx.author.voice.channel.connect(timeout=20.0, reconnect=True)
            elif vc.channel != ctx.author.voice.channel:
                await vc.move_to(ctx.author.voice.channel)
            tracks = [self.build_lazy_track(r, ctx.author.mention, uid) for r in favs[:20]]
            added, first = await self.enqueue_tracks(ctx.guild.id, tracks, shuffle=False, start_if_idle=True)
            await ctx.reply(f"❤️ Đã nạp **{added} bài Yêu thích**! Bắt đầu với **{(first or {}).get('title', '')}**.")
            return

        if not favs:
            await ctx.reply("❤️ Danh sách Yêu thích của cậu đang trống. Bấm nút **❤️ Lưu** trên bảng nhạc hoặc gõ `!fav add` khi đang phát nhạc nhé!")
            return
        lines = [
            f"**{i}.** [{r['title']}]({r['webpage_url']}) — *{r.get('artist') or 'Không rõ'}*"
            for i, r in enumerate(favs[:15], start=1)
        ]
        embed = discord.Embed(title=f"❤️ List Yêu Thích Của {ctx.author.display_name}", description="\n".join(lines), color=0xFF8FB1)
        embed.set_footer(text="Dùng !fav play để phát • !fav add để lưu bài đang nghe • !fav remove <số>")
        await ctx.reply(embed=embed)

    @commands.command(name="autoplay", aliases=["radio", "ap"])
    async def autoplay(self, ctx):
        """Bật/tắt chế độ Autoplay / Radio tự phát bài cùng gu trên YouTube Music."""
        if not ctx.guild:
            await ctx.reply("Lệnh này chỉ dùng trong máy chủ Discord nhé cậu!")
            return
        new_state = not bool(self.autoplay_mode.get(ctx.guild.id, False))
        self.autoplay_mode[ctx.guild.id] = new_state
        await self.update_player_message(ctx.guild.id)
        if new_state:
            await ctx.reply("♾️ Đã **bật** chế độ Autoplay (Radio)! Hết hàng đợi Ayaka sẽ tự tìm bài cùng gu trên YouTube Music phát tiếp.")
        else:
            await ctx.reply("⏹️ Đã **tắt** chế độ Autoplay (Radio).")

    @commands.command(name="queue", aliases=["q", "hangdoi"])
    async def queue_cmd(self, ctx):
        """Xem danh sách bài hát sắp phát trong hàng đợi."""
        if not ctx.guild:
            await ctx.reply("Lệnh này chỉ dùng trong máy chủ Discord nhé cậu!")
            return
        current = self.current_song.get(ctx.guild.id)
        queue = self.get_queue(ctx.guild.id)
        if not current and not queue:
            await ctx.reply("🎵 Hàng đợi đang trống. Gõ `!play <bài>` hoặc `!playlist <ca sĩ>` nhé!")
            return
        lines = []
        if current:
            lines.append(f"▶️ **Đang phát:** {current.get('title')} `[{format_duration(current.get('duration', 0))}]`")
        if queue:
            lines.append("")
            for i, q in enumerate(queue[:12], start=1):
                lines.append(f"**{i}.** {q.get('title')} `[{format_duration(q.get('duration', 0))}]`")
            if len(queue) > 12:
                lines.append(f"*+ {len(queue) - 12} bài khác...*")
        embed = discord.Embed(title="🎶 Hàng Đợi Phát Nhạc", description="\n".join(lines), color=0x8ACBEB)
        await ctx.reply(embed=embed)

    @commands.command(name="shuffle", aliases=["tron"])
    async def shuffle_cmd(self, ctx):
        """Trộn ngẫu nhiên hàng đợi phát nhạc."""
        if not ctx.guild:
            return
        queue = self.get_queue(ctx.guild.id)
        if len(queue) < 2:
            await ctx.reply("Cần ít nhất **2 bài** trong hàng đợi mới trộn được cậu ạ.")
            return
        random.shuffle(queue)
        await self.update_player_message(ctx.guild.id)
        await ctx.reply(f"🔀 Đã trộn ngẫu nhiên **{len(queue)} bài** trong hàng đợi!")

    @commands.command(name="loop")
    async def loop_cmd(self, ctx, mode: str = ""):
        """Đổi chế độ lặp: `!loop [off|one|all]`."""
        if not ctx.guild:
            return
        m = (mode or "").strip().lower()
        if m in ("off", "tat", "0"):
            new_mode = 0
        elif m in ("one", "1", "bai", "track"):
            new_mode = 1
        elif m in ("all", "2", "queue", "list"):
            new_mode = 2
        else:
            new_mode = (self.loop_mode.get(ctx.guild.id, 0) + 1) % 3
        self.loop_mode[ctx.guild.id] = new_mode
        await self.update_player_message(ctx.guild.id)
        labels = {0: "Đã **tắt** lặp lại.", 1: "🔂 Đã bật lặp **1 bài hiện tại**.", 2: "🔁 Đã bật lặp **toàn bộ hàng đợi**."}
        await ctx.reply(labels[new_mode])

    @commands.command(name="volume", aliases=["vol"])
    async def volume_cmd(self, ctx, level: Optional[int] = None):
        """Xem hoặc đặt âm lượng nhạc (10–100%)."""
        if not ctx.guild:
            return
        if level is None:
            cur = int(round(self.volumes.get(ctx.guild.id, 1.0) * 100))
            await ctx.reply(f"🔊 Âm lượng hiện tại: **{cur}%**. Dùng `!volume <10-100>` để chỉnh.")
            return
        clamped = max(10, min(100, int(level)))
        new_vol = round(clamped / 100.0, 2)
        self.volumes[ctx.guild.id] = new_vol
        vc = ctx.voice_client
        if vc and vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = new_vol
        await self.update_player_message(ctx.guild.id)
        await ctx.reply(f"🔊 Đã đặt âm lượng nhạc: **{clamped}%**.")

    @commands.command(name="lyrics", aliases=["loibaihat"])
    async def lyrics(self, ctx):
        guild_id = ctx.guild.id
        if not self.is_playing.get(guild_id, False) or guild_id not in self.current_song:
            await ctx.reply("🎵 Hiện tại Ayaka không phát bài nhạc nào cả cậu ạ.")
            return

        current = self.current_song[guild_id]
        status_msg = await ctx.reply(f"🔍 Đang tìm lời bài hát **{current['title']}**...")

        synced_lrc = str(current.get('synced_lrc') or '').strip()
        lyrics_text = (
            strip_lrc_timestamps(synced_lrc)
            if synced_lrc
            else await self.fetch_lyrics(current.get('clean_title') or current['title'], current.get('artist', ''))
        )
        if not lyrics_text:
            await status_msg.edit(content="Tớ không tìm thấy lời bài hát chuẩn cho bản phối này! 😥")
            return

        if len(lyrics_text) > 3000:
            lyrics_text = lyrics_text[:3000] + "..."

        embed = discord.Embed(title=f"📜 {current['title']}", description=lyrics_text, color=discord.Color.blue())
        await status_msg.edit(content=None, embed=embed)


async def setup(bot):
    await bot.add_cog(MusicCog(bot))
