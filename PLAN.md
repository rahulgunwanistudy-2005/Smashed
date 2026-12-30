# Plan

Updated 31 December 2026. Submit by 24 January 2027, 8 pm IST.

## Where things stand

| Stage | Finish by | Status |
|---|---|---|
| 0. Read, check docs, plan | 31 Dec | Done |
| 1. Riskiest part first: memory rules, in text | 2 Jan | Next |
| 2. Full engine in the simulator | 8 Jan | |
| 3. First real calls | 48 h after the Twilio upgrade | Blocked: account not upgraded |
| 4. Web app and voice | 16 Jan | |
| 5. Real people play | 18 Jan | |
| 6. Feature freeze | 19 Jan | |
| 7. Video, page, README | 22 Jan | |
| 8. Submit | 23 Jan | |

Stop rule: no working real call by 14 January, or 3 days after the upgrade if later, means we cut scope that day.
Cut order: second case, returning-player scores, the inspector's own voice.

## How one turn works

```
caller speaks
  -> Conversation Relay sends the transcript
  -> reader (model): what does this question assume? quotes only the caller's words
  -> rules (code): which details stick, and how firmly
  -> Ruth (model): answers from her current beliefs only
  -> gate (code): every sentence is checked before it is spoken
  -> Conversation Relay speaks it, and reports what was really played
```

The model talks. Code decides. Every step is saved as an event, and a call's state is always rebuilt from its events.

## The three biggest risks

**1. Ruth invents something.** One detail nobody planted breaks the promise that the caller did it.
The gate works on a closed list: Ruth may only use words from facts she saw, details the caller planted in their own words, and a fixed set of everyday words. Anything else is rejected, tried once more, then replaced by a written line.
Test: 30 scripted interrogations. Target: zero unexplained details. We also measure how often good sentences are wrongly rejected, because too many written lines would make her sound flat.

**2. We blame the caller for something they never said.** If speech recognition hears "smashed" when they said "passed", the reveal accuses them falsely.
A planted detail needs a quote from the transcript, and a borderline word needs a second mention before it sticks. On real calls we compare every blamed sentence with the recording.
Test: a hand check of every reveal from real calls, results in `evidence/`.

**3. She answers too slowly.** Each turn needs two model calls in a row, and the target is a median under 700 ms from final transcript to first word sent.
Known loaded words are read by code, with no model call. The model reader handles the rest, and can start on partial transcripts before the caller finishes. We record both the first sound and the first real word, so a filler "um" can never hide a slow answer.
Test: timing on every simulated and real turn.

## Stage 1: the next work

- [ ] Case file: Ruth's facts, each marked clear, hazy or not noticed
- [ ] Event types and the function that rebuilds state from events
- [ ] Memory rules, with property tests: same questions, same damage
- [ ] Question reader, with a check that every quote is really in the caller's words
- [ ] Ruth's reply and the sentence gate
- [ ] 30 scripted interrogations, results in `evidence/`
- [ ] Plan the video, so its shots shape the build

## Needed from the owner

| What | When | Why |
|---|---|---|
| Anthropic API key in `.env` | Stage 1 | Ruth and the reader need a model |
| Gemini API key in `.env` | Stage 1 | Second model for the comparison |
| Twilio upgrade, then one US number | As soon as possible | Every live test waits on it |
| Choice of hosting | Stage 3 | The line must stay awake until 17 February |
| 10 testers | 16 to 18 January | The main proof number |
