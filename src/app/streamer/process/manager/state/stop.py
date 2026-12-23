from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.stop import StopReq

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class StopState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_enter(self, owner: StreamerManager, dto: object) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, StopReq):
            raise TypeError(f"StopState requires StopReq: {dto!r}")

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_STOP_REQ,
            owner.get_active_sensors(),
            rep_protocol_id=E_PROTOCOL_ID.INR_STOP_REP,
        )

    def on_proc_every_frame(self, owner: StreamerManager) -> None:
        pass
