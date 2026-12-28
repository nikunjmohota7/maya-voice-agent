# Maya: a credit card voice agent on Sarvam

Maya is a voice agent for Lumen Bank, a fictional bank. She calls a customer, asks if it's a good time, and recommends a credit card in their language. She checks which cards they qualify for, answers questions from the bank's documents, and saves whether they want to apply, want a callback or said no.

The demo runs in a browser, so you start the call yourself. Maya then speaks as if she had called you.

## How one reply is made

![How Maya works](architecture.png)

Pipecat connects the stages and stops Maya when the customer interrupts. Silero detects when someone is speaking. On your computer, WebRTC carries the audio. On the live link, a WebSocket does.

[ARCHITECTURE.md](ARCHITECTURE.md) covers each situation, how to check latency and how to find what broke.

## Which model does what

| Job | Model | Made by | Why this one |
|---|---|---|---|
| Notice when someone is speaking | Silero VAD | Silero | Small and fast, and runs on our own server |
| Decide if they have finished | Smart Turn v3 | Pipecat (Daily) | Judges how the sentence sounds, not only the silence |
| Speech to text | `saaras:v4` | Sarvam AI | Detects the language and writes mixed Hindi and English well |
| Write the reply and choose tools | `sarvam-105b`, low reasoning | Sarvam AI | Strong in Indian languages, and can use tools |
| Text to speech | `bulbul:v4-flash` | Sarvam AI | Speaks 9 languages, with little delay |
| Search the PDFs by meaning | `paraphrase-multilingual-MiniLM-L12-v2` | Sentence Transformers | Free, works across languages, and runs on our own server |

Two jobs use no AI model: **eligibility** is plain code, and **word search** uses BM25, a standard ranking formula.

## Where everything is

| Path | What it holds |
|---|---|
| `bot.py` | **Start here.** Connects the stages and runs the call |
| `app.py` | The live link: serves the web page and starts a call for each visitor, using `bot.py` |
| `web/index.html` | The web page for the live link |
| `settings.py` | Where the database and logs are saved: this folder, or `/tmp` on Vercel |
| `vercel.json` | Vercel's settings: Mumbai region, 300-second limit, the build step, and no automatic deploys from GitHub |
| `.vercelignore` | The only files allowed onto Vercel. Keeps `.env`, the database and call logs on your computer |
| `agent/prompt.md` | Maya's instructions, in plain English. The card list is filled in from the database |
| `agent/tools.py` | The four things she can do: check eligibility, save a lead, search documents, hang up |
| `agent/language.py` | Tells Bulbul which language to speak when the customer changes language |
| `agent/latency.py` | Records how long each step took. `python -m agent.latency` shows a summary |
| `agent/fallback.py` | Plays a recorded message on a phone call if credits run out |
| `database/bank.sql` | Card rules, leads and dropped calls. Readable as text |
| `database/bank.py` | Every database read and write |
| `knowledge/documents/` | The bank's PDFs. Add one here and restart to include it |
| `knowledge/search.py` | Hybrid search over the PDFs |
| `evals/` | `run_evals.py` scores the rules and the search. `EVALS.md` explains how to judge the rest |

## Run it on your computer

Needs Python 3.11 to 3.13 and a Sarvam API key.

```
pip install -r requirements-local.txt
cp .env.example .env              # then paste your key into .env
python scripts/make_clips.py      # once: records the out-of-credits message
python bot.py                     # then open http://localhost:7860
```

The first start downloads a free embedding model (about 220 MB) into `knowledge/model/`. It is not stored on GitHub. To score the rules and the search, without using credits:

```
python -m evals.run_evals
```

## The live link

The same Maya runs on Vercel. Three things differ from your computer:

| | `python bot.py` | Live link |
|---|---|---|
| Audio | WebRTC | WebSocket |
| Call length | No limit | About 280 seconds, because Vercel's free plan stops everything at 300 |
| Leads and logs | Kept in this folder | **Temporary.** Saved in `/tmp`, which Vercel empties often |

Vercel installs `requirements.txt`, which leaves out WebRTC and Daily to stay small. To deploy your own copy:

```
npx vercel login
npx vercel link
npx vercel env add SARVAM_API_KEY      # paste your key when asked
npx vercel env add VERCEL_SUPPORT_LARGE_FUNCTIONS --value 1 --environment production,preview
npx vercel deploy --dry                # lists what would be uploaded. Check that .env is under "ignored"
npx vercel deploy                      # a preview. Add --prod for the public link
```

The large-functions setting is a Vercel beta. Maya needs it because the search model (about 240 MB) and the Python packages together pass the standard 500 MB limit.

Calls on the live link use the owner's Sarvam credits.

## Design decisions

- **Code decides, the model asks.** Eligibility is a rule in code, so the model can't talk itself into approving someone. It never writes a database query.
- **Rules in the database, wording in PDFs.** Facts that need an exact yes or no are in tables. Policies that need explaining are in documents.
- **A missing CIBIL score is not a low score.** If the customer doesn't know it, Maya says they may qualify and saves their details, and the bank checks the score. If they have no credit history, she offers Lumen Secure, which needs none.
- **Hybrid search.** BM25 matches words, such as "MITC" or "Voyager". Embeddings match meaning, so "I forgot to pay" finds late charges, in several languages. The two rankings are combined by position.
- **Languages.** Saaras detects the language of each sentence, and Maya's voice follows it. She speaks 9 languages. For others that Saaras understands, she says so and replies in English.
- **Failure.** Hearing, thinking and voice share one credit balance, so the backup message is a recording that needs none of them.

## Known limits

- The bank, cards, fees and documents are invented.
- No phone number is connected yet, so the credit fallback has only been rehearsed with a simulated failure.
- Leads saved on the live link are temporary. A real service would need a hosted database.
- The database is a single file. A bank would use its own systems, reached through `database/bank.py`.
