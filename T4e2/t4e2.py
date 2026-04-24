import discord
from discord.ext import commands
from discord import app_commands
import os
from dotenv import load_dotenv
import google.generativeai as genai
import yt_dlp
from gtts import gTTS
import asyncio
import imageio_ffmpeg
import random
import uuid
import json
import urllib.request
import urllib.parse

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
GEMINI_KEY = os.getenv('GEMINI_API_KEY')

if GEMINI_KEY and GEMINI_KEY != 'your_gemini_api_key_here':
    genai.configure(api_key=GEMINI_KEY)
    ai_model = genai.GenerativeModel('gemini-1.5-flash')
else:
    ai_model = None

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
bot = commands.Bot(command_prefix='!', intents=intents)

YTDL_OPTIONS = {
    'format': 'bestaudio/best',
    'extractaudio': True,
    'audioformat': 'mp3',
    'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': True,
    'nocheckcertificate': True,
    'ignoreerrors': False,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0',
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
    }
}

# Check for cookies.txt to bypass YouTube bot detection
if os.path.exists('cookies.txt'):
    YTDL_OPTIONS['cookiefile'] = 'cookies.txt'

ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)

# ----------------- FAVORITES DB -----------------
FAV_FILE = 'favorites.json'

def load_favorites():
    if os.path.exists(FAV_FILE):
        try:
            with open(FAV_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except: return {}
    return {}

def save_favorites(favs):
    try:
        with open(FAV_FILE, 'w', encoding='utf-8') as f:
            json.dump(favs, f, ensure_ascii=False, indent=4)
    except: pass

def add_favorite(user_id, title, query):
    favs = load_favorites()
    uid = str(user_id)
    if uid not in favs: favs[uid] = []
    
    for f in favs[uid]:
        if f['title'] == title: return False
    
    favs[uid].append({'title': title, 'query': query})
    save_favorites(favs)
    return True

# ----------------- PRAYER & TAFSIR LOGIC -----------------
async def get_prayer_embed(city: str):
    city_enc = urllib.parse.quote(city)
    url = f"http://api.aladhan.com/v1/timingsByAddress?address={city_enc}"
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
        if data['code'] == 200:
            timings = data['data']['timings']
            date = data['data']['date']['readable']
            embed = discord.Embed(title=f"🕋 مواقيت الصلاة: {city.title()}", description=f"تاريخ اليوم: {date}", color=0xFFD700)
            embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3034/3034177.png")
            embed.add_field(name="الفجر", value=timings['Fajr'], inline=True)
            embed.add_field(name="الشروق", value=timings['Sunrise'], inline=True)
            embed.add_field(name="الظهر", value=timings['Dhuhr'], inline=True)
            embed.add_field(name="العصر", value=timings['Asr'], inline=True)
            embed.add_field(name="المغرب", value=timings['Maghrib'], inline=True)
            embed.add_field(name="العشاء", value=timings['Isha'], inline=True)
            return embed
    except: pass
    return None

async def get_tafsir_embed(ayah: str):
    if not ai_model: return None
    try:
        prompt = f"أعطني بشكل مختصر وميسر جداً تفسيراً لهذه الآية أو الكلمة (بدون سياق فلسفي): '{ayah}'."
        response = ai_model.generate_content(prompt)
        embed = discord.Embed(title=f"📖 رفيق التفسير الذكي", description=f"**الآية:** {ayah}\n\n**الشرح والتفسير:**\n{response.text[:3900]}", color=0xFFD700)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3257/3257529.png")
        embed.set_footer(text="تم استخلاص التفسير عبر Gemini AI")
        return embed
    except: return None


# ----------------- MODALS -----------------
class PrayerModal(discord.ui.Modal, title='مواقيت الصلاة 🕋'):
    city_input = discord.ui.TextInput(label='اسم مدينتك أو دولتك', placeholder='مثال: الرياض، الجزائر، Cairo...')

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        embed = await get_prayer_embed(self.city_input.value)
        if embed: await interaction.followup.send(embed=embed)
        else: await interaction.followup.send("❌ عذراً، لم أتمكن من العثور على توقيت هذه المدينة.")

class TafsirModal(discord.ui.Modal, title='التفسير الذكي 📖'):
    ayah_input = discord.ui.TextInput(label='الآية للتوضيح والشرح', placeholder='اختر آية واستلهم معناها...', style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        embed = await get_tafsir_embed(self.ayah_input.value)
        if embed: await interaction.followup.send(embed=embed)
        else: await interaction.followup.send("❌ خطأ في الإتصال بمخادم الذكاء الاصطناعي.")


# ----------------- PLAY HELPERS -----------------
def create_music_embed(song_info, state, status="جاري التشغيل ▶️"):
    embed = discord.Embed(title=f"🎵 {song_info.get('title', 'Unknown')}", url=song_info.get('webpage_url', ''), color=0x3498db)
    if 'thumbnail' in song_info: embed.set_thumbnail(url=song_info['thumbnail'])
    
    duration = song_info.get('duration', 0)
    mins, secs = divmod(duration, 60) if duration else (0, 0)
    dur_str = f"**{mins:02d}:{secs:02d}**" if duration else "**بث مباشر 🔴**"
    
    embed.add_field(name="🔹 القناة", value=f"[{song_info.get('uploader', 'Unknown')}]({song_info.get('uploader_url', '')})", inline=True)
    embed.add_field(name="🔹 المدة", value=dur_str, inline=True)
    
    vol_str = f"{int(state.volume * 100)}%"
    if state.volume == 0: vol_str += " 🔇 (Mute)"
    elif state.volume > 1.0: vol_str += " 🔊 (Boosted)"
    else: vol_str += " 🔉"
    
    status_str = f"📊 **لوحة المؤشرات الحية:**\n"
    status_str += f"▫️ **مستوى الصوت:** {vol_str}\n"
    status_str += f"▫️ **نظام التكرار:** {'مُفعل 🔁' if state.loop else 'معطل ❌'}\n"
    status_str += f"▫️ **تأثيرات ديس جي:** {'Nightcore ⚡ ' if state.nightcore else 'أصلي (بدون تعديل)'}{'Bass Boost 🔊 ' if state.bass_boost else ''}"
    
    embed.description = status_str
    
    req_name = song_info.get('requester_name', 'Unknown')
    req_icon = song_info.get('requester_icon', '')
    embed.set_footer(text=f"{status} | طلب بواسطة: {req_name}", icon_url=req_icon)
    return embed

async def execute_search_and_play(interaction: discord.Interaction, query: str, context_title: str, is_live: bool = False, is_interaction_deferred: bool = False):
    try:
        if not is_interaction_deferred:
            await interaction.response.defer()
    except: pass 
    
    if getattr(interaction, 'user', None) and not getattr(interaction.user, 'voice', None):
        await interaction.followup.send(embed=discord.Embed(title="رفض أمني ⚠️", description="ادخل للغرفة الصوتية أولاً!", color=discord.Color.red()), ephemeral=True)
        return
        
    channel = interaction.user.voice.channel
    vc = interaction.guild.voice_client
    if not vc: vc = await channel.connect()
    else: await vc.move_to(channel)
    
    state = get_state(interaction.guild.id)
    state.vc = vc
    state.interaction_channel = interaction.channel

    loop = asyncio.get_event_loop()
    try:
        # Check if query is a URL or search
        if query.startswith('http'):
            search_query = query
        else:
            search_query = f"ytsearch1:{query}"
            
        data = await loop.run_in_executor(None, lambda: ytdl.extract_info(search_query, download=False))
        
        if not data:
            await interaction.followup.send("🏜️ يوتيوب لم يجد نتائج (البيانات فارغة).")
            return

        if 'entries' in data:
            if len(data['entries']) > 0:
                song_info = data['entries'][0]
            else:
                await interaction.followup.send("🏜️ يوتيوب لم يجد نتائج لهذه الكلمة.")
                return
        else:
            song_info = data # Case for direct URL

        song_info['requester_name'] = interaction.user.display_name
        song_info['requester_icon'] = interaction.user.display_avatar.url if interaction.user.display_avatar else ''
        if is_live: song_info['duration'] = 0 
        
        state.queue.append(song_info)
        
        if not vc.is_playing() and not vc.is_paused():
            await play_next(interaction.guild.id)
            tmp = await interaction.followup.send(embed=discord.Embed(title="جاري تجهيز المشغل ⚙️...", color=0x2b2d31))
            await asyncio.sleep(1)
            try: await tmp.delete()
            except: pass
        else:
            embed = discord.Embed(title=f"تمت الإضافة 📋 | {context_title}", description=f"✅ {song_info['title']}", color=0x2b2d31)
            embed.set_thumbnail(url=song_info.get('thumbnail', ''))
            await interaction.followup.send(embed=embed)
    except Exception as e:
        await interaction.followup.send(f"عطل 🛑: {e}")

# ----------------- MUSIC STATE -----------------
class MusicState:
    def __init__(self, guild_id):
        self.guild_id = guild_id
        self.queue = []
        self.current_song = None
        self.volume = 1.0
        self.loop = False
        self.bass_boost = False
        self.nightcore = False
        self.twenty_four_seven = False
        self.current_source = None
        self.vc = None
        self.interaction_channel = None
        self.dashboard_message = None

guild_states = {}

def get_state(guild_id):
    if guild_id not in guild_states: guild_states[guild_id] = MusicState(guild_id)
    return guild_states[guild_id]

async def refresh_dashboard_ui(interaction: discord.Interaction, state: MusicState, status="جاري التشغيل ▶️"):
    if not state.current_song: return
    embed = create_music_embed(state.current_song, state, status=status)
    view = MusicControlView(state.guild_id)
    try:
        if not interaction.response.is_done(): await interaction.response.edit_message(embed=embed, view=view)
        else: await interaction.message.edit(embed=embed, view=view)
    except: pass

async def update_dashboard(guild_id, status="جاري التشغيل ▶️"):
    state = get_state(guild_id)
    if not state.current_song: return
    
    try:
        activity_name = state.current_song.get('title', 'Media')[:100]
        await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name=activity_name))
    except: pass
    
    embed = create_music_embed(state.current_song, state, status=status)
    view = MusicControlView(guild_id)
    
    try:
        if state.dashboard_message: await state.dashboard_message.edit(embed=embed, view=view)
        elif state.interaction_channel: state.dashboard_message = await state.interaction_channel.send(embed=embed, view=view)
    except:
        state.dashboard_message = None
        if state.interaction_channel:
            try: state.dashboard_message = await state.interaction_channel.send(embed=embed, view=view)
            except: pass

