"""Whole calls, through the real webhook and WebSocket, against the simulator."""

import asyncio
import json
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
import pytest
import uvicorn

from smashed import app as app_module
from smashed.app import create_app
from smashed.call import session as session_module
from smashed.config import Settings
from smashed.core.events import Asked, Ended, Said, Timed
from smashed.core.memory import rebuild
from smashed.core.reveal import reveal
from smashed.simulator import SimulatedCall
from smashed.store import MemoryStore

TOKEN = "test-token"
SMASHED = "How fast was the van going when it smashed into the car?"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@asynccontextmanager
async def server(
    store: MemoryStore | None = None, port: int = 0, **changes: Any
) -> AsyncIterator[Any]:
    port = port or free_port()
    settings = Settings(
        _env_file=None,
        public_origin=f"http://127.0.0.1:{port}",
        twilio_auth_token=TOKEN,
        **{"model": "none", "words_per_second": 156, **changes},
    )
    app = create_app(settings, store or MemoryStore())
    runner = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    task = asyncio.create_task(runner.serve())
    while not runner.started:
        await asyncio.sleep(0.01)
    app.state.origin = settings.public_origin
    try:
        yield app
    finally:
        runner.should_exit = True
        runner.force_exit = True
        await task


def dial(app: Any, **options: Any) -> SimulatedCall:
    return SimulatedCall(app.state.origin, TOKEN, **options)


async def events_of(app: Any, call: SimulatedCall) -> list[Any]:
    return await app.state.desk.store.events(call.sid)


async def until(condition: Any, timeout: float = 5) -> None:
    async with asyncio.timeout(timeout):
        while not await condition():
            await asyncio.sleep(0.01)


async def test_a_whole_call_from_hello_to_the_reveal():
    async with server() as app, dial(app) as call:
        await call.listen()
        assert "Inspector Cole" in call.said[0]
        assert "I heard a bang." in call.said[-1]
        assert "broken glass" in await call.ask(SMASHED)
        await call.say("That's all, thank you")
        await until(lambda: _ended(call), 20)

        final = " ".join(call.said)
        assert "One word did it: smashed." in final
        assert "She never lied. You did this." in final
        state = rebuild(await events_of(app, call))
        assert state.ended == "finished"
        code = (await app.state.desk.store.by_id(call.sid)).code
        assert ", ".join(code[:3]) in final


async def _ended(call: SimulatedCall) -> bool:
    return call.ended


async def test_cutting_her_off_keeps_the_detail_out():
    async with server() as app, dial(app) as call:
        await call.listen()
        await call.say(SMASHED)
        heard = await call.cut_in(3, "Sorry. What did you hear?")
        await call.listen()
        assert "glass" not in heard
        events = await events_of(app, call)
        assert [e.text for e in events if isinstance(e, Said) and e.cut] == [heard]
        assert rebuild(events).held() == ()


async def test_the_call_survives_the_server_dying():
    store, port = MemoryStore(), free_port()
    async with server(store, port) as app:
        call = await dial(app).__aenter__()
        await call.listen()
        await call.ask(SMASHED)
    # that server is gone; a new one starts with nothing but the stored events
    async with server(store, port) as app:
        await call.reconnect()
        answer = await call.ask("Was there broken glass?")
        assert "There was broken glass" in answer
        assert rebuild(await events_of(app, call)).turn == 2
        await call.hang_up()


async def test_an_answer_cut_by_a_dropped_line_is_remembered():
    async with server() as app:
        call = await dial(app, speed=60).__aenter__()
        await call.listen()
        call.speed = 2  # slow enough to lose the line while she is talking
        await call.say(SMASHED)
        await until(lambda: _spoke(app, call))
        await call.drop()
        await call.reconnect()
        assert "glass" in await call.listen()
        await call.ask("What time was it?")
        assert "glass" in {b.id for b in rebuild(await events_of(app, call)).held()}
        await call.hang_up()


async def test_a_line_dropped_before_she_answers_still_gets_an_answer(monkeypatch):
    real = session_module.speak
    slow = asyncio.Event()

    async def speak(*args: Any) -> AsyncIterator[str]:
        if not slow.is_set():
            slow.set()
            await asyncio.sleep(30)
        async for sentence in real(*args):
            yield sentence

    monkeypatch.setattr(session_module, "speak", speak)
    async with server() as app:
        call = await dial(app).__aenter__()
        await call.listen()
        await call.say("What time was it?")
        await asyncio.wait_for(slow.wait(), 5)
        await call.drop()
        await call.reconnect()
        assert "nine" in await call.listen()
        await call.hang_up()


