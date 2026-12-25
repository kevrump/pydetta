from dataclasses import asdict, is_dataclass
import json
from typing import Any

from pydantic_core import to_jsonable_python

from pydetta.rest.exceptions import HTTPException

# Handles what plain JSON can't, such as datetime, UUID, Decimal and Enum values
_json_encoder = json.JSONEncoder(default=to_jsonable_python)


def serialize_response(payload: Any) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    """Normalize handler return values into (status_code, asgi_headers, body_bytes)."""
    status_code = 200
    headers: dict[str, str] = {"content-type": "application/json; charset=utf-8"}

    if isinstance(payload, tuple) and len(payload) == 2 and isinstance(payload[1], int):
        body_obj, status_code = payload
    else:
        body_obj = payload

    if body_obj is None:
        return (204 if status_code == 200 else status_code), [], b""

    if isinstance(body_obj, bytes):
        headers["content-type"] = "application/octet-stream"
        raw_bytes = body_obj
    elif isinstance(body_obj, str):
        headers["content-type"] = "text/plain; charset=utf-8"
        raw_bytes = body_obj.encode("utf-8")
    else:
        normalized = _to_json_compatible(body_obj)
        raw_bytes = _json_encoder.encode(normalized).encode("utf-8")

    asgi_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in headers.items()
    ]
    return status_code, asgi_headers, raw_bytes


def serialize_error(exc: HTTPException) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    """Turn an HTTPException into (status_code, asgi_headers, body_bytes)."""
    headers = [(b"content-type", b"application/json; charset=utf-8")]
    for k, v in exc.headers.items():
        headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    return exc.status_code, headers, _json_encoder.encode({"detail": exc.detail}).encode("utf-8")


_JSON_SCALARS = frozenset({str, int, float, bool, type(None)})


def _to_json_compatible(obj: Any) -> Any:
    # Plain built-in types are the common case, so skip the model checks for them
    obj_type = type(obj)
    if obj_type in _JSON_SCALARS:
        return obj
    if obj_type is dict:
        return {str(k): _to_json_compatible(v) for k, v in obj.items()}
    if obj_type is list:
        return [_to_json_compatible(item) for item in obj]
    # Pydantic v2 BaseModel support without hard-requiring Pydantic if unused
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return obj.model_dump()
    # Pydantic v1 fallback
    if hasattr(obj, "dict") and callable(obj.dict):
        return obj.dict()
    if is_dataclass(obj) and not isinstance(obj, type):
        return asdict(obj)
    if isinstance(obj, dict):
        return {str(k): _to_json_compatible(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_json_compatible(item) for item in obj]
    return obj