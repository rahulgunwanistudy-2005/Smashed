import os
import time
import uuid
from dataclasses import replace

import pytest

from smashed.core.memory import rebuild
from smashed.store import Call, MemoryStore, PostgresStore
from tests.helpers import interrogate

URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture(params=["memory", "postgres"])
async def store(request):
    if request.param == "postgres" and not URL:
        pytest.skip("set TEST_DATABASE_URL to test Postgres")
    made = PostgresStore(URL) if request.param == "postgres" else MemoryStore()
    await made.open()
    yield made
    await made.close()


def a_call(**changes) -> Call:
    unique = uuid.uuid4().hex
    call = Call(
        id=unique,
        code=f"{int(unique[:8], 16) % 1_000_000:06d}",
        caller=unique,
        channel="phone",
        case_id="mill-street",
        attempt=1,
        created=time.time(),
    )
    return replace(call, **changes)


async def test_a_call_comes_back_exactly_as_it_was(store):
    call = a_call()
    events = interrogate("What did you see?", "How fast was it going when it smashed?")
    assert await store.create(call)
    for event in events:
        await store.append(call.id, event)
    assert await store.by_id(call.id) == call
    assert await store.by_code(call.code) == call
    assert await store.events(call.id) == events
    assert rebuild(await store.events(call.id)) == rebuild(events)
    await store.delete(call.id)
    assert await store.by_id(call.id) is None
    assert await store.events(call.id) == []


async def test_a_case_number_is_never_given_twice(store):
    call = a_call()
    assert await store.create(call)
    assert not await store.create(a_call(code=call.code))
    await store.delete(call.id)


async def test_old_calls_can_be_found_and_deleted_with_their_events(store):
    old, new = a_call(created=1.0), a_call()
    for call in (old, new):
        await store.create(call)
        await store.append(call.id, interrogate("What did you see?")[0])
    found = await store.older_than(100.0)
    assert old in found and new not in found
    await store.delete(old.id)
    assert await store.by_id(old.id) is None
    assert await store.events(old.id) == []
    assert await store.by_id(new.id) == new
    await store.delete(new.id)


async def test_callers_see_their_newest_call_first(store):
    mine = uuid.uuid4().hex
    calls = [a_call(caller=mine, created=t) for t in (10.0, 30.0, 20.0)]
    for call in calls:
        await store.create(call)
    assert [c.created for c in await store.by_caller(mine)] == [30.0, 20.0, 10.0]
    for call in calls:
        await store.delete(call.id)


async def test_the_pause_switch(store):
    await store.pause(True)
    assert await store.paused()
    await store.pause(False)
    assert not await store.paused()
