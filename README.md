# Maya: a credit card voice agent on Sarvam

Maya is a voice agent for Lumen Bank, a fictional bank. She speaks with a customer in their language, checks which credit cards they qualify for, answers questions from the bank's documents, and takes their details if they want to apply.

## How one reply is made

![How Maya works](architecture.png)

Pipecat connects the stages and stops Maya when the customer interrupts. Silero detects when someone is speaking. WebRTC carries the audio.

[ARCHITECTURE.md](ARCHITECTURE.md) covers each situation, how to check latency and how to find what broke.

## Where everything is

| Path | What it holds |
|---|---|
| `bot.py` | **Start here.** Connects the stages and runs the call |
| `agent/prompt.md` | Maya's instructions, in plain English. The card list is filled in from the database |
| `agent/tools.py` | The three things she can do: check eligibility, save a lead, search documents |
| `agent/language.py` | Tells Bulbul which language to speak when the customer changes language |
| `agent/latency.py` | Records how long each step took. `python -m agent.latency` shows a summary |
| `agent/fallback.py` | Plays a recorded message on a phone call if credits run out |
| `database/bank.sql` | Card rules, leads and dropped calls. Readable as text |
| `database/bank.py` | Every database read and write |
| `knowledge/documents/` | The bank's PDFs. Add one here and restart to include it |
| `knowledge/search.py` | Hybrid search over the PDFs |
| `evals/` | `run_evals.py` scores the rules and the search. `EVALS.md` explains how to judge the rest |

## Run it

Needs Python 3.11 to 3.13 and a Sarvam API key.

```
pip install -r requirements.txt
cp .env.example .env              # then paste your key into .env
python scripts/make_clips.py      # once: records the out-of-credits message
python bot.py                     # then open http://localhost:7860
```

The first start downloads a free embedding model (about 220 MB) into `knowledge/model/`. It is not stored on GitHub. To score the rules and the search, without using credits:

```
python -m evals.run_evals
```

## Design decisions

- **Code decides, the model asks.** Eligibility is a rule in code, so the model can't talk itself into approving someone. It never writes a database query.
- **Rules in the database, wording in PDFs.** Facts that need an exact yes or no are in tables. Policies that need explaining are in documents.
- **Hybrid search.** BM25 matches words, such as "MITC" or "Voyager". Embeddings match meaning, so "I forgot to pay" finds late charges, in several languages. The two rankings are combined by position.
- **Languages.** Saaras detects the language of each sentence, and Maya's voice follows it. She speaks 9 languages. For others that Saaras understands, she says so and replies in English.
- **Failure.** Hearing, thinking and voice share one credit balance, so the backup message is a recording that needs none of them.

## Known limits

- The bank, cards, fees and documents are invented.
- No phone number is connected yet, so the credit fallback has only been rehearsed with a simulated failure.
- The database is a single file. A bank would use its own systems, reached through `database/bank.py`.
