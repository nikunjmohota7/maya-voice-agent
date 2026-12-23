"""Run once, while you have credits:  python scripts/make_clips.py
Records the two "we'll call you back" clips that agent/fallback.py plays."""
import base64
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()
LINES = {
    "en": ("en-IN", "I'm sorry, we're having a technical problem on our side. "
                    "Our team will call you back on this number. Thank you for your patience."),
    "hi": ("hi-IN", "माफ़ कीजिए, हमारी तरफ़ से एक तकनीकी समस्या आ गई है। "
                    "हमारी टीम आपको इसी नंबर पर वापस कॉल करेगी। आपके धैर्य के लिए धन्यवाद।"),
}
folder = Path(__file__).parent.parent / "sounds"

for name, (language, text) in LINES.items():
    reply = httpx.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={"api-subscription-key": os.getenv("SARVAM_API_KEY") or ""},
        json={"text": text, "language_code": language, "model": "bulbul:v4-flash",
              "speaker": os.getenv("VOICE") or "kavya_hi_conversational", "speech_sample_rate": 24000},
        timeout=60,
    )
    if reply.status_code != 200:
        raise SystemExit(f"Sarvam said {reply.status_code}: {reply.text}")
    path = folder / f"callback_{name}.wav"
    path.write_bytes(base64.b64decode(reply.json()["audios"][0]))
    print("Saved", path)