async def _spoke(app: Any, call: SimulatedCall) -> bool:
    return bool(call._playing)


async def test_two_calls_at_once_do_not_mix():
    async with server() as app, dial(app) as a, dial(app, caller="+15005550007") as b:
        await asyncio.gather(a.listen(), b.listen())
        answers = await asyncio.gather(a.ask(SMASHED), b.ask("What time was it?"))
        assert "glass" in answers[0] and "nine" in answers[1]
        assert rebuild(await events_of(app, b)).held() == ()


async def test_silence_gets_a_nudge_and_then_an_ending():
    async with server(quiet_seconds=0.15) as app, dial(app) as call:
        await until(lambda: _ended(call), 20)
        said = " ".join(call.said)
        assert "Are you still there?" in said
        assert "It's gone quiet" in said


async def test_a_nudge_does_not_undo_what_she_said():
    async with server(quiet_seconds=0.3) as app, dial(app) as call:
        await call.listen()
        await call.ask(SMASHED)
        await until(lambda: _nudged(call))
        assert [b.id for b in rebuild(await events_of(app, call)).held()] == ["glass", "fast"]


async def _nudged(call: SimulatedCall) -> bool:
    return any("still there" in s for s in call.said)


async def test_mm_hm_is_not_a_question():
    async with server() as app, dial(app) as call:
        await call.listen()
        await call.say("Okay, right")
        await asyncio.sleep(0.1)
        await call.ask("What time was it?")
        assert rebuild(await events_of(app, call)).turn == 1


async def test_a_question_split_by_a_pause_is_joined():
    async with server() as app, dial(app) as call:
        await call.listen()
        desk = app.state.desk
        session = desk.session(call.sid)
        original = session._reader.read

        async def slow(*args: Any) -> Any:
            await asyncio.sleep(0.05)
            return await original(*args)

        session._reader.read = slow
        await call.say("Was the driver")
        await call.say("wearing a hat?")
        await call.listen()
        state = rebuild(await events_of(app, call))
        assert state.questions[-1].text == "Was the driver wearing a hat?"
        assert [b.claim for b in state.held()] == ["the driver was wearing a hat"]


async def test_nonsense_and_unknown_messages_do_not_drop_the_call():
    async with server() as app, dial(app) as call:
        await call.listen()
        await call.send_raw('{"type":"something-new","value":1}')
        await call.send_raw("not json at all")
        await call.press("5")
        assert "didn't catch that" in await call.ask("Florble")
        assert "nine" in await call.ask("What time was it?")


async def test_the_last_question_ends_the_call():
    async with server(max_questions=2) as app, dial(app) as call:
        await call.listen()
        await call.ask("What time was it?")
        await call.say("What did you hear?")
        await until(lambda: _ended(call), 20)
        assert "That's all the time we have." in " ".join(call.said)


async def test_hanging_up_early_still_leaves_a_case_file():
    async with server() as app:
        call = await dial(app).__aenter__()
        await call.listen()
        await call.ask(SMASHED)
        await call.hang_up()
        await until(lambda: _over(app, call))
        events = await events_of(app, call)
        assert isinstance(events[-1], Ended) and events[-1].reason == "hangup"
        assert reveal(rebuild(events)).details


async def _over(app: Any, call: SimulatedCall) -> bool:
    events = await events_of(app, call)
    return bool(events) and isinstance(events[-1], Ended)


async def test_a_careless_caller_gets_the_same_case_again():
    async with server() as app:
        first = await dial(app).__aenter__()
        await first.listen()
        await first.ask(SMASHED)
        await first.hang_up()
        await until(lambda: _over(app, first))
        async with dial(app) as second:
            await second.listen()
            assert "you're back" in second.said[0]
            assert "Mill Street" in second.said[0]


async def test_a_careful_caller_gets_a_new_case():
    async with server() as app:
        first = await dial(app).__aenter__()
        await first.listen()
        await first.ask("What did you see?")
        await first.hang_up()
        await until(lambda: _over(app, first))
        async with dial(app) as second:
            await second.listen()
            assert "flower stand" in second.said[0]