async def play_next(guild_id):
    state = get_state(guild_id)
    vc = state.vc
    if getattr(state, 'last_tts_file', None) and os.path.exists(state.last_tts_file):
        try: os.remove(state.last_tts_file)
        except: pass
            
    if not vc or not vc.is_connected(): return

    if state.loop and state.current_song and not state.current_song.get('url', '').startswith('tts_'):
        state.queue.insert(0, state.current_song)
        
    if len(state.queue) == 0:
        state.current_song = None
        try:
            if state.dashboard_message:
                embed = discord.Embed(title="انتهت قائمة التشغيل ⏹️", description="لا يوجد مهام بالانتظار.", color=0x2b2d31)
                await state.dashboard_message.edit(embed=embed, view=None)
                state.dashboard_message = None
            if not getattr(vc, 'is_playing', lambda:True)() and vc.is_connected():
                await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name="Radio & Quran & Podcasts"))
        except: pass
        if not state.twenty_four_seven:
            await asyncio.sleep(60) 
            if not getattr(vc, 'is_playing', lambda:True)() and len(state.queue) == 0 and vc.is_connected():
                await vc.disconnect()
        return

    state.current_song = state.queue.pop(0)
    url = state.current_song['url']
    if url.startswith('tts_'): state.last_tts_file = url
        
    options = '-vn'
    af_filters = []
    if state.bass_boost: af_filters.append("bass=g=15")
    if state.nightcore: af_filters.append("asetrate=44100*1.25,aresample=44100,atempo=1/1.25")
    if af_filters: options += f' -af "{",".join(af_filters)}"'

    ffmpeg_opts = {'options': options}
    if not url.startswith('tts_'): ffmpeg_opts['before_options'] = '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5'

    try:
        audio_source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(url, executable=FFMPEG_EXE, **ffmpeg_opts), volume=state.volume
        )
        state.current_source = audio_source
        vc.play(audio_source, after=lambda e: asyncio.run_coroutine_threadsafe(play_next(guild_id), bot.loop))
        await update_dashboard(guild_id)
    except Exception as e:
        await play_next(guild_id)


