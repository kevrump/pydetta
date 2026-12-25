import asyncio
from collections.abc import Coroutine
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Mapping, Optional, Union

if TYPE_CHECKING:
    import aiosqlite
    import asyncpg

    from pydetta.db.executors.base import DBExecutor


@dataclass
class TransactionState:
    conn: Union["asyncpg.Connection", "aiosqlite.Connection"]
    is_active: bool = False


# One entry per executor, so transactions on different databases stay separate.
# The mapping is replaced, never changed, because child tasks share the object.
_tx_states: ContextVar[Mapping["DBExecutor", TransactionState]] = ContextVar("pydetta_tx_states", default={})


def current_transaction(executor: "DBExecutor") -> Optional[TransactionState]:
    """Return the active transaction of `executor` in this task, if there is one."""
    state = _tx_states.get().get(executor)
    return state if state and state.is_active else None


def start_transaction(executor: "DBExecutor", conn: Any) -> None:
    _tx_states.set({**_tx_states.get(), executor: TransactionState(conn=conn, is_active=True)})


def end_transaction(executor: "DBExecutor") -> Optional[TransactionState]:
    """Forget the active transaction of `executor` and return it."""
    state = current_transaction(executor)
    if state:
        # Child tasks may still hold this state, so mark it as finished for them too
        state.is_active = False
        _tx_states.set({ex: st for ex, st in _tx_states.get().items() if ex is not executor})
    return state


async def run_to_completion(coro: Coroutine[Any, Any, Any]) -> Any:
    """Await `coro` and let it finish even if the calling task is cancelled."""
    task = asyncio.ensure_future(coro)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        if not task.done():
            await asyncio.wait([task])
        if not task.cancelled():
            task.exception()  # Mark as seen: the cancellation is what gets raised
        raise