async def test_every_answer_is_timed_and_every_question_placed():
    async with server() as app, dial(app) as call:
        await call.listen()
        await call.ask(SMASHED)
        events = await events_of(app, call)
        timed = [e for e in events if isinstance(e, Timed)]
        asked = [e for e in events if isinstance(e, Asked)]
        assert len(timed) == 1 and timed[0].first_word_ms < 200
        assert 0 <= asked[0].at <= asked[0].until


@pytest.mark.parametrize(
    ("limit", "reason"),
    [
        ({"max_calls_per_caller": 1}, "called a lot"),
        ({"max_calls_per_day": 1}, "talked all day"),
        ({"max_calls_at_once": 1}, "on another call"),
    ],
)
async def test_limits_are_explained_to_the_caller(limit, reason):
    async with server(**limit) as app, dial(app) as first:
        await first.listen()
        async with dial(app) as second:
            assert reason in second.refused


async def test_the_usage_trigger_stops_new_calls():
    async with server() as app:
        call = dial(app)
        await call.post("/twilio/usage", {"UsageCategory": "totalprice"})
        async with dial(app) as second:
            assert "isn't taking calls" in second.refused


async def test_only_twilio_can_reach_the_twilio_side():
    async with server() as app:
        forged = SimulatedCall(app.state.origin, "wrong-token")
        assert (await forged.post("/twilio/voice", {"From": "+1"})).status_code == 403
        assert (await forged.post("/twilio/usage", {})).status_code == 403
        import websockets

        with pytest.raises(websockets.exceptions.InvalidStatus):
            await websockets.connect(app.state.origin.replace("http", "ws") + "/twilio/relay")


async def test_the_page_never_hints_before_the_end():
    async with server() as app, httpx2.AsyncClient(base_url=app.state.origin) as web:
        code = (await web.post("/api/calls", json={})).json()["code"]
        await web.post(f"/api/calls/{code}/ask", json={"text": SMASHED})
        await asyncio.sleep(0.2)
        seen = (await web.get(f"/api/calls/{code}")).json()
        assert seen["reveal"] is None
        assert "glass" in json.dumps(seen["transcript"])
        await web.post(f"/api/calls/{code}/ask", json={"text": "That's all"})
        await asyncio.sleep(0.2)
        seen = (await web.get(f"/api/calls/{code}")).json()
        assert seen["status"] == "ended"
        detail = seen["reveal"]["details"][0]
        assert detail["pushes"][0]["quote"] == "smashed"
        assert detail["pushes"][0]["question"] == SMASHED


async def test_a_player_can_delete_everything():
    async with server() as app, httpx2.AsyncClient(base_url=app.state.origin) as web:
        code = (await web.post("/api/calls", json={})).json()["code"]
        assert (await web.delete(f"/api/calls/{code}")).status_code == 204
        assert (await web.get(f"/api/calls/{code}")).status_code == 404


async def test_case_numbers_cannot_be_guessed_quickly():
    async with server() as app, httpx2.AsyncClient(base_url=app.state.origin) as web:
        codes = [(await web.get(f"/api/calls/{n:06d}")).status_code for n in range(12)]
        assert codes[:10] == [404] * 10
        assert codes[-1] == 429


async def test_twilios_copy_of_a_recording_is_deleted_too(monkeypatch):
    deleted = []

    class Twilio:
        def __init__(self, **options: Any) -> None: ...
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *error: Any) -> None: ...
        async def delete(self, url: str, **options: Any) -> httpx2.Response:
            deleted.append(url)
            return httpx2.Response(204)

    async with server() as app:
        call = await dial(app).__aenter__()
        await call.listen()
        await call.hang_up()
        await call.post(
            "/twilio/recording", {"RecordingSid": "RE123", "RecordingStatus": "completed"}
        )
        found = await app.state.desk.store.by_id(call.sid)
        monkeypatch.setattr(app_module.httpx2, "AsyncClient", Twilio)
        await app_module._erase(app.state.desk, found)
        assert deleted and deleted[0].endswith("/Recordings/RE123.json")
        assert await app.state.desk.store.by_id(call.sid) is None
