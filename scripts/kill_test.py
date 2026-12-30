"""Kill the server in the middle of a call, for real, and carry on.

    createdb smashed_test
    uv run python scripts/kill_test.py postgresql://localhost/smashed_test

The caller is the simulator, not a phone. The server, the kill signal and the database are real.
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx2

from smashed.simulator import SimulatedCall
from smashed.store import PostgresStore

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
TOKEN = "kill-test"


def start(database: str) -> subprocess.Popen[bytes]:
    env = os.environ | {
        "PUBLIC_ORIGIN": ORIGIN,
        "TWILIO_AUTH_TOKEN": TOKEN,
        "DATABASE_URL": database,
        "MODEL": "none",
        "WORDS_PER_SECOND": "52",
    }
    command = ["uvicorn", "--factory", "smashed.app:create_app", "--port", str(PORT)]
    return subprocess.Popen([sys.executable, "-m", *command], env=env, stderr=subprocess.DEVNULL)


async def ready() -> None:
    async with httpx2.AsyncClient() as client:
        for _ in range(200):
            try:
                if (await client.get(f"{ORIGIN}/healthz")).status_code == 200:
                    return
            except httpx2.HTTPError:
                await asyncio.sleep(0.05)
    raise TimeoutError("the server did not start")


async def main(database: str) -> None:
    server = start(database)
    await ready()
    call = await SimulatedCall(ORIGIN, TOKEN, speed=20).__aenter__()
    try:
        await call.listen(60)
        before = await call.ask("How fast was the van going when it smashed into the car?")

        killed_at = time.monotonic()
        server.send_signal(signal.SIGKILL)
        server.wait()
        server = start(database)
        await ready()
        await call.reconnect()
        after = await call.ask("Was there broken glass?")
        away = time.monotonic() - killed_at

        await call.say("That's all")
        while not call.ended:
            await asyncio.sleep(0.05)
        reveal = call.said[-1]
    finally:
        await call.hang_up()
        server.terminate()
        server.wait()

    store = PostgresStore(database)
    await store.open()
    events = await store.events(call.sid)
    await store.delete(call.sid)
    await store.close()

    remembered = "There was broken glass" in after
    result = {
        "caller": "simulator",
        "signal": "SIGKILL",
        "seconds_from_kill_to_next_answer": round(away, 2),
        "before": before,
        "after": after,
        "remembered_across_the_kill": remembered,
        "reveal": reveal,
        "events_stored": len(events),
    }
    path = Path(__file__).parent.parent / "evidence" / "server-killed-mid-call.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not remembered:
        sys.exit("She forgot.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
