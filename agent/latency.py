"""Records how long each step took before Maya replied.

During a call:   prints one line per reply, and adds a row to logs/latency.csv
After calls:     python -m agent.latency     shows the typical and slow times for each step
"""
import csv
import statistics
from datetime import datetime
from pathlib import Path

from loguru import logger
from pipecat.observers.user_bot_latency_observer import MeasuredFrom, UserBotLatencyObserver

LOGS = Path(__file__).parent.parent / "logs"
CSV_FILE = LOGS / "latency.csv"

# Pipecat splits the wait into small named parts. We group them into the steps of our diagram.
STEPS = {
    "end_of_speech": ("endpointing_wait", "turn_detection"),       # is the customer done? Silero + Smart Turn
    "saaras": ("transcription",),                                  # speech to text
    "sarvam_105b": ("llm_inference", "llm_tool_call"),             # both model calls, if a tool was used
    "tools": ("function_handler",),                                # our code in agent/tools.py
    "bulbul": ("sentence_aggregation", "speech_synthesis"),        # text to speech
}
COLUMNS = ["time", *STEPS, "other", "total"]


def split_into_steps(breakdown):
    row = {step: sum(part.duration_secs for part in breakdown.contributions if part.key in keys)
           for step, keys in STEPS.items()}
    row["other"] = max(0.0, breakdown.total_secs - sum(row.values()))
    row["total"] = breakdown.total_secs
    return row


def create_latency_observer():
    observer = UserBotLatencyObserver()

    @observer.event_handler("on_latency_breakdown")
    async def on_breakdown(observer, breakdown):
        if breakdown.measured_from == MeasuredFrom.CLIENT_CONNECTED:
            return  # the greeting: nobody had spoken yet, so it isn't a reply
        row = split_into_steps(breakdown)
        steps = " | ".join(f"{name} {seconds:.2f}" for name, seconds in row.items() if name != "total")
        logger.info(f"TOTAL WAIT {row['total']:.2f}s = {steps}")

        LOGS.mkdir(exist_ok=True)
        is_new = not CSV_FILE.exists()
        with open(CSV_FILE, "a", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS)
            if is_new:
                writer.writeheader()
            writer.writerow({"time": datetime.now().isoformat(timespec="seconds"),
                             **{name: round(seconds, 3) for name, seconds in row.items()}})

    return observer


def report():
    if not CSV_FILE.exists():
        print("No replies recorded yet. Make a call first.")
        return
    with open(CSV_FILE, newline="") as file:
        rows = list(csv.DictReader(file))
    print(f"{len(rows)} replies, in seconds\n\n{'step':<15}{'typical':>9}{'slow':>9}")
    for step in COLUMNS[1:]:
        times = sorted(float(row[step]) for row in rows)
        slow = times[min(len(times) - 1, int(len(times) * 0.95))]  # 95 of 100 replies are faster than this
        print(f"{step:<15}{statistics.median(times):>9.2f}{slow:>9.2f}")


if __name__ == "__main__":
    report()
