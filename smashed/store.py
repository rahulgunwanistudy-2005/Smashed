"""Where calls live. Events are only ever added, or deleted with the whole call."""

import secrets
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import asyncpg

from smashed.core.events import EVENT, AnyEvent


@dataclass(frozen=True)
class Call:
    id: str
    code: str
    """The six digits a caller types in to see what happened."""
    caller: str
    """A keyed hash. We never store a phone number."""
    channel: str
    case_id: str
    attempt: int
    created: float


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class Store(Protocol):
    async def open(self) -> None: ...
    async def close(self) -> None: ...
    async def create(self, call: Call) -> bool:
        """False if the code is already taken."""
        ...

    async def by_id(self, call_id: str) -> Call | None: ...
    async def by_code(self, code: str) -> Call | None: ...
    async def by_caller(self, caller: str) -> list[Call]:
        """Newest first."""
        ...

    async def count_since(self, since: float) -> int: ...
    async def append(self, call_id: str, event: AnyEvent) -> None: ...
    async def events(self, call_id: str) -> list[AnyEvent]: ...
    async def delete(self, call_id: str) -> None: ...
    async def purge(self, before: float) -> int: ...
    async def paused(self) -> bool: ...
    async def pause(self, value: bool) -> None: ...


class MemoryStore:
    """For tests, the simulator, and a first run with no database."""

    def __init__(self) -> None:
        self._calls: dict[str, Call] = {}
        self._events: defaultdict[str, list[AnyEvent]] = defaultdict(list)
        self._paused = False

    async def open(self) -> None: ...
    async def close(self) -> None: ...

    async def create(self, call: Call) -> bool:
        if await self.by_code(call.code):
            return False
        self._calls[call.id] = call
        return True

    async def by_id(self, call_id: str) -> Call | None:
        return self._calls.get(call_id)

    async def by_code(self, code: str) -> Call | None:
        return next((c for c in self._calls.values() if c.code == code), None)

    async def by_caller(self, caller: str) -> list[Call]:
        calls = [c for c in self._calls.values() if c.caller == caller]
        return sorted(calls, key=lambda c: -c.created)

    async def count_since(self, since: float) -> int:
        return sum(c.created >= since for c in self._calls.values())

    async def append(self, call_id: str, event: AnyEvent) -> None:
        self._events[call_id].append(event)

    async def events(self, call_id: str) -> list[AnyEvent]:
        return list(self._events[call_id])

    async def delete(self, call_id: str) -> None:
        self._calls.pop(call_id, None)
        self._events.pop(call_id, None)

    async def purge(self, before: float) -> int:
        old = [c.id for c in self._calls.values() if c.created < before]
        for call_id in old:
            await self.delete(call_id)
        return len(old)

    async def paused(self) -> bool:
        return self._paused

    async def pause(self, value: bool) -> None:
        self._paused = value


SCHEMA = """
create table if not exists calls (
  id text primary key,
  code text unique not null,
  caller text not null,
  channel text not null,
  case_id text not null,
  attempt int not null,
  created double precision not null
);
create index if not exists calls_by_caller on calls (caller, created desc);
create index if not exists calls_by_time on calls (created);
create table if not exists events (
  seq bigserial primary key,
  call_id text not null references calls (id) on delete cascade,
  body text not null
);
create index if not exists events_by_call on events (call_id, seq);
create table if not exists switches (name text primary key, on_ boolean not null);
"""


class PostgresStore:
    def __init__(self, url: str) -> None:
        self._url = url
        self._pool: Any = None

    async def open(self) -> None:
        self._pool = await asyncpg.create_pool(self._url, min_size=1, max_size=8)
        await self._pool.execute(SCHEMA)

    async def close(self) -> None:
        await self._pool.close()

    async def create(self, call: Call) -> bool:
        added = await self._pool.execute(
            "insert into calls (id, code, caller, channel, case_id, attempt, created) "
            "values ($1, $2, $3, $4, $5, $6, $7) on conflict (code) do nothing",
            call.id, call.code, call.caller, call.channel, call.case_id, call.attempt,
            call.created,
        )  # fmt: skip
        return bool(added.endswith("1"))

    async def by_id(self, call_id: str) -> Call | None:
        return _one(await self._pool.fetch("select * from calls where id = $1", call_id))

    async def by_code(self, code: str) -> Call | None:
        return _one(await self._pool.fetch("select * from calls where code = $1", code))

    async def by_caller(self, caller: str) -> list[Call]:
        rows = await self._pool.fetch(
            "select * from calls where caller = $1 order by created desc limit 50", caller
        )
        return [Call(**dict(r)) for r in rows]

    async def count_since(self, since: float) -> int:
        return int(
            await self._pool.fetchval("select count(*) from calls where created >= $1", since)
        )

    async def append(self, call_id: str, event: AnyEvent) -> None:
        await self._pool.execute(
            "insert into events (call_id, body) values ($1, $2)", call_id, event.model_dump_json()
        )

    async def events(self, call_id: str) -> list[AnyEvent]:
        rows = await self._pool.fetch(
            "select body from events where call_id = $1 order by seq", call_id
        )
        return [EVENT.validate_json(r["body"]) for r in rows]

    async def delete(self, call_id: str) -> None:
        await self._pool.execute("delete from calls where id = $1", call_id)

    async def purge(self, before: float) -> int:
        done = await self._pool.execute("delete from calls where created < $1", before)
        return int(done.split()[-1])

    async def paused(self) -> bool:
        return bool(await self._pool.fetchval("select on_ from switches where name = 'paused'"))

    async def pause(self, value: bool) -> None:
        await self._pool.execute(
            "insert into switches values ('paused', $1) "
            "on conflict (name) do update set on_ = excluded.on_",
            value,
        )


def _one(rows: Sequence[Any]) -> Call | None:
    return Call(**dict(rows[0])) if rows else None


def make_store(url: str) -> Store:
    return PostgresStore(url) if url else MemoryStore()


def now() -> float:
    return time.time()
