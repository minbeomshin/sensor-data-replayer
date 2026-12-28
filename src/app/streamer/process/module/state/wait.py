from __future__ import annotations

from python_library.state import abState

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE


class WaitState(abState[StreamerModule, E_STREAMER_MODULE_STATE]):
    def on_proc_every_frame(self, owner: StreamerModule) -> None:
        owner.notify_play_end()
