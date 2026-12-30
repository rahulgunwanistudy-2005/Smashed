# You Smashed It

A detective game you play by phone. The witness never lies, but your own questions can rewrite her memory.

![Ruth's first statement beside her last. A yellow line runs from "broken glass" back to the caller's own question, "How fast was the van going when it smashed into the car?"](docs/images/reveal.png)

*A real game, played in writing. Nobody mentioned glass. The word "smashed" put it there.*

> **Not ready to call yet.** The game runs in the browser and against a simulator. No real phone call has been made. See [What is not real or not done](#what-is-not-real-or-not-done).

## The game

A van hit a parked car and drove off. Ruth saw it. You have ten questions.

> **You:** How fast was the van going when it *smashed* into the car?
> **Ruth:** Smashed... yes. I think there was broken glass.

There was no glass. At the end an inspector tells you what you did, in your own words, on the call. The page then draws the line from her false memory back to your question.

It is based on [real research](https://pmc.ncbi.nlm.nih.gov/articles/PMC4183265/): people asked how fast cars were going when they "smashed" rather than "hit" gave higher speeds and more often remembered broken glass. The game exaggerates that effect, and says so.

## Run it, with no keys

You need [uv](https://docs.astral.sh/uv/), Node 24 and pnpm.

```bash
cd web && pnpm install && pnpm build && cd ..
uv run uvicorn --factory smashed.app:create_app --port 8000
```

Open http://localhost:8000 and choose "Type your questions". Without an API key Ruth uses her written lines, and everything else is the same.

To add a model, a phone line or a database, copy `.env.example` to `.env`. Then `uv run python scripts/twilio_setup.py` points your Twilio number at the server.

## How it works

```mermaid
flowchart LR
  P[Caller] <-->|voice| R[Twilio Conversation Relay]
  R <-->|signed WebSocket, text| S[Session: one worker per call]
  S --> Q[Reader: what does the question assume?]
  Q --> M[Memory rules: which details stick]
  M --> V[Ruth: how to say it]
  V --> G[Gate: may she say this?]
  G --> S
  S --> E[(Events in Postgres)]
  E --> W[Web page: statement and reveal]
```

**The model talks. Code decides.**

- A model helps read hard questions, but every detail it reports must quote the caller's own words, or it is thrown away.
- Plain code decides what takes hold. Loaded words weigh more, repetition hardens, and what Ruth saw clearly resists.
- A model may choose how Ruth says it. Each sentence is checked against everything she has a reason to know before it is spoken.
- A call is a list of events. Its state is always rebuilt from them, so a restarted server picks up where it left off.

## For judges

| Criterion | Where to look |
|---|---|
| Technological Implementation | [session.py](smashed/call/session.py): interruptions, silence, reconnects. [memory.py](smashed/core/memory.py): the rules. [gate.py](smashed/core/gate.py): the check on every sentence. [docs/twilio.md](docs/twilio.md): each Twilio feature and why |
| Design | [ruth.py](smashed/voice/ruth.py) and [script.py](smashed/call/script.py): how the call sounds. [DESIGN.md](DESIGN.md): how the page looks |
| Potential Impact | [How to ask better](web/src/pages/HowPage.tsx), and a second case for anyone who does |
| Innovation | [reveal.py](smashed/core/reveal.py): every false detail traced to the caller's sentence |
| Presentation | The picture above, and the video when it is made |

## Evidence

Each number comes from a command you can run again. Raw results are in [evidence/](evidence).

| Claim | Result | Command |
|---|---|---|
| False details with no caller sentence behind them | 0, in 46 scripted conversations and 83 questions | `uv run python -m smashed.evaluate --model none` |
| Untrue sentences Ruth spoke | 0, in the same run | same |
| Conversations that ended exactly as expected | 42 of 46 with no model. The other 4 missed a planted detail | same |
| The server is killed mid-call | Answering again after 1.2 s, memory intact. Simulated caller, real kill, real database | `uv run python scripts/kill_test.py postgresql://localhost/smashed_test` |

Tests: `uv run pytest -n 4` for the server, `cd web && pnpm test` for the browser.

## What is not real or not done

- **No real phone call yet.** Everything above was measured with a simulator that sends Twilio's documented messages. It has no sound.
- **No live model yet.** The Claude and Gemini code is written and tested with stand-ins, but has not been run against either service.
- **Voices are not chosen.** Ruth and the inspector currently share a default voice.
- **Speech recognition can mishear.** Ruth repeats a loaded word back, so a caller can correct her. How often this goes wrong is not yet known.
- **The gate checks words, not meaning.** It stops new details. It could still pass a sentence that rearranges true words into something false.
- **Nobody outside the team has played it.** The number we most want, how many people change her story without noticing, does not exist yet.
- Ruth, Mill Street and both cases are fiction.

## Privacy

Caller numbers are stored only as a keyed hash. Calls and recordings are deleted after 30 days, or at once from the call's page.

MIT licence.