# ----------------- UI VIEWS -----------------
class QuranSystemView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.selected_reciter = None
    @discord.ui.select(placeholder="1️⃣ اختر القارئ...", options=[discord.SelectOption(label=r, emoji="👳") for r in ["مشاري العفاسي", "عبدالباسط عبدالصمد", "ياسر الدوسري", "ماهر المعيقلي", "السديس", "سعد الغامدي", "المنشاوي"]], custom_id="qu_r")
    async def select_reciter(self, interaction: discord.Interaction, select: discord.ui.Select):
        self.selected_reciter = select.values[0]
        await interaction.response.send_message(f"✅ تم تحديد القارئ: **{self.selected_reciter}**.", ephemeral=True)
    @discord.ui.select(placeholder="2️⃣ التلاوة (السورة)...", options=[discord.SelectOption(label=f"سورة {s}", emoji="📖") for s in ["الفاتحة", "البقرة", "آل عمران", "الكهف", "مريم", "طه", "يس", "الرحمن", "الواقعة", "الملك"]], custom_id="qu_s")
    async def select_surah(self, interaction: discord.Interaction, select: discord.ui.Select):
        if not self.selected_reciter:
            await interaction.response.send_message("❌ الرجاء اختيار القارئ أولاً!", ephemeral=True)
            return
        await interaction.response.send_message("🔍 جاري التحضير...", ephemeral=True)
        await execute_search_and_play(interaction, f"{select.values[0]} بصوت {self.selected_reciter}", "نظام القرآن الكريم 🕌", is_interaction_deferred=True)

