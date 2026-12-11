"""Make one ElevenLabs voice clip per scene: video/audio/<scene>.mp3.
Reads ELEVENLABS_API_KEY from .env (never printed). Optional: ELEVENLABS_VOICE_ID."""
import os
import sys

import requests
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(__file__))
from scenes import SCENES  # noqa: E402

load_dotenv(".env")
KEY = os.environ["ELEVENLABS_API_KEY"]
VOICE = os.getenv("ELEVENLABS_VOICE_ID", "XrExE9yKIg1WjnnlVkGX")  # "Matilda", professional and clear
OUT = "video/audio"
os.makedirs(OUT, exist_ok=True)

for name, text in SCENES:
    path = f"{OUT}/{name}.mp3"
    if os.path.exists(path):
        continue  # already made; delete the file to redo it
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128",
        headers={"xi-api-key": KEY, "Content-Type": "application/json"},
        json={"text": text, "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
        timeout=120)
    if r.status_code != 200:
        sys.exit(f"{name}: ElevenLabs error {r.status_code}: {r.text[:300]}")
    with open(path, "wb") as f:
        f.write(r.content)
    print("made", path)
