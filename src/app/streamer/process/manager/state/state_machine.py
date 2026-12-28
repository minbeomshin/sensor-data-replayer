from __future__ import annotations

from typing import ClassVar

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.close import CloseState
from app.streamer.process.manager.state.pause import PauseState
from app.streamer.process.manager.state.play import PlayState
from app.streamer.process.manager.state.seek import SeekState
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE
from app.streamer.process.manager.state.stop import StopState
from app.streamer.process.manager.state.wait import WaitState
from common.state.locked_state_machine import LockedStateMachine


class StreamerManagerStateMachine(LockedStateMachine[StreamerManager, E_STREAMER_MANAGER_STATE]):
    STATES: ClassVar = {
        E_STREAMER_MANAGER_STATE.WAIT: WaitState,
        E_STREAMER_MANAGER_STATE.PLAY: PlayState,
        E_STREAMER_MANAGER_STATE.PAUSE: PauseState,
        E_STREAMER_MANAGER_STATE.SEEK: SeekState,
        E_STREAMER_MANAGER_STATE.CLOSE: CloseState,
        E_STREAMER_MANAGER_STATE.STOP: StopState,
    }
    INITIAL: ClassVar = E_STREAMER_MANAGER_STATE.WAIT

    def __init__(self, owner: StreamerManager) -> None:
        super().__init__(owner, self.STATES, self.INITIAL)

    def request_from(self, expected: E_STREAMER_MANAGER_STATE, target: E_STREAMER_MANAGER_STATE) -> None:
        """현재 상태가 expected이고 예약된 전환이 없을 때만 target으로 전환한다."""
        with self._lock:
            if self._current_id == expected and self._pending is None:
                self.request(target)
