"""What happens if Sarvam credits run out during a PHONE call.

Maya's hearing, thinking and voice all use the same credits, so she can't even say sorry.
Instead we play a clip recorded earlier, save the caller's number and hang up.
A browser call has no phone number, so there we only end the call.
"""
import wave
from pathlib import Path

from loguru import logger
from pipecat.frames.frames import EndFrame, InputAudioRawFrame, OutputAudioRawFrame
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.utils.errors import ErrorCategory

from database import bank

SOUNDS = Path(__file__).parent.parent / "sounds"
CLIPS = {"en-IN": SOUNDS / "callback_en.wav", "hi-IN": SOUNDS / "callback_hi.wav"}
NO_CREDIT_WORDS = ("credits exhausted", "no credits", "insufficient_quota", "quota_exceeded")


def is_out_of_credits(error_frame) -> bool:
    """Read the message, not the number: Sarvam closes live audio with 1003 for several reasons."""
    text = str(error_frame.error).lower()
    return error_frame.category == ErrorCategory.QUOTA or any(w in text for w in NO_CREDIT_WORDS)


class NoCreditsFallback(FrameProcessor):
    """Sits between the microphone and the ears. Does nothing until credits run out."""

    def __init__(self, caller_number):
        super().__init__()
        self.caller_number = caller_number
        self.active = False

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        # Once active, stop sending audio to Sarvam. Otherwise: 50 errors a second.
        if self.active and isinstance(frame, InputAudioRawFrame):
            return
        await self.push_frame(frame, direction)

    async def start(self, worker, language):
        if self.active:  # many errors arrive for one cause; react to the first only
            return
        self.active = True

        if not self.caller_number:
            logger.error("OUT OF CREDITS. Browser call, so no number to call back. Ending the call.")
            await worker.queue_frames([EndFrame()])
            return

        bank.add_dropped_call(self.caller_number, language, reason="out_of_credits")
        clip = CLIPS.get(language, CLIPS["en-IN"])
        frames = []
        if clip.exists():
            with wave.open(str(clip)) as w:
                audio = OutputAudioRawFrame(w.readframes(w.getnframes()), w.getframerate(), w.getnchannels())
            audio.interruptible = False  # keep playing even if the caller says "hello? hello?"
            frames.append(audio)
            logger.error(f"OUT OF CREDITS. Playing {clip.name}, then ending the call.")
        else:
            logger.error(f"OUT OF CREDITS and {clip.name} is missing. Run: python scripts/make_clips.py")
        frames.append(EndFrame())  # hang up, after everything queued before it has played
        await worker.queue_frames(frames)
