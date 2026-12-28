"""
MAYA: a credit card voice agent on Sarvam's stack.

One conversation turn, in order:
  your microphone  ->  Saaras (speech -> text)  ->  Sarvam-105B (writes the reply, may use a tool)
  ->  Bulbul (text -> speech)  ->  your speaker

Run:  python bot.py      then open http://localhost:7860 in Chrome and click Connect.

See README.md for what every other file does.
"""
import asyncio
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

from pipecat.audio.mixers.soundfile_mixer import SoundfileMixer
from pipecat.frames.frames import EndFrame, LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.services.sarvam.stt import SarvamSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.workers.runner import WorkerRunner

from agent.fallback import NoCreditsFallback, is_out_of_credits
from agent.language import MatchCustomerLanguage
from agent.latency import create_latency_observer
from agent.tools import ALL_TOOLS
from database import bank
from settings import DATA_DIR

load_dotenv()  # reads SARVAM_API_KEY from the .env file
KEY = os.getenv("SARVAM_API_KEY")

HERE = Path(__file__).parent

# Maya's instructions, with the card list filled in from the database, so it is kept in one place only.
CARD_LIST = "\n".join(f"- {card['name']}: {card['best_for']}." for card in bank.all_cards())
SYSTEM_PROMPT = (HERE / "agent" / "prompt.md").read_text(encoding="utf-8").replace("{{CARDS}}", CARD_LIST)

# Change these in .env, without touching the code.
VOICE = os.getenv("VOICE") or "kavya_hi_conversational"
BACKGROUND_VOLUME = float(os.getenv("BACKGROUND_VOLUME") or 0.3)  # 0 = silent, 1 = loud

SILENCE_SECONDS = 15  # hang up if the customer says nothing for this long after Maya speaks


async def bot(runner_args: RunnerArguments):
    # Keep everything Terminal prints for this call in its own file, so it can be checked later.
    log_file = logger.add(DATA_DIR / "logs" / f"call_{datetime.now():%Y-%m-%d_%H-%M-%S}.log", level="DEBUG")

    # 1. EARS + MOUTH CONNECTION: carries audio between the browser and this program.
    #    The mixer adds quiet office sound under Maya's voice, and between her replies.
    office = SoundfileMixer(sound_files={"office": str(HERE / "sounds" / "office.wav")},
                            default_sound="office", volume=BACKGROUND_VOLUME) if BACKGROUND_VOLUME else None
    transport = await create_transport(runner_args, audio_out_mixer=office)

    # The number Maya called, if this is a phone call. A browser call has none, so to rehearse
    # one, put TEST_CALLER_NUMBER=9999999999 in .env.
    call = runner_args.call_data
    customer_number = (call and call.to_number) or os.getenv("TEST_CALLER_NUMBER")
    fallback = NoCreditsFallback(customer_number)
    language = MatchCustomerLanguage()

    # 2. EARS: speech -> text. language=None means "detect the language automatically".
    #    codemix writes Hinglish the way people do: Hindi words in Hindi script, English words in English.
    stt = SarvamSTTService(api_key=KEY, mode="codemix", settings=SarvamSTTService.Settings(model="saaras:v4", language=None))

    # 3. BRAIN: writes the reply. "low" reasoning = faster replies, still reliable.
    llm = SarvamLLMService(api_key=KEY, settings=SarvamLLMService.Settings(model="sarvam-105b", reasoning_effort="low"))

    # 4. MOUTH: text -> speech. en-IN is only the STARTING language, for the greeting.
    #    agent/language.py switches it once the customer speaks.
    tts = SarvamTTSService(api_key=KEY, settings=SarvamTTSService.Settings(
        model="bulbul:v4-flash", voice=VOICE, language="en-IN"))

    # 5. MEMORY: the conversation so far, starting with the instructions and the tools she may use.
    context = LLMContext(messages=[{"role": "system", "content": SYSTEM_PROMPT}], tools=ALL_TOOLS)
    user_memory, assistant_memory = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(user_idle_timeout=SILENCE_SECONDS))

    # 6. THE PIPELINE: audio flows through these steps, top to bottom, every turn.
    pipeline = Pipeline([
        transport.input(),   # audio in from the browser
        fallback,            # does nothing, unless credits run out
        stt,                 # speech -> text
        language,            # switch Maya's voice to the customer's language
        user_memory,         # add what the customer said to the conversation
        llm,                 # write the reply
        tts,                 # text -> speech
        transport.output(),  # audio out to the browser
        assistant_memory,    # add what Maya said to the conversation
    ])

    # The latency observer times each step from "customer stops talking" to "Maya starts talking".
    worker = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=True),
                            observers=[create_latency_observer()],
                            app_resources={"language": language, "mobile": customer_number})  # for the tools

    connected = asyncio.Event()

    # Runs on every error from any station. We act only on "no credits".
    @worker.event_handler("on_pipeline_error")
    async def on_error(worker, frame):
        if is_out_of_credits(frame) and not fallback.active:
            await connected.wait()  # an error can arrive before the caller can hear us
            await fallback.start(worker, language.current)

    @transport.event_handler("on_client_connected")
    async def on_connect(transport, client):
        logger.info("Customer connected — Maya speaks first")
        connected.set()
        if os.getenv("SIMULATE_NO_CREDITS") == "yes":  # rehearsal: pretend credits are gone
            await stt.push_error("SIMULATED: Credits exhausted")
            return
        context.add_message({"role": "user", "content": "The customer has just picked up your call. In English, say you are Maya, an AI card advisor from Lumen Bank, that you'd like to recommend a credit card for them, and ask if this is a good time."})
        await worker.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_disconnect(transport, client):
        logger.info("Customer left — ending the call")
        await worker.cancel()

    # Maya hangs up herself with the end_call tool. This is the backup, so a finished call never stays open.
    @user_memory.event_handler("on_user_turn_idle")
    async def on_silence(user_memory):
        logger.info(f"Nobody spoke for {SILENCE_SECONDS}s — ending the call")
        await worker.queue_frames([EndFrame()])

    # Optional time limit. Only app.py sets it, because Vercel stops everything at 300 seconds.
    async def end_call_after(seconds):
        await asyncio.sleep(seconds)
        logger.info(f"Time limit of {seconds}s reached — ending the call")
        await worker.queue_frames([EndFrame()])  # hang up once Maya has finished her sentence
        await asyncio.sleep(10)
        await worker.cancel()  # still talking: stop now

    max_seconds = (runner_args.body or {}).get("max_seconds")
    timer = asyncio.create_task(end_call_after(max_seconds)) if max_seconds else None

    runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
    await runner.run(worker)
    if timer:
        timer.cancel()
    logger.remove(log_file)


if __name__ == "__main__":
    from pipecat.runner.run import main
    main()
