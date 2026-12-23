"""Where Maya saves files: the database and the call logs.

On your computer: this project folder.
On Vercel:        /tmp, the only folder it lets us write to. Vercel empties it often, so files there are temporary.
"""
import os
from pathlib import Path

DATA_DIR = Path("/tmp") if os.getenv("VERCEL") else Path(__file__).parent  # Vercel sets VERCEL=1 itself
