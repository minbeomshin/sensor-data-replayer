from __future__ import annotations

from python_library.state import abState

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class WaitState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_proc_every_frame(self, owner: StreamerManager) -> None:
        pass
