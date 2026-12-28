from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from enum import Enum

from python_library.state import StateMachine, abState


class LockedStateMachine[OwnerT, IdT: Enum](StateMachine[OwnerT, IdT]):
    """요청은 리스너 스레드에서, tick은 메인 루프에서 오는 프로세스의 상태 머신.

    예약 칸이 하나라서 잠그지 않으면 tick 도중에 온 요청을 상태가 돌려준 전환이 덮어써, 요청이 응답 없이 사라진다.
    """

    def __init__(
        self,
        owner: OwnerT,
        states: Mapping[IdT, Callable[[], abState[OwnerT, IdT]]],
        initial: IdT,
    ) -> None:
        self._lock = threading.RLock()
        super().__init__(owner, states, initial)

    @property
    def lock(self) -> AbstractContextManager[bool]:
        """상태를 확인하고 응답과 전환까지 마치는 동안 다른 스레드의 요청과 tick을 막을 때 쥔다."""
        return self._lock

    @property
    def next_id(self) -> IdT | None:
        """예약된 전환이 있으면 그 목적지, 없으면 현재 상태."""
        with self._lock:
            return self._current_id if self._pending is None else self._pending.id

    def request(self, state_id: IdT, dto: object = None) -> None:
        with self._lock:
            super().request(state_id, dto)

    def request_from(self, expected: IdT, target: IdT) -> bool:
        """현재 상태가 expected이고 예약된 전환이 없을 때만 target으로 전환한다. 전환했는지를 돌려준다."""
        with self._lock:
            if self._current_id != expected or self._pending is not None:
                return False
            self.request(target)
            return True

    def tick(self) -> None:
        with self._lock:
            super().tick()
