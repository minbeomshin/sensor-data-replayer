from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.seek import SeekReq

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class SeekState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_enter(self, owner: StreamerManager, dto: object) -> None:
        from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, SeekReq):
            raise TypeError(f"SeekState requires SeekReq: {dto!r}")

        # 전환을 예약한 뒤 재생이 실패했다. 모듈에 보내면 정지를 덮어쓴다.
        if owner.has_failed():
            owner.handle_seek_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
            return

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_SEEK_REQ,
            owner.get_active_sensors(),
            dto.start_time,
            rep_protocol_id=E_PROTOCOL_ID.INR_SEEK_REP,
        )

    def on_proc_every_frame(self, owner: StreamerManager) -> None:
        pass
