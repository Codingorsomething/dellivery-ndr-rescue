
import asyncio
import time
from contextlib import contextmanager
from contextvars import ContextVar

from app.tms import TMS


SESSION_TTL_SECONDS = 60 * 60

_sessions: dict[str, dict] = {}
_lock = asyncio.Lock()

_request_tms: ContextVar[TMS | None] = ContextVar(
    "evaluation_request_tms",
    default=None,
)


class EvaluationSessions:
    async def register(self, conversation_id: str, tms: TMS) -> None:
        async with _lock:
            previous = _sessions.pop(conversation_id, None)

            _sessions[conversation_id] = {
                "tms": tms,
                "created_at": time.monotonic(),
            }

        if previous is not None:
            await previous["tms"].aclose()

    async def get(self, conversation_id: str) -> TMS | None:
        async with _lock:
            session = _sessions.get(conversation_id)

            if session is None:
                return None

            expired = (
                time.monotonic() - session["created_at"]
                > SESSION_TTL_SECONDS
            )

            if expired:
                _sessions.pop(conversation_id, None)

        if expired:
            await session["tms"].aclose()
            return None

        return session["tms"]

    async def close_all(self) -> None:
        async with _lock:
            sessions = list(_sessions.values())
            _sessions.clear()

        await asyncio.gather(
            *(session["tms"].aclose() for session in sessions),
            return_exceptions=True,
        )


@contextmanager
def use_tms(tms: TMS):
    token = _request_tms.set(tms)
    try:
        yield
    finally:
        _request_tms.reset(token)


def get_request_tms(default: TMS | None) -> TMS | None:
    return _request_tms.get() or default
