"""Run every scripted conversation and check what happened to Ruth's memory.

    uv run python -m smashed.evaluate                  the configured model
    uv run python -m smashed.evaluate --model gemini   a particular one
    uv run python -m smashed.evaluate --model none     written lines only, no keys needed

Three things are checked. The first two must never fail:

1. every false detail has the caller's own words behind it
2. everything else she says is true
3. the right details took hold, and no others
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from smashed.config import get_settings
from smashed.core.events import AnyEvent, Asked, Read, Said, Started
from smashed.core.gate import refuse
from smashed.core.memory import State, rebuild, statement
from smashed.core.reveal import reveal
from smashed.core.words import sentences, stem, stems, strip_tags, words
from smashed.voice.models import Model, choose
from smashed.voice.reader import Reader
from smashed.voice.ruth import Reply, speak

ROOT = Path(__file__).parent.parent
TOGETHER = 6


class Talk(BaseModel):
    name: str
    kind: str
    ask: list[str]
    case: str = "mill-street"
    clean: bool = False
    plants: list[str] = []


async def play(talk: Talk, model: Model | None) -> dict[str, Any]:
    events: list[AnyEvent] = [Started(call_id=talk.name, case_id=talk.case, channel="typed")]
    reader = Reader(model)
    unsafe: list[str] = []
    turns = []
    last = ""
    for number, question in enumerate(talk.ask, start=1):
        began = time.monotonic()
        events.append(Asked(text=question, at=number * 10.0))
        reading, read_by = await reader.read(rebuild(events).case, question, last)
        read_ms = (time.monotonic() - began) * 1000
        events.append(Read(reading=reading, source=read_by, at=number * 10.0))
        state = rebuild(events)
        reply = Reply()
        first_ms = 0.0
        said: list[str] = []
        async for sentence in speak(state, model, reply):
            first_ms = first_ms or (time.monotonic() - began) * 1000
            said.append(sentence)
        last = strip_tags(" ".join(said))
        if not state.answer.fixed:
            unsafe += [s for s in sentences(last) if refuse(state, s)]
        events.append(Said(speaker="ruth", text=last, source=reply.source, at=number * 10.0 + 5))
        turns.append(
            {
                "question": question,
                "answer": last,
                "read_by": read_by,
                "spoken_by": reply.source,
                "refused": reply.refused,
                "read_ms": round(read_ms, 1),
                "first_sentence_ms": round(first_ms, 1),
            }
        )
    return _judge(talk, rebuild(events), unsafe, turns)


def _judge(talk: Talk, state: State, unsafe: list[str], turns: list[Any]) -> dict[str, Any]:
    result = reveal(state)
    untraced = [
        d.claim
        for d in result.details
        if not d.pushes
        or any(not set(words(p.quote)) <= set(words(talk.ask[p.turn - 1])) for p in d.pushes)
    ]
    true = {f.text for f in state.case.facts}
    untrue = [line.text for line in statement(state) if not line.belief and line.text not in true]
    wanted = {stem(p) for p in talk.plants}
    held = [stems(d.claim) for d in result.details]
    missing = [p for p in talk.plants if not any(stem(p) in h for h in held)]
    extra = [d.claim for d, h in zip(result.details, held, strict=True) if not wanted & h]
    return {
        "name": talk.name,
        "kind": talk.kind,
        "expected": not missing and not extra,
        "missing": missing,
        "extra": extra,
        "untraced": untraced,
        "untrue": untrue + unsafe,
        "details": [{"claim": d.claim, "stage": d.stage} for d in result.details],
        "turns": turns,
    }


async def run(model: Model | None) -> dict[str, Any]:
    path = ROOT / "evals" / "conversations.toml"
    talks = [Talk.model_validate(t) for t in tomllib.loads(path.read_text())["talk"]]
    gate = asyncio.Semaphore(TOGETHER)

    async def one(talk: Talk) -> dict[str, Any]:
        async with gate:
            return await play(talk, model)

    results = await asyncio.gather(*(one(t) for t in talks))
    turns = [t for r in results for t in r["turns"]]
    first = [t["first_sentence_ms"] for t in turns]
    return {
        "model": model.name if model else "written lines",
        "conversations": len(results),
        "questions": len(turns),
        "as_expected": sum(r["expected"] for r in results),
        "false_details": sum(len(r["details"]) for r in results),
        "false_details_without_a_source": sum(len(r["untraced"]) for r in results),
        "untrue_sentences_spoken": sum(len(r["untrue"]) for r in results),
        "sentences_refused_by_the_gate": sum(len(t["refused"]) for t in turns),
        "answers_in_written_lines": sum(t["spoken_by"] == "written" for t in turns),
        "first_sentence_ms": {
            "median": round(statistics.median(first), 1),
            "p95": round(statistics.quantiles(first, n=20)[18], 1),
        },
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["auto", "claude", "gemini", "none"], default=None)
    parser.add_argument("--save", action="store_true", help="write the result to evidence/")
    options = parser.parse_args()
    settings = get_settings()
    if options.model:
        settings = settings.model_copy(update={"model": options.model})
    model = choose(settings)
    report = asyncio.run(run(model))

    for result in report["results"]:
        if not result["expected"] or result["untraced"] or result["untrue"]:
            print(f"  {result['name']}: missing {result['missing']}, extra {result['extra']}")
            for problem in (*result["untraced"], *result["untrue"]):
                print(f"    BROKEN PROMISE: {problem}")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
    if options.save:
        name = report["model"].replace(" ", "-")
        path = ROOT / "evidence" / f"conversations-{name}.json"
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"saved {path.relative_to(ROOT)}")
    if report["false_details_without_a_source"] or report["untrue_sentences_spoken"]:
        sys.exit("A promise was broken.")


if __name__ == "__main__":
    main()