class RadioSelectView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.select(placeholder="📻 محطات البث الحي العالمية...", options=[discord.SelectOption(label=k, value=v, emoji="📡") for k,v in {"إذاعة القرآن الكريم🕋": "قناة القرآن الكريم بث مباشر", "السُنة النبوية🕌": "قناة السنة النبوية بث مباشر", "أذكار الصباح 24/7🕋": "اذكار الصباح والمساء بث مباشر", "الشيخ الشعراوي📖": "الشيخ الشعراوي مباشر", "قناة الجزيرة📰": "Al Jazeera Arabic Live", "BBC News🌍": "bbc news live", "استرخاء المطر 🌧️": "heavy rain sounds sleep live no music"}.items()], custom_id="ra_s")
    async def select_radio(self, interaction: discord.Interaction, select: discord.ui.Select):
        query = select.values[0]
        await interaction.response.send_message("📡 جاري الاتصال...", ephemeral=True)
        await execute_search_and_play(interaction, query, "راديو البث المباشر 📻", is_live=True, is_interaction_deferred=True)

class PodcastSelectView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.select(placeholder="🎙️ البودكاست المشهور...", options=[discord.SelectOption(label=k, value=v, emoji="🎧") for k,v in {"فنجان ثمانية☕": "بودكاست فنجان", "بدون ورق🎙️": "بودكاست بدون ورق", "Joe Rogan 🇺🇸": "joe rogan podcast", "بودكاست وعي💡": "بودكاست وعي"}.items()], custom_id="po_s")
    async def select_podcast(self, interaction: discord.Interaction, select: discord.ui.Select):
        await interaction.response.send_message("🎙️ جاري البحث...", ephemeral=True)
        await execute_search_and_play(interaction, select.values[0], "بودكاست 🎙️", is_interaction_deferred=True)

