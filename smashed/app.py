"""The web server: Twilio's side, and the players' side."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Any

import httpx2
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.websockets import WebSocketDisconnect
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant
from twilio.request_validator import RequestValidator

from smashed.call import messages as relay
from smashed.call import twiml
from smashed.config import Settings, get_settings
from smashed.core.case import load_cases
from smashed.core.events import Recorded
from smashed.desk import Desk, Refused
from smashed.limits import Window
from smashed.store import Call, Store, make_store, new_code, now
from smashed.view import CallView
from smashed.voice.models import choose

log = logging.getLogger("smashed.app")
WEB = Path(__file__).parent.parent / "web" / "dist"


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    settings = settings or get_settings()
    desk = Desk(store or make_store(settings.database_url), settings, choose(settings))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await desk.store.open()
        tidy = asyncio.create_task(_tidy(desk))
        yield
        tidy.cancel()
        await desk.close()
        await desk.store.close()

    app = FastAPI(title="You Smashed It", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.desk = desk
    app.state.settings = settings
    _twilio_routes(app, desk, settings)
    _player_routes(app, desk, settings)
    _pages(app)
    return app


async def _tidy(desk: Desk) -> None:
    """Delete calls once they are older than we said we would keep them."""
    while True:
        try:
            for call in await desk.store.older_than(now() - desk.settings.keep_days * 86_400):
                await _erase(desk, call)
                log.info("deleted call %s, %d days old", call.id, desk.settings.keep_days)
        except Exception:
            log.exception("could not delete old calls; will try again")
        await asyncio.sleep(3600)


async def _erase(desk: Desk, call: Call) -> None:
    """Delete everything about a call, starting with the recording that Twilio holds."""
    if sid := await _recording_sid(desk, call):
        async with httpx2.AsyncClient(timeout=20) as client:
            url = _recording_url(desk.settings, sid) + ".json"
            gone = await client.delete(url, auth=_auth(desk.settings))
        if gone.status_code not in (204, 404):
            raise RuntimeError(f"Twilio kept recording {sid}: {gone.status_code}")
    await desk.store.delete(call.id)


# --- Twilio's side --------------------------------------------------------------------------


def _twilio_routes(app: FastAPI, desk: Desk, settings: Settings) -> None:
    validator = RequestValidator(settings.twilio_auth_token.get_secret_value())
    origin = settings.public_origin.rstrip("/")

    async def signed(request: Request) -> dict[str, str]:
        """The form Twilio sent, once we know it was Twilio."""
        form = {k: str(v) for k, v in (await request.form()).items()}
        signature = request.headers.get("X-Twilio-Signature", "")
        url = origin + request.url.path
        if not settings.live or not validator.validate(url, form, signature):
            raise HTTPException(403)
        return form

    Form = Annotated[dict[str, str], Depends(signed)]

    @app.post("/twilio/voice")
    async def voice(form: Form) -> Response:
        """A call has come in, from a phone or from the web page."""
        caller = form.get("From", "")
        browser = caller.startswith("client:")
        try:
            call = await desk.accept(
                caller,
                "browser" if browser else "phone",
                call_id=form["CallSid"],
                case_id=form.get("case", ""),
                code=form.get("code", "") if browser and _is_code(form.get("code", "")) else "",
            )
        except Refused as refusal:
            return _xml(twiml.refuse(str(refusal)))
        return _xml(twiml.connect(settings, load_cases()[call.case_id], call.id, record=True))

    @app.websocket("/twilio/relay")
    async def relay_socket(socket: WebSocket) -> None:
        signature = socket.headers.get("X-Twilio-Signature", "")
        url = origin.replace("http", "ws", 1) + "/twilio/relay"
        # Twilio's notes say a handshake may be signed with a trailing slash
        genuine = any(validator.validate(u, {}, signature) for u in (url, url + "/"))
        if not settings.live or not genuine:
            await socket.close(1008)
            return
        await socket.accept()
        first = relay.parse(await socket.receive_text())
        call = None
        if isinstance(first, relay.Setup):
            call = await desk.store.by_id(first.custom_parameters.get("call", first.call_sid))
        if call is None:
            await socket.close(1008)
            return

        async def send(message: relay.Message) -> None:
            with suppress(RuntimeError, WebSocketDisconnect):
                await socket.send_text(json.dumps(message))

        session = await desk.connect(call, send)
        session.feed(first)  # type: ignore[arg-type]
        try:
            while True:
                raw = await socket.receive_text()
                if message := relay.parse(raw):
                    session.feed(message)
                else:
                    log.warning("unknown relay message: %s", raw[:200])
        except WebSocketDisconnect:
            desk.disconnected(call.id, session)

    @app.post("/twilio/ended")
    async def ended(form: Form) -> Response:
        failed = form.get("SessionStatus") == "failed"
        if failed:
            log.error("session failed: %s %s", form.get("ErrorCode"), form.get("ErrorMessage"))
        desk.hung_up(form["CallSid"], failed=failed)
        if failed and form.get("CallStatus") == "in-progress":
            sorry = "Sorry, we lost Ruth for a moment. Please call back."
            return _xml(twiml.refuse(sorry))
        return _xml(twiml.goodbye())

    @app.post("/twilio/recording")
    async def recording(form: Form) -> Response:
        call = await desk.store.by_id(form["CallSid"])
        if call and form.get("RecordingStatus") == "completed":
            await desk.store.append(call.id, Recorded(sid=form["RecordingSid"]))
            desk.changed(call.id)
        return Response(status_code=204)

    @app.post("/twilio/usage")
    async def usage(form: Form) -> Response:
        """A Twilio usage trigger fired. Stop taking calls until a person looks."""
        log.error("usage trigger: %s", form.get("UsageCategory"))
        await desk.store.pause(True)
        return Response(status_code=204)


def _is_code(text: str) -> bool:
    return re.fullmatch(r"\d{6}", text) is not None


def _xml(body: str) -> Response:
    return Response(body, media_type="application/xml")


# --- the players' side ----------------------------------------------------------------------


class Site(BaseModel):
    phone_number: str
    browser_calls: bool
    model: str


class Pass(BaseModel):
    code: str
    token: str


class Opened(BaseModel):
    code: str


class Start(BaseModel):
    case: str = ""


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=300)


def _player_routes(app: FastAPI, desk: Desk, settings: Settings) -> None:
    starts = Window(settings.starts_per_hour, 3600)
    misses = Window(10, 60)
    asks = Window(40, 60)

    def visitor(request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return forwarded or (request.client.host if request.client else "unknown")

    Visitor = Annotated[str, Depends(visitor)]

    async def find(code: str, who: Visitor) -> Call:
        call = await desk.store.by_code(code) if _is_code(code) else None
        if call is None:
            if not misses.allow(who):  # case numbers are short, so guessing has to be slow
                raise HTTPException(429, "Too many tries. Wait a minute.")
            raise HTTPException(404, "No case with that number.")
        return call

    Found = Annotated[Call, Depends(find)]

    @app.get("/healthz")
    async def health() -> dict[str, bool]:
        return {"ok": True, "taking_calls": not await desk.store.paused()}

    @app.get("/api/site")
    async def site() -> Site:
        return Site(
            phone_number=settings.twilio_phone_number,
            browser_calls=settings.browser_calls,
            model=desk.model.name if desk.model else "written lines",
        )

    @app.post("/api/pass")
    async def browser_pass(who: Visitor) -> Pass:
        """Lets this page place one call to Ruth. It cannot call anyone else."""
        if not settings.browser_calls:
            raise HTTPException(503, "Calls from this page aren't switched on yet.")
        if not starts.allow(who):
            raise HTTPException(429, "You've started a lot of calls. Try again in an hour.")
        token = AccessToken(
            settings.twilio_account_sid,
            settings.twilio_api_key_sid,
            settings.twilio_api_key_secret.get_secret_value(),
            identity=f"web-{desk.hash_caller(who)[:16]}",
            ttl=600,
        )
        token.add_grant(VoiceGrant(outgoing_application_sid=settings.twilio_twiml_app_sid))
        return Pass(code=new_code(), token=token.to_jwt())

    @app.post("/api/calls")
    async def type_instead(body: Start, who: Visitor) -> Opened:
        """The same game in writing, for anyone who can't or would rather not talk."""
        if not starts.allow(who):
            raise HTTPException(429, "You've started a lot of calls. Try again in an hour.")
        try:
            call = await desk.accept(f"typed:{who}", "typed", case_id=body.case)
        except Refused as refusal:
            raise HTTPException(503, str(refusal)) from refusal

        async def nowhere(message: relay.Message) -> None: ...

        session = await desk.connect(call, nowhere, typed=True)
        session.feed(relay.Setup(type="setup", session_id=call.id, call_sid=call.id))
        return Opened(code=call.code)

    @app.post("/api/calls/{code}/ask", status_code=202)
    async def ask(body: Question, call: Found, who: Visitor) -> None:
        session = desk.session(call.id)
        if call.channel != "typed" or session is None:
            raise HTTPException(409, "This call is over.")
        if not asks.allow(who):
            raise HTTPException(429, "Slow down a little.")
        session.feed(relay.Prompt(type="prompt", voice_prompt=body.text))

    @app.get("/api/calls/{code}")
    async def look(call: Found) -> CallView:
        return await desk.look(call)

    @app.get("/api/calls/{code}/live")
    async def live(call: Found) -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            async for seen in desk.watch(call):
                yield f"data: {seen.model_dump_json()}\n\n" if seen else ": still here\n\n"

        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)

    @app.get("/api/calls/{code}/recording")
    async def play(call: Found) -> Response:
        sid = await _recording_sid(desk, call)
        if sid is None:
            raise HTTPException(404, "There is no recording for this call.")
        async with httpx2.AsyncClient(timeout=20) as client:
            sound = await client.get(_recording_url(settings, sid) + ".mp3", auth=_auth(settings))
        if sound.status_code != 200:
            raise HTTPException(502, "The recording isn't ready yet.")
        headers = {"Cache-Control": "private, max-age=3600"}
        return Response(sound.content, media_type="audio/mpeg", headers=headers)

    @app.delete("/api/calls/{code}", status_code=204)
    async def forget(call: Found) -> None:
        try:
            await _erase(desk, call)
        except (RuntimeError, httpx2.HTTPError) as error:
            raise HTTPException(502, "The recording wasn't deleted. Try again.") from error


async def _recording_sid(desk: Desk, call: Call) -> str | None:
    events = await desk.store.events(call.id)
    return next((e.sid for e in reversed(events) if isinstance(e, Recorded)), None)


def _recording_url(settings: Settings, sid: str) -> str:
    account = settings.twilio_account_sid
    return f"https://api.twilio.com/2010-04-01/Accounts/{account}/Recordings/{sid}"


def _auth(settings: Settings) -> Any:
    return (settings.twilio_account_sid, settings.twilio_auth_token.get_secret_value())


# --- pages ----------------------------------------------------------------------------------


def _pages(app: FastAPI) -> None:
    if not WEB.exists():
        return
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def page(path: str) -> FileResponse:
        if path.startswith(("api/", "twilio/")):
            raise HTTPException(404)
        file = (WEB / path).resolve()
        if path and file.is_file() and file.is_relative_to(WEB):
            return FileResponse(file)
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
