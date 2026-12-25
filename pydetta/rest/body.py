import json
from typing import Any, Callable, Awaitable
from urllib.parse import parse_qs

from pydetta.rest.exceptions import HTTPException

Receive = Callable[[], Awaitable[dict[str, Any]]]


async def read_raw_body(scope: dict[str, Any], receive: Receive) -> tuple[bytes, Receive]:
    """Read request body once, cache it on scope, and return a replayable receive callable."""
    cached: bytes | None = scope.get("_pydetta_raw_body")
    if cached is not None:
        return cached, _make_replay_receive(cached)

    chunks: list[bytes] = []
    while True:
        message = await receive()
        msg_type = message.get("type")
        if msg_type == "http.request":
            body_part = message.get("body", b"")
            if body_part:
                chunks.append(body_part)
            if not message.get("more_body", False):
                break
        elif msg_type == "http.disconnect":
            break

    raw = b"".join(chunks)
    scope["_pydetta_raw_body"] = raw
    return raw, _make_replay_receive(raw)


def _make_replay_receive(raw: bytes) -> Receive:
    sent = False

    async def replay_receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    return replay_receive


async def parse_body(scope: dict[str, Any], receive: Receive) -> tuple[Any, Receive]:
    raw, replay_receive = await read_raw_body(scope, receive)
    if not raw:
        return {}, replay_receive

    headers = {
        k.decode("latin-1").lower(): v.decode("latin-1")
        for k, v in scope.get("headers", [])
    }
    content_type = headers.get("content-type", "").split(";")[0].strip().lower()

    if content_type in ("application/json", "") or content_type.endswith("+json"):
        try:
            return json.loads(raw.decode("utf-8")), replay_receive
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    if content_type == "application/x-www-form-urlencoded":
        parsed = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}, replay_receive

    return raw.decode("utf-8", errors="replace"), replay_receive