import yt_dlp
import json
import asyncio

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
    'quiet': False,
    'no_warnings': False,
    'default_search': 'auto',
    'source_address': '0.0.0.0',
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
    }
}

ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)

async def test_search(query):
    search_query = f"ytsearch1:{query}"
    print(f"Searching...")
    try:
        data = await asyncio.get_event_loop().run_in_executor(None, lambda: ytdl.extract_info(search_query, download=False))
        if 'entries' in data:
            print(f"Found {len(data['entries'])} entries")
            if len(data['entries']) > 0:
                print(f"First title: {data['entries'][0].get('title', 'NO TITLE').encode('ascii', 'ignore').decode()}")
            else:
                print("Entries list is empty.")
        else:
            print("No entries field in data.")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_search("never gonna give you up"))
