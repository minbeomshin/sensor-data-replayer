from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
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

    def request(self, state_id: IdT, dto: object = None) -> None:
        with self._lock:
            super().request(state_id, dto)

    def tick(self) -> None:
        with self._lock:
            super().tick()
