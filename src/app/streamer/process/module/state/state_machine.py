from __future__ import annotations

from typing import ClassVar

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.close import CloseState
from app.streamer.process.module.state.pause import PauseState
from app.streamer.process.module.state.play import PlayState
from app.streamer.process.module.state.seek import SeekState
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE
from app.streamer.process.module.state.stop import StopState
from app.streamer.process.module.state.wait import WaitState
from common.state.locked_state_machine import LockedStateMachine


class StreamerModuleStateMachine(LockedStateMachine[StreamerModule, E_STREAMER_MODULE_STATE]):
    STATES: ClassVar = {
        E_STREAMER_MODULE_STATE.WAIT: WaitState,
        E_STREAMER_MODULE_STATE.PLAY: PlayState,
        E_STREAMER_MODULE_STATE.PAUSE: PauseState,
        E_STREAMER_MODULE_STATE.SEEK: SeekState,
        E_STREAMER_MODULE_STATE.CLOSE: CloseState,
        E_STREAMER_MODULE_STATE.STOP: StopState,
    }
    INITIAL: ClassVar = E_STREAMER_MODULE_STATE.WAIT

    def __init__(self, owner: StreamerModule) -> None:
        super().__init__(owner, self.STATES, self.INITIAL)
