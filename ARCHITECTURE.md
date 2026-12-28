# Architecture

![How Maya works](architecture.png)

## Two ways to run

Both use the same `bot.py`, so Maya behaves the same. Only the way in differs.

| | On your computer | Live link (Vercel) |
|---|---|---|
| Start | `python bot.py` | `app.py` |
| Audio | WebRTC, on Pipecat's own page | WebSocket at `/api/ws`, on `web/index.html` |
| Audio format | Chosen by WebRTC | 16 kHz from the microphone, 24 kHz back, in Pipecat's protobuf messages |
| Database and logs | This folder | `/tmp`, so leads are temporary. `settings.py` decides |
| Embedding model | Downloaded on first start | Added while building, by `scripts/download_model.py` |
| Time limit | None | 280 seconds. If Maya is speaking, she gets up to 10 seconds to finish |

If the embedding model fails to load, both use word search (BM25) only, and the log says `word-only search`.

## What happens when the customer...

| Situation | What happens | Where |
|---|---|---|
| asks about a fee or policy | The model calls the search, gets 3 sections and answers from them. This takes two model calls | `agent/tools.py`, `knowledge/search.py` |
| says it's a bad time | Maya asks once if they'd like a callback | `agent/prompt.md` |
| says no | Maya thanks them and hangs up. The call is saved in the `leads` table as `not_interested`, with the number she called. A browser call has no number | `agent/tools.py`, `database/bank.sql` |
| asks which card they can get | Maya collects age, work type, income and CIBIL score. Code applies the rules | `agent/tools.py`, `database/bank.py` |
| doesn't know their CIBIL score | Cards that fit their age and income are marked "may qualify". Maya offers to save their details, and the bank checks the score | `agent/tools.py` |
| has no credit history | Only Lumen Secure is offered | `agent/tools.py` |
| agrees to apply | The lead is saved with the call's language. If the number or consent is missing, the tool refuses and Maya asks for it | `agent/tools.py`, `database/bank.py` |
| changes language | Saaras detects it, and `language.py` tells Bulbul to switch, after a sentence of 3 or more words | `agent/language.py` |
| speaks a language Bulbul can't, such as Malayalam | Maya says she understands it but can't speak it, and continues in English | `agent/language.py`, `agent/prompt.md` |
| interrupts | Silero hears speech and Pipecat stops Maya | `bot.py` |
| asks something the PDFs don't cover | Maya is told to say she isn't sure and offer a callback | `agent/prompt.md`, `agent/tools.py` |
| is finished: says bye or needs nothing else | Maya says goodbye and hangs up. If she doesn't, 15 seconds of silence ends the call | `agent/tools.py`, `bot.py` |
| shares an OTP or card number | Maya is told to stop them | `agent/prompt.md` |
| is on the phone when credits run out | A recorded message plays, the number is saved and the call ends. Rehearsed only: no phone line is connected yet | `agent/fallback.py` |

## Checking latency

Every reply prints one line, which adds up to the wait the customer felt. The numbers here are only an example:

```
TOTAL WAIT 2.44s = end_of_speech 0.30 | saaras 0.30 | sarvam_105b 1.49 | tools 0.02 | bulbul 0.30 | other 0.03
```

After a few calls, `python -m agent.latency` shows the typical and slow time for each step. "Slow" means about 95 of 100 replies were faster.

| If this step is slow | Likely reason | What to try |
|---|---|---|
| `end_of_speech` | Waiting to be sure the customer has finished | Shorten the silence setting, but too short cuts people off |
| `saaras` | Network, or a long sentence | Host closer to Sarvam's servers |
| `sarvam_105b` | Long prompt or conversation, or a tool that needs a second model call | Shorten the prompt, summarise old turns, try a smaller model |
| `tools` | Slow database or search | Time each tool on its own |
| `bulbul` | Long first sentence | Shorter sentences, or check the network |
| `other` | Passing data between steps, or a busy server | A bigger server |

## Finding what broke

Each call has its own file in `logs/`. Search it for `ERROR` first and read the **first** one, because later errors often repeat it. Then follow the call in order:

| What the customer noticed | Look in the log for | Likely step |
|---|---|---|
| Maya is silent | `ERROR`, then `Credits exhausted`, `403` or `429` | Sarvam: credits, key or rate limit |
| She misheard | The transcript of what the customer said | Saaras, or a noisy line |
| Wrong language or accent | `Customer language` | `agent/language.py` |
| Wrong fee or policy | `TOOL search_bank_documents`: is the right section there? | No: `knowledge/search.py`. Yes: the model or `agent/prompt.md` |
| Wrong card suggested | `TOOL check_eligibility`: was it called? | Rules in `database/bank.sql`, or details heard wrongly |
| Details not saved | `TOOL save_lead`: saved, or what was missing | Missing number, consent or callback time |
| Long pauses | `TOTAL WAIT`: the largest number | That step, using the table above |
| She interrupts people | A reply that starts mid-sentence | Turn detection |

On the live link, read the logs with `npx vercel logs`. The files in `/tmp` can't be opened from outside.

Logs hold what customers said. On your computer they stay there and are not uploaded to GitHub. On the live link they also appear in the owner's private Vercel logs.