class FavoritesUI(discord.ui.View):
    def __init__(self, user_favs):
        super().__init__(timeout=None)
        options = [discord.SelectOption(label=f['title'][:98], value=f['query'][:100], emoji="⭐️") for f in user_favs[-25:]]
        select = discord.ui.Select(placeholder="اختر مقطعك المفضل...", options=options, custom_id="fav_select")
        select.callback = self.select_callback
        self.add_item(select)
    async def select_callback(self, interaction: discord.Interaction):
        await interaction.response.send_message("⭐️ استدعاء المفضلة...", ephemeral=True)
        await execute_search_and_play(interaction, self.children[0].values[0], "مكتبتك المفضلات ⭐️", is_interaction_deferred=True)

class MusicControlView(discord.ui.View):
    def __init__(self, guild_id):
        super().__init__(timeout=None)
        self.guild_id = guild_id
        state = get_state(guild_id)
        for c in self.children:
            if c.custom_id == "mc_loop": c.style = discord.ButtonStyle.success if state.loop else discord.ButtonStyle.secondary
            if c.custom_id == "mc_bass": c.style = discord.ButtonStyle.primary if state.bass_boost else discord.ButtonStyle.secondary
            if c.custom_id == "mc_nightcore": c.style = discord.ButtonStyle.primary if state.nightcore else discord.ButtonStyle.secondary
            if c.custom_id == "mc_247": c.style = discord.ButtonStyle.success if state.twenty_four_seven else discord.ButtonStyle.secondary

    @discord.ui.button(label="Play/Pause", style=discord.ButtonStyle.blurple, emoji="⏯️", custom_id="mc_playpause", row=0)
    async def play_pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        state = get_state(self.guild_id)
        if vc and vc.is_paused(): vc.resume(); await refresh_dashboard_ui(interaction, state, "▶️")
        elif vc and vc.is_playing(): vc.pause(); await refresh_dashboard_ui(interaction, state, "⏸️")
        else: await interaction.response.send_message("لا يوجد تشغيل.", ephemeral=True)

    @discord.ui.button(label="Skip", style=discord.ButtonStyle.secondary, emoji="⏭️", custom_id="mc_skip", row=0)
    async def skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        if vc: get_state(self.guild_id).loop = False; vc.stop(); await interaction.response.defer()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger, emoji="🛑", custom_id="mc_stop", row=0)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        state = get_state(self.guild_id)
        state.queue.clear(); state.loop = False
        if vc: vc.stop()
        await interaction.response.send_message("إخلاء المشغل 🛑", ephemeral=True)

    @discord.ui.button(label="Vol -", style=discord.ButtonStyle.secondary, emoji="🔉", custom_id="mc_voldn", row=1)
    async def vol_down(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.volume = max(0.0, state.volume - 0.2)
        if state.current_source: state.current_source.volume = state.volume
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="Vol +", style=discord.ButtonStyle.secondary, emoji="🔊", custom_id="mc_volup", row=1)
    async def vol_up(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.volume = min(2.0, state.volume + 0.2)
        if state.current_source: state.current_source.volume = state.volume
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="Looping", style=discord.ButtonStyle.secondary, emoji="🔁", custom_id="mc_loop", row=1)
    async def toggle_loop(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.loop = not state.loop
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="Lyrics", style=discord.ButtonStyle.primary, emoji="📝", custom_id="mc_lyr", row=1)
    async def show_lyrics(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not ai_model: return await interaction.response.send_message("الذكاء غير مفعل", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        try:
            res = ai_model.generate_content(f"Lyrics/Summary for: '{get_state(self.guild_id).current_song['title']}'.")
            await interaction.followup.send(embed=discord.Embed(title="📝", description=res.text[:3990]), ephemeral=True)
        except: await interaction.followup.send("❌ خلل", ephemeral=True)

    @discord.ui.button(label="Shuffle", style=discord.ButtonStyle.blurple, emoji="🔀", custom_id="mc_shf", row=2)
    async def shuffle_queue(self, interaction: discord.Interaction, button: discord.ui.Button):
        random.shuffle(get_state(self.guild_id).queue); await interaction.response.send_message("🔀 تم تخبيط القائمة", ephemeral=True)

    @discord.ui.button(label="Queue", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="mc_queue", row=2)
    async def show_queue(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id)
        if not state.queue: return await interaction.response.send_message("القائمة فارغة.", ephemeral=True)
        q_text = "\n".join([f"{i+1}. {s['title'][:50]}" for i, s in enumerate(state.queue[:10])])
        await interaction.response.send_message(f"📋 **قائمة الانتظار (أول 10):**\n{q_text}", ephemeral=True)

    @discord.ui.button(label="Clear", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="mc_clear", row=2)
    async def clear_queue(self, interaction: discord.Interaction, button: discord.ui.Button):
        get_state(self.guild_id).queue.clear()
        await interaction.response.send_message("🗑️ تم مسح القائمة بنجاح.", ephemeral=True)

    @discord.ui.button(label="Mute Lock", style=discord.ButtonStyle.secondary, emoji="🔇", custom_id="mc_mute", row=3)
    async def mute_lock(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id)
        state.volume = 0.0 if state.volume > 0 else 1.0
        if state.current_source: state.current_source.volume = state.volume
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="Bass Boost", style=discord.ButtonStyle.secondary, emoji="🔊", custom_id="mc_bass", row=3)
    async def bass_boost(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.bass_boost = not state.bass_boost
        vc = interaction.guild.voice_client
        if vc and vc.is_playing() and state.current_song: state.queue.insert(0, state.current_song); vc.stop()
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="Nightcore", style=discord.ButtonStyle.secondary, emoji="⚡", custom_id="mc_nightcore", row=3)
    async def nightcore(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.nightcore = not state.nightcore
        vc = interaction.guild.voice_client
        if vc and vc.is_playing() and state.current_song: state.queue.insert(0, state.current_song); vc.stop()
        await refresh_dashboard_ui(interaction, state)

    @discord.ui.button(label="24/7 Mode", style=discord.ButtonStyle.secondary, emoji="⏰", custom_id="mc_247", row=4)
    async def auto_247(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = get_state(self.guild_id); state.twenty_four_seven = not state.twenty_four_seven; await refresh_dashboard_ui(interaction, state)


# ----------------- MASTER HUB UI -----------------
class MasterHubView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        
    @discord.ui.button(label="القرآن الكريم", style=discord.ButtonStyle.success, emoji="🕌", custom_id="hub_q", row=0)
    async def hub_quran(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=discord.Embed(title="🕌 القرآن", color=0xFFD700), view=QuranSystemView(), ephemeral=True)

    @discord.ui.button(label="محطات الراديو", style=discord.ButtonStyle.danger, emoji="📻", custom_id="hub_r", row=0)
    async def hub_radio(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=discord.Embed(title="📻 الراديو", color=0xE74C3C), view=RadioSelectView(), ephemeral=True)

    @discord.ui.button(label="البودكاست الشامل", style=discord.ButtonStyle.primary, emoji="🎙️", custom_id="hub_p", row=0)
    async def hub_podcast(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=discord.Embed(title="🎙️ البودكاست", color=0x3498DB), view=PodcastSelectView(), ephemeral=True)

    @discord.ui.button(label="أوقات الصلاة", style=discord.ButtonStyle.secondary, emoji="🕋", custom_id="hub_pr", row=1)
    async def hub_prayer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(PrayerModal())

    @discord.ui.button(label="التفسير الذكي", style=discord.ButtonStyle.secondary, emoji="📖", custom_id="hub_t", row=1)
    async def hub_tafsir(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TafsirModal())

    @discord.ui.button(label="مفضلتي ⭐️", style=discord.ButtonStyle.secondary, emoji="⭐️", custom_id="hub_f", row=1)
    async def hub_favorites(self, interaction: discord.Interaction, button: discord.ui.Button):
        favs = load_favorites().get(str(interaction.user.id), [])
        if not favs: await interaction.response.send_message("مكتبتك فارغة ⭐️", ephemeral=True)
        else: await interaction.response.send_message("مكتبة مفضلاتك ⭐️", view=FavoritesUI(favs), ephemeral=True)

@bot.tree.command(name='hub', description='اللوحة الشاملة التي تغنيك عن أي أمر آخر (نظام SOKI OS)')
async def master_hub(interaction: discord.Interaction):
    embed = discord.Embed(title="🎛️ مركز التحكم الشامل (Soki OS Hub)", description="أهلاً بك في نظام التحكم المركزي. من هنا يمكنك بنقرة زر فتح أي قسم واستخدام ميزات البوت الخارقة للعادة، استعرض الأقسام من الأزرار بالأسفل لتجربة لا تعوض.", color=0x2b2d31)
    embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3257/3257529.png")
    await interaction.response.send_message(embed=embed, view=MasterHubView())

# ----------------- OVERKILL QUIZ SYSTEM -----------------
class QuizView(discord.ui.View):
    def __init__(self, answer_idx, options):
        super().__init__(timeout=60)
        self.answer_idx = answer_idx
        for i, opt in enumerate(options):
            btn = discord.ui.Button(label=str(opt)[:80], custom_id=f"qz_{i}", style=discord.ButtonStyle.secondary)
            btn.callback = self.make_callback(i)
            self.add_item(btn)

    def make_callback(self, idx):
        async def callback(interaction: discord.Interaction):
            for c in self.children: c.disabled = True
            self.children[self.answer_idx].style = discord.ButtonStyle.success
            if idx == self.answer_idx:
                await interaction.response.edit_message(content=f"🎉 إجابة صحيحة من العبقري {interaction.user.mention}!", view=self)
            else:
                self.children[idx].style = discord.ButtonStyle.danger
                await interaction.response.edit_message(content=f"❌ إجابة خاطئة {interaction.user.mention}! الصح كان باللون الأخضر.", view=self)
        return callback

@bot.tree.command(name='quiz', description='تحدي مسابقة ذكاء اصطناعي حصري ومباشر (أسئلة عامة أو إسلامية) 🏆')
async def ai_quiz(interaction: discord.Interaction):
    if not ai_model: return await interaction.response.send_message("الذكاء غير مفعل.", ephemeral=True)
    await interaction.response.defer()
    try:
        res = ai_model.generate_content('ولد سؤال ثقافي أو إسلامي متقدم مع خيارات بشكل صلب JSON فقط بدون تنسيق نص: {"question": "السؤال", "options": ["أ", "ب", "ج", "د"], "correct_index": 0}')
        data = json.loads(res.text.strip().replace('```json', '').replace('```', ''))
        embed = discord.Embed(title="🏆 تحدي العقول (Gemini AI Question)", description=f"**{data['question']}**\nاختر الإجابة الصحيحة بالأسفل:", color=0x3498db)
        await interaction.followup.send(embed=embed, view=QuizView(data['correct_index'], data['options']))
    except: await interaction.followup.send("❌ فشل في توليد السؤال حالياً.")

# ----------------- MP3 DOWNLOAD SYSTEM -----------------
@bot.tree.command(name='download', description='تنزيل مقطع من يوتيوب كملف صوتي MP3 📥')
async def download_mp3(interaction: discord.Interaction, query: str):
    await interaction.response.defer(ephemeral=False)
    tmp_name = f"dl_{uuid.uuid4().hex[:8]}.mp3"
    opts = {'format': 'bestaudio/best', 'outtmpl': tmp_name, 'extractaudio': True, 'audioformat': 'mp3', 'noplaylist': True, 'quiet': True, 'max_filesize': 25000000}
    try:
        await interaction.followup.send("📥 جاري تحميل المقطع من المخدم قد يستغرق دقيقة...")
        def _dl():
            with yt_dlp.YoutubeDL(opts) as y: y.download([f"ytsearch:{query}"])
        await asyncio.get_event_loop().run_in_executor(None, _dl)
        
        target_f = ""
        for f in os.listdir('.'):
            if f.startswith(tmp_name.replace('.mp3', '')): target_f = f; break
            
        if os.path.exists(target_f):
            if os.path.getsize(target_f) < 24000000:
                await interaction.channel.send(f"✅ تمت المعالجة {interaction.user.mention}", file=discord.File(target_f))
            else: await interaction.channel.send("❌ ملف ضخم جداً للديسكورد.")
            os.remove(target_f)
        else: await interaction.channel.send("❌ فشل التنزيل.")
    except Exception as e:
        await interaction.channel.send("❌ خطأ أمان.")

# ----------------- REGULAR COMMANDS -----------------
@bot.tree.command(name='play', description='المشغل الذكي لسماع الأغاني')
async def play_a(i: discord.Interaction, q: str): await execute_search_and_play(i, q, "المشغل الموسيقي")
@bot.tree.command(name='quran', description='لوحة القرآن')
async def qa(i: discord.Interaction): await i.response.send_message(embed=discord.Embed(title="🕌 القرآن",color=0xFFD700), view=QuranSystemView())
@bot.tree.command(name='radio', description='لوحة الراديو')
async def rq(i: discord.Interaction): await i.response.send_message(embed=discord.Embed(title="📻 الراديو",color=0x2b2d31), view=RadioSelectView())
@bot.tree.command(name='podcast', description='البودكاست')
async def pp(i: discord.Interaction): await i.response.send_message(view=PodcastSelectView())
@bot.tree.command(name='favorites', description='مفضلاتك')
async def fq(i: discord.Interaction): await i.response.send_message(view=FavoritesUI(load_favorites().get(str(i.user.id), [])))
@bot.tree.command(name='prayer', description='مواقيت الصلاة')
async def ps(i: discord.Interaction, city: str):
    await i.response.defer()
    e = await get_prayer_embed(city)
    if e: await i.followup.send(embed=e)
@bot.tree.command(name='tafsir', description='تفسير قرآن آية')
async def ts(i: discord.Interaction, ayah: str):
    await i.response.defer()
    e = await get_tafsir_embed(ayah)
    if e: await i.followup.send(embed=e)
@bot.tree.command(name='say', description='انطاق بوت')
async def sy(i: discord.Interaction, text: str):
    await i.response.defer(ephemeral=False)
    if not i.user.voice: return await i.followup.send("الغرفة أولاً")
    f = f"tts_{uuid.uuid4().hex[:8]}.mp3"; gTTS(text=text, lang='ar').save(f)
    get_state(i.guild.id).queue.append({'title': f'رسالة: {text[:40]}', 'url': f, 'duration': 0})
    await i.followup.send(embed=discord.Embed(title="🗣️ مُجدول"))
    vc = i.guild.voice_client
    if vc and not vc.is_playing() and not vc.is_paused(): await play_next(i.guild.id)
    elif not vc: 
        vc = await i.user.voice.channel.connect(); get_state(i.guild.id).vc = vc; get_state(i.guild.id).interaction_channel = i.channel; await play_next(i.guild.id)

@bot.tree.command(name='ai', description='شات ذكي')
async def ac(i: discord.Interaction, p: str):
    await i.response.defer(); await i.followup.send(ai_model.generate_content(p).text[:2000])

@bot.command()
@commands.is_owner()
async def sync(ctx):
    """Command to manually sync slash commands"""
    try:
        synced = await bot.tree.sync()
        await ctx.send(f"✅ تم مزامنة {len(synced)} أمر بنجاح! قد تستغرق دقيقة لتظهر للجميع.")
    except Exception as e:
        await ctx.send(f"❌ فشل المزامنة: {e}")

@bot.event
async def on_ready():
    print("--------------------------------------------------")
    print(f'✅ تمت عملية تسجيل الدخول بنجاح!')
    print(f'🤖 اسم البوت: {bot.user.name}')
    print(f'🆔 معرف البوت: {bot.user.id}')
    print("--------------------------------------------------")
    try:
        print("🔍 جاري مزامنة الأوامر (Slash Commands)...")
        synced = await bot.tree.sync()
        print(f"✅ تم مزامنة {len(synced)} أمر!")
    except Exception as e:
        print(f"❌ فشل مزامنة الأوامر: {e}")
    print("🚀 SOKI OS MASTER HUB IS READY!")
    print("--------------------------------------------------")
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name="Radio & Quran & Podcasts"))

if __name__ == "__main__":
    bot.run(TOKEN)
