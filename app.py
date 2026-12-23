"""The live link: serves the web page and carries each call over a WebSocket. Vercel runs this file.

On your computer, use  python bot.py  instead. Both run the same Maya, from bot.py.
"""
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from pipecat.runner.types import WebSocketRunnerArguments

from bot import bot

PAGE = Path(__file__).parent / "web" / "index.html"
MAX_CALL_SECONDS = 280  # Vercel's free plan stops everything at 300, so we end the call first

app = FastAPI()


@app.get("/")
def page():
    return FileResponse(PAGE)


@app.websocket("/api/ws")
async def call(websocket: WebSocket):
    await websocket.accept()
    await bot(WebSocketRunnerArguments(websocket=websocket, transport_type="websocket",
                                       body={"max_seconds": MAX_CALL_SECONDS}))
