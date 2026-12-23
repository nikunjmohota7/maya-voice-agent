"""Keeps Maya's voice in the same language as the customer.

Saaras only reports which language it heard. Bulbul has to be told which language to speak.
This file passes that on. If Bulbul can't speak the language, the voice goes to English.
"""
from loguru import logger
from pipecat.frames.frames import TranscriptionFrame, TTSUpdateSettingsFrame
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.services.sarvam.tts import SarvamTTSService

# Languages bulbul:v4-flash can speak.
VOICE_LANGUAGES = {"en-IN", "hi-IN", "bn-IN", "gu-IN", "kn-IN", "mr-IN", "pa-IN", "ta-IN", "te-IN"}


class MatchCustomerLanguage(FrameProcessor):
    """Sits right after speech-to-text, which tells us the language of each sentence."""

    def __init__(self):
        super().__init__()
        self.current = "en-IN"  # the greeting is in English

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)

        if isinstance(frame, TranscriptionFrame) and frame.language:
            # Not every language Saaras understands can be spoken by Bulbul (Malayalam, for example).
            wanted = frame.language if frame.language in VOICE_LANGUAGES else "en-IN"
            long_enough = len(frame.text.split()) >= 3  # "ok" or "yes" is too short to judge
            if wanted != self.current and long_enough:
                logger.info(f"Customer language: {frame.language}. Maya's voice: {self.current} -> {wanted}")
                self.current = wanted
                await self.push_frame(TTSUpdateSettingsFrame(delta=SarvamTTSService.Settings(language=wanted)))

        await self.push_frame(frame, direction)  # always pass the frame on
